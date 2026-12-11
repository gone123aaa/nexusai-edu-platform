"""JSON-backed subject tree loader (D-20: data/seed/subjects.json is the only source)."""

from __future__ import annotations

import json
from pathlib import Path
from threading import Lock

from contexts.sales_assistant.domain.models import SubjectTree
from contexts.sales_assistant.domain.rules import parse_subject_tree
from shared.common.exception.base import InternalError

DEFAULT_SUBJECTS_PATH = Path(__file__).resolve().parents[3] / "data" / "seed" / "subjects.json"


class JsonSubjectTreeLoader:
    """Load, validate and cache the subject tree for the process lifetime."""

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path is not None else DEFAULT_SUBJECTS_PATH
        self._tree: SubjectTree | None = None
        self._lock = Lock()

    def load(self) -> SubjectTree:
        if self._tree is not None:
            return self._tree
        with self._lock:
            if self._tree is None:
                self._tree = self._read()
        return self._tree

    def _read(self) -> SubjectTree:
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise InternalError("分类树加载失败") from exc
        try:
            return parse_subject_tree(raw)
        except ValueError as exc:
            raise InternalError("分类树数据格式不合法") from exc
