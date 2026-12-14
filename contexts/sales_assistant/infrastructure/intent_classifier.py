"""LLM-backed intent classifier with schema validation and one retry (D-29 / ACC-012)."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from contexts.sales_assistant.domain.models import (
    ConversationState,
    Intent,
    IntentDecision,
    SubjectTree,
)
from contexts.sales_assistant.domain.ports import SubjectTreePort
from shared.infrastructure.llm.port import LLMPort
from shared.infrastructure.observability.logging import get_logger

_PROMPT_PATH = Path(__file__).parent / "prompts" / "intent.md"


class _IntentPayload(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    intent: Intent
    parent_hint: str | None = Field(default=None, alias="parentHint")
    child_hint: str | None = Field(default=None, alias="childHint")
    rewritten_query: str | None = Field(default=None, alias="rewrittenQuery")


class LlmIntentClassifier:
    """Classify one message; invalid JSON is retried once, then degraded."""

    def __init__(
        self,
        llm: LLMPort,
        prompt_path: Path | None = None,
        tree_port: SubjectTreePort | None = None,
    ) -> None:
        self._llm = llm
        self._prompt = (prompt_path or _PROMPT_PATH).read_text(encoding="utf-8")
        self._tree_port = tree_port
        self._logger = get_logger("sales_assistant.intent")

    def classify(self, message: str, state: ConversationState) -> IntentDecision:
        context: dict[str, object] = {
            "message": message,
            "recentTurns": [{"role": turn.role, "text": turn.text} for turn in state.recent_turns],
            "lastCourses": [course.title for course in state.last_courses],
            "currentSelection": None,
        }
        if self._tree_port is not None:
            tree = self._tree_port.load()
            context["currentSelection"] = _current_selection_titles(tree, state)
            context["subjectOptions"] = [
                {
                    "parent": root.title,
                    "description": root.description,
                    "children": [child.title for child in root.children],
                }
                for root in tree.roots
            ]
        elif state.parent_id or state.child_id:
            context["currentSelection"] = {
                "parent": state.parent_id,
                "child": state.child_id,
            }
        messages = [
            {"role": "system", "content": self._prompt},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ]
        for attempt in range(2):
            result = self._llm.chat(
                messages,
                temperature=0.0,
                response_format={"type": "json_object"},
            )
            try:
                payload = _IntentPayload.model_validate_json(result.content)
            except ValidationError as exc:
                if attempt == 0:
                    continue
                self._logger.warning("sales.intent_parse_failed", error=str(exc)[:200])
                return IntentDecision(Intent.DIRECTION_GUIDE)
            return IntentDecision(
                intent=payload.intent,
                parent_hint=_clean(payload.parent_hint),
                child_hint=_clean(payload.child_hint),
                rewritten_query=_clean(payload.rewritten_query),
            )
        return IntentDecision(Intent.DIRECTION_GUIDE)


def _current_selection_titles(
    tree: SubjectTree, state: ConversationState
) -> dict[str, str | None] | None:
    if not state.parent_id and not state.child_id:
        return None
    parent_title: str | None = None
    child_title: str | None = None
    for root in tree.roots:
        if root.id == state.parent_id:
            parent_title = root.title
            for child in root.children:
                if child.id == state.child_id:
                    child_title = child.title
                    break
            break
    if parent_title is None and child_title is None:
        return None
    return {"parent": parent_title, "child": child_title}


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None
