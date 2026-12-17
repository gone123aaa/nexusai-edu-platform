from collections.abc import Iterator

import pytest

from contexts.sales_assistant.application.services import (
    ChatDelta,
    ChatDone,
    SalesChatService,
)
from contexts.sales_assistant.domain import rules
from contexts.sales_assistant.domain.models import (
    ContactType,
    ConversationState,
    CourseCard,
    FaqHit,
    FollowStatus,
    Intent,
    IntentDecision,
    LeadDraft,
    OptionLevel,
    StoredLead,
)
from shared.common.exception.base import BadRequestError, LLMUnavailableError


def _tree():
    return rules.parse_subject_tree(
        {
            "subjects": [
                {
                    "id": "1",
                    "title": "人工智能",
                    "children": [
                        {"id": "11", "title": "大模型应用开发岗"},
                        {"id": "12", "title": "大模型算法开发岗"},
                    ],
                },
                {
                    "id": "2",
                    "title": "前端开发",
                    "children": [{"id": "21", "title": "JavaScript"}],
                },
            ]
        }
    )


class FakeClassifier:
    def __init__(self, decision: IntentDecision) -> None:
        self.decision = decision
        self.calls: list[tuple[str, ConversationState]] = []

    def classify(self, message: str, state: ConversationState) -> IntentDecision:
        self.calls.append((message, state))
        return self.decision


class FakeTree:
    def __init__(self) -> None:
        self.tree = _tree()
        self.calls = 0

    def load(self):
        self.calls += 1
        return self.tree


class FakeCatalog:
    def __init__(self, courses: list[CourseCard] | None = None) -> None:
        self.courses = list(courses or [])
        self.calls = []

    def list_courses(self, selection):
        self.calls.append(selection)
        return list(self.courses)


class FakeFaq:
    def __init__(self, hits: list[FaqHit] | None = None) -> None:
        self.hits = list(hits or [])
        self.calls: list[tuple[str, int]] = []

    def search(self, query: str, *, top_k: int = 3) -> list[FaqHit]:
        self.calls.append((query, top_k))
        return list(self.hits)


class FakeReplier:
    def __init__(self, chunks: list[str] | None = None, error: Exception | None = None) -> None:
        self.chunks = list(chunks if chunks is not None else ["默认回答"])
        self.error = error
        self.calls = []

    def stream_reply(self, facts) -> Iterator[str]:
        self.calls.append(facts)
        if self.error is not None:
            raise self.error
        yield from self.chunks


class FakeLeads:
    def __init__(self) -> None:
        self.upserts: list[tuple[LeadDraft, str]] = []

    def upsert(self, draft: LeadDraft, *, conversation_id: str) -> StoredLead:
        self.upserts.append((draft, conversation_id))
        return StoredLead(
            lead_id="lead-1",
            conversation_id=conversation_id,
            contact_type=draft.contact_type,
            contact_value=draft.contact_value,
            intent_direction=draft.intent_direction,
            follow_status=FollowStatus.NEW,
            vip_reported=True,
        )

    def find_by_conversation(self, conversation_id: str) -> list[StoredLead]:
        return []


class FakeVip:
    def __init__(self) -> None:
        self.reported: list[StoredLead] = []

    def report(self, lead: StoredLead) -> bool:
        self.reported.append(lead)
        return True


class FakeLog:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def append_turn(
        self,
        *,
        conversation_id: str,
        user_message: str,
        assistant_message: str,
        sources: list[dict],
        meta: dict | None,
    ) -> str:
        self.calls.append(
            {
                "conversation_id": conversation_id,
                "user_message": user_message,
                "assistant_message": assistant_message,
                "sources": sources,
                "meta": meta,
            }
        )
        return "msg-1"


class FakeState:
    def __init__(self, state: ConversationState | None = None) -> None:
        self.state = state or ConversationState("c1")
        self.saved: list[ConversationState] = []

    def load(self, conversation_id: str) -> ConversationState:
        return self.state

    def save(self, state: ConversationState) -> None:
        self.state = state
        self.saved.append(state)


