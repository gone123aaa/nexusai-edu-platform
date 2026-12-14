"""学情分析的端口契约（domain 层定义，infrastructure 层实现）。

用途：把「外部课程系统」和「本地练习记录」抽象成 domain 可以依赖的接口，
使统计逻辑只面对领域对象，不感知 HTTP、数据库或 LLM SDK。

依赖方向：infrastructure → domain；domain 不导入任何具体实现。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Protocol

from contexts.learning_analytics.domain.models import (
    GradedAnswer,
    PurchasedCourse,
    SubmittedSession,
    VideoProgress,
)


class StudyProgressPort(Protocol):
    """外部课程系统的学习进度端口（mbz-edu.cn，实时调用）。"""

    def list_purchased_courses(self, token: str) -> list[PurchasedCourse]:
        """查询学员已购课程。

        Args:
            token: 学员登录凭证，只用于调用外部系统，不落库、不写日志。

        Returns:
            已购课程列表；无课程时返回空列表。

        Raises:
            MbzUnavailableError: 外部系统不可用、超时或响应异常。
            MbzTokenExpiredError: 凭证缺失或失效。
        """
        ...

    def list_videos(self, token: str, course_id: str) -> list[VideoProgress]:
        """查询某课程下的全部视频进度。

        Args:
            token: 学员登录凭证。
            course_id: 课程 id（字符串）。

        Returns:
            视频进度列表；无视频时返回空列表。

        Raises:
            MbzUnavailableError: 外部系统不可用、超时或响应异常。
            MbzTokenExpiredError: 凭证缺失或失效。
        """
        ...


class LocalVideoProgressReader(Protocol):
    """站内视频最高播放进度的只读端口（读取 `video_play_progress` 表）。"""

    def get_student_max_progress(self, student_id: str) -> Mapping[str, float]:
        """返回某学员所有视频的站内最高完成百分比（video_id -> 0–100）。"""
        ...


class PracticeRecordReader(Protocol):
    """本地练习记录的只读仓储端口。"""

    def list_submitted_answers(
        self, student_id: str, session_types: Sequence[str]
    ) -> list[GradedAnswer]:
        """读取学员已提交会话中的全部作答。

        Args:
            student_id: 学员 id（字符串）。
            session_types: 参与统计的会话类型，例如 `("practice", "chapter_exam")`。

        Returns:
            作答列表，按 `answered_at` 升序；没有记录时返回空列表。
        """
        ...

    def list_submitted_sessions(
        self,
        student_id: str,
        session_types: Sequence[str],
        submitted_from: datetime,
        submitted_to: datetime | None = None,
    ) -> list[SubmittedSession]:
        """读取学员在指定提交时间范围内的已提交会话。

        Args:
            student_id: 学员 id（字符串）。
            session_types: 参与统计的会话类型。
            submitted_from: 提交时间下界（含，UTC）。
            submitted_to: 提交时间上界（不含，UTC）；None 表示不限制。

        Returns:
            会话起止时间列表，按 `submitted_at` 升序；没有记录时返回空列表。
        """
        ...


class StudyTimeStore(Protocol):
    """站内视频学习秒数的读写端口（`study_time_daily` 表）。"""

    def get_video_seconds(self, student_id: str, stat_date: date) -> int:
        """读取某学员某中国时区自然日的视频学习秒数。

        Returns:
            已累计秒数；没有记录时返回 0。
        """
        ...

    def get_video_seconds_by_date(
        self, student_id: str, start_date: date, end_date: date
    ) -> Mapping[date, int]:
        """读取日期区间（含两端）内每个有记录日期的视频学习秒数。"""
        ...

    def add_video_seconds(
        self, student_id: str, stat_date: date, seconds: int, cap: int
    ) -> tuple[int, int]:
        """原子累加某日视频学习秒数。

        Args:
            student_id: 学员 id。
            stat_date: 中国时区自然日。
            seconds: 本次希望累加的秒数。
            cap: 当日上限（今日已过秒数）。

        Returns:
            `(accepted_seconds, today_video_seconds)`：本次实际计入的秒数，
            以及累加后的当日视频总秒数。并发首插冲突需由实现重试处理。
        """
        ...


@dataclass(frozen=True)
class AttributionRequest:
    """一次薄弱点归因的输入。

    Attributes:
        course_id: 课程 id。
        course_title: 课程标题，可能为空字符串。
        accuracy: 该课程正确率 0–1。
        wrong_question_stems: 错题题干（已去重、截断、按上限截取）。
        graded_answer_count: 该课程的统计样本数，供 prompt 参考。
    """

    course_id: str
    course_title: str
    accuracy: float
    wrong_question_stems: list[str] = field(default_factory=list)
    graded_answer_count: int = 0


class AttributionPort(Protocol):
    """薄弱点一句话归因端口（LLM 实现，测试用 Fake）。"""

    def attribute(self, request: AttributionRequest) -> str:
        """为一门薄弱课程生成一句话归因。

        Args:
            request: 课程信息、正确率与错题题干。

        Returns:
            不超过 100 个中文字符的一句话。

        Raises:
            LLMUnavailableError: LLM 不可用；
            ValueError: LLM 输出无法通过结构校验，重试一次后仍失败。
        """
        ...
