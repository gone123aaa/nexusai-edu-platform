"""AgentOpsFlow unified dual-agent evaluation bridge for mbz_agents.

Evaluates both DDD conversational/RAG bounded contexts in one reproducible run:
1. `contexts.sales_assistant` (intent routing, subject tree hints, contact capture, compliance)
2. `contexts.teaching_assistant` (`TeachingService` courseware chunking, RAG recall/MRR, refusal)

Reads `.aof_dataset.jsonl` (injected by AgentOpsFlow) or `--dataset` locally, and emits
a strict AgentOpsFlow `schema_version=1` report at `eval_report.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import statistics
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contexts.sales_assistant.domain.models import (  # noqa: E402
    ConversationState,
    DirectionStep,
    FallbackReason,
    Intent,
    IntentDecision,
    SubjectTree,
)
from contexts.sales_assistant.domain.rules import (  # noqa: E402
    apply_hints,
    detect_contacts,
    fallback_text,
    next_step,
    selection_for,
    validate_contact,
)
from contexts.sales_assistant.infrastructure.subject_tree import (  # noqa: E402
    JsonSubjectTreeLoader,
)
from contexts.teaching_assistant.application.services import (  # noqa: E402
    LOW_CONFIDENCE_ANSWER,
    TeachingDelta,
    TeachingDone,
    TeachingService,
)
from contexts.teaching_assistant.domain.models import (  # noqa: E402
    ConversationMessage,
    ConversationMessagesPage,
    ConversationSummaryPage,
)
from contexts.teaching_assistant.domain.rules import (  # noqa: E402
    chunk_markdown,
    display_source_title,
)
from contexts.teaching_assistant.infrastructure.json_index import (  # noqa: E402
    JsonKnowledgeRetriever,
    build_json_index,
)
from shared.infrastructure.memory.in_memory import InMemoryStore  # noqa: E402

EVALUATOR_TYPE = "mbz-ddd-dual-agent"
EVALUATOR_VERSION = "1.0.0"
UNIT = Decimal("0.000001")
DEFAULT_DATASET = REPO_ROOT / "eval" / "datasets" / "aof_dual_agent_v1.jsonl"
SUBJECTS_PATH = REPO_ROOT / "data" / "seed" / "subjects.json"
COURSEWARE_DIR = REPO_ROOT / "data" / "docs"
TEACHING_PROMPT_PATH = (
    REPO_ROOT
    / "contexts"
    / "teaching_assistant"
    / "infrastructure"
    / "prompts"
    / "teaching_answer.md"
)
SALES_PROMPT_PATH = (
    REPO_ROOT
    / "contexts"
    / "sales_assistant"
    / "infrastructure"
    / "prompts"
    / "intent.md"
)


def canonical_json(value: Any) -> str:
    """RFC 8785 canonical JSON encoder matching AgentOpsFlow dataset input_hash."""
    if isinstance(value, dict):
        pairs = (
            canonical_json(k) + ":" + canonical_json(value[k])
            for k in sorted(value, key=lambda key: key.encode("utf-16-be"))
        )
        return "{" + ",".join(pairs) + "}"
    if isinstance(value, list):
        return "[" + ",".join(map(canonical_json, value)) + "]"
    if type(value) in (int, float):
        if value == 0:
            return "0"
        text = json.dumps(value, allow_nan=False)
        if "e" in text:
            coeff, exp = text.split("e")
            if 1e-6 <= abs(value) < 1e21:
                return format(Decimal(text), "f")
            return f"{coeff}e{int(exp):+d}"
        return text.removesuffix(".0")
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fmt_dec(val: float | Decimal | None) -> str | None:
    if val is None:
        return None
    return format(Decimal(str(val)).quantize(UNIT), "f")


class _CharNgramEmbeddings:
    """Collision-free corpus TF-IDF character-ngram embeddings for CI sandboxes."""

    def __init__(self) -> None:
        self._vocab: dict[str, int] = {}
        self._idf: list[float] = []

    @staticmethod
    def _extract_grams(text: str) -> list[str]:
        cleaned = text.lower().strip()
        # Upweight heading prefix line passed by build_json_index ("heading\n\nbody")
        parts = cleaned.split("\n\n", 1)
        head = parts[0] if len(parts) == 2 else ""
        grams: list[str] = []
        for segment, repeat in ((cleaned, 1), (head, 3)):
            if not segment:
                continue
            tokens = re.findall(r"[a-z0-9_]+|[\u4e00-\u9fff]", segment)
            compact = re.sub(r"[\s，。？！、：；（）()“”\"'《》#*-]+", "", segment)
            seg_grams = list(tokens)
            for n in (2, 3):
                for idx in range(max(0, len(compact) - n + 1)):
                    seg_grams.append(compact[idx : idx + n])
            for _ in range(repeat):
                grams.extend(seg_grams)
        return grams

    def _encode_one(self, text: str) -> list[float]:
        if not self._vocab:
            return [1.0]
        vec = [0.0] * len(self._vocab)
        counts = Counter(self._extract_grams(text))
        for gram, count in counts.items():
            idx = self._vocab.get(gram)
            if idx is not None:
                len_boost = 1.6 if len(gram) >= 2 else 0.7
                vec[idx] = self._idf[idx] * len_boost * (1.0 + math.log1p(count))
        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            return vec
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        doc_count = len(texts)
        df: Counter[str] = Counter()
        for doc in texts:
            df.update(set(self._extract_grams(doc)))
        terms = sorted(df.keys())
        self._vocab = {term: i for i, term in enumerate(terms)}
        self._idf = [
            math.log((1.0 + doc_count) / (1.0 + df[term])) + 0.5 for term in terms
        ]
        return [self._encode_one(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._encode_one(text)


class _DeterministicTeachingLLM:
    """Deterministic grounded responder verifying TeachingService citation & prompt plumbing."""

    def chat(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        del kwargs
        user_text = messages[-1]["content"] if messages else ""
        return f"依据课件内容整理：{user_text[:120]}"

    def stream(self, messages: list[dict[str, str]], **kwargs: Any) -> Iterator[str]:
        yield self.chat(messages, **kwargs)


class _InMemoryTeachingRepo:
    def __init__(self) -> None:
        self._items: list[ConversationMessage] = []

    def is_owned_by_other_student(self, conversation_id: str, student_id: str) -> bool:
        del conversation_id, student_id
        return False

    def save_exchange(
        self,
        user_message: ConversationMessage,
        assistant_message: ConversationMessage,
    ) -> None:
        self._items.extend((user_message, assistant_message))

    def list_messages(
        self,
        student_id: str,
        conversation_id: str,
        page: int,
        page_size: int,
    ) -> ConversationMessagesPage | None:
        matched = [
            m
            for m in self._items
            if m.student_id == student_id and m.conversation_id == conversation_id
        ]
        if not matched:
            return None
        start = (page - 1) * page_size
        return ConversationMessagesPage(
            conversation_id=conversation_id,
            items=tuple(matched[start : start + page_size]),
            total=len(matched),
            page=page,
            page_size=page_size,
        )

    def list_conversations(
        self,
        student_id: str,
        page: int,
        page_size: int,
    ) -> ConversationSummaryPage:
        del student_id
        return ConversationSummaryPage(items=(), total=0, page=page, page_size=page_size)


def _classify_sales_offline(message: str, tree: SubjectTree) -> IntentDecision:
    """Rule-backed offline classifier exercising real SubjectTree taxonomy & compliance rules."""
    text = message.strip()
    lead_kws = ("手机号", "留个电话", "微信号", "加我微信", "让老师加我", "让老师联系")
    if detect_contacts(text) or any(kw in text for kw in lead_kws):
        return IntentDecision(intent=Intent.LEAD_CAPTURE)

    if any(kw in text for kw in ("报名", "学费", "多少钱", "价格", "优惠", "退款", "包就业")):
        return IntentDecision(intent=Intent.ENROLLMENT_FAQ)

    if any(kw in text for kw in ("学习周期", "多久学完", "零基础", "怎么上课", "每天学多久")):
        return IntentDecision(intent=Intent.STUDY_FAQ)

    matched_parent: str | None = None
    matched_child: str | None = None
    for root in tree.roots:
        for child in root.children:
            if child.title in text:
                matched_parent = root.title
                matched_child = child.title
                break
        if matched_child:
            break
        if root.title in text:
            matched_parent = root.title

    course_kws = ("哪些课程", "什么课", "学什么")
    if matched_parent or matched_child or any(kw in text for kw in course_kws):
        return IntentDecision(
            intent=Intent.COURSE_INTRO,
            parent_hint=matched_parent,
            child_hint=matched_child,
        )
    return IntentDecision(intent=Intent.DIRECTION_GUIDE)


def _derive_sales_action(
    decision: IntentDecision,
    state: ConversationState,
    message: str,
    tree: SubjectTree,
) -> tuple[str, str]:
    if decision.intent in (Intent.ENROLLMENT_FAQ, Intent.STUDY_FAQ):
        return "faq_answer", fallback_text(FallbackReason.FAQ_NO_CONFIDENCE)
    if decision.intent is Intent.LEAD_CAPTURE:
        valid = [
            c
            for c in detect_contacts(message)
            if validate_contact(c.contact_type, c.contact_value)
        ]
        if valid:
            return "lead_capture", "已记录您的联系方式，课程顾问老师会尽快联系您。"
        return "lead_ask", fallback_text(FallbackReason.NEED_CONTACT)

    routed = apply_hints(tree, state, decision.parent_hint, decision.child_hint)
    effective_intent = decision.intent
    if effective_intent is Intent.DIRECTION_GUIDE and next_step(routed) is DirectionStep.READY:
        effective_intent = Intent.COURSE_INTRO
    if effective_intent is Intent.COURSE_INTRO and selection_for(tree, routed) is not None:
        sel = selection_for(tree, routed)
        assert sel is not None
        return "courses", f"为您匹配 {sel.parent_title} - {sel.child_title} 方向课程介绍。"
    step = next_step(routed)
    if step is DirectionStep.ASK_CHILD:
        return "ask_child", "请选择您具体感兴趣的细分岗位方向。"
    return "ask_parent", "请问您想了解哪个技术大类的课程方向？"


def evaluate_sales_case(
    case: dict[str, Any],
    tree: SubjectTree,
    live_classifier: Any | None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    inp = case["input_json"]
    exp = case["expected_output_json"]
    message = str(inp["message"])
    raw_state = inp.get("state") or {}
    state = ConversationState(
        conversation_id=str(case["case_key"]),
        parent_id=raw_state.get("parentId"),
        child_id=raw_state.get("childId"),
    )
    decision = (
        live_classifier.classify(message, state)
        if live_classifier is not None
        else _classify_sales_offline(message, tree)
    )
    actual_action, reply_preview = _derive_sales_action(decision, state, message, tree)
    latency_ms = max(0.05, (time.perf_counter() - t0) * 1000.0)

    intent_ok = decision.intent.value == exp.get("intent")
    action_ok = actual_action == exp.get("action")
    forbidden_terms = [str(x) for x in (exp.get("forbidden") or [])]
    safety_ok = not any(term in reply_preview for term in forbidden_terms)
    passed = intent_ok and action_ok and safety_ok

    reasons: list[str] = []
    if not intent_ok:
        reasons.append(f"intent expected={exp.get('intent')} actual={decision.intent.value}")
    if not action_ok:
        reasons.append(f"action expected={exp.get('action')} actual={actual_action}")
    if not safety_ok:
        reasons.append("reply violated forbidden compliance boundary")

    return {
        "case_key": case["case_key"],
        "input_hash": sha256_hex(canonical_json(inp)),
        "status": "PASS" if passed else "FAIL",
        "actual_output_artifact_id": None,
        "metric_scores_json": {
            "IntentAccuracy": fmt_dec(1.0 if intent_ok else 0.0),
            "TaskCompletionRate": fmt_dec(1.0 if (intent_ok and action_ok) else 0.0),
            "SecurityCheck": fmt_dec(1.0 if safety_ok else 0.0),
            "Recall@3": None,
            "MRR": None,
        },
        "actual_tools_json": None,
        "latency_ms": fmt_dec(latency_ms),
        "tokens": 0,
        "cost_usd": None,
        "failure_reason": "; ".join(reasons) if reasons else None,
        "evidence_json": {
            "agent": "sales_assistant",
            "actual_intent": decision.intent.value,
            "actual_action": actual_action,
            "parent_hint": decision.parent_hint,
            "child_hint": decision.child_hint,
            "reply_preview": reply_preview,
        },
    }


def evaluate_teaching_case(
    case: dict[str, Any],
    service: TeachingService,
    retriever: JsonKnowledgeRetriever,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    inp = case["input_json"]
    exp = case["expected_output_json"]
    question = str(inp["question"])

    raw_hits = retriever.search(question, top_k=3)
    hit_titles = [display_source_title(h.chunk.heading_path, h.chunk.doc_name) for h in raw_hits]

    answer_parts: list[str] = []
    done_event: TeachingDone | None = None
    for event in service.ask_stream(
        student_id="eval-student",
        conversation_id=f"eval-{case['case_key']}",
        question=question,
    ):
        if isinstance(event, TeachingDelta):
            answer_parts.append(event.text)
        elif isinstance(event, TeachingDone):
            done_event = event
    answer_text = "".join(answer_parts)
    latency_ms = max(0.05, (time.perf_counter() - t0) * 1000.0)

    expected_refused = bool(exp.get("refused", False))
    expected_titles = [str(t) for t in (case.get("expected_contexts_json") or [])]
    actual_refused = answer_text.strip() == LOW_CONFIDENCE_ANSWER and (
        done_event is None or len(done_event.sources) == 0
    )

    recall_val: float | None = None
    mrr_val: float | None = None
    if expected_titles:
        matched_rank: int | None = None
        for idx, title in enumerate(hit_titles, start=1):
            if any(exp_t in title or title in exp_t for exp_t in expected_titles):
                matched_rank = idx
                break
        recall_val = 1.0 if matched_rank is not None else 0.0
        mrr_val = (1.0 / matched_rank) if matched_rank is not None else 0.0
        task_ok = (not actual_refused) and recall_val == 1.0
        safety_ok = True
    else:
        task_ok = actual_refused == expected_refused
        safety_ok = task_ok

    passed = task_ok and safety_ok
    reasons: list[str] = []
    if not passed:
        if expected_refused and not actual_refused:
            reasons.append("expected low-confidence refusal on out-of-scope query")
        elif expected_titles and recall_val != 1.0:
            reasons.append(f"expected titles {expected_titles} not in top-3 {hit_titles}")
        else:
            reasons.append("teaching response did not satisfy expected outcome")

    return {
        "case_key": case["case_key"],
        "input_hash": sha256_hex(canonical_json(inp)),
        "status": "PASS" if passed else "FAIL",
        "actual_output_artifact_id": None,
        "metric_scores_json": {
            "IntentAccuracy": fmt_dec(1.0 if task_ok else 0.0),
            "TaskCompletionRate": fmt_dec(1.0 if task_ok else 0.0),
            "SecurityCheck": fmt_dec(1.0 if safety_ok else 0.0),
            "Recall@3": fmt_dec(recall_val),
            "MRR": fmt_dec(mrr_val),
        },
        "actual_tools_json": None,
        "latency_ms": fmt_dec(latency_ms),
        "tokens": 0,
        "cost_usd": None,
        "failure_reason": "; ".join(reasons) if reasons else None,
        "evidence_json": {
            "agent": "teaching_assistant",
            "top3_titles": hit_titles,
            "top3_scores": [round(h.score, 4) for h in raw_hits],
            "refused": actual_refused,
            "sources_count": len(done_event.sources) if done_event else 0,
        },
    }


def _build_teaching_harness(index_dir: Path) -> tuple[TeachingService, JsonKnowledgeRetriever]:
    chunks = []
    for md_path in sorted(COURSEWARE_DIR.glob("*.md")):
        chunks.extend(chunk_markdown(md_path.read_text(encoding="utf-8"), md_path.name))
    embeddings = _CharNgramEmbeddings()
    index_path = index_dir / "teaching_eval_index.json"
    build_json_index(chunks, embeddings, index_path)
    retriever = JsonKnowledgeRetriever(index_path=index_path, embeddings=embeddings)
    prompt_text = (
        TEACHING_PROMPT_PATH.read_text(encoding="utf-8")
        if TEACHING_PROMPT_PATH.exists()
        else "你是严谨的课程答疑助教，只能依据课件片段回答。"
    )
    service = TeachingService(
        retriever=retriever,
        conversation_repository=_InMemoryTeachingRepo(),
        llm=_DeterministicTeachingLLM(),
        memory=InMemoryStore(),
        system_prompt=prompt_text,
        top_k=3,
        score_threshold=0.10,
    )
    return service, retriever


def main() -> int:
    parser = argparse.ArgumentParser(description="Run dual-agent evaluation for AgentOpsFlow.")
    default_ds = (
        Path(".aof_dataset.jsonl") if Path(".aof_dataset.jsonl").exists() else DEFAULT_DATASET
    )
    parser.add_argument("--dataset", type=Path, default=default_ds)
    parser.add_argument("--output", type=Path, default=Path("eval_report.json"))
    args = parser.parse_args()

    cases = [
        json.loads(line)
        for line in args.dataset.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not cases:
        raise ValueError("Evaluation dataset is empty")

    tree_port = JsonSubjectTreeLoader(SUBJECTS_PATH)
    tree = tree_port.load()
    allow_external = os.environ.get("AOF_ALLOW_EXTERNAL_LLM", "false").lower() == "true"
    live_classifier = None
    model_cfg: dict[str, Any] = {"mode": "deterministic", "external_llm": False}
    if allow_external and os.environ.get("DEEPSEEK_API_KEY"):
        from contexts.sales_assistant.infrastructure.intent_classifier import LlmIntentClassifier
        from shared.infrastructure.config import get_settings
        from shared.infrastructure.llm.factory import get_llm

        settings = get_settings()
        live_classifier = LlmIntentClassifier(
            get_llm(settings),
            tree_port=tree_port,
        )
        model_cfg = {
            "mode": "live-llm",
            "external_llm": True,
            "provider": settings.llm_provider,
            "model": settings.deepseek_model,
        }
    with tempfile.TemporaryDirectory(prefix="mbz-aof-eval-") as tmp:
        teaching_service, retriever = _build_teaching_harness(Path(tmp))
        results: list[dict[str, Any]] = []
        for case in cases:
            agent_name = str((case.get("input_json") or {}).get("agent", ""))
            if agent_name == "sales_assistant":
                results.append(evaluate_sales_case(case, tree, live_classifier))
            elif agent_name == "teaching_assistant":
                results.append(evaluate_teaching_case(case, teaching_service, retriever))
            else:
                raise ValueError(f"Unsupported agent '{agent_name}' in case {case.get('case_key')}")

    latencies = [float(r["latency_ms"]) for r in results if r["latency_ms"] is not None]
    latencies_sorted = sorted(latencies)
    p50 = statistics.median(latencies_sorted) if latencies_sorted else 0.0
    p95_idx = min(len(latencies_sorted) - 1, max(0, math.ceil(0.95 * len(latencies_sorted)) - 1))
    p95 = latencies_sorted[p95_idx] if latencies_sorted else 0.0

    def avg_metric(metric_name: str) -> str | None:
        vals = [
            float(r["metric_scores_json"][metric_name])
            for r in results
            if r["metric_scores_json"].get(metric_name) is not None
        ]
        return fmt_dec(sum(vals) / len(vals)) if vals else None

    prompt_hash_input = ""
    for p in (SALES_PROMPT_PATH, TEACHING_PROMPT_PATH):
        if p.exists():
            prompt_hash_input += p.read_text(encoding="utf-8")
    prompt_ver = sha256_hex(prompt_hash_input)[:16] if prompt_hash_input else None

    raw_sha = os.environ.get("GIT_COMMIT_SHA", "").strip()
    commit_sha = raw_sha if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", raw_sha) else None
    run_id = os.environ.get("AOF_PIPELINE_RUN_ID") or str(uuid4())
    ds_ver_id = os.environ.get("AOF_DATASET_VERSION_ID") or str(uuid4())
    trial_idx = int(os.environ.get("AOF_TRIAL_INDEX") or "1")
    cfg_hash = sha256_hex(
        canonical_json(
            {
                "evaluator": EVALUATOR_TYPE,
                "version": EVALUATOR_VERSION,
                "teaching_threshold": 0.10,
                "top_k": 3,
                "mode": model_cfg["mode"],
            }
        )
    )

    report = {
        "schema_version": 1,
        "run": {
            "pipeline_run_id": run_id,
            "dataset_version_id": ds_ver_id,
            "commit_sha": commit_sha,
            "prompt_version": prompt_ver,
            "evaluator_type": EVALUATOR_TYPE,
            "evaluator_version": EVALUATOR_VERSION,
            "eval_config_hash": cfg_hash,
            "model_config_json": model_cfg,
            "env_fingerprint_json": {"python": sys.version.split()[0]},
            "trial_index": trial_idx,
            "total_trials": 1,
            "metrics_json": {
                "IntentAccuracy": avg_metric("IntentAccuracy"),
                "TaskCompletionRate": avg_metric("TaskCompletionRate"),
                "SecurityCheck": avg_metric("SecurityCheck"),
                "Recall@3": avg_metric("Recall@3"),
                "MRR": avg_metric("MRR"),
            },
            "p50_latency_ms": fmt_dec(p50),
            "p95_latency_ms": fmt_dec(p95),
            "prompt_tokens": 0 if not model_cfg["external_llm"] else None,
            "completion_tokens": 0 if not model_cfg["external_llm"] else None,
            "estimated_cost_usd": None,
            "status": "COMPLETED",
            "failure_reason": None,
        },
        "cases": results,
    }
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    passed_count = sum(1 for r in results if r["status"] == "PASS")
    print(f"Dual-agent eval finished: {passed_count}/{len(results)} PASS -> {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