class Harness:
    def __init__(
        self,
        *,
        decision: IntentDecision,
        courses: list[CourseCard] | None = None,
        faq_hits: list[FaqHit] | None = None,
        replier: FakeReplier | None = None,
        state: ConversationState | None = None,
        threshold: float = 0.5,
    ) -> None:
        self.classifier = FakeClassifier(decision)
        self.tree = FakeTree()
        self.catalog = FakeCatalog(courses)
        self.faq = FakeFaq(faq_hits)
        self.replier = replier or FakeReplier()
        self.leads = FakeLeads()
        self.vip = FakeVip()
        self.log = FakeLog()
        self.state = FakeState(state)
        self.service = SalesChatService(
            tree_port=self.tree,
            classifier=self.classifier,
            catalog=self.catalog,
            faq_retriever=self.faq,
            reply_generator=self.replier,
            lead_repository=self.leads,
            vip_reporter=self.vip,
            conversation_log=self.log,
            state_store=self.state,
            faq_score_threshold=threshold,
        )

    def run(self, message: str = "你好", conversation_id: str = "c1"):
        return list(self.service.prepare(conversation_id, message).events())


def test_first_turn_asks_parent_and_logs_both_messages() -> None:
    harness = Harness(decision=IntentDecision(Intent.DIRECTION_GUIDE))
    events = harness.run("想学编程")

    assert [type(event) for event in events] == [ChatDelta, ChatDone]
    delta, done = events
    assert done.message_id == "msg-1"
    assert "人工智能" in delta.text and "前端开发" in delta.text
    assert done.intent is Intent.DIRECTION_GUIDE
    assert done.subject is None
    assert [option.level for option in done.options] == [OptionLevel.PARENT, OptionLevel.PARENT]
    assert done.courses == ()
    assert done.sources == ()
    assert done.lead_captured is False

    assert harness.replier.calls == []
    assert len(harness.log.calls) == 1
    logged = harness.log.calls[0]
    assert logged["user_message"] == "想学编程"
    assert logged["assistant_message"] == delta.text
    assert logged["meta"]["intent"] == "direction_guide"
    assert logged["meta"]["subject"] is None
    assert harness.state.state.last_intent is Intent.DIRECTION_GUIDE
    assert harness.state.state.recent_user_messages == ("想学编程",)


def test_parent_hint_asks_for_child() -> None:
    harness = Harness(decision=IntentDecision(Intent.DIRECTION_GUIDE, parent_hint="人工智能"))
    events = harness.run("想学人工智能")

    done = events[-1]
    assert done.intent is Intent.DIRECTION_GUIDE
    assert "大模型应用开发岗" in events[0].text
    assert [option.id for option in done.options] == ["11", "12"]
    assert all(option.level is OptionLevel.CHILD for option in done.options)
    assert harness.state.state.parent_id == "1"


def test_child_selection_returns_course_intro_from_catalog() -> None:
    courses = [CourseCard("c1", "示例课程", 88, "课程简介")]
    harness = Harness(
        decision=IntentDecision(
            Intent.DIRECTION_GUIDE, parent_hint="人工智能", child_hint="大模型应用开发岗"
        ),
        courses=courses,
        replier=FakeReplier(["推荐", "课程"]),
    )
    events = harness.run("人工智能 大模型应用开发岗")

    assert [event.text for event in events[:-1]] == ["推荐", "课程"]
    done = events[-1]
    assert done.intent is Intent.COURSE_INTRO
    assert done.subject is not None
    assert done.subject.child_title == "大模型应用开发岗"
    assert done.courses == tuple(courses)
    assert done.options == ()

    assert len(harness.catalog.calls) == 1
    assert harness.catalog.calls[0].child_id == "11"
    assert harness.replier.calls[0].courses == tuple(courses)
    assert len(harness.log.calls) == 1
    assert harness.log.calls[0]["meta"]["intent"] == "course_intro"
    assert harness.log.calls[0]["meta"]["subject"]["childId"] == "11"


def test_course_intro_without_selection_asks_direction_and_skips_catalog() -> None:
    harness = Harness(decision=IntentDecision(Intent.COURSE_INTRO))
    events = harness.run("有什么课程")

    done = events[-1]
    assert done.intent is Intent.DIRECTION_GUIDE
    assert "人工智能" in events[0].text
    assert harness.catalog.calls == []
    assert harness.replier.calls == []


def test_course_intro_with_parent_hint_asks_child_without_catalog() -> None:
    harness = Harness(decision=IntentDecision(Intent.COURSE_INTRO, parent_hint="人工智能"))
    events = harness.run("人工智能有哪些课")

    done = events[-1]
    assert done.intent is Intent.DIRECTION_GUIDE
    assert "大模型应用开发岗" in events[0].text
    assert harness.catalog.calls == []
    assert harness.state.state.parent_id == "1"


