"""学情统计的确定性纯函数。

用途：所有百分比、趋势分组、薄弱点筛选都在这里完成，不依赖 LLM、数据库或网络，
方便单测覆盖边界（AGENTS.md §7「确定性代码兜底 LLM」）。

口径（见 `docs/contracts/api/analytics.md` §5）：
- 只统计已判分（`GradeStatus.GRADED`）且 `is_correct` 非空的作答；
- 主观题均分按 `score / full_score` 计算；
- 趋势按课程 × 中国时区自然日聚合；
- 薄弱点严格 `< 60%`（用未舍入的原始比值判断），升序取前 3。
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime

from contexts.learning_analytics.domain.models import (
    GradedAnswer,
    GradeStatus,
    MasteryPoint,
    PurchasedCourse,
    VideoProgress,
    WeakPointCourse,
)
from shared.common.constants.question_types import SUBJECTIVE_QUESTION_TYPES
from shared.common.util.date_util import CHINA_TZ

# 参与学情统计的会话类型：自主练习 + 章节考试（FR-038）。
INCLUDED_SESSION_TYPES: tuple[str, ...] = ("practice", "chapter_exam")

# 薄弱点阈值：正确率严格小于该值才计入（FR-024）。
WEAK_POINT_THRESHOLD = 0.6

# 薄弱点最多返回条数（FR-024）。
WEAK_POINT_LIMIT = 3

# 比率保留的小数位数（契约 §4）。
RATIO_DIGITS = 4


def _as_utc(value: datetime) -> datetime:
    """把时间统一成带 UTC 时区的时间。

    Args:
        value: 数据库读出的时间，可能是 naive（SQLite 不保存时区）。

    Returns:
        带 `UTC` 时区的时间。

    数据库统一存 UTC（D-24），因此 naive 时间按 UTC 解释。
    """
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _round_ratio(value: float) -> float:
    """按契约保留 4 位小数。"""
    return round(value, RATIO_DIGITS)


def is_counted_answer(answer: GradedAnswer) -> bool:
    """判断一条作答是否计入正确率统计。

    Args:
        answer: 作答记录。

    Returns:
        `True` 表示已判分且 `is_correct` 非空；`pending_review` 或对错未知的
        脏数据返回 `False`（「没检查成」不等于「答错」，ACC-013）。

    主观题只要已判分且 `is_correct` 非空，同样计入。
    """
    return answer.grade_status == GradeStatus.GRADED and answer.is_correct is not None


def calculate_accuracy(answers: Sequence[GradedAnswer]) -> float:
    """计算一组作答的原始正确率（未四舍五入）。

    Args:
        answers: 待计算的一组作答，必须非空。

    Returns:
        `is_correct 为 True 的条数 / 总条数`，0–1。

    Raises:
        ValueError: 传入空列表。

    上层按需再用 `_round_ratio` 输出；薄弱点阈值判断必须用这里的原始比值，
    避免「四舍五入后刚好 0.6」被误判进薄弱点（FR-024 要求严格小于 60%）。
    """
    if not answers:
        raise ValueError("calculate_accuracy 需要至少一条作答")
    return sum(1 for answer in answers if answer.is_correct) / len(answers)


def calculate_overall_accuracy(answers: Sequence[GradedAnswer]) -> float | None:
    """计算整体正确率（FR-022）。

    Args:
        answers: 已提交会话中的全部作答。

    Returns:
        0–1 的正确率，保留 4 位小数；没有可统计的作答时返回 `None`
        （不返回 0.0，避免把「没数据」显示成「全错」）。
    """
    counted = [answer for answer in answers if is_counted_answer(answer)]
    if not counted:
        return None
    return _round_ratio(calculate_accuracy(counted))


def calculate_subjective_average(answers: Sequence[GradedAnswer]) -> float | None:
    """计算主观题平均分（FR-022）。

    Args:
        answers: 已提交会话中的全部作答。

    Returns:
        `score / full_score` 的算术平均，保留 4 位小数；无有效样本时返回 `None`。

    主观题题型取自 `shared.common.constants.question_types.SUBJECTIVE_QUESTION_TYPES`
    （D-13 唯一来源），模块内不手写题型字符串。
    """
    ratios = [
        answer.score / answer.full_score
        for answer in answers
        if answer.question_type in SUBJECTIVE_QUESTION_TYPES
        and answer.grade_status == GradeStatus.GRADED
        and answer.score is not None
        and answer.full_score > 0
    ]
    if not ratios:
        return None
    return _round_ratio(sum(ratios) / len(ratios))


def count_completed_videos(videos: Sequence[VideoProgress], threshold: float) -> int:
    """统计已完成视频数。

    Args:
        videos: 已购课程下的全部视频。
        threshold: 完成阈值，与外部进度同刻度（默认 80.0）。

    Returns:
        进度 `>= threshold` 的视频数；阈值取闭区间，正好 80 算已完成。

    外部 mbz 的 `progress` 是 0–100 刻度（契约 §5.8），因此阈值默认
    80.0，而不是 0–1 刻度下的 0.8。
    """
    return sum(1 for video in videos if video.progress >= threshold)


def find_last_active_at(answers: Sequence[GradedAnswer]) -> datetime | None:
    """计算最近活跃时间：最近一条作答时间（D-31）。

    Args:
        answers: 已提交会话中的全部作答。

    Returns:
        最近作答时间（UTC）；没有作答时返回 `None`。

    `pending_review` 的作答也是真实的作答行为，参与比较；
    不与视频完成时间比较（D-31 覆盖 SRS FR-022 原文）。
    """
    if not answers:
        return None
    return max(_as_utc(answer.answered_at) for answer in answers)


def resolve_course_titles(
    answers: Sequence[GradedAnswer], courses: Sequence[PurchasedCourse]
) -> Mapping[str, str]:
    """为作答涉及到的每门课程解析展示标题。

    Args:
        answers: 已提交会话中的全部作答。
        courses: mbz 返回的已购课程。

    Returns:
        `course_id -> title` 映射。

    回退优先级（契约 §5.7）：会话上最近一条非空 `course_title` → 已购课程标题
    → 空字符串。空字符串由前端显示 courseId，后端不编造标题。
    """
    latest_title: dict[str, tuple[datetime, str]] = {}
    course_ids: list[str] = []
    for answer in answers:
        if answer.course_id not in course_ids:
            course_ids.append(answer.course_id)
        if not answer.course_title:
            continue
        answered_at = _as_utc(answer.answered_at)
        current = latest_title.get(answer.course_id)
        # 同一时间戳时后出现的记录覆盖，保证结果与输入顺序无关地取「最新」。
        if current is None or answered_at >= current[0]:
            latest_title[answer.course_id] = (answered_at, answer.course_title)

    purchased_titles = {course.course_id: course.title for course in courses if course.title}
    return {
        course_id: latest_title[course_id][1]
        if course_id in latest_title
        else purchased_titles.get(course_id, "")
        for course_id in course_ids
    }


def build_mastery_trend(
    answers: Sequence[GradedAnswer], course_titles: Mapping[str, str]
) -> list[MasteryPoint]:
    """构建掌握度趋势：课程 × 中国时区自然日的正确率（FR-023 / D-12）。

    Args:
        answers: 已提交会话中的全部作答。
        course_titles: `course_id -> title`，未知课程会回退成空字符串。

    Returns:
        趋势点列表，按 `date` 升序、同日按 `courseId` 升序；无数据时返回空列表。

    日期取每条作答的 `answered_at` 转中国时区后的自然日，而不是会话提交时间，
    这样跨零点的作答会落到用户实际所在的自然日。没有 `course_id` 的脏数据无法
    归属到课程，直接跳过。
    """
    groups: dict[tuple[str, str], list[GradedAnswer]] = defaultdict(list)
    for answer in answers:
        if not answer.course_id or not is_counted_answer(answer):
            continue
        china_date = _as_utc(answer.answered_at).astimezone(CHINA_TZ).date().isoformat()
        groups[(china_date, answer.course_id)].append(answer)

    points = [
        MasteryPoint(
            course_id=course_id,
            course_title=course_titles.get(course_id, ""),
            date=china_date,
            accuracy=_round_ratio(calculate_accuracy(group)),
            graded_answer_count=len(group),
        )
        for (china_date, course_id), group in groups.items()
    ]
    points.sort(key=lambda point: (point.date, point.course_id))
    return points


def find_weak_points(answers: Sequence[GradedAnswer]) -> list[WeakPointCourse]:
    """找出薄弱课程（FR-024）。

    Args:
        answers: 已提交会话中的全部作答。

    Returns:
        正确率严格 `< 0.6` 的课程，按正确率升序、同正确率按 `courseId` 升序，
        最多 3 条；没有薄弱课程时返回空列表。

    SRS 未要求最小样本数，因此单条作答也能形成薄弱点。
    阈值判断使用未舍入的原始比值：例如原始值 0.59995 四舍五入后是 0.6，
    但仍严格小于 60%，应当计入。没有 `course_id` 的脏数据直接跳过。
    """
    per_course: dict[str, list[GradedAnswer]] = defaultdict(list)
    for answer in answers:
        if answer.course_id and is_counted_answer(answer):
            per_course[answer.course_id].append(answer)

    candidates: list[WeakPointCourse] = []
    for course_id, group in per_course.items():
        raw_accuracy = calculate_accuracy(group)
        if raw_accuracy < WEAK_POINT_THRESHOLD:
            candidates.append(
                WeakPointCourse(course_id=course_id, accuracy=_round_ratio(raw_accuracy))
            )

    candidates.sort(key=lambda item: (item.accuracy, item.course_id))
    return candidates[:WEAK_POINT_LIMIT]


def fallback_attribution(course_title: str, accuracy: float) -> str:
    """生成薄弱点的确定性兜底话术（LLM 归因失败时使用）。

    Args:
        course_title: 课程标题，可能为空字符串。
        accuracy: 课程正确率 0–1。

    Returns:
        一句话归因，与契约 §7 的兜底文案一致。
    """
    prefix = f"课程「{course_title}」" if course_title else "该课程"
    return f"{prefix}正确率为 {accuracy:.1%}，建议回看对应视频并针对错题知识点加强练习。"
