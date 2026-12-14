"""Application service for PDF/Markdown upload, review, and atomic vector index publishing."""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from threading import Lock
from typing import Any
from uuid import uuid4

from contexts.admin_console.domain.models import AdminRole
from contexts.admin_console.domain.rules import allowed_sources_for_role, can_access_source
from shared.common.exception.base import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    InternalError,
    NotFoundError,
)
from shared.infrastructure.config import Settings
from shared.infrastructure.knowledge import (
    KnowledgeIndexPublisher,
    KnowledgeTarget,
    convert_pdf,
    has_marker_pagination,
    markdown_pages,
    render_pdf_page,
    resolve_marker_command,
    write_atomic,
)

MAX_PDF_BYTES = 32 * 1024 * 1024
MAX_MARKDOWN_CHARS = 500_000
logger = logging.getLogger(__name__)

PdfConverterFn = Callable[[str, Path, Path], tuple[str, int]]
PdfPageRendererFn = Callable[[str, Path, int], bytes]


class AdminDocumentImportService:
    """Manage multi-target (teaching / sales) PDF and Markdown document import jobs."""

    def __init__(
        self,
        *,
        settings: Settings,
        publisher: KnowledgeIndexPublisher,
        pdf_converter: PdfConverterFn = convert_pdf,
        pdf_page_renderer: PdfPageRendererFn = render_pdf_page,
    ) -> None:
        self._settings = settings
        self._root = Path(settings.knowledge_storage_dir)
        self._publisher = publisher
        self._pdf_converter = pdf_converter
        self._pdf_page_renderer = pdf_page_renderer
        self._lock = Lock()
        self._active_job_id: str | None = None

    def list_jobs(self, role: AdminRole, target: KnowledgeTarget | None = None) -> list[dict]:
        allowed = allowed_sources_for_role(role)
        targets = [target] if target is not None else sorted(allowed)
        for item in targets:
            if item not in allowed:
                raise ForbiddenError("当前角色无权访问该目标知识库")

        jobs: list[tuple[float, dict[str, Any]]] = []
        with self._lock:
            for item in targets:
                imports_dir = self._imports_dir(item)  # type: ignore[arg-type]
                if not imports_dir.is_dir():
                    continue
                for path in imports_dir.glob("*/job.json"):
                    try:
                        job = self._public_job(self._read_job_file(path))
                        jobs.append((path.stat().st_mtime, job))
                    except (OSError, ValueError):
                        continue
        jobs.sort(key=lambda pair: pair[0], reverse=True)
        return [job for _, job in jobs[:100]]

    def create_upload_job(
        self,
        role: AdminRole,
        *,
        target: KnowledgeTarget,
        filename: str,
        content: bytes,
    ) -> tuple[dict[str, Any], bool]:
        """Store uploaded PDF or Markdown; returns (job, needs_pdf_conversion)."""
        self._assert_target_access(role, target)
        clean_name = _validate_filename(filename)
        is_pdf = clean_name.lower().endswith(".pdf")

        if not content:
            raise BadRequestError("上传文件内容不能为空")
        if is_pdf:
            if len(content) > MAX_PDF_BYTES:
                raise BadRequestError("PDF 文件不能超过 32 MiB")
            if not content.startswith(b"%PDF-"):
                raise BadRequestError("文件内容不是有效的 PDF")
            # Fail fast if Marker executable is missing when using default converter
            if self._pdf_converter is convert_pdf:
                try:
                    resolve_marker_command(self._settings.marker_command)
                except FileNotFoundError as exc:
                    raise BadRequestError(str(exc)) from exc
        else:
            markdown_text = _decode_markdown(content)
            if not markdown_text.strip():
                raise BadRequestError("Markdown 文件内容不能为空")

        now_iso = datetime.now(UTC).isoformat()
        with self._lock:
            if is_pdf and self._active_job_id is not None:
                raise ConflictError("正在转换或入库另一份文档，请稍后重试")

            job_id = uuid4().hex
            folder = self._job_folder(target, job_id)
            doc_id = hashlib.sha256(content).hexdigest()
            md_filename = f"{Path(clean_name).stem}_{job_id[:8]}.md"

            if is_pdf:
                write_atomic(folder / "original.pdf", content)
                job: dict[str, Any] = {
                    "id": job_id,
                    "target": target,
                    "filename": clean_name,
                    "fileType": "pdf",
                    "docId": doc_id,
                    "status": "converting",
                    "pages": None,
                    "markdownFile": md_filename,
                    "revision": None,
                    "publishedRevision": None,
                    "chunks": None,
                    "totalChunks": None,
                    "error": None,
                    "createdAt": now_iso,
                    "updatedAt": now_iso,
                }
                self._save_job(folder, job)
                self._active_job_id = job_id
                return dict(job), True

            markdown_text = _decode_markdown(content)
            md_path = self._markdown_dir(target) / md_filename
            revision = self._write_draft_file(md_path, markdown_text)
            detected_pages = _detect_pages_if_paginated(markdown_text)
            job = {
                "id": job_id,
                "target": target,
                "filename": clean_name,
                "fileType": "markdown",
                "docId": doc_id,
                "status": "review",
                "pages": detected_pages,
                "markdownFile": md_filename,
                "revision": revision,
                "publishedRevision": None,
                "chunks": None,
                "totalChunks": None,
                "error": None,
                "createdAt": now_iso,
                "updatedAt": now_iso,
            }
            self._save_job(folder, job)
            return job | {"markdown": markdown_text}, False

    def run_pdf_conversion(self, target: KnowledgeTarget, job_id: str) -> dict[str, Any]:
        """Run Marker conversion for a queued PDF job (safe for background execution)."""
        folder = self._job_folder(target, job_id)
        try:
            job = self._read_job_file(folder / "job.json")
            with TemporaryDirectory(dir=folder) as work:
                markdown, page_count = self._pdf_converter(
                    self._settings.marker_command,
                    folder / "original.pdf",
                    Path(work) / "converted.md",
                )
            if len(markdown) > MAX_MARKDOWN_CHARS:
                raise ValueError("转换后的 Markdown 超过大小上限")
            md_path = self._markdown_dir(target) / Path(str(job["markdownFile"])).name
            revision = self._write_draft_file(md_path, markdown)
            with self._lock:
                self._save_job(
                    folder,
                    job,
                    status="review",
                    pages=page_count,
                    revision=revision,
                    error=None,
                    updatedAt=datetime.now(UTC).isoformat(),
                )
            return job
        except Exception as exc:
            logger.warning(
                "PDF conversion failed target=%s job=%s error=%s",
                target,
                job_id,
                type(exc).__name__,
            )
            with self._lock:
                if (folder / "job.json").is_file():
                    job = self._read_job_file(folder / "job.json")
                    self._save_job(
                        folder,
                        job,
                        status="conversion_failed",
                        error=str(exc) or type(exc).__name__,
                        updatedAt=datetime.now(UTC).isoformat(),
                    )
                    return job
            return {"id": job_id, "status": "conversion_failed", "error": str(exc)}
        finally:
            with self._lock:
                if self._active_job_id == job_id:
                    self._active_job_id = None

    def get_job(self, role: AdminRole, job_id: str) -> dict[str, Any]:
        target, folder, job = self._locate_job(role, job_id)
        with self._lock:
            public = self._public_job(job)
            if public.get("revision"):
                current, markdown = self._read_draft(target, public)
                return current | {"markdown": markdown}
            return public

    def get_pdf_page_image(self, role: AdminRole, job_id: str, page: int) -> bytes:
        """Render a physical page of an uploaded PDF job as PNG for side-by-side review."""
        _, folder, job = self._locate_job(role, job_id)
        if job.get("fileType") != "pdf":
            raise BadRequestError("仅 PDF 文档支持原页预览")
        total_pages = int(job.get("pages") or 0)
        if not 1 <= page <= total_pages:
            raise NotFoundError("请求的 PDF 页码超出范围")
        pdf_path = folder / "original.pdf"
        if not pdf_path.is_file():
            raise NotFoundError("原始 PDF 文件不存在")
        try:
            return self._pdf_page_renderer(self._settings.marker_command, pdf_path, page)
        except Exception as exc:
            logger.warning(
                "PDF page render failed job=%s page=%s error=%s", job_id, page, type(exc).__name__
            )
            raise InternalError("PDF 页面渲染失败") from exc

    def update_draft(
        self,
        role: AdminRole,
        job_id: str,
        *,
        markdown: str,
        revision: str,
    ) -> dict[str, Any]:
        target, folder, _ = self._locate_job(role, job_id)
        if len(markdown) > MAX_MARKDOWN_CHARS or not markdown.strip():
            raise BadRequestError("稿件内容不能为空或超过大小上限")

        with self._lock:
            job = self._read_job_file(folder / "job.json")
            if not job.get("revision"):
                raise ConflictError("当前文档尚未生成可编辑稿件")
            current, _ = self._read_draft(target, job)
            if current["status"] not in {"review", "publish_failed", "interrupted", "published"}:
                raise ConflictError("当前状态不允许编辑稿件")
            if current["revision"] != revision:
                raise ConflictError("稿件版本已变化，请刷新后再编辑")

            md_path = self._markdown_dir(target) / Path(str(job["markdownFile"])).name
            new_revision = self._write_draft_file(md_path, markdown)
            self._save_job(
                folder,
                job,
                status="review",
                revision=new_revision,
                error=None,
                updatedAt=datetime.now(UTC).isoformat(),
            )
            return job | {"markdown": markdown}

    def publish_job(
        self,
        role: AdminRole,
        job_id: str,
        *,
        revision: str,
        confirmed: bool,
    ) -> dict[str, Any]:
        if not confirmed:
            raise BadRequestError("请先勾选确认当前稿件版本后再入库")
        target, folder, _ = self._locate_job(role, job_id)

        with self._lock:
            if self._active_job_id is not None and self._active_job_id != job_id:
                raise ConflictError("正在处理另一份文档，请稍后重试")
            job = self._read_job_file(folder / "job.json")
            if not job.get("revision"):
                raise ConflictError("当前文档尚未生成可入库稿件")
            current, markdown = self._read_draft(target, job)
            if current["revision"] != revision:
                raise ConflictError("稿件已更新，请重新核对版本后再确认入库")
            if current["status"] not in {"review", "publish_failed", "interrupted", "published"}:
                raise ConflictError("当前状态不允许提交入库")
            self._save_job(
                folder,
                job,
                status="indexing",
                revision=current["revision"],
                error=None,
                updatedAt=datetime.now(UTC).isoformat(),
            )
            self._active_job_id = job_id

        try:
            result = self._publisher.publish(
                target=target,
                markdown=markdown,
                doc_name=str(job["filename"]),
                doc_id=str(job["docId"]),
                revision=revision,
                is_pdf=(job.get("fileType") == "pdf"),
                pdf_pages=job.get("pages"),
            )
            with self._lock:
                self._save_job(
                    folder,
                    job,
                    status="published",
                    chunks=result.chunk_count,
                    totalChunks=result.total_chunks,
                    publishedRevision=revision,
                    indexPath=str(result.index_path),
                    chunksPath=str(result.chunks_path),
                    receiptPath=str(result.receipt_path),
                    skippedUnchanged=result.skipped_unchanged,
                    error=None,
                    updatedAt=datetime.now(UTC).isoformat(),
                )
            return job
        except Exception as exc:
            logger.warning(
                "Knowledge index publish failed target=%s job=%s error=%s",
                target,
                job_id,
                type(exc).__name__,
            )
            with self._lock:
                self._save_job(
                    folder,
                    job,
                    status="publish_failed",
                    error=str(exc) or type(exc).__name__,
                    updatedAt=datetime.now(UTC).isoformat(),
                )
            raise InternalError(f"切片入库失败，已有索引保持不变：{exc}") from exc
        finally:
            with self._lock:
                if self._active_job_id == job_id:
                    self._active_job_id = None

    def delete_job(self, role: AdminRole, job_id: str) -> dict[str, Any]:
        """Delete an import job, removing its chunks from the vector index when published."""
        target, folder, job = self._locate_job(role, job_id)

        with self._lock:
            if self._active_job_id is not None:
                raise ConflictError("正在处理文档，请稍后再删除")
            job = self._read_job_file(folder / "job.json")
            if job.get("status") in {"converting", "indexing"}:
                raise ConflictError("正在处理文档，请稍后再删除")

            filename = str(job.get("filename", ""))
            published = job.get("status") == "published" or bool(job.get("publishedRevision"))
            other_same_name = self._has_other_published_same_name(target, job_id, filename)

            removed_from_index = False
            removed_chunks = 0
            remaining_chunks: int | None = None
            if published:
                # If another published job shares the filename, only match by docId so
                # the still-published document's chunks are never removed by name.
                result = self._publisher.remove(
                    target=target,
                    doc_id=str(job["docId"]),
                    doc_name=None if other_same_name else filename,
                )
                removed_from_index = result.removed_chunks > 0
                removed_chunks = result.removed_chunks
                remaining_chunks = result.remaining_chunks

            self._cleanup_local_files(target, folder, job, clean_chunks=not other_same_name)
            return {
                "id": job_id,
                "target": target,
                "filename": filename,
                "removedFromIndex": removed_from_index,
                "removedChunks": removed_chunks,
                "remainingChunks": remaining_chunks,
            }

    def _has_other_published_same_name(
        self, target: KnowledgeTarget, job_id: str, filename: str
    ) -> bool:
        if not filename:
            return False
        for path in self._imports_dir(target).glob("*/job.json"):
            try:
                other = self._read_job_file(path)
            except (OSError, ValueError):
                continue
            if other.get("id") == job_id or other.get("filename") != filename:
                continue
            if other.get("status") == "published" or bool(other.get("publishedRevision")):
                return True
        return False

    def _cleanup_local_files(
        self,
        target: KnowledgeTarget,
        folder: Path,
        job: dict[str, Any],
        *,
        clean_chunks: bool,
    ) -> None:
        """Remove the job folder, markdown draft, and (optionally) exported chunks/receipt."""
        shutil.rmtree(folder, ignore_errors=True)
        markdown_file = job.get("markdownFile")
        if markdown_file:
            (self._markdown_dir(target) / Path(str(markdown_file)).name).unlink(missing_ok=True)
        if clean_chunks:
            for key in ("chunksPath", "receiptPath"):
                recorded = job.get(key)
                if not recorded:
                    continue
                exported = Path(str(recorded))
                shutil.rmtree(exported.parent, ignore_errors=True)
            # Also remove by safe_stem so legacy jobs without recorded paths are cleaned.
            safe_stem = Path(str(job.get("filename", ""))).stem or str(job.get("docId", ""))[:16]
            if safe_stem:
                shutil.rmtree(
                    Path(self._settings.knowledge_storage_dir) / target / "chunks" / safe_stem,
                    ignore_errors=True,
                )

    def _assert_target_access(self, role: AdminRole, target: KnowledgeTarget) -> None:
        if not can_access_source(role, target):
            raise ForbiddenError("当前角色无权向该知识库导入文档")

    def _imports_dir(self, target: KnowledgeTarget) -> Path:
        return self._root / target / "imports"

    def _markdown_dir(self, target: KnowledgeTarget) -> Path:
        return self._root / target / "markdown"

    def _job_folder(self, target: KnowledgeTarget, job_id: str) -> Path:
        return self._imports_dir(target) / job_id

    def _locate_job(self, role: AdminRole, job_id: str) -> tuple[KnowledgeTarget, Path, dict]:
        if not job_id or any(ch not in "0123456789abcdef" for ch in job_id.lower()):
            raise NotFoundError("导入任务不存在")
        for target in ("teaching", "sales"):
            folder = self._job_folder(target, job_id)
            path = folder / "job.json"
            if path.is_file():
                self._assert_target_access(role, target)
                return target, folder, self._read_job_file(path)
        raise NotFoundError("导入任务不存在")

    def _read_job_file(self, path: Path) -> dict[str, Any]:
        if not path.is_file():
            raise NotFoundError("导入任务不存在")
        return json.loads(path.read_bytes())

    def _save_job(self, folder: Path, job: dict[str, Any], **updates: Any) -> None:
        job.update(updates)
        write_atomic(
            folder / "job.json",
            json.dumps(job, ensure_ascii=False, indent=2).encode("utf-8"),
        )

    def _public_job(self, job: dict[str, Any]) -> dict[str, Any]:
        if job.get("status") in {"converting", "indexing"} and self._active_job_id != job.get("id"):
            return job | {"status": "interrupted"}
        return dict(job)

    def _write_draft_file(self, path: Path, markdown: str) -> str:
        raw = markdown.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
        write_atomic(path, raw)
        return hashlib.sha256(raw).hexdigest()

    def _read_draft(self, target: KnowledgeTarget, job: dict[str, Any]) -> tuple[dict, str]:
        path = self._markdown_dir(target) / Path(str(job["markdownFile"])).name
        try:
            raw = path.read_bytes()
            markdown = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        except (OSError, UnicodeError) as exc:
            raise BadRequestError("无法读取本地 Markdown 稿件") from exc
        revision = hashlib.sha256(raw).hexdigest()
        current = self._public_job(job) | {"revision": revision, "draftPath": str(path)}
        published_rev = job.get("publishedRevision")
        if current.get("status") == "published" and published_rev and revision != published_rev:
            current["status"] = "review"
        return current, markdown


def _validate_filename(filename: str) -> str:
    clean = filename.strip()
    lower = clean.lower()
    if (
        not clean
        or len(clean) > 180
        or not (lower.endswith(".pdf") or lower.endswith(".md"))
        or PureWindowsPath(clean).is_reserved()
        or any(ord(ch) < 32 or ch in '/\\:*?"<>|' for ch in clean)
    ):
        raise BadRequestError("仅支持有效的 .pdf 或 .md 文件名")
    return clean


def _decode_markdown(content: bytes) -> str:
    try:
        text = content.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError as exc:
        raise BadRequestError("Markdown 文件必须为 UTF-8 编码") from exc
    if len(text) > MAX_MARKDOWN_CHARS:
        raise BadRequestError("Markdown 文件内容超过大小上限")
    return text


def _detect_pages_if_paginated(markdown: str) -> int | None:
    if not has_marker_pagination(markdown):
        return None
    try:
        return len(markdown_pages(markdown))
    except ValueError:
        return None