def test_course_intro_with_child_hint_goes_straight_to_courses() -> None:
    courses = [CourseCard("c1", "示例课程", 88, "课程简介")]
    harness = Harness(
        decision=IntentDecision(Intent.COURSE_INTRO, child_hint="大模型应用开发岗"),
        courses=courses,
        replier=FakeReplier(["推荐"]),
    )
    events = harness.run("大模型应用开发岗学什么")

    done = events[-1]
    assert done.intent is Intent.COURSE_INTRO
    assert done.subject is not None
    assert done.subject.parent_title == "人工智能"
    assert done.subject.child_title == "大模型应用开发岗"
    assert done.courses == tuple(courses)
    assert harness.catalog.calls[0].child_id == "11"


def test_no_matching_courses_uses_fixed_fallback_without_llm() -> None:
    state = ConversationState("c1", parent_id="1", child_id="11")
    harness = Harness(decision=IntentDecision(Intent.COURSE_INTRO), state=state)
    events = harness.run("大模型应用开发岗有哪些课")

    done = events[-1]
    assert done.intent is Intent.COURSE_INTRO
    assert done.courses == ()
    assert done.subject is not None and done.subject.child_id == "11"
    assert "没有上架" in events[0].text
    assert harness.replier.calls == []
    assert len(harness.catalog.calls) == 1


def test_faq_hits_are_used_as_sources() -> None:
    hits = [FaqHit("faq-enroll-01", "怎么报名？", "报名分三步。", 0.9)]
    harness = Harness(
        decision=IntentDecision(Intent.ENROLLMENT_FAQ),
        faq_hits=hits,
        replier=FakeReplier(["报名一般"]),
    )
    events = harness.run("怎么报名")

    done = events[-1]
    assert done.intent is Intent.ENROLLMENT_FAQ
    assert done.sources == tuple(hits)
    assert harness.replier.calls[0].faq_hits == tuple(hits)
    assert harness.log.calls[0]["sources"] == [
        {
            "faqId": "faq-enroll-01",
            "title": "怎么报名？",
            "snippet": "报名分三步。",
            "score": 0.9,
        }
    ]


def test_faq_low_confidence_uses_fixed_text_without_llm() -> None:
    hits = [FaqHit("faq-enroll-01", "怎么报名？", "报名分三步。", 0.1)]
    harness = Harness(decision=IntentDecision(Intent.STUDY_FAQ), faq_hits=hits)
    events = harness.run("学习周期多久")

    done = events[-1]
    assert done.sources == ()
    assert "无法可靠回答" in events[0].text
    assert harness.replier.calls == []


def test_lead_capture_with_contact_writes_lead_and_reports_vip() -> None:
    harness = Harness(decision=IntentDecision(Intent.LEAD_CAPTURE))
    events = harness.run("我的手机号是 17612345678")

    done = events[-1]
    assert done.intent is Intent.LEAD_CAPTURE
    assert done.lead_captured is True
    assert "联系方式" in events[0].text
    assert len(harness.leads.upserts) == 1
    draft, conversation_id = harness.leads.upserts[0]
    assert conversation_id == "c1"
    assert draft.contact_type is ContactType.PHONE
    assert draft.contact_value == "17612345678"
    assert len(harness.vip.reported) == 1
    assert harness.log.calls[0]["meta"]["intent"] == "lead_capture"


def test_lead_capture_without_contact_asks_for_contact() -> None:
    harness = Harness(decision=IntentDecision(Intent.LEAD_CAPTURE))
    events = harness.run("我想报名")

    done = events[-1]
    assert done.lead_captured is False
    assert "手机号" in events[0].text
    assert harness.leads.upserts == []
    assert harness.vip.reported == []


def test_lead_capture_accepts_wechat() -> None:
    harness = Harness(decision=IntentDecision(Intent.LEAD_CAPTURE))
    harness.run("微信：coder_2026")

    draft, _ = harness.leads.upserts[0]
    assert draft.contact_type is ContactType.WECHAT
    assert draft.contact_value == "coder_2026"


def test_empty_message_is_rejected() -> None:
    harness = Harness(decision=IntentDecision(Intent.DIRECTION_GUIDE))

    with pytest.raises(BadRequestError):
        harness.service.prepare("c1", "   ")

    assert harness.log.calls == []


def test_faq_search_uses_rewritten_query_for_follow_up() -> None:
    harness = Harness(
        decision=IntentDecision(Intent.STUDY_FAQ, rewritten_query="示例课程 零基础"),
        faq_hits=[FaqHit("faq-1", "零基础", "可以学。", 0.9)],
        replier=FakeReplier(["可以学"]),
    )

    events = harness.run("第一门适合零基础吗")

    assert harness.faq.calls[0][0] == "示例课程 零基础"
    assert events[-1].sources[0].faq_id == "faq-1"


