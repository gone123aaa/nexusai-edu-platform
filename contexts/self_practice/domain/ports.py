"""self_practice 端口契约（消费者驱动）。

对应 `docs/contracts/ports.md`，是本模块端口的唯一签字依据：
- 跨上下文端口（QuestionGenerationPort / GradingPort）由生产者实现；
- 本上下文内部端口由 self_practice.infrastructure 实现。

所有共享类型从 `models` re-export，生产者只需依赖本模块，无需知道 models 的存在。
domain 层禁止导入 FastAPI / SQLAlchemy / SDK（import-linter 契约）。
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from contexts.self_practice.domain.models import (
    FRONTEND_TYPE,
    OBJECTIVE_QUESTION_TYPES,
    SUBJECTIVE_QUESTION_TYPES,
    DurationCheck,
    GradedAnswer,
    GradeResult,
    GradeStatus,
    PracticeSession,
    PracticeSummary,
    PurchasedCourse,
    Question,
    QuestionCounts,
    QuestionType,
    VideoContent,
    to_frontend_question_type,
)

__all__ = [
    "FRONTEND_TYPE",
    "OBJECTIVE_QUESTION_TYPES",
    "SUBJECTIVE_QUESTION_TYPES",
    "DurationCheck",
    "GradeResult",
    "GradeStatus",
    "GradedAnswer",
    "PracticeSession",
    "PracticeSummary",
    "PurchasedCourse",
    "Question",
    "QuestionCounts",
    "QuestionType",
    "VideoContent",
    "to_frontend_question_type",
    "QuestionGenerationPort",
    "GradingPort",
    "VideoContentPort",
    "LocalVideoProgressPort",
    "PurchasedCoursePort",
    "PracticeRepository",
]


class QuestionGenerationPort(Protocol):
    """出题生产者端口（exam_paper_generation 实现）。"""

    def plan_counts(self, content_chars: int) -> QuestionCounts:
        """按清洗后总字数映射题量（D-10）；代码填空从不定项扣减（D-11）。"""

    def generate_by_video(self, video: VideoContent, counts: QuestionCounts) -> list[Question]:
        """依据单个视频 course_document 出题；供自主练习复用缺口补齐。"""

    def generate_from_document(self, document: str, counts: QuestionCounts) -> list[Question]:
        """依据合并文档出题（无视频上下文）。"""

    def generate_chapter_exam(
        self, videos: list[VideoContent], history_stems: list[str] | None = None
    ) -> list[Question]:
        """依据全部视频 summary 拼接出题，固定 20/5/1/1，每次重新出题（D-09）。

        history_stems 为本课程历史题干，注入 prompt 作负向去重约束（避免同素材趋同）。
        """


class GradingPort(Protocol):
    """批改生产者端口（exam_grading 实现）。"""

    def grade(self, question: Question, answer: list[int] | list[str] | str) -> GradeResult:
        """客观题确定性判分；主观题调 LLM；异常一律返回 PENDING_REVIEW，不抛异常。"""


class VideoContentPort(Protocol):
    """视频内容适配器（self_practice.infrastructure 实现）。"""

    def list_videos(self, token: str, course_id: str) -> list[VideoContent]:
        """调 MbzClient.getFrontVideoList，逐条转领域对象；id 转字符串（D-26）。"""


class LocalVideoProgressPort(Protocol):
    """站内视频最高播放进度只读端口（读取 video_play_progress 表）。"""

    def get_course_max_progress(self, student_id: str, course_id: str) -> dict[str, float]:
        """返回某学员在某课程下各视频的站内最高完成百分比（0–100）。"""


class PurchasedCoursePort(Protocol):
    """已购课程校验（self_practice.infrastructure 实现）。"""

    def get_purchased_course(self, token: str, course_id: str) -> PurchasedCourse | None:
        """校验已购并返回课程标题；未购返回 None（→ 40300）。"""


class PracticeRepository(Protocol):
    """练习仓储（self_practice.infrastructure 实现）。"""

    def count_sessions_since(self, student_id: str, session_type: str, since_utc: datetime) -> int:
        """统计某学员某类型在某 UTC 时刻之后创建的会话数（每日限额，D-24）。"""

    def find_reusable_questions(
        self, video_ids: list[str], qtype: QuestionType, limit: int
    ) -> list[Question]:
        """复用 status=active 且 origin=practice 的历史题，返回前需打乱顺序（D-09）。"""

    def list_course_question_stems(self, student_id: str, course_id: str, limit: int) -> list[str]:
        """取某学员在某课程下最近做过的若干道题干（按会话时间倒序），供出题去重复使用。"""

    def create_session(
        self, session: PracticeSession, questions: list[Question]
    ) -> PracticeSession:
        """一次事务写入会话 + 新题入库 + 题目关联；为新题回填 question_id。"""

    def get_session(self, practice_id: str) -> PracticeSession | None:
        """按主键取会话。"""

    def get_questions(self, practice_id: str) -> list[Question]:
        """按会话取全部题目（含答案/解析字段），按题目关联顺序返回。"""

    def get_answers(self, practice_id: str) -> list[GradedAnswer]:
        """按会话取已提交的作答及判分结果；仅 submitted 会话有数据。"""

    def save_submission(
        self, practice_id: str, results: list[GradedAnswer], total: float, full: float
    ) -> None:
        """一次事务写入全部作答并标记 submitted；同时写 pending_review_count。"""

    def list_history(self, student_id: str, session_type: str | None) -> list[PracticeSummary]:
        """仅已提交，按 started_at 倒序；session_type=None 返回全部。"""
