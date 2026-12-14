"""Runtime config override store with audit log for FR-034 (admin-owned)."""

import os
import tempfile
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from contexts.admin_console.domain.config_models import ConfigAuditRecord
from contexts.admin_console.domain.config_rules import is_whitelisted
from shared.common.exception.base import BadRequestError, InternalError
from shared.infrastructure.db.base import utcnow
from shared.infrastructure.db.models import AdminTask


class EnvConfigStore:
    """Parses/writes whitelisted keys in a runtime override env-format file.

    D-38: the writable target is a dedicated override file (default
    ``storage/runtime_config.env``), NOT ``.env`` / ``.env.prod``. This avoids
    touching secrets and survives container rebuilds when the storage dir is a
    mounted volume. Writes are mirrored into ``os.environ`` so the running
    process sees the new value immediately; ``get_settings`` cache is cleared by
    the application service. ``read_all`` returns the effective values with
    ``os.environ`` taking precedence (matching pydantic-settings at runtime).
    """

    def __init__(self, env_path: str | Path, session: Session) -> None:
        self._env_path = Path(env_path)
        self._session = session

    def read_all(self) -> dict[str, str]:
        """Return effective values of whitelisted keys only.

        Priority matches pydantic-settings at runtime: values written into
        ``os.environ`` (runtime writes, or injected by docker env_file) win over
        the override file. Non-whitelisted keys are never read back.
        """
        effective: dict[str, str] = {}
        if self._env_path.is_file():
            for line in self._env_path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or "=" not in stripped:
                    continue
                key, _, value = stripped.partition("=")
                key = key.strip()
                if is_whitelisted(key):
                    effective[key] = value.strip()
        for key, value in os.environ.items():
            if is_whitelisted(key):
                effective[key] = value
        return effective

    def write_values(self, updates: dict[str, str], operator: str) -> dict[str, str | None]:
        """Atomically upsert whitelisted values into the override file, mirror to
        ``os.environ``, and append one audit row per key. Returns key -> old value.

        Any non-whitelisted key is rejected outright: secrets (API keys, JWT
        secret, DB password) can never be written back through this path.
        """
        unsafe = [key for key in updates if not is_whitelisted(key)]
        if unsafe:
            raise BadRequestError(f"不支持写入非白名单配置: {', '.join(sorted(unsafe))}")

        current = self.read_all()
        old_values: dict[str, str | None] = {key: current.get(key) for key in updates}

        lines = (
            self._env_path.read_text(encoding="utf-8").splitlines()
            if self._env_path.is_file()
            else []
        )
        seen: set[str] = set()
        new_lines: list[str] = []
        for line in lines:
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and "=" in stripped:
                key = stripped.partition("=")[0].strip()
                if key in updates:
                    if key in seen:
                        continue
                    new_lines.append(f"{key}={updates[key]}")
                    seen.add(key)
                    continue
            new_lines.append(line)
        for key, value in updates.items():
            if key not in seen:
                new_lines.append(f"{key}={value}")

        self._atomic_write(new_lines)
        # Mirror into os.environ so the change takes effect in this process now.
        for key, value in updates.items():
            os.environ[key] = value
        self._append_audit(updates, old_values, operator)
        return old_values

    def _atomic_write(self, lines: list[str]) -> None:
        """Write via temp file + os.replace to avoid partial writes."""
        self._env_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=str(self._env_path.parent), prefix=".runtime.tmp-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write("\n".join(lines) + "\n")
            os.replace(tmp_name, self._env_path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise InternalError("配置写入失败") from None

    def _append_audit(
        self, updates: dict[str, str], old_values: dict[str, str | None], operator: str
    ) -> None:
        for key, new_value in updates.items():
            self._session.add(
                AdminTask(
                    task_id=str(uuid.uuid4()),
                    task_type="config_change",
                    status="success",
                    detail={
                        "configKey": key,
                        "oldValue": old_values.get(key),
                        "newValue": new_value,
                        "operator": operator,
                    },
                    started_at=utcnow(),
                    finished_at=utcnow(),
                )
            )
        self._session.commit()

    def list_audit(self, limit: int = 50) -> list[ConfigAuditRecord]:
        """Return recent config-change audit rows (newest first)."""
        rows = (
            self._session.query(AdminTask)
            .filter(AdminTask.task_type == "config_change")
            .order_by(AdminTask.started_at.desc())
            .limit(limit)
            .all()
        )
        records: list[ConfigAuditRecord] = []
        for row in rows:
            detail = row.detail or {}
            records.append(
                ConfigAuditRecord(
                    config_key=detail.get("configKey", ""),
                    old_value=detail.get("oldValue"),
                    new_value=detail.get("newValue", ""),
                    operator=detail.get("operator", ""),
                    changed_at=row.started_at.isoformat() if row.started_at else "",
                )
            )
        return records
