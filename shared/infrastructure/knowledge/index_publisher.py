"""Atomic multi-target vector index publisher for teaching and sales knowledge bases."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.embeddings import EmbeddingsPort
from shared.infrastructure.knowledge.chunking import (
    DEFAULT_PDF_CHUNK_OVERLAP,
    DEFAULT_PDF_CHUNK_SIZE,
    KnowledgeChunk,
    split_markdown_for_knowledge,
)
from shared.infrastructure.knowledge.pdf_converter import write_atomic

KnowledgeTarget = Literal["teaching", "sales"]
INDEX_VERSION = 1
_EMBED_BATCH_SIZE = 16
DEFAULT_SALES_MD_CHUNK_SIZE = 1200


@dataclass(frozen=True, slots=True)
class PublishResult:
    """Result summary after publishing a reviewed document into a target vector index."""

    target: KnowledgeTarget
    doc_id: str
    doc_name: str
    chunk_count: int
    total_chunks: int
    index_path: Path
    chunks_path: Path
    receipt_path: Path
    skipped_unchanged: bool


@dataclass(frozen=True, slots=True)
class RemoveResult:
    """Result summary after removing a document's chunks from a target vector index."""

    target: KnowledgeTarget
    doc_id: str
    removed_chunks: int
    remaining_chunks: int
    index_path: Path


def resolve_index_path(target: KnowledgeTarget, settings: Settings | None = None) -> Path:
    """Resolve the active vector index path for `target`, isolating BGE-M3 from legacy indexes."""
    cfg = settings if settings is not None else get_settings()
    base = Path(cfg.teaching_index_path if target == "teaching" else cfg.sales_faq_index_path)
    provider = (cfg.embedding_provider or "fake").strip().lower()
    if provider != "bge_m3":
        return base

    if base.is_file():
        existing_provider, existing_dim = _inspect_index_metadata(base, target)
        if existing_provider and existing_provider != "bge_m3":
            return base.with_name(f"{base.stem}_bge_m3{base.suffix}")
        if existing_dim is not None and existing_dim != 1024:
            return base.with_name(f"{base.stem}_bge_m3{base.suffix}")
    return base


def _inspect_index_metadata(path: Path, target: KnowledgeTarget) -> tuple[str | None, int | None]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, None
    if not isinstance(payload, dict):
        return None, None
    provider = payload.get("embeddingProvider")
    dim = payload.get("embeddingDim")
    if isinstance(dim, int):
        return (str(provider) if provider else None), dim
    key = "items" if target == "teaching" else "chunks"
    entries = payload.get(key)
    if isinstance(entries, list) and entries and isinstance(entries[0], dict):
        vector = entries[0].get("vector")
        if isinstance(vector, list):
            return (str(provider) if provider else None), len(vector)
    return (str(provider) if provider else None), None


