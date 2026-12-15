import json
import math
import re
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from contexts.teaching_assistant.domain.models import DocumentChunk, RetrievedChunk
from shared.infrastructure.embeddings import EmbeddingsPort

INDEX_VERSION = 1
RRF_K = 60
BM25_K1 = 1.5
BM25_B = 0.75
MAX_EXPANDED_CHUNK_CHARS = 2600
MAX_PARENT_EXPANSION_ANCHORS = 4
HYBRID_IDENTIFIER_BONUS = 0.10
HYBRID_LEXICAL_SMOOTHING = 5.0
MIN_HYBRID_RESCUE_DENSE = 0.55
MIN_IDENTIFIER_LENGTH = 3
_CANDIDATE_MULTIPLIER = 4
_MIN_CANDIDATE_POOL = 16
_IDENTIFIER_RE = re.compile(r"[A-Za-z0-9_@./+\-()]+")
_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+")


class JsonKnowledgeRetriever:
    """Hybrid dense/BM25 retriever with RRF ranking and leaf/parent context expansion."""

    def __init__(
        self,
        index_path: Path,
        embeddings: EmbeddingsPort,
        *,
        score_threshold: float = 0.0,
    ) -> None:
        if not 0 <= score_threshold <= 1:
            raise ValueError("score_threshold must be between 0 and 1")
        self._index_path = index_path
        self._embeddings = embeddings
        self._score_threshold = float(score_threshold)
        self._cached_mtime_ns: int | None = None
        self._cached_items: list[dict[str, Any]] = []
        self._cached_token_counts: list[Counter[str]] = []
        self._cached_token_lengths: list[int] = []
        self._cached_average_length = 0.0
        self._cached_identifiers: list[frozenset[str]] = []

    def search(self, query: str, top_k: int) -> list[RetrievedChunk]:
        if top_k <= 0:
            raise ValueError("top_k must be positive")

        items = self._load_items()
        if not items:
            return []

        query_vector = self._embeddings.embed_query(query)
        dense_scores: list[float] = []
        for item in items:
            vector = [float(value) for value in item["vector"]]
            dense_scores.append(max(0.0, _cosine_similarity(query_vector, vector)))

        dense_order = sorted(
            range(len(items)),
            key=lambda index: (
                -dense_scores[index],
                str(items[index]["chunkId"]),
            ),
        )
        lexical_scores = _bm25_scores(
            _tokenize(query),
            self._cached_token_counts,
            self._cached_token_lengths,
            self._cached_average_length,
        )
        query_identifiers = _identifier_tokens(query)
        hybrid_scores = [
            _hybrid_confidence(
                dense_scores[index],
                lexical_scores[index],
                query_identifiers,
                self._cached_identifiers[index],
            )
            for index in range(len(items))
        ]
        lexical_order = sorted(
            (index for index, score in enumerate(lexical_scores) if score > 0),
            key=lambda index: (
                -lexical_scores[index],
                str(items[index]["chunkId"]),
            ),
        )

        pool_size = max(_MIN_CANDIDATE_POOL, top_k * _CANDIDATE_MULTIPLIER)
        candidate_indices = set(dense_order[:pool_size]) | set(lexical_order[:pool_size])
        rrf_scores: dict[int, float] = {}
        for rank, index in enumerate(dense_order[:pool_size], start=1):
            rrf_scores[index] = rrf_scores.get(index, 0.0) + 1.0 / (RRF_K + rank)
        for rank, index in enumerate(lexical_order[:pool_size], start=1):
            rrf_scores[index] = rrf_scores.get(index, 0.0) + 1.0 / (RRF_K + rank)

        ranked_indices = sorted(
            candidate_indices,
            key=lambda index: (
                -rrf_scores.get(index, 0.0),
                -dense_scores[index],
                str(items[index]["chunkId"]),
            ),
        )
        grouped, positions = _neighbor_groups(items)
        parent_groups = _parent_sibling_groups(items)
        used_member_ids: set[str] = set()
        expanded_parent_keys: set[tuple[str, tuple[str, ...]]] = set()
        results: list[RetrievedChunk] = []
        for index in ranked_indices:
            hybrid_score = hybrid_scores[index]
            item = items[index]
            parent_key = _parent_expansion_key(item)
            include_parent_siblings = (
                parent_key is not None
                and hybrid_score >= self._score_threshold
                and parent_key not in expanded_parent_keys
                and len(expanded_parent_keys) < MAX_PARENT_EXPANSION_ANCHORS
            )
            expanded, leaf_member_ids = _expand_neighbors(
                index,
                items,
                grouped,
                positions,
                parent_groups,
                include_parent_siblings=include_parent_siblings,
            )
            if leaf_member_ids & used_member_ids:
                continue
            if include_parent_siblings and parent_key is not None:
                expanded_parent_keys.add(parent_key)
            # Parent siblings are borrowed context only. They remain eligible as
            # independent high-scoring hits so their precise source title is kept.
            used_member_ids.update(leaf_member_ids)
            results.append(
                RetrievedChunk(
                    chunk=_item_to_chunk(expanded),
                    score=hybrid_score,
                )
            )
            if len(results) >= top_k:
                break
        return results

    def _load_items(self) -> list[dict[str, Any]]:
        stat = self._index_path.stat()
        if self._cached_mtime_ns == stat.st_mtime_ns:
            return self._cached_items

        payload = json.loads(self._index_path.read_text(encoding="utf-8"))
        if payload.get("version") != INDEX_VERSION:
            raise ValueError("unsupported teaching index version")
        items = payload.get("items")
        if not isinstance(items, list):
            raise ValueError("teaching index items must be a list")

        self._cached_mtime_ns = stat.st_mtime_ns
        self._cached_items = items
        token_counts = [_token_counts(_item_search_text(item)) for item in items]
        self._cached_token_counts = token_counts
        self._cached_token_lengths = [sum(counts.values()) for counts in token_counts]
        self._cached_identifiers = [
            frozenset(_identifier_tokens(_item_search_text(item))) for item in items
        ]
        self._cached_average_length = (
            sum(self._cached_token_lengths) / len(self._cached_token_lengths)
            if self._cached_token_lengths
            else 0.0
        )
        return items


