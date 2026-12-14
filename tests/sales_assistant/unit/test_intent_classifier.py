import json

import pytest

from contexts.sales_assistant.domain.models import (
    ChatTurn,
    ConversationState,
    CourseCard,
    Intent,
)
from contexts.sales_assistant.domain.rules import parse_subject_tree
from contexts.sales_assistant.infrastructure.intent_classifier import LlmIntentClassifier
from shared.common.exception.base import LLMUnavailableError
from shared.infrastructure.llm.fake import FakeLLMAdapter


class _TreePort:
    def load(self):
        return parse_subject_tree(
            {
                "subjects": [
                    {
                        "id": "1",
                        "title": "人工智能",
                        "children": [{"id": "11", "title": "大模型应用开发岗"}],
                    }
                ]
            }
        )


def test_classify_parses_json_and_returns_hints() -> None:
    llm = FakeLLMAdapter(
        [json.dumps({"intent": "course_intro", "parentHint": "人工智能", "childHint": None})]
    )
    classifier = LlmIntentClassifier(llm)

    decision = classifier.classify("人工智能有哪些课", ConversationState("c1"))

    assert decision.intent is Intent.COURSE_INTRO
    assert decision.parent_hint == "人工智能"
    assert decision.child_hint is None
    assert len(llm.calls) == 1
    messages = llm.calls[0]
    assert messages[0]["role"] == "system"
    assert "意图分类器" in messages[0]["content"]
    assert messages[1]["role"] == "user"
    assert "人工智能有哪些课" in messages[1]["content"]


def test_classify_includes_canonical_subject_options() -> None:
    llm = FakeLLMAdapter([json.dumps({"intent": "course_intro", "parentHint": "人工智能"})])
    classifier = LlmIntentClassifier(llm, tree_port=_TreePort())

    classifier.classify("人工智能有哪些课", ConversationState("c1"))

    payload = json.loads(llm.calls[0][1]["content"])
    assert payload["subjectOptions"][0]["parent"] == "人工智能"
    assert payload["subjectOptions"][0]["children"] == ["大模型应用开发岗"]
    assert "逐字复制" in llm.calls[0][0]["content"]


def test_classify_parses_rewritten_query_and_includes_history() -> None:
    llm = FakeLLMAdapter(
        [json.dumps({"intent": "study_faq", "rewrittenQuery": "示例课程 零基础 适合吗"})]
    )
    classifier = LlmIntentClassifier(llm, tree_port=_TreePort())
    state = ConversationState(
        "c1",
        recent_turns=(
            ChatTurn("user", "有哪些课"),
            ChatTurn("assistant", "推荐示例课程"),
        ),
        last_courses=(CourseCard("c1", "示例课程", 60, "简介"),),
    )

    decision = classifier.classify("第一门适合零基础吗", state)

    assert decision.rewritten_query == "示例课程 零基础 适合吗"
    payload = json.loads(llm.calls[0][1]["content"])
    assert payload["recentTurns"][0] == {"role": "user", "text": "有哪些课"}
    assert payload["lastCourses"] == ["示例课程"]


def test_classify_retries_once_after_invalid_json() -> None:
    llm = FakeLLMAdapter(["not-json", json.dumps({"intent": "study_faq"})])
    classifier = LlmIntentClassifier(llm)

    decision = classifier.classify("学习周期多久", ConversationState("c1"))

    assert decision.intent is Intent.STUDY_FAQ
    assert len(llm.calls) == 2


def test_classify_falls_back_to_direction_guide_after_two_failures() -> None:
    llm = FakeLLMAdapter(["not-json", "still-not-json"])
    classifier = LlmIntentClassifier(llm)

    decision = classifier.classify("随便问问", ConversationState("c1"))

    assert decision.intent is Intent.DIRECTION_GUIDE
    assert decision.parent_hint is None
    assert decision.child_hint is None
    assert len(llm.calls) == 2


def test_classify_propagates_llm_unavailable() -> None:
    classifier = LlmIntentClassifier(FakeLLMAdapter(error=LLMUnavailableError("down")))

    with pytest.raises(LLMUnavailableError):
        classifier.classify("你好", ConversationState("c1"))


def test_classify_treats_blank_hints_as_none() -> None:
    llm = FakeLLMAdapter([json.dumps({"intent": "direction_guide", "parentHint": "  "})])
    classifier = LlmIntentClassifier(llm)

    decision = classifier.classify("想学编程", ConversationState("c1"))

    assert decision.parent_hint is None


def test_intent_prompt_separates_industry_and_career_faq_from_course_intro() -> None:
    llm = FakeLLMAdapter([json.dumps({"intent": "study_faq"})])
    classifier = LlmIntentClassifier(llm, tree_port=_TreePort())

    classifier.classify("AI有哪些岗位？哪些前途好？", ConversationState("c1"))

    system_prompt = llm.calls[0][0]["content"]
    assert "行业岗位" in system_prompt
    assert "就业" in system_prompt
    assert "本平台" in system_prompt or "开设" in system_prompt


def test_classify_includes_subject_descriptions() -> None:
    class _DescTreePort:
        def load(self):
            return parse_subject_tree(
                {
                    "subjects": [
                        {
                            "id": "1",
                            "title": "后端开发",
                            "description": "覆盖 Java 核心、企业级框架、系统架构与全链路实战项目。",
                            "children": [{"id": "11", "title": "框架技术"}],
                        }
                    ]
                }
            )

    llm = FakeLLMAdapter([json.dumps({"intent": "course_intro", "parentHint": "后端开发"})])
    classifier = LlmIntentClassifier(llm, tree_port=_DescTreePort())
    classifier.classify("Java企业级框架在哪个方向学？", ConversationState("c1"))
    payload = json.loads(llm.calls[0][1]["content"])
    assert "企业级框架" in payload["subjectOptions"][0]["description"]


def test_classify_sends_current_selection_titles_without_echoing_hint_keys() -> None:
    llm = FakeLLMAdapter(
        [json.dumps({"intent": "course_intro", "parentHint": "人工智能", "childHint": None})]
    )
    classifier = LlmIntentClassifier(llm, tree_port=_TreePort())
    state = ConversationState("c1", parent_id="1", child_id="11")

    classifier.classify("我想换个方向了解", state)

    payload = json.loads(llm.calls[0][1]["content"])
    assert "parentHint" not in payload
    assert "childHint" not in payload
    assert payload["currentSelection"] == {"parent": "人工智能", "child": "大模型应用开发岗"}
    system_prompt = llm.calls[0][0]["content"]
    assert "currentSelection" in system_prompt
    assert "切换" in system_prompt
