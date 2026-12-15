"""Evaluate teaching retrieval with local BGE-M3 and optional DeepSeek smoke calls."""

import argparse
import json
import math
import statistics
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contexts.teaching_assistant.application.services import (  # noqa: E402
    TeachingDelta,
    TeachingDone,
    TeachingService,
)
from contexts.teaching_assistant.domain.models import (  # noqa: E402
    ConversationMessage,
    ConversationMessagesPage,
    DocumentChunk,
)
from contexts.teaching_assistant.domain.rules import display_source_title  # noqa: E402
from contexts.teaching_assistant.infrastructure.json_index import (  # noqa: E402
    JsonKnowledgeRetriever,
    build_json_index,
)
from shared.infrastructure.config import Settings  # noqa: E402
from shared.infrastructure.embeddings import get_embeddings  # noqa: E402
from shared.infrastructure.llm.factory import get_llm  # noqa: E402
from shared.infrastructure.memory.in_memory import InMemoryStore  # noqa: E402

DEFAULT_DATASET = REPO_ROOT / "eval" / "datasets" / "teaching_assistant" / "retrieval_v1.json"
DEFAULT_CHUNKS = REPO_ROOT / "storage" / "teaching" / "chunks.jsonl"
DEFAULT_INDEX = REPO_ROOT / "storage" / "teaching" / "vector_index_bge_m3.json"
DEFAULT_RESULTS = REPO_ROOT / "eval" / "results" / "teaching_assistant" / "retrieval_v1.json"
MODEL_PATH = REPO_ROOT / "models" / "bge-m3"
PROMPT_PATH = (
    REPO_ROOT
    / "contexts"
    / "teaching_assistant"
    / "infrastructure"
    / "prompts"
    / "teaching_answer.md"
)


class _CaptureRepository:
    """In-memory repository used only for the local evaluation runner."""

    def __init__(self) -> None:
        self.messages: list[tuple[ConversationMessage, ConversationMessage]] = []

    def is_owned_by_other_student(self, conversation_id: str, student_id: str) -> bool:
        del conversation_id, student_id
        return False

    def save_exchange(
        self,
        user_message: ConversationMessage,
        assistant_message: ConversationMessage,
    ) -> None:
        self.messages.append((user_message, assistant_message))

    def list_messages(
        self,
        student_id: str,
        conversation_id: str,
        page: int,
        page_size: int,
    ) -> ConversationMessagesPage | None:
        items = sorted(
            (
                message
                for user_message, assistant_message in self.messages
                for message in (user_message, assistant_message)
                if message.student_id == student_id and message.conversation_id == conversation_id
            ),
            key=lambda message: (message.created_at, message.message_id),
        )
        if not items:
            return None
        start = (page - 1) * page_size
        return ConversationMessagesPage(
            conversation_id=conversation_id,
            items=tuple(items[start : start + page_size]),
            page=page,
            page_size=page_size,
            total=len(items),
        )


def _load_chunks(path: Path) -> list[DocumentChunk]:
    chunks = []
    for line in path.read_text(encoding="utf-8").splitlines():
        item = json.loads(line)
        chunks.append(
            DocumentChunk(
                chunk_id=str(item["chunkId"]),
                doc_name=str(item["docName"]),
                heading_path=tuple(str(value) for value in item["headingPath"]),
                video_id=str(item["videoId"]) if item.get("videoId") is not None else None,
                text=str(item["text"]),
                char_start=int(item["charStart"]),
                doc_id=str(item["docId"]) if item.get("docId") is not None else None,
                page=int(item["page"]) if item.get("page") is not None else None,
                char_end=int(item["charEnd"]) if item.get("charEnd") is not None else None,
            )
        )
    return chunks


def _pick_threshold(samples: Sequence[dict[str, Any]]) -> dict[str, float]:
    positives = [max(item["scores"], default=0.0) for item in samples if item["kind"] == "positive"]
    negatives = [max(item["scores"], default=0.0) for item in samples if item["kind"] == "negative"]
    best_threshold = 0.5
    best_balanced_accuracy = -1.0
    for step in range(101):
        threshold = step / 100
        true_positive = sum(score >= threshold for score in positives)
        true_negative = sum(score < threshold for score in negatives)
        sensitivity = true_positive / len(positives)
        specificity = true_negative / len(negatives)
        balanced_accuracy = (sensitivity + specificity) / 2
        if balanced_accuracy > best_balanced_accuracy:
            best_threshold = threshold
            best_balanced_accuracy = balanced_accuracy
    recommended_threshold = min(
        1.0,
        math.ceil(((min(positives) + max(negatives)) / 2) * 100) / 100,
    )
    recommended_accuracy = (
        sum(score >= recommended_threshold for score in positives) / len(positives)
        + sum(score < recommended_threshold for score in negatives) / len(negatives)
    ) / 2
    return {
        "recommendedThreshold": recommended_threshold,
        "recommendedBalancedAccuracy": round(recommended_accuracy, 4),
        "bestClassificationThreshold": round(best_threshold, 2),
        "bestBalancedAccuracy": round(best_balanced_accuracy, 4),
        "minimumPositiveTopScore": round(min(positives), 4),
        "maximumNegativeTopScore": round(max(negatives), 4),
    }


