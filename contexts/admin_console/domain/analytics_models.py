"""FR-033 后台学情看板的领域对象（纯 dataclasses，无框架依赖）。

admin 侧没有学员的外部课程系统 token，因此学情只基于本地练习表
（practice_session / practice_answer / practice_question）统计，口径参照
learning_analytics，但按「叶子上下文互相独立」契约在本 context 内自建。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class StudentSummary:
    """多学员对比列表中的一行。"""

    student_id: str
    session_count: int
    submitted_count: int
    answer_count: int
    overall_accuracy: float | None
    average_score: float | None
    last_active_at: datetime | None


@dataclass(frozen=True)
class PracticeSessionItem:
    """练习记录列表中的一次会话。"""

    practice_id: str
    student_id: str
    session_type: str
    course_id: str
    course_title: str
    status: str
    total_score: float | None
    full_score: float | None
    question_count: int
    created_at: str


@dataclass(frozen=True)
class AnswerDetail:
    """作答明细中的一道题。"""

    answer_id: str
    question_id: str
    question_type: str
    stem: str
    grade_status: str
    is_correct: bool | None
    score: float | None
    full_score: float
    answered_at: str
