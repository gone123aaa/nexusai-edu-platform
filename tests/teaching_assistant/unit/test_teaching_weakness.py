from datetime import UTC, datetime

from contexts.teaching_assistant.application.services import (
    LOW_CONFIDENCE_ANSWER,
    NO_PRACTICE_HISTORY_ANSWER,
    NO_WEAKNESS_FOUND_ANSWER,
    TeachingDelta,
    TeachingDone,
    TeachingService,
)
from contexts.teaching_assistant.domain.models import (
    ConversationMessage,
    ConversationMessagesPage,
    ConversationSummaryPage,
    DocumentChunk,
    RetrievedChunk,
    StudentWeaknessProfile,
    WeakCourseSummary,
    WrongQuestionSummary,
)
from contexts.teaching_assistant.domain.rules import (
    build_weakness_retrieval_query,
    format_weakness_context,
)
from shared.infrastructure.llm.fake import FakeLLMAdapter
from shared.infrastructure.memory.in_memory import InMemoryStore


class _FakeRetriever:
    def __init__(self, results: dict[str, list[RetrievedChunk]]) -> None:
        self.results = results
        self.calls: list[tuple[str, int]] = []

    def search(self, query: str, top_k: int) -> list[RetrievedChunk]:
        self.calls.append((query, top_k))
        for key, items in self.results.items():
            if key in query:
                return items[:top_k]
        return []


class _FakeRepo:
    def __init__(self) -> None:
        self.saved: list[tuple[ConversationMessage, ConversationMessage]] = []

    def is_owned_by_other_student(self, conversation_id: str, student_id: str) -> bool:
        del conversation_id, student_id
        return False

    def save_exchange(
        self,
        user_message: ConversationMessage,
        assistant_message: ConversationMessage,
    ) -> None:
        self.saved.append((user_message, assistant_message))

    def list_conversations(self, student_id: str, page: int, page_size: int):
        del student_id, page, page_size
        return ConversationSummaryPage((), 1, 20, 0)

    def list_messages(self, student_id: str, conversation_id: str, page: int, page_size: int):
        del student_id, conversation_id, page, page_size
        return ConversationMessagesPage("conv-1", (), 1, 20, 0)

    def delete_conversation(self, student_id: str, conversation_id: str) -> int:
        del student_id, conversation_id
        return 0


class _FakeWeaknessProvider:
    def __init__(
        self,
        profile: StudentWeaknessProfile | None = None,
        *,
        error: Exception | None = None,
    ) -> None:
        self.profile = profile or StudentWeaknessProfile()
        self.error = error
        self.calls: list[tuple[str, str | None]] = []

    def get_weakness_profile(
        self,
        student_id: str,
        *,
        course_id: str | None = None,
    ) -> StudentWeaknessProfile:
        self.calls.append((student_id, course_id))
        if self.error is not None:
            raise self.error
        return self.profile


def _sample_profile() -> StudentWeaknessProfile:
    return StudentWeaknessProfile(
        weak_courses=(
            WeakCourseSummary(
                course_id="course-1",
                course_title="第五模块：Transformer 热身赛",
                accuracy=0.4,
                graded_count=10,
                wrong_count=6,
            ),
        ),
        recent_wrong_questions=(
            WrongQuestionSummary(
                course_id="course-1",
                course_title="第五模块：Transformer 热身赛",
                video_id="v1",
                question_type="short_answer",
                stem="为什么缩放点积注意力要除以 sqrt(d_k)？",
                feedback="未说明点积方差增大导致 Softmax 梯度消失。",
            ),
        ),
        total_graded_count=10,
    )


def _sample_chunk() -> RetrievedChunk:
    return RetrievedChunk(
        chunk=DocumentChunk(
            chunk_id="chunk-attn-1",
            doc_name="transformer.md",
            heading_path=("注意力机制原理",),
            video_id="v1",
            text="点积结果除以 sqrt(d_k) 可以避免数值过大导致 Softmax 进入梯度饱和区。",
            char_start=0,
        ),
        score=0.88,
    )


def test_format_weakness_context_empty_returns_empty_string() -> None:
    assert format_weakness_context(StudentWeaknessProfile()) == ""


def test_format_weakness_context_renders_courses_and_wrong_questions() -> None:
    text = format_weakness_context(_sample_profile())

    assert "第五模块：Transformer 热身赛" in text
    assert "40.0%" in text
    assert "sqrt(d_k)" in text
    assert "Softmax 梯度消失" in text