def _run_deepseek_smoke(
    samples: Sequence[dict[str, Any]],
    *,
    sample_ids: set[str],
    retriever: JsonKnowledgeRetriever,
    threshold: float,
    top_k: int,
) -> list[dict[str, Any]]:
    settings = Settings(
        _env_file=None,
        llm_provider="deepseek",
        embedding_provider="bge_m3",
        bge_m3_model_path=str(MODEL_PATH),
        teaching_score_threshold=threshold,
        teaching_top_k=top_k,
    )
    service = TeachingService(
        retriever=retriever,
        conversation_repository=_CaptureRepository(),  # type: ignore[arg-type]
        llm=get_llm(settings),
        memory=InMemoryStore(),
        system_prompt=PROMPT_PATH.read_text(encoding="utf-8"),
        top_k=top_k,
        score_threshold=threshold,
    )
    results = []
    selected = [
        sample for sample in samples if sample["id"] in sample_ids and sample["kind"] == "positive"
    ]
    for sample in selected:
        text_parts = []
        done = None
        for event in service.ask_stream(
            student_id="eval-student",
            conversation_id=f"eval-{sample['id']}",
            question=sample["input"],
        ):
            if isinstance(event, TeachingDelta):
                text_parts.append(event.text)
            elif isinstance(event, TeachingDone):
                done = event
        answer = "".join(text_parts)
        results.append(
            {
                "id": sample["id"],
                "answerLength": len(answer),
                "answerPreview": answer[:200],
                "sourceTitles": [source.title for source in done.sources] if done else [],
                "sourceCount": len(done.sources) if done else 0,
            }
        )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--chunks", type=Path, default=DEFAULT_CHUNKS)
    parser.add_argument("--index", type=Path, default=DEFAULT_INDEX)
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--rebuild-index", action="store_true")
    parser.add_argument("--deepseek-smoke", action="store_true")
    parser.add_argument(
        "--smoke-sample-ids",
        default="pos-001,pos-004,pos-008,pos-011",
        help="Comma-separated positive sample ids for 4 real DeepSeek calls.",
    )
    args = parser.parse_args()

    if not MODEL_PATH.exists():
        raise FileNotFoundError(f"BGE-M3 model not found: {MODEL_PATH}")
    if args.rebuild_index or not args.index.exists():
        chunks = _load_chunks(args.chunks)
        embeddings = get_embeddings(
            Settings(
                _env_file=None,
                embedding_provider="bge_m3",
                bge_m3_model_path=str(MODEL_PATH),
            )
        )
        build_json_index(chunks, embeddings, args.index)

    settings = Settings(
        _env_file=None,
        embedding_provider="bge_m3",
        bge_m3_model_path=str(MODEL_PATH),
    )
    retriever = JsonKnowledgeRetriever(args.index, get_embeddings(settings))
    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    samples = []
    for sample in dataset["samples"]:
        results = retriever.search(sample["input"], args.top_k)
        titles = [
            display_source_title(item.chunk.heading_path, item.chunk.doc_name) for item in results
        ]
        scores = [item.score for item in results]
        expected_titles = sample.get("expectedTitles", [])
        matching_ranks = [
            rank for rank, title in enumerate(titles, start=1) if title in expected_titles
        ]
        samples.append(
            {
                **sample,
                "retrievedTitles": titles,
                "scores": scores,
                "firstRelevantRank": matching_ranks[0] if matching_ranks else None,
            }
        )

    positives = [sample for sample in samples if sample["kind"] == "positive"]
    negatives = [sample for sample in samples if sample["kind"] == "negative"]
    threshold_metrics = _pick_threshold(samples)
    positive_scores = [sample["scores"][0] for sample in positives]
    negative_scores = [sample["scores"][0] for sample in negatives]
    metrics = {
        "sampleCount": len(samples),
        "positiveCount": len(positives),
        "negativeCount": len(negatives),
        "hitAt1": round(
            sum(sample["firstRelevantRank"] == 1 for sample in positives) / len(positives), 4
        ),
        "hitAt3": round(
            sum(
                sample["firstRelevantRank"] is not None and sample["firstRelevantRank"] <= 3
                for sample in positives
            )
            / len(positives),
            4,
        ),
        "meanReciprocalRank": round(
            statistics.mean(
                1 / sample["firstRelevantRank"] if sample["firstRelevantRank"] is not None else 0.0
                for sample in positives
            ),
            4,
        ),
        "positiveTopScoreMean": round(statistics.mean(positive_scores), 4),
        "negativeTopScoreMean": round(statistics.mean(negative_scores), 4),
        **threshold_metrics,
    }

    deepseek_results = None
    if args.deepseek_smoke:
        sample_ids = {item.strip() for item in args.smoke_sample_ids.split(",") if item.strip()}
        deepseek_results = _run_deepseek_smoke(
            samples,
            sample_ids=sample_ids,
            retriever=retriever,
            threshold=threshold_metrics["recommendedThreshold"],
            top_k=args.top_k,
        )

    payload = {
        "datasetVersion": dataset["version"],
        "generatedAt": datetime.now(UTC).isoformat(),
        "model": str(MODEL_PATH),
        "topK": args.top_k,
        "metrics": metrics,
        "samples": samples,
        "deepseekSmoke": deepseek_results,
    }
    args.results.parent.mkdir(parents=True, exist_ok=True)
    args.results.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    if deepseek_results is not None:
        print(json.dumps(deepseek_results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
