"""LLM-backed reply generator; only curated `ChatFacts` enter the prompt (D-29)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from contexts.sales_assistant.domain.models import (
    ChatFacts,
    Intent,
    SubjectSelection,
)
from shared.infrastructure.llm.port import LLMPort

_PROMPT_DIR = Path(__file__).parent / "prompts"
_PROMPT_FILES: dict[Intent, str] = {
    Intent.COURSE_INTRO: "course_intro.md",
    Intent.ENROLLMENT_FAQ: "faq.md",
    Intent.STUDY_FAQ: "faq.md",
}


class LlmReplyGenerator:
    def __init__(self, llm: LLMPort, prompt_dir: Path | None = None) -> None:
        self._llm = llm
        directory = prompt_dir or _PROMPT_DIR
        self._generic = (directory / "generic.md").read_text(encoding="utf-8")
        self._prompts = {
            intent: (directory / filename).read_text(encoding="utf-8")
            for intent, filename in _PROMPT_FILES.items()
        }

    def stream_reply(self, facts: ChatFacts) -> Iterator[str]:
        system_prompt = self._prompts.get(facts.intent, self._generic)
        history = list(facts.state.recent_turns)
        # The latest user turn is the current message; it goes in the facts
        # payload instead of being duplicated as a history message.
        if history and history[-1].role == "user":
            history = history[:-1]
        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        messages.extend({"role": turn.role, "content": turn.text} for turn in history)
        messages.append({"role": "user", "content": _facts_json(facts)})
        yield from self._llm.stream(messages, temperature=0.3)


def _facts_json(facts: ChatFacts) -> str:
    return json.dumps(_facts_payload(facts), ensure_ascii=False)


def _facts_payload(facts: ChatFacts) -> dict[str, Any]:
    return {
        "intent": facts.intent.value,
        "leadCaptured": facts.state.lead_captured,
        "message": facts.message,
        "subject": _subject_payload(facts.selection),
        "courses": [
            {
                "title": course.title,
                "durationMinutes": course.duration_minutes,
                "description": course.description,
            }
            for course in facts.courses
        ],
        "faq": [
            {"title": hit.title, "snippet": hit.snippet, "score": hit.score}
            for hit in facts.faq_hits
        ],
        "previousCourses": [
            {"title": course.title, "durationMinutes": course.duration_minutes}
            for course in facts.state.last_courses
        ]
        if facts.intent in (Intent.ENROLLMENT_FAQ, Intent.STUDY_FAQ)
        else [],
    }


def _subject_payload(selection: SubjectSelection | None) -> dict[str, str] | None:
    if selection is None:
        return None
    return {"parentTitle": selection.parent_title, "childTitle": selection.child_title}