class KnowledgeIndexPublisher:
    """Idempotent, atomic vector index publisher supporting teaching & sales knowledge bases."""

    def __init__(
        self,
        *,
        embeddings: EmbeddingsPort,
        settings: Settings | None = None,
        embedding_provider: str | None = None,
    ) -> None:
        self._settings = settings if settings is not None else get_settings()
        self._embeddings = embeddings
        self._provider = (
            (embedding_provider or self._settings.embedding_provider or "fake").strip().lower()
        )

    def publish(
        self,
        *,
        target: KnowledgeTarget,
        markdown: str,
        doc_name: str,
        doc_id: str,
        revision: str,
        is_pdf: bool,
        pdf_pages: int | None = None,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
    ) -> PublishResult:
        """Chunk, embed, validate, and atomically publish a document into the target index."""
        if chunk_size is not None:
            size = chunk_size
        elif target == "sales" and not is_pdf:
            size = max(
                self._settings.pdf_chunk_size or DEFAULT_PDF_CHUNK_SIZE,
                DEFAULT_SALES_MD_CHUNK_SIZE,
            )
        else:
            size = self._settings.pdf_chunk_size or DEFAULT_PDF_CHUNK_SIZE
        overlap = chunk_overlap if chunk_overlap is not None else self._settings.pdf_chunk_overlap
        chunks = split_markdown_for_knowledge(
            markdown,
            doc_name=doc_name,
            doc_id=doc_id,
            is_pdf=is_pdf,
            pdf_pages=pdf_pages,
            chunk_size=size,
            chunk_overlap=overlap if overlap is not None else DEFAULT_PDF_CHUNK_OVERLAP,
        )
        if not chunks:
            raise ValueError("文档内容为空，无法切片入库")

        index_path = resolve_index_path(target, self._settings)
        existing_entries = self._load_existing_entries(index_path, target)

        id_field = "chunkId" if target == "teaching" else "faqId"
        kept_entries = [
            entry
            for entry in existing_entries
            if not _belongs_to_document(entry, doc_id=doc_id, doc_name=doc_name)
        ]
        existing_doc_entries = [
            entry
            for entry in existing_entries
            if _belongs_to_document(entry, doc_id=doc_id, doc_name=doc_name)
        ]

        new_metadata_rows = [_chunk_to_entry(chunk, target) for chunk in chunks]
        if _entries_match_metadata(existing_doc_entries, new_metadata_rows, id_field):
            chunks_path, receipt_path = self._export_receipt(
                target=target,
                doc_name=doc_name,
                doc_id=doc_id,
                revision=revision,
                entries=existing_doc_entries,
                index_path=index_path,
            )
            return PublishResult(
                target=target,
                doc_id=doc_id,
                doc_name=doc_name,
                chunk_count=len(chunks),
                total_chunks=len(existing_entries),
                index_path=index_path,
                chunks_path=chunks_path,
                receipt_path=receipt_path,
                skipped_unchanged=True,
            )

        vectors = self._embed_chunks(chunks)
        dim = len(vectors[0])
        if self._provider == "bge_m3" and dim != 1024:
            raise ValueError(f"BGE-M3 向量维度应为 1024，实际为 {dim}")
        for entry in kept_entries:
            existing_vec = entry.get("vector")
            if not isinstance(existing_vec, list) or len(existing_vec) != dim:
                raise ValueError("目标索引已有向量维度与当前编码器不一致，请使用独立索引或重建")

        new_entries = [
            row | {"vector": [float(v) for v in vector]}
            for row, vector in zip(new_metadata_rows, vectors, strict=True)
        ]
        combined = kept_entries + new_entries
        _validate_combined_entries(combined, id_field=id_field, expected_dim=dim)

        list_key = "items" if target == "teaching" else "chunks"
        payload = {
            "version": INDEX_VERSION,
            "embeddingProvider": self._provider,
            "embeddingDim": dim,
            list_key: combined,
        }
        write_atomic(
            index_path,
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
        )
        chunks_path, receipt_path = self._export_receipt(
            target=target,
            doc_name=doc_name,
            doc_id=doc_id,
            revision=revision,
            entries=new_entries,
            index_path=index_path,
        )
        return PublishResult(
            target=target,
            doc_id=doc_id,
            doc_name=doc_name,
            chunk_count=len(new_entries),
            total_chunks=len(combined),
            index_path=index_path,
            chunks_path=chunks_path,
            receipt_path=receipt_path,
            skipped_unchanged=False,
        )

    def remove(
        self,
        *,
        target: KnowledgeTarget,
        doc_id: str,
        doc_name: str | None = None,
    ) -> RemoveResult:
        """Remove every chunk belonging to a document from the active target index.

        When ``doc_name`` is provided, legacy entries that only carry ``docName``
        (no ``docId``) are matched too; otherwise only exact ``docId`` matches are
        removed, so a same-named already-published document stays intact. The
        index JSON file is always kept — even when the last chunk is removed —
        with a legal empty top-level structure, so retrievers never hit a
        missing-file 500. Atomic write refreshes ``st_mtime_ns`` for hot reload.
        """
        index_path = resolve_index_path(target, self._settings)
        if not index_path.is_file():
            return RemoveResult(
                target=target,
                doc_id=doc_id,
                removed_chunks=0,
                remaining_chunks=0,
                index_path=index_path,
            )
        try:
            payload = json.loads(index_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError("无法读取目标向量索引") from exc
        if not isinstance(payload, dict) or payload.get("version") != INDEX_VERSION:
            raise ValueError("不支持的目标向量索引格式版本")
        list_key = "items" if target == "teaching" else "chunks"
        entries = payload.get(list_key)
        if not isinstance(entries, list):
            raise ValueError(f"目标索引缺少列表字段 {list_key}")

        def _matches(entry: Any) -> bool:
            if not isinstance(entry, dict):
                return False
            if doc_name is None:
                return entry.get("docId") == doc_id
            return _belongs_to_document(entry, doc_id=doc_id, doc_name=doc_name)

        kept = [entry for entry in entries if not _matches(entry)]
        removed_count = len(entries) - len(kept)
        if removed_count == 0:
            return RemoveResult(
                target=target,
                doc_id=doc_id,
                removed_chunks=0,
                remaining_chunks=len(kept),
                index_path=index_path,
            )

        write_atomic(
            index_path,
            json.dumps(
                {
                    "version": INDEX_VERSION,
                    "embeddingProvider": payload.get("embeddingProvider", self._provider),
                    "embeddingDim": payload.get("embeddingDim"),
                    list_key: kept,
                },
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8"),
        )
        return RemoveResult(
            target=target,
            doc_id=doc_id,
            removed_chunks=removed_count,
            remaining_chunks=len(kept),
            index_path=index_path,
        )

    def _load_existing_entries(
        self, index_path: Path, target: KnowledgeTarget
    ) -> list[dict[str, Any]]:
        if not index_path.is_file():
            return []
        payload = json.loads(index_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or payload.get("version") != INDEX_VERSION:
            raise ValueError("不支持的目标向量索引格式版本")
        list_key = "items" if target == "teaching" else "chunks"
        entries = payload.get(list_key)
        if not isinstance(entries, list):
            raise ValueError(f"目标索引缺少列表字段 {list_key}")
        return [entry for entry in entries if isinstance(entry, dict)]

    def _embed_chunks(self, chunks: list[KnowledgeChunk]) -> list[list[float]]:
        texts = [_embedding_text(chunk) for chunk in chunks]
        vectors: list[list[float]] = []
        for offset in range(0, len(texts), _EMBED_BATCH_SIZE):
            batch = texts[offset : offset + _EMBED_BATCH_SIZE]
            encoded = self._embeddings.embed_documents(batch)
            if len(encoded) != len(batch):
                raise ValueError("向量化返回数量与切片数量不一致")
            vectors.extend(encoded)
        if not vectors or any(not vec for vec in vectors):
            raise ValueError("向量化结果不能为空")
        return vectors

    def _export_receipt(
        self,
        *,
        target: KnowledgeTarget,
        doc_name: str,
        doc_id: str,
        revision: str,
        entries: list[dict[str, Any]],
        index_path: Path,
    ) -> tuple[Path, Path]:
        safe_stem = Path(doc_name).stem or doc_id[:16]
        folder = Path(self._settings.knowledge_storage_dir) / target / "chunks" / safe_stem
        chunks_path = folder / "chunks.jsonl"
        receipt_path = folder / "receipt.json"
        stripped = [{k: v for k, v in entry.items() if k != "vector"} for entry in entries]
        chunks_bytes = "".join(
            json.dumps(row, ensure_ascii=False) + "\n" for row in stripped
        ).encode("utf-8")
        receipt = {
            "status": "published",
            "target": target,
            "docId": doc_id,
            "docName": doc_name,
            "markdownSha256": revision,
            "chunkCount": len(entries),
            "chunksFile": chunks_path.name,
            "chunksSha256": hashlib.sha256(chunks_bytes).hexdigest(),
            "indexPath": str(index_path),
            "embeddingProvider": self._provider,
            "publishedAt": datetime.now(UTC).isoformat(),
        }
        write_atomic(chunks_path, chunks_bytes)
        write_atomic(
            receipt_path,
            (json.dumps(receipt, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
        )
        return chunks_path, receipt_path


def _embedding_text(chunk: KnowledgeChunk) -> str:
    if chunk.heading_path:
        return "\n".join((*chunk.heading_path, chunk.text))
    return chunk.text


def _belongs_to_document(entry: dict[str, Any], *, doc_id: str, doc_name: str) -> bool:
    entry_doc_id = entry.get("docId")
    entry_doc_name = entry.get("docName")
    return (entry_doc_id is not None and entry_doc_id == doc_id) or (
        entry_doc_name is not None and entry_doc_name == doc_name
    )


def _chunk_to_entry(chunk: KnowledgeChunk, target: KnowledgeTarget) -> dict[str, Any]:
    if target == "teaching":
        return {
            "chunkId": chunk.chunk_id,
            "docId": chunk.doc_id,
            "docName": chunk.doc_name,
            "headingPath": list(chunk.heading_path),
            "videoId": None,
            "page": chunk.page,
            "charStart": chunk.char_start,
            "charEnd": chunk.char_end,
            "text": chunk.text,
            "reviewStatus": chunk.review_status,
        }
    title = chunk.heading_path[-1] if chunk.heading_path else chunk.doc_name
    if chunk.page is not None:
        page_label = f"第 {chunk.page} 页" if chunk.page > 0 else "未知页码"
        title = f"{chunk.doc_name} · {page_label}"
    return {
        "faqId": chunk.chunk_id,
        "docId": chunk.doc_id,
        "docName": chunk.doc_name,
        "title": title,
        "headingPath": list(chunk.heading_path),
        "page": chunk.page,
        "charStart": chunk.char_start,
        "charEnd": chunk.char_end,
        "text": chunk.text,
        "reviewStatus": chunk.review_status,
    }


def _entries_match_metadata(
    existing: list[dict[str, Any]],
    candidate: list[dict[str, Any]],
    id_field: str,
) -> bool:
    if len(existing) != len(candidate):
        return False
    for left, right in zip(existing, candidate, strict=True):
        if left.get(id_field) != right.get(id_field):
            return False
        for key, value in right.items():
            if left.get(key) != value:
                return False
    return True


def _validate_combined_entries(
    entries: list[dict[str, Any]],
    *,
    id_field: str,
    expected_dim: int,
) -> None:
    seen_ids: set[str] = set()
    for entry in entries:
        item_id = str(entry.get(id_field, ""))
        if not item_id or item_id in seen_ids:
            raise ValueError(f"索引切片 ID 重复或为空: {item_id}")
        seen_ids.add(item_id)
        vector = entry.get("vector")
        if not isinstance(vector, list) or len(vector) != expected_dim:
            raise ValueError("索引中存在维度不一致的向量")
