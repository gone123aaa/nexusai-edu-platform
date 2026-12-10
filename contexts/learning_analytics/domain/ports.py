"""学情分析的端口契约（domain 层定义，infrastructure 层实现）。

用途：把「外部课程系统」和「本地练习记录」抽象成 domain 可以依赖的接口，
使统计逻辑只面对领域对象，不感知 HTTP、数据库或 LLM SDK。

依赖方向：infrastructure → domain；domain 不导入任何具体实现。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from contexts.learning_analytics.domain.models import (
    GradedAnswer,
    PurchasedCourse,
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

        Raises:
            SQLAlchemyError: 数据库读取失败（由上层转换为 50000）。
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
