"""学情分析的领域模型。

用途：
- 把外部课程系统（mbz）的课程 / 视频进度和本地练习作答投影成领域对象；
- 承载画像、趋势点、薄弱点与接口总览的数据结构。

这些都是不可变值对象，只做数据承载，不含统计逻辑（统计在 `rules.py`）。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from shared.common.constants.question_types import QuestionType


class GradeStatus(StrEnum):
    """作答判分状态（`practice_answer.grade_status`）的取值。

    `shared` 暂没有统一的判分状态常量（只有 `practice.py` 里的裸字符串），
    这里在 domain 内定义，避免业务代码散落 `"graded"` / `"pending_review"`。
    若组长后续在 `shared` 提供统一枚举，再把导入切过去。
    """

    GRADED = "graded"
    PENDING_REVIEW = "pending_review"


@dataclass(frozen=True)
class PurchasedCourse:
    """学员已购课程。

    Attributes:
        course_id: 课程 id（外部 id，字符串，D-26）。
        title: 课程标题，可能为空字符串。
    """

    course_id: str
    title: str


@dataclass(frozen=True)
class VideoProgress:
    """单个视频的学习进度。

    Attributes:
        video_id: 视频 id（外部 id，字符串）。
        course_id: 所属课程 id。
        title: 视频标题。
        progress: 学习进度，0–100（外部 mbz 口径，T1 实测确认，见契约 §5.8）。
    """

    video_id: str
    course_id: str
    title: str
    progress: float


@dataclass(frozen=True)
class GradedAnswer:
    """一条已提交会话中的作答记录（领域视图）。

    只保留统计与归因需要的字段，不携带 token、联系方式等敏感信息。

    Attributes:
        answer_id: 作答 id。
        course_id: 会话所属课程 id。
        course_title: 会话上记录的课程标题，可能为空。
        question_type: 题型，取自 `shared.common.constants.question_types.QuestionType`
            （D-13 唯一来源，模块内不手写题型字符串）。
        grade_status: 判分状态，取 `GradeStatus` 的值（`graded` / `pending_review`）；
            数据库读出的是字符串，因此按 `str` 接收，比较时用 `GradeStatus`。
        is_correct: 是否正确；未判定时为 None。
        score: 得分；未评分时为 None。
        full_score: 该题满分。
        answered_at: 作答时间（UTC 或 naive，naive 按 UTC 处理）。
        question_stem: 题干，用于薄弱点归因，可能为空。
    """

    answer_id: str
    course_id: str
    course_title: str
    question_type: QuestionType
    grade_status: str
    is_correct: bool | None
    score: float | None
    full_score: float
    answered_at: datetime
    question_stem: str = ""


@dataclass(frozen=True)
class LearningProfile:
    """学习画像（FR-022）。

    Attributes:
        purchased_course_count: 已购课程数（按 courseId 去重）。
        completed_video_count: 已完成视频数。
        total_video_count: 已购课程下视频总数。
        overall_accuracy: 整体正确率 0–1；无已判分作答时为 None。
        subjective_average_score: 主观题平均分 0–1；无样本时为 None。
        last_active_at: 最近作答时间（UTC）；无作答时为 None。
    """

    purchased_course_count: int
    completed_video_count: int
    total_video_count: int
    overall_accuracy: float | None
    subjective_average_score: float | None
    last_active_at: datetime | None


@dataclass(frozen=True)
class MasteryPoint:
    """掌握度趋势的一个点：某课程在某中国时区自然日的正确率（FR-023 / D-12）。

    Attributes:
        course_id: 课程 id。
        course_title: 课程标题，未知时为空字符串。
        date: 中国时区自然日，格式 `YYYY-MM-DD`。
        accuracy: 该组正确率 0–1，保留 4 位小数。
        graded_answer_count: 该组参与统计的作答数。
    """

    course_id: str
    course_title: str
    date: str
    accuracy: float
    graded_answer_count: int


@dataclass(frozen=True)
class WeakPointCourse:
    """薄弱点候选：只有课程与正确率，标题和归因由上层补齐。

    Attributes:
        course_id: 课程 id。
        accuracy: 该课程正确率 0–1，严格小于 0.6。
    """

    course_id: str
    accuracy: float


@dataclass(frozen=True)
class WeakPoint:
    """薄弱点（FR-024）。

    Attributes:
        course_id: 课程 id。
        course_title: 课程标题，未知时为空字符串。
        accuracy: 该课程正确率 0–1。
        attribution: LLM 一句话归因；失败时为确定性兜底话术。
    """

    course_id: str
    course_title: str
    accuracy: float
    attribution: str


@dataclass(frozen=True)
class AnalyticsOverview:
    """`GET /api/v1/analytics/student/{studentId}` 的完整领域结果。

    Attributes:
        profile: 学习画像。
        mastery_trend: 掌握度趋势点，按日期、课程 id 升序。
        weak_points: 薄弱点，按正确率升序，最多 3 条。
    """

    profile: LearningProfile
    mastery_trend: list[MasteryPoint]
    weak_points: list[WeakPoint]


@dataclass(frozen=True)
class SubmittedSession:
    """一次已提交练习/考试会话的起止时间，用于计算作答时长（D-36）。

    Attributes:
        session_id: 会话 id（`practice_session.practice_id`）。
        started_at: 开始作答时间（UTC 或 naive，naive 按 UTC 处理）。
        submitted_at: 提交时间（同上）。
    """

    session_id: str
    started_at: datetime
    submitted_at: datetime


@dataclass(frozen=True)
class StudySummary:
    """个人中心的学习时长汇总（D-36），单位统一为秒。

    Attributes:
        today_seconds: 今日学习秒数。
        week_seconds: 本周（周一 00:00 起）学习秒数。
        month_seconds: 本月（1 日 00:00 起）学习秒数。
        quarter_seconds: 本自然季度（季度首日 00:00 起）学习秒数。
    """

    today_seconds: int
    week_seconds: int
    month_seconds: int
    quarter_seconds: int


@dataclass(frozen=True)
class StudyHeartbeatResult:
    """一次视频学习心跳的处理结果。

    Attributes:
        accepted_seconds: 本次实际计入的秒数（可能因当日上限被截断）。
        today_video_seconds: 计入后当日的视频学习总秒数。
    """

    accepted_seconds: int
    today_video_seconds: int
