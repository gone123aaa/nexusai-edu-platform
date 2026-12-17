from contexts.sales_assistant.domain.models import (
    ChatFacts,
    ChatTurn,
    ConversationState,
    CourseCard,
    FaqHit,
    Intent,
)
from contexts.sales_assistant.infrastructure.reply_generator import LlmReplyGenerator
from shared.infrastructure.llm.fake import FakeLLMAdapter


def test_course_intro_prompt_contains_courses_but_no_price_or_lesson_num() -> None:
    llm = FakeLLMAdapter(["推荐回答"])
    generator = LlmReplyGenerator(llm)
    facts = ChatFacts(
        intent=Intent.COURSE_INTRO,
        message="有哪些课程",
        state=ConversationState("c1"),
        courses=(CourseCard("c1", "示例课程", 88, "课程简介"),),
    )

    chunks = list(generator.stream_reply(facts))

    assert chunks == list("推荐回答")
    system_prompt = llm.calls[0][0]["content"]
    user_payload = llm.calls[0][1]["content"]
    assert "示例课程" in user_payload
    assert "88" in user_payload
    assert "price" not in user_payload
    assert "lessonNum" not in user_payload
    assert "不要提价格" in system_prompt


def test_faq_prompt_uses_only_retrieved_snippets() -> None:
    llm = FakeLLMAdapter(["回答"])
    generator = LlmReplyGenerator(llm)
    facts = ChatFacts(
        intent=Intent.ENROLLMENT_FAQ,
        message="怎么报名",
        state=ConversationState("c1"),
        faq_hits=(FaqHit("faq-enroll-01", "怎么报名？", "报名分三步。", 0.9),),
    )

    list(generator.stream_reply(facts))

    system_prompt = llm.calls[0][0]["content"]
    user_payload = llm.calls[0][1]["content"]
    assert "报名分三步。" in user_payload
    assert "FAQ 片段" in system_prompt
    assert "不要编造" in system_prompt


def test_reply_generator_includes_bilateral_history() -> None:
    llm = FakeLLMAdapter(["回答"])
    generator = LlmReplyGenerator(llm)
    facts = ChatFacts(
        intent=Intent.STUDY_FAQ,
        message="第一门适合零基础吗",
        state=ConversationState(
            "c1",
            recent_turns=(
                ChatTurn("user", "有哪些课"),
                ChatTurn("assistant", "推荐示例课程"),
                ChatTurn("user", "第一门适合零基础吗"),
            ),
            last_courses=(CourseCard("c1", "示例课程", 60, "简介"),),
        ),
        faq_hits=(FaqHit("faq-1", "零基础", "可以。", 0.9),),
    )

    list(generator.stream_reply(facts))

    messages = llm.calls[0]
    assert [message["role"] for message in messages] == [
        "system",
        "user",
        "assistant",
        "user",
    ]
    assert messages[1]["content"] == "有哪些课"
    assert "previousCourses" in messages[-1]["content"]


def test_unknown_intent_falls_back_to_generic_prompt() -> None:
    llm = FakeLLMAdapter(["回答"])
    generator = LlmReplyGenerator(llm)
    facts = ChatFacts(
        intent=Intent.LEAD_CAPTURE,
        message="我想报名",
        state=ConversationState("c1"),
    )

    list(generator.stream_reply(facts))

    assert "营销助手" in llm.calls[0][0]["content"]


def test_faq_prompt_instructs_partial_fact_answering_without_fabrication() -> None:
    llm = FakeLLMAdapter(["回答"])
    generator = LlmReplyGenerator(llm)
    facts = ChatFacts(
        intent=Intent.ENROLLMENT_FAQ,
        message="包就业吗？",
        state=ConversationState("c1"),
        faq_hits=(FaqHit("faq-1", "报名后老师能服务多久？", "服务期限直到你就业为止。", 0.58),),
    )

    list(generator.stream_reply(facts))

    system_prompt = llm.calls[0][0]["content"]
    assert "部分" in system_prompt
    assert "不要编造" in system_prompt
    assert "不要提及" in system_prompt
    assert "2–3 句" not in system_prompt
    assert "完整" in system_prompt or "逐项" in system_prompt


def test_reply_generator_passes_intent_and_lead_captured_flag() -> None:
    llm = FakeLLMAdapter(["回答"])
    generator = LlmReplyGenerator(llm)
    facts = ChatFacts(
        intent=Intent.ENROLLMENT_FAQ,
        message="怎么报名",
        state=ConversationState("c1", lead_captured=False),
        faq_hits=(FaqHit("faq-1", "报名流程", "先交费再报到。", 0.9),),
    )

    list(generator.stream_reply(facts))

    system_prompt = llm.calls[0][0]["content"]
    user_payload = llm.calls[0][1]["content"]
    assert '"intent": "enrollment_faq"' in user_payload
    assert '"leadCaptured": false' in user_payload
    assert "手机号" in system_prompt or "微信号" in system_prompt
    assert "leadCaptured" in system_prompt


def test_course_intro_prompt_includes_lead_guidance_and_respects_captured_flag() -> None:
    llm = FakeLLMAdapter(["推荐回答"])
    generator = LlmReplyGenerator(llm)
    facts = ChatFacts(
        intent=Intent.COURSE_INTRO,
        message="有哪些课程",
        state=ConversationState("c1", lead_captured=True),
        courses=(CourseCard("c1", "示例课程", 88, "课程简介"),),
    )

    list(generator.stream_reply(facts))

    system_prompt = llm.calls[0][0]["content"]
    user_payload = llm.calls[0][1]["content"]
    assert '"leadCaptured": true' in user_payload
    assert "手机号" in system_prompt or "微信号" in system_prompt
    assert "leadCaptured" in system_prompt