def test_build_weakness_retrieval_query_uses_recent_wrong_stems() -> None:
    query = build_weakness_retrieval_query(_sample_profile())

    assert query is not None
    assert "sqrt(d_k)" in query
    assert build_weakness_retrieval_query(StudentWeaknessProfile()) is None


def test_teaching_service_injects_weakness_context_into_prompt() -> None:
    llm = FakeLLMAdapter(["除以 sqrt(d_k) 可以稳定梯度。"])
    provider = _FakeWeaknessProvider(_sample_profile())
    service = TeachingService(
        retriever=_FakeRetriever({"注意力": [_sample_chunk()]}),
        conversation_repository=_FakeRepo(),
        llm=llm,
        memory=InMemoryStore(),
        system_prompt="你是助教",
        top_k=3,
        score_threshold=0.5,
        weakness_provider=provider,
        clock=lambda: datetime(2026, 12, 17, tzinfo=UTC),
    )

    events = list(
        service.ask_stream(
            student_id="stu-1",
            conversation_id="conv-1",
            question="注意力机制为什么要缩放？",
            course_id="course-1",
        )
    )

    assert any(isinstance(e, TeachingDone) for e in events)
    assert provider.calls == [("stu-1", "course-1")]
    # First-pass retrieval hit -> zero extra semantic-intent LLM calls
    assert len(llm.calls) == 1
    user_prompt = llm.calls[0][-1]["content"]
    assert "学员近期薄弱画像" in user_prompt
    assert "sqrt(d_k)" in user_prompt
    assert "Softmax 梯度消失" in user_prompt


def test_teaching_service_omits_weakness_section_when_profile_is_empty() -> None:
    llm = FakeLLMAdapter(["正常回答"])
    service = TeachingService(
        retriever=_FakeRetriever({"注意力": [_sample_chunk()]}),
        conversation_repository=_FakeRepo(),
        llm=llm,
        memory=InMemoryStore(),
        system_prompt="你是助教",
        top_k=3,
        score_threshold=0.5,
        weakness_provider=_FakeWeaknessProvider(StudentWeaknessProfile()),
        clock=lambda: datetime(2026, 12, 17, tzinfo=UTC),
    )

    list(
        service.ask_stream(
            student_id="stu-1", conversation_id="conv-1", question="注意力机制是什么"
        )
    )

    user_prompt = llm.calls[0][-1]["content"]
    assert "学员近期薄弱画像" not in user_prompt


def test_paraphrased_learning_status_question_triggers_semantic_weakness_review() -> None:
    """Original user feedback: '我哪个模块学的不好' without fixed keywords."""
    llm = FakeLLMAdapter(
        [
            '{"isLearningStatusQuery": true}',
            "你目前最薄弱的是第五模块：Transformer 热身赛，建议重点复习缩放点积注意力。",
        ]
    )
    retriever = _FakeRetriever({"sqrt(d_k)": [_sample_chunk()]})
    service = TeachingService(
        retriever=retriever,
        conversation_repository=_FakeRepo(),
        llm=llm,
        memory=InMemoryStore(),
        system_prompt="你是助教",
        top_k=3,
        score_threshold=0.5,
        weakness_provider=_FakeWeaknessProvider(_sample_profile()),
        clock=lambda: datetime(2026, 12, 17, tzinfo=UTC),
    )

    events = list(
        service.ask_stream(
            student_id="stu-1",
            conversation_id="conv-1",
            question="我哪个模块学的不好",
        )
    )

    done = [e for e in events if isinstance(e, TeachingDone)][-1]
    text = "".join(e.text for e in events if isinstance(e, TeachingDelta))
    assert "Transformer" in text
    assert len(done.sources) == 1
    assert done.sources[0].chunk_id == "chunk-attn-1"
    assert len(retriever.calls) == 2
    assert "sqrt(d_k)" in retriever.calls[1][0]


def test_learning_status_question_still_answers_from_profile_when_no_courseware_hits() -> None:
    """Even if secondary retrieval misses threshold, real DB weakness stats must still answer."""
    llm = FakeLLMAdapter(
        [
            '{"isLearningStatusQuery": true}',
            "根据你的练习记录，目前正确率较低的模块是第五模块：Transformer 热身赛（40.0%）。",
        ]
    )
    service = TeachingService(
        retriever=_FakeRetriever({}),
        conversation_repository=_FakeRepo(),
        llm=llm,
        memory=InMemoryStore(),
        system_prompt="你是助教",
        top_k=3,
        score_threshold=0.5,
        weakness_provider=_FakeWeaknessProvider(_sample_profile()),
        clock=lambda: datetime(2026, 12, 17, tzinfo=UTC),
    )

    events = list(
        service.ask_stream(
            student_id="stu-1",
            conversation_id="conv-1",
            question="我最近哪块掌握得最差",
        )
    )

    done = [e for e in events if isinstance(e, TeachingDone)][-1]
    text = "".join(e.text for e in events if isinstance(e, TeachingDelta))
    assert text != LOW_CONFIDENCE_ANSWER
    assert "Transformer" in text
    assert done.sources == ()
    assert "学员近期薄弱画像" in llm.calls[-1][-1]["content"]