def build_json_index(
    chunks: Sequence[DocumentChunk],
    embeddings: EmbeddingsPort,
    output_path: Path,
) -> None:
    """Rebuild the local teaching index atomically."""

    vectors = embeddings.embed_documents([_embedding_text(chunk) for chunk in chunks])
    if len(vectors) != len(chunks):
        raise ValueError("embedding count does not match chunk count")

    items = []
    for chunk, vector in zip(chunks, vectors, strict=True):
        if not vector:
            raise ValueError("embedding vector must not be empty")
        entry: dict[str, Any] = {
            "chunkId": chunk.chunk_id,
            "docName": chunk.doc_name,
            "headingPath": list(chunk.heading_path),
            "videoId": chunk.video_id,
            "text": chunk.text,
            "charStart": chunk.char_start,
            "vector": [float(value) for value in vector],
        }
        if chunk.doc_id is not None:
            entry["docId"] = chunk.doc_id
        if chunk.page is not None:
            entry["page"] = chunk.page
        if chunk.char_end is not None:
            entry["charEnd"] = chunk.char_end
        items.append(entry)

    payload = {"version": INDEX_VERSION, "items": items}
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(output_path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    temporary_path.replace(output_path)


def _embedding_text(chunk: DocumentChunk) -> str:
    """Keep heading context in the vector while preserving raw snippet text."""

    return "\n".join((*chunk.heading_path, chunk.text))


def _item_search_text(item: dict[str, Any]) -> str:
    heading_path = "\n".join(str(value) for value in item.get("headingPath", []))
    return f"{heading_path}\n{item.get('text', '')}"


def _item_to_chunk(item: dict[str, Any]) -> DocumentChunk:
    return DocumentChunk(
        chunk_id=str(item["chunkId"]),
        doc_name=str(item["docName"]),
        heading_path=tuple(str(value) for value in item.get("headingPath", [])),
        video_id=str(item["videoId"]) if item.get("videoId") is not None else None,
        text=str(item["text"]),
        char_start=int(item["charStart"]),
        doc_id=str(item["docId"]) if item.get("docId") is not None else None,
        page=int(item["page"]) if item.get("page") is not None else None,
        char_end=int(item["charEnd"]) if item.get("charEnd") is not None else None,
    )


def _token_counts(text: str) -> Counter[str]:
    return Counter(_tokenize(text))


def _tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for match in _IDENTIFIER_RE.finditer(text):
        identifier = match.group(0).casefold()
        if any(character.isalnum() for character in identifier):
            tokens.append(identifier)
    for match in _CJK_RE.finditer(text):
        sequence = match.group(0)
        if len(sequence) == 1:
            tokens.append(sequence)
            continue
        if len(sequence) <= 8:
            tokens.append(sequence)
        tokens.extend(sequence[index : index + 2] for index in range(len(sequence) - 1))
    return tokens


def _bm25_scores(
    query_tokens: Sequence[str],
    document_tokens: Sequence[Counter[str]],
    document_lengths: Sequence[int],
    average_length: float,
) -> list[float]:
    if not document_tokens or not query_tokens:
        return [0.0 for _ in document_tokens]
    document_count = len(document_tokens)
    document_frequency: Counter[str] = Counter()
    for counts in document_tokens:
        document_frequency.update(counts.keys())

    scores = [0.0 for _ in document_tokens]
    for token in set(query_tokens):
        frequency = document_frequency[token]
        if not frequency:
            continue
        inverse_document_frequency = math.log(
            1.0 + (document_count - frequency + 0.5) / (frequency + 0.5)
        )
        for index, counts in enumerate(document_tokens):
            term_frequency = counts[token]
            if not term_frequency:
                continue
            length_ratio = document_lengths[index] / average_length if average_length > 0 else 0.0
            denominator = term_frequency + BM25_K1 * (1.0 - BM25_B + BM25_B * length_ratio)
            scores[index] += (
                inverse_document_frequency * term_frequency * (BM25_K1 + 1.0) / denominator
            )
    return scores


def _identifier_tokens(text: str) -> set[str]:
    tokens = set()
    for match in _IDENTIFIER_RE.finditer(text):
        token = match.group(0).casefold()
        if len(token) >= MIN_IDENTIFIER_LENGTH and any(character.isalnum() for character in token):
            tokens.add(token)
    return tokens


def _hybrid_confidence(
    dense_score: float,
    lexical_score: float,
    query_identifiers: set[str],
    item_identifiers: frozenset[str],
) -> float:
    """Give a bounded lexical-confidence bonus only to exact technical identifiers."""

    if dense_score < MIN_HYBRID_RESCUE_DENSE or lexical_score <= 0 or not query_identifiers:
        return dense_score
    matched = query_identifiers & item_identifiers
    if not matched:
        return dense_score
    coverage = len(matched) / len(query_identifiers)
    lexical_strength = lexical_score / (lexical_score + HYBRID_LEXICAL_SMOOTHING)
    bonus = HYBRID_IDENTIFIER_BONUS * coverage * lexical_strength
    return min(1.0, dense_score + bonus)


def _neighbor_groups(
    items: Sequence[dict[str, Any]],
) -> tuple[dict[tuple[str, tuple[str, ...]], list[int]], dict[int, int]]:
    grouped: dict[tuple[str, tuple[str, ...]], list[int]] = {}
    for index, item in enumerate(items):
        key = (
            _document_key(item),
            tuple(str(value) for value in item.get("headingPath", [])),
        )
        grouped.setdefault(key, []).append(index)
    positions: dict[int, int] = {}
    for indices in grouped.values():
        indices.sort(
            key=lambda index: (
                int(items[index].get("charStart", 0)),
                str(items[index].get("chunkId", "")),
            )
        )
        positions.update({index: position for position, index in enumerate(indices)})
    return grouped, positions


def _expand_neighbors(
    index: int,
    items: Sequence[dict[str, Any]],
    grouped: dict[tuple[str, tuple[str, ...]], list[int]],
    positions: dict[int, int],
    parent_groups: dict[tuple[str, tuple[str, ...]], list[list[int]]],
    *,
    include_parent_siblings: bool,
) -> tuple[dict[str, Any], set[str]]:
    item = items[index]
    heading_path = tuple(str(value) for value in item.get("headingPath", []))
    parent_key = _parent_expansion_key(item)
    key = (
        _document_key(item),
        heading_path,
    )
    indices = grouped[key]
    position = positions[index]
    leaf_selected: list[int] = [index]
    for neighbor_position in (position - 1, position + 1):
        if 0 <= neighbor_position < len(indices):
            leaf_selected.append(indices[neighbor_position])
    leaf_selected = list(dict.fromkeys(leaf_selected))

    sibling_candidates: list[int] = []
    if include_parent_siblings and parent_key is not None:
        sibling_sections = parent_groups.get(parent_key, [])
        anchor_section = next(
            (
                group_position
                for group_position, group in enumerate(sibling_sections)
                if index in group
            ),
            None,
        )
        if anchor_section is not None:
            section_order = [anchor_section]
            distance = 1
            while len(section_order) < len(sibling_sections):
                added = False
                for candidate in (anchor_section - distance, anchor_section + distance):
                    if 0 <= candidate < len(sibling_sections):
                        section_order.append(candidate)
                        added = True
                if not added:
                    break
                distance += 1
            for group_position in section_order:
                sibling_candidates.extend(sibling_sections[group_position])

    chosen: list[int] = []
    rendered: dict[int, str] = {}
    seen_rendered_paths: set[tuple[str, ...]] = set()
    text_length = 0
    for candidate in sorted(leaf_selected, key=lambda value: _item_position(items[value])):
        candidate_text = str(items[candidate]["text"])
        candidate_path = _heading_path(items[candidate])
        prefix = ""
        if include_parent_siblings and candidate_path and candidate_path not in seen_rendered_paths:
            prefix = f"{candidate_path[-1]}\n"
        rendered_text = f"{prefix}{candidate_text}"
        added_length = len(rendered_text) + (1 if chosen else 0)
        if text_length + added_length > MAX_EXPANDED_CHUNK_CHARS:
            continue
        chosen.append(candidate)
        rendered[candidate] = rendered_text
        seen_rendered_paths.add(candidate_path)
        text_length += added_length

    if index not in chosen:
        chosen = [index]
        fallback_text = str(item["text"])
        if include_parent_siblings and heading_path:
            fallback_text = f"{heading_path[-1]}\n{fallback_text}"
        text_length = len(fallback_text)
        rendered = {index: fallback_text}
        seen_rendered_paths = {heading_path}

    seen = set(chosen)
    for candidate in sibling_candidates:
        if candidate in seen:
            continue
        candidate_text = str(items[candidate]["text"])
        candidate_path = _heading_path(items[candidate])
        prefix = ""
        if candidate_path not in seen_rendered_paths and candidate_path:
            prefix = f"{candidate_path[-1]}\n"
        rendered_text = f"{prefix}{candidate_text}"
        added_length = len(rendered_text) + (1 if chosen else 0)
        if text_length + added_length > MAX_EXPANDED_CHUNK_CHARS:
            continue
        chosen.append(candidate)
        rendered[candidate] = rendered_text
        seen_rendered_paths.add(candidate_path)
        text_length += added_length
        seen.add(candidate)

    chosen.sort(key=lambda candidate: _item_position(items[candidate]))

    expanded = dict(item)
    expanded["text"] = "\n".join(rendered[candidate] for candidate in chosen)
    expanded["charStart"] = min(int(items[candidate]["charStart"]) for candidate in chosen)
    char_ends = [
        int(items[candidate]["charEnd"])
        for candidate in chosen
        if items[candidate].get("charEnd") is not None
    ]
    if char_ends:
        expanded["charEnd"] = max(char_ends)
    leaf_member_set = set(leaf_selected)
    leaf_member_ids = {
        str(items[candidate]["chunkId"]) for candidate in chosen if candidate in leaf_member_set
    }
    return expanded, leaf_member_ids


def _parent_sibling_groups(
    items: Sequence[dict[str, Any]],
) -> dict[tuple[str, tuple[str, ...]], list[list[int]]]:
    grouped: dict[tuple[str, tuple[str, ...]], dict[tuple[str, ...], list[int]]] = {}
    for index, item in enumerate(items):
        heading_path = tuple(str(value) for value in item.get("headingPath", []))
        if len(heading_path) < 2:
            continue
        parent_key = (_document_key(item), heading_path[:-1])
        grouped.setdefault(parent_key, {}).setdefault(heading_path, []).append(index)

    result: dict[tuple[str, tuple[str, ...]], list[list[int]]] = {}
    for parent_key, sections in grouped.items():
        ordered_sections = list(sections.values())
        for section in ordered_sections:
            section.sort(key=lambda candidate: _item_position(items[candidate]))
        ordered_sections.sort(key=lambda section: _item_position(items[section[0]]))
        result[parent_key] = ordered_sections
    return result


def _document_key(item: dict[str, Any]) -> str:
    return str(item.get("docId") or item.get("docName") or "")


def _heading_path(item: dict[str, Any]) -> tuple[str, ...]:
    return tuple(str(value) for value in item.get("headingPath", []))


def _parent_expansion_key(
    item: dict[str, Any],
) -> tuple[str, tuple[str, ...]] | None:
    heading_path = _heading_path(item)
    if item.get("page") is not None or len(heading_path) < 2:
        return None
    return (_document_key(item), heading_path[:-1])


def _item_position(item: dict[str, Any]) -> tuple[int, str]:
    return (
        int(item.get("charStart", 0)),
        str(item.get("chunkId", "")),
    )


def _cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right):
        raise ValueError("embedding dimensions do not match")
    left_norm = math.sqrt(sum(float(value) ** 2 for value in left))
    right_norm = math.sqrt(sum(float(value) ** 2 for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    dot = sum(float(a) * float(b) for a, b in zip(left, right, strict=True))
    return dot / (left_norm * right_norm)
