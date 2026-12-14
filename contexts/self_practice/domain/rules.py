"""self_practice 确定性纯函数。

所有函数无 I/O、无 LLM、无框架依赖，便于单测覆盖边界（AGENTS.md §7）。
口径见 `docs/contracts/ports.md` §4 与 D-08 / D-09 / D-10 / D-19 / D-24。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from decimal import ROUND_HALF_UP, Decimal

from contexts.self_practice.domain.models import (
    DurationCheck,
    GradeResult,
    GradeStatus,
    Question,
    QuestionType,
    VideoContent,
    to_frontend_question_type,
)

# 计分保留小数位（§4.3）。
SCORE_DIGITS = "0.01"

# 自主练习百分制分值（开发者 2026-12-12 指定）：按字数档位给每种题型单题满分。
# 档位由「论述题数」反推（D-10 题量映射中论述数 3/4/5 唯一对应三档）；
# 代码填空归入选择题分档（否则三档满分均不为 100）。每档满分恰好 100。
#   <1500 字：论述3 → 选择4 / 代码4 / 论述10 / 场景30
#   1500–4000 字：论述4 → 选择4 / 代码4 / 论述8 / 场景20
#   >4000 字：论述5 → 选择3 / 代码3 / 论述6 / 场景25
_SCORE_BANDS: dict[int, dict[QuestionType, float]] = {
    3: {
        QuestionType.MULTI_CHOICE: 4.0,
        QuestionType.CODE_FILL: 4.0,
        QuestionType.SHORT_ANSWER: 10.0,
        QuestionType.SCENARIO: 30.0,
    },
    4: {
        QuestionType.MULTI_CHOICE: 4.0,
        QuestionType.CODE_FILL: 4.0,
        QuestionType.SHORT_ANSWER: 8.0,
        QuestionType.SCENARIO: 20.0,
    },
    5: {
        QuestionType.MULTI_CHOICE: 3.0,
        QuestionType.CODE_FILL: 3.0,
        QuestionType.SHORT_ANSWER: 6.0,
        QuestionType.SCENARIO: 25.0,
    },
}


def score_weights_for_questions(questions: list[Question]) -> dict[QuestionType, float] | None:
    """按论述题数反推字数档位，返回各题型单题满分；无法判档返回 None（保持原计分）。

    仅用于自主练习：章节考试论述题固定 5 会命中档 3，但调用方按 session_type 隔离。
    """
    essay_count = sum(1 for q in questions if q.type is QuestionType.SHORT_ANSWER)
    return _SCORE_BANDS.get(essay_count)


# 章节考试固定分值（开发者 2026-12-12 指定）：题量固定 20 不定项 + 5 论述 +
# 1 代码填空 + 1 场景（D-10 / FR-037），单题满分按下表，合计恰好 100：
#   20×2 + 5×4 + 1×20 + 1×20 = 100
_EXAM_SCORE_WEIGHTS: dict[QuestionType, float] = {
    QuestionType.MULTI_CHOICE: 2.0,
    QuestionType.SHORT_ANSWER: 4.0,
    QuestionType.CODE_FILL: 20.0,
    QuestionType.SCENARIO: 20.0,
}


def exam_score_weights() -> dict[QuestionType, float]:
    """返回章节考试各题型单题满分（固定分值，满分 100）。

    与字数档位无关；调用方按 session_type 选择本函数或 score_weights_for_questions。
    返回副本，避免调用方改动共享常量。
    """
    return dict(_EXAM_SCORE_WEIGHTS)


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


def merge_video_progress(
    videos: list[VideoContent], local_progress: Mapping[str, float]
) -> list[VideoContent]:
    """合并外部 mbz 进度与站内播放最高进度，取较大值（0–100）。"""
    if not local_progress:
        return list(videos)
    merged: list[VideoContent] = []
    for video in videos:
        local_pct = float(local_progress.get(video.video_id, 0.0))
        effective = max(video.progress, min(100.0, max(0.0, local_pct)))
        if effective != video.progress:
            merged.append(replace(video, progress=effective))
        else:
            merged.append(video)
    return merged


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
    # 满分按每题 full_score 求和：自主练习百分制权重由调用方在 submit 注入，
    # 章节考试/未判档时每题仍为 1.0，行为与改造前一致。
    full = _round2(sum((Decimal(str(r.full_score)) for r in graded), Decimal(0)))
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