def test_course_turn_remembers_last_courses_and_assistant_turn() -> None:
    courses = [CourseCard("c1", "示例课程", 88, "简介")]
    harness = Harness(
        decision=IntentDecision(
            Intent.DIRECTION_GUIDE, parent_hint="人工智能", child_hint="大模型应用开发岗"
        ),
        courses=courses,
        replier=FakeReplier(["推荐这门课"]),
    )

    harness.run("人工智能 大模型应用开发岗")

    assert harness.state.state.last_courses == tuple(courses)
    assert harness.state.state.recent_turns[-1].role == "assistant"
    assert harness.state.state.recent_turns[-1].text == "推荐这门课"


def test_reply_failure_does_not_write_conversation_log() -> None:
    state = ConversationState("c1", parent_id="1", child_id="11")
    harness = Harness(
        decision=IntentDecision(Intent.COURSE_INTRO),
        courses=[CourseCard("c1", "示例课程", 88, "简介")],
        replier=FakeReplier(error=LLMUnavailableError("down")),
        state=state,
    )

    prepared = harness.service.prepare("c1", "有哪些课")
    with pytest.raises(LLMUnavailableError):
        list(prepared.events())

    assert harness.log.calls == []


def test_study_faq_retrieves_faq_even_after_subject_is_selected() -> None:
    state = ConversationState("c1", parent_id="1", child_id="11")
    hits = [FaqHit("faq-ai-roles", "AI有哪些岗位？哪些前途好？", "AI 岗位分三层。", 0.8)]
    harness = Harness(
        decision=IntentDecision(Intent.STUDY_FAQ),
        courses=[CourseCard("c1", "示例课程", 88, "简介")],
        faq_hits=hits,
        replier=FakeReplier(["AI 岗位分三层"]),
        state=state,
    )

    events = harness.run("AI有哪些岗位？哪些前途好？")

    done = events[-1]
    assert done.intent is Intent.STUDY_FAQ
    assert done.sources == tuple(hits)
    assert done.courses == ()
    assert harness.catalog.calls == []
    assert harness.faq.calls == [("AI有哪些岗位？哪些前途好？", 3)]


def test_lead_captured_persists_in_state_for_follow_up_turns() -> None:
    hits = [FaqHit("faq-enroll-01", "报名流程", "先交费再报到。", 0.9)]
    harness = Harness(
        decision=IntentDecision(Intent.LEAD_CAPTURE),
        faq_hits=hits,
        replier=FakeReplier(["报名流程说明"]),
    )

    first_done = harness.run("我的手机号是 17612345678")[-1]
    assert first_done.lead_captured is True
    assert harness.state.state.lead_captured is True

    harness.classifier.decision = IntentDecision(Intent.ENROLLMENT_FAQ)
    second_done = harness.run("入学流程呢")[-1]

    assert second_done.intent is Intent.ENROLLMENT_FAQ
    assert second_done.lead_captured is False
    assert harness.replier.calls[0].state.lead_captured is True
    assert harness.state.state.lead_captured is True


def test_mixed_enrollment_message_with_contact_captures_lead_and_answers_faq() -> None:
    hits = [FaqHit("faq-enroll-01", "报名流程", "先交费再报到。", 0.9)]
    harness = Harness(
        decision=IntentDecision(Intent.ENROLLMENT_FAQ),
        faq_hits=hits,
        replier=FakeReplier(["报名流程如下"]),
        state=ConversationState("c1", parent_id="1"),
    )

    events = harness.run("怎么报名，我的手机号是 17612345678")

    done = events[-1]
    assert done.intent is Intent.ENROLLMENT_FAQ
    assert done.lead_captured is True
    assert done.sources == tuple(hits)
    assert len(harness.leads.upserts) == 1
    draft, conversation_id = harness.leads.upserts[0]
    assert conversation_id == "c1"
    assert draft.contact_type is ContactType.PHONE
    assert draft.contact_value == "17612345678"
    assert draft.intent_direction == "人工智能"
    assert len(harness.vip.reported) == 1
    assert harness.replier.calls[0].state.lead_captured is True
    assert harness.state.state.lead_captured is True


def test_non_lead_message_without_valid_contact_does_not_capture_lead() -> None:
    hits = [FaqHit("faq-enroll-01", "报名流程", "先交费再报到。", 0.9)]
    harness = Harness(
        decision=IntentDecision(Intent.ENROLLMENT_FAQ),
        faq_hits=hits,
        replier=FakeReplier(["报名流程如下"]),
    )

    done = harness.run("2026年怎么报名，电话 12345678901 不行")[-1]

    assert done.lead_captured is False
    assert harness.leads.upserts == []
    assert harness.vip.reported == []
    assert harness.state.state.lead_captured is False
