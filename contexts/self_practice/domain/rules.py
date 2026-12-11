"""self_practice 确定性纯函数。

所有函数无 I/O、无 LLM、无框架依赖，便于单测覆盖边界（AGENTS.md §7）。
口径见 `docs/contracts/ports.md` §4 与 D-08 / D-09 / D-10 / D-19 / D-24。
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from contexts.self_practice.domain.models import (
    DurationCheck,
    GradeResult,
    GradeStatus,
    Question,
    VideoContent,
    to_frontend_question_type,
)

# 计分保留小数位（§4.3）。
SCORE_DIGITS = "0.01"


def count_chars(text: str) -> int:
    """统计去掉所有空白后的字符数（D-10，出题与测试共用）。"""
    return sum(1 for ch in text if not ch.isspace())


def check_duration(selected_seconds: float, min_minutes: int, max_minutes: int) -> DurationCheck:
    """校验所选视频累计时长是否落在 [min, max] 分钟闭区间（D-08）。

    message 在失败时给出已选时长与差额（分钟），供 40010 提示。
    """
    lower = float(min_minutes * 60)
    upper = float(max_minutes * 60)
    selected_minutes = Decimal(str(selected_seconds)) / Decimal(60)
    if lower <= selected_seconds <= upper:
        return DurationCheck(
            ok=True,
            selected_seconds=selected_seconds,
            lower_bound_seconds=lower,
            upper_bound_seconds=upper,
            message="",
        )
    if selected_seconds < lower:
        diff = Decimal(str(lower)) - Decimal(str(selected_seconds))
        message = f"已选时长 {_fmt(selected_minutes)} 分钟，低于下限，还差 {_fmt(diff)} 秒"
    else:
        diff = Decimal(str(selected_seconds)) - Decimal(str(upper))
        message = f"已选时长 {_fmt(selected_minutes)} 分钟，超出上限 {_fmt(diff)} 秒"
    return DurationCheck(
        ok=False,
        selected_seconds=selected_seconds,
        lower_bound_seconds=lower,
        upper_bound_seconds=upper,
        message=message,
    )


def _fmt(value: Decimal) -> str:
    """把 Decimal 格式化为最多 2 位小数的字符串（用于提示文案）。"""
    rounded = value.quantize(Decimal(SCORE_DIGITS), rounding=ROUND_HALF_UP)
    return str(rounded).rstrip("0").rstrip(".")


def select_completed(videos: list[VideoContent], threshold: float) -> list[VideoContent]:
    """过滤出 progress >= threshold 的已学完视频（D-19 T1）。"""
    return [v for v in videos if v.progress >= threshold]


def sort_videos_by_sort(videos: list[VideoContent]) -> list[VideoContent]:
    """按 sort 稳定升序排序（SRS FR-010 区间选择的基准顺序）。

    sort 由外部系统提供，可能出现跳号（如 1、3、5），只用于确定相对先后，
    不假设相邻元素的 sort 差值必须为 1。
    """
    return sorted(videos, key=lambda v: v.sort)


def is_contiguous_selection(ordered_ids: list[str], selected_ids: list[str]) -> bool:
    """所选 id 在有序基准 id 列表中的下标是否连续（FR-010 区间连续）。

    判定基于 ordered_ids 的**下标**而非 sort 数值，因此外部 sort 跳号不影响结果：
    「选第 1 和第 3 个、跳过第 2 个」判为不连续，「选 sort=1 与 sort=5 且中间无其它
    视频」判为连续。

    - 只统计能匹配到基准的 selected id；不存在/未学完的 id 由上层按既有逻辑过滤；
    - 下标去重后 max-min+1 == 个数 即连续；空集与单元素视为连续（空集由上层空校验拦截）。
    """
    position = {vid: i for i, vid in enumerate(ordered_ids)}
    picked = {position[vid] for vid in selected_ids if vid in position}
    if len(picked) <= 1:
        return True
    return max(picked) - min(picked) + 1 == len(picked)


def split_shortfall(reusable: int, target: int) -> int:
    """复用题不足时返回需新生成的缺口数，下限为 0（D-09）。"""
    return max(0, target - reusable)


def remaining_quota(used: int, limit: int) -> int:
    """返回剩余每日次数，下限为 0（D-24）。"""
    return max(0, limit - used)


def _round2(value: Decimal) -> float:
    """按 ROUND_HALF_UP 保留 2 位小数（§4.3）。"""
    return float(value.quantize(Decimal(SCORE_DIGITS), rounding=ROUND_HALF_UP))


def summarize_score(results: list[GradeResult]) -> tuple[float, float, int]:
    """汇总判分：仅 GRADED 题计入 total/full，PENDING_REVIEW 单独计数（§4.3）。

    Returns:
        (total_score, full_score, pending_review_count)
    """
    graded = [r for r in results if r.status is GradeStatus.GRADED]
    pending = sum(1 for r in results if r.status is GradeStatus.PENDING_REVIEW)
    total = _round2(sum((Decimal(str(r.score or 0.0)) for r in graded), Decimal(0)))
    full = _round2(Decimal(len(graded)) * Decimal("1.0"))
    return total, full, pending


def merge_document(videos: list[VideoContent]) -> str:
    """按视频顺序合并 course_document，跳过空内容（D-10 自主练习出题依据）。"""
    return "\n".join(v.course_document for v in videos if v.course_document.strip())


def to_frontend_question(question: Question) -> dict:
    """把领域题目转为前端契约字段（camelCase 由 interface 层负责，这里只做题型映射 D-13）。"""
    return {
        "question_id": question.question_id,
        "video_id": question.video_id,
        "type": to_frontend_question_type(question.type),
        "stem": question.stem,
        "options": question.options,
        "scenario": question.scenario,
        "code": question.code,
        "reference_answer": question.reference_answer,
        "explanation": question.explanation,
    }
