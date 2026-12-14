"""FR-035 system monitoring use case (admin-owned, read-only)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from contexts.admin_console.application.document_import_service import AdminDocumentImportService
from contexts.admin_console.domain.models import AdminRole
from contexts.admin_console.domain.monitor_models import HealthCheck
from shared.infrastructure.config import Settings
from shared.infrastructure.db.models import AdminTask


class AdminMonitorService:
    """Aggregates health, token usage, and background task status."""

    def __init__(
        self,
        session: Session,
        settings: Settings,
        documents: AdminDocumentImportService,
    ) -> None:
        self._session = session
        self._settings = settings
        self._documents = documents

    def health(self) -> dict:
        checks = [
            self._check("backend", "ok", "服务运行中"),
            self._db_check(),
            self._index_check("教学向量索引", self._settings.teaching_index_path),
            self._index_check("营销问答向量索引", self._settings.sales_faq_index_path),
            self._dir_check("知识库存储目录", self._settings.knowledge_storage_dir),
        ]
        items = [{"name": c.name, "status": c.status, "detail": c.detail} for c in checks]
        healthy = all(c.status == "ok" for c in checks)
        return {"healthy": healthy, "items": items}

    def _check(self, name: str, status: str, detail: str) -> HealthCheck:
        return HealthCheck(name=name, status=status, detail=detail)

    def _db_check(self) -> HealthCheck:
        try:
            self._session.execute(text("SELECT 1"))
            return self._check("数据库", "ok", "连接正常")
        except Exception as exc:
            return self._check("数据库", "error", str(exc)[:120])

    def _index_check(self, name: str, path: str) -> HealthCheck:
        candidate = Path(path)
        if candidate.is_file():
            return self._check(name, "ok", str(candidate))
        return self._check(name, "missing", f"文件不存在: {candidate}")

    def _dir_check(self, name: str, path: str) -> HealthCheck:
        candidate = Path(path)
        if candidate.is_dir():
            return self._check(name, "ok", str(candidate))
        return self._check(name, "missing", f"目录不存在: {candidate}")

    def token_usage(self, days: int = 7) -> dict:
        """Read token usage from llm_usage table if present (wired by team leader)."""
        engine = self._session.get_bind()
        has_table = "llm_usage" in inspect(engine).get_table_names()
        if not has_table:
            return {
                "connected": False,
                "message": "token 用量表未接通（需组长在 LLM 出口落库），当前无数据",
                "items": [],
            }
        # Leading team leader: filter to the trailing N-day window so the stats
        # stay correct even when a single day has more than 10 models.
        since = (datetime.now(UTC) - timedelta(days=days - 1)).date().isoformat()
        rows = self._session.execute(
            text(
                "SELECT model, date, prompt_tokens, completion_tokens, call_count "
                "FROM llm_usage WHERE date >= :since "
                "ORDER BY date DESC LIMIT :limit"
            ),
            {"since": since, "limit": days * 10},
        ).fetchall()
        items = [
            {
                "model": r[0],
                "date": r[1].isoformat() if hasattr(r[1], "isoformat") else str(r[1]),
                "promptTokens": r[2],
                "completionTokens": r[3],
                "callCount": r[4],
            }
            for r in rows
        ]
        return {"connected": True, "items": items}

    def tasks(self, role: AdminRole, task_type: str | None = None) -> dict:
        """Merge document-import jobs (job.json) and AdminTask rows."""
        items: list[dict[str, Any]] = []
        admin_role = AdminRole.ADMIN
        if role in (admin_role, AdminRole.TEACHER) and task_type in (None, "document_import"):
            try:
                for job in self._documents.list_jobs(role):
                    items.append(
                        {
                            "taskId": job.get("id", ""),
                            "taskType": "document_import",
                            "status": job.get("status", ""),
                            "target": job.get("target", ""),
                            "filename": job.get("filename", ""),
                            "startedAt": job.get("createdAt", ""),
                            "finishedAt": job.get("publishedAt", ""),
                            "source": "job_file",
                        }
                    )
            except Exception:
                pass
        query = self._session.query(AdminTask)
        if task_type:
            query = query.filter(AdminTask.task_type == task_type)
        for row in query.order_by(AdminTask.started_at.desc()).limit(100).all():
            items.append(
                {
                    "taskId": row.task_id,
                    "taskType": row.task_type,
                    "status": row.status,
                    "detail": row.detail,
                    "startedAt": row.started_at.isoformat() if row.started_at else "",
                    "finishedAt": row.finished_at.isoformat() if row.finished_at else "",
                    "source": "admin_task",
                }
            )
        return {"items": items}

    def task_logs(self, task_id: str) -> dict:
        """Return logs for a task: AdminTask.detail + job.json process logs if any."""
        row = self._session.get(AdminTask, task_id)
        if row is not None:
            return {
                "taskId": task_id,
                "status": row.status,
                "detail": row.detail or {},
                "logs": (row.detail or {}).get("logs", []),
            }
        return {"taskId": task_id, "status": "unknown", "detail": {}, "logs": []}
