from contexts.teaching_assistant.application.services import (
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
    VideoContext,
)
from shared.infrastructure.llm.fake import FakeLLMAdapter
from shared.infrastructure.memory.in_memory import InMemoryStore


class _FakeRetriever:
    def __init__(self, results: list[RetrievedChunk]) -> None:
        self.results = results
        self.calls: list[str] = []

    def search(self, query: str, top_k: int) -> list[RetrievedChunk]:
        self.calls.append(query)
        return self.results[:top_k]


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

    def list_conversations(
        self, student_id: str, page: int, page_size: int
    ) -> ConversationSummaryPage:
        del student_id, page, page_size
        return ConversationSummaryPage((), 1, 20, 0)

    def list_messages(
        self, student_id: str, conversation_id: str, page: int, page_size: int
    ) -> ConversationMessagesPage | None:
        del student_id, conversation_id, page, page_size
        return None

    def delete_conversation(self, student_id: str, conversation_id: str) -> int:
        del student_id, conversation_id
        return 0


class _FakeVideoProvider:
    def __init__(self, ctx: VideoContext | None = None, *, fail: bool = False) -> None:
        self.ctx = ctx
        self.fail = fail
        self.calls: list[tuple[str, str, str]] = []

    def get_video_context(self, token: str, course_id: str, video_id: str) -> VideoContext | None:
        self.calls.append((token, course_id, video_id))
        if self.fail:
            raise RuntimeError("mbz unavailable")
        return self.ctx


def test_video_scope_prioritizes_current_video_content() -> None:
    video_ctx = VideoContext(
        course_id="course-1",
        video_id="vid-1",
        title="1、seq2seq模型架构",
        summary="编码器把输入序列压缩为上下文向量，解码器逐步生成目标序列。",
        course_document="seq2seq 由 Encoder 和 Decoder 组成，瓶颈在于定长上下文向量。",
    )
    provider = _FakeVideoProvider(video_ctx)
    retriever = _FakeRetriever([])
    llm = FakeLLMAdapter(responses=["本节中 Encoder 负责将输入序列编码为语义向量。"])
    service = TeachingService(
        retriever=retriever,
        conversation_repository=_FakeRepo(),
        llm=llm,
        memory=InMemoryStore(),
        system_prompt="你是课程答疑助教。",
        top_k=4,
        score_threshold=0.5,
        video_provider=provider,
    )

    events = list(
        service.ask_stream(
            student_id="stu-1",
            conversation_id="conv-video-1",
            question="编码器的作用是什么？",
            scope="video",
            course_id="course-1",
            video_id="vid-1",
            video_title="1、seq2seq模型架构",
            student_token="tok-123",
        )
    )

    assert provider.calls == [("tok-123", "course-1", "vid-1")]
    deltas = [e.text for e in events if isinstance(e, TeachingDelta)]
    done = next(e for e in events if isinstance(e, TeachingDone))
    assert "".join(deltas) == "本节中 Encoder 负责将输入序列编码为语义向量。"
    assert done.sources[0].chunk_id == "video-vid-1"
    assert done.sources[0].video_id == "vid-1"
    assert "学员当前正在观看视频《1、seq2seq模型架构》" in llm.calls[-1][-1]["content"]


def test_video_scope_falls_back_to_kb_when_video_provider_fails() -> None:
    kb_chunk = RetrievedChunk(
        chunk=DocumentChunk(
            chunk_id="kb-1",
            doc_name="05_Transformer.md",
            heading_path=("Transformer", "seq2seq"),
            video_id="vid-1",
            text="Encoder 负责把源序列编码为隐藏表示。",
            char_start=0,
        ),
        score=0.88,
    )
    provider = _FakeVideoProvider(fail=True)
    retriever = _FakeRetriever([kb_chunk])
    llm = FakeLLMAdapter(responses=["根据课件，Encoder 负责把源序列编码为隐藏表示。"])
    service = TeachingService(
        retriever=retriever,
        conversation_repository=_FakeRepo(),
        llm=llm,
        memory=InMemoryStore(),
        system_prompt="你是课程答疑助教。",
        top_k=4,
        score_threshold=0.5,
        video_provider=provider,
    )

    events = list(
        service.ask_stream(
            student_id="stu-1",
            conversation_id="conv-video-2",
            question="Encoder 做什么？",
            scope="video",
            course_id="course-1",
            video_id="vid-1",
            video_title="1、seq2seq模型架构",
            student_token="tok-123",
        )
    )

    done = next(e for e in events if isinstance(e, TeachingDone))
    assert done.sources[0].chunk_id == "kb-1"


def test_default_all_scope_does_not_call_video_provider() -> None:
    provider = _FakeVideoProvider(
        VideoContext(course_id="c1", video_id="v1", title="T1", summary="S1")
    )
    kb_chunk = RetrievedChunk(
        chunk=DocumentChunk(
            chunk_id="kb-2",
            doc_name="doc.md",
            heading_path=("章节",),
            video_id=None,
            text="多头注意力允许模型关注不同子空间。",
            char_start=0,
        ),
        score=0.9,
    )
    service = TeachingService(
        retriever=_FakeRetriever([kb_chunk]),
        conversation_repository=_FakeRepo(),
        llm=FakeLLMAdapter(responses=["多头注意力关注不同子空间。"]),
        memory=InMemoryStore(),
        system_prompt="你是课程答疑助教。",
        top_k=4,
        score_threshold=0.5,
        video_provider=provider,
    )

    list(
        service.ask_stream(
            student_id="stu-1",
            conversation_id="conv-all-1",
            question="什么是多头注意力？",
        )
    )

    assert provider.calls == []