def test_learning_status_question_without_practice_records_gives_honest_prompt() -> None:
    llm = FakeLLMAdapter(['{"isLearningStatusQuery": true}'])
    service = TeachingService(
        retriever=_FakeRetriever({}),
        conversation_repository=_FakeRepo(),
        llm=llm,
        memory=InMemoryStore(),
        system_prompt="你是助教",
        top_k=3,
        score_threshold=0.5,
        weakness_provider=_FakeWeaknessProvider(StudentWeaknessProfile(total_graded_count=0)),
        clock=lambda: datetime(2026, 12, 17, tzinfo=UTC),
    )

    events = list(
        service.ask_stream(
            student_id="stu-1",
            conversation_id="conv-1",
            question="我哪个模块学的不好",
        )
    )

    text = "".join(e.text for e in events if isinstance(e, TeachingDelta))
    assert text == NO_PRACTICE_HISTORY_ANSWER
    assert len(llm.calls) == 1


def test_learning_status_question_with_good_mastery_gives_positive_honest_answer() -> None:
    llm = FakeLLMAdapter(['{"isLearningStatusQuery": true}'])
    service = TeachingService(
        retriever=_FakeRetriever({}),
        conversation_repository=_FakeRepo(),
        llm=llm,
        memory=InMemoryStore(),
        system_prompt="你是助教",
        top_k=3,
        score_threshold=0.5,
        weakness_provider=_FakeWeaknessProvider(StudentWeaknessProfile(total_graded_count=12)),
        clock=lambda: datetime(2026, 12, 17, tzinfo=UTC),
    )

    events = list(
        service.ask_stream(
            student_id="stu-1",
            conversation_id="conv-1",
            question="我哪些地方掌握得不好",
        )
    )

    text = "".join(e.text for e in events if isinstance(e, TeachingDelta))
    assert text == NO_WEAKNESS_FOUND_ANSWER
    assert len(llm.calls) == 1


def test_unrelated_question_rejected_by_semantic_classifier_returns_low_confidence() -> None:
    llm = FakeLLMAdapter(['{"isLearningStatusQuery": false}'])
    retriever = _FakeRetriever({"sqrt(d_k)": [_sample_chunk()]})
    service = TeachingService(
        retriever=retriever,
        conversation_repository=_FakeRepo(),
        llm=llm,
        memory=InMemoryStore(),
        system_prompt="你是助教",
        top_k=3,
        score_threshold=0.5,
        weakness_provider=_FakeWeaknessProvider(_sample_profile()),
        clock=lambda: datetime(2026, 12, 17, tzinfo=UTC),
    )

    events = list(
        service.ask_stream(
            student_id="stu-1",
            conversation_id="conv-1",
            question="今天北京天气怎么样",
        )
    )

    text = "".join(e.text for e in events if isinstance(e, TeachingDelta))
    done = [e for e in events if isinstance(e, TeachingDone)][-1]
    assert text == LOW_CONFIDENCE_ANSWER
    assert done.sources == ()
    assert len(retriever.calls) == 1


def test_weakness_provider_failure_degrades_gracefully_without_blocking_qa() -> None:
    llm = FakeLLMAdapter(["正常回答"])
    service = TeachingService(
        retriever=_FakeRetriever({"注意力": [_sample_chunk()]}),
        conversation_repository=_FakeRepo(),
        llm=llm,
        memory=InMemoryStore(),
        system_prompt="你是助教",
        top_k=3,
        score_threshold=0.5,
        weakness_provider=_FakeWeaknessProvider(error=RuntimeError("db hiccup")),
        clock=lambda: datetime(2026, 12, 17, tzinfo=UTC),
    )

    events = list(
        service.ask_stream(
            student_id="stu-1",
            conversation_id="conv-1",
            question="注意力机制是什么",
        )
    )

    text = "".join(e.text for e in events if isinstance(e, TeachingDelta))
    assert text == "正常回答"
    assert "学员近期薄弱画像" not in llm.calls[0][-1]["content"]
