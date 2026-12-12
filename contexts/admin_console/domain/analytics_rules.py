"""FR-033 后台学情看板的统计纯函数。

只依赖 Python 标准库与 domain 内的 dataclass；口径与 learning_analytics 一致
（已判分作答计入、正确率保留 4 位小数、无数据显示 None），但按
「叶子上下文互相独立」契约在本 context 内自建，不 import 其他 context。
"""

from __future__ import annotations

from collections.abc import Sequence

GRADED = "graded"
RATIO_DIGITS = 4


def is_counted(grade_status: str | None, is_correct: bool | None) -> bool:
    """已判分且对错非空才计入（pending_review 不算错，ACC-013）。"""
    return grade_status == GRADED and is_correct is not None


def overall_accuracy(
    answers: Sequence[tuple[str | None, bool | None]],
) -> float | None:
    """由 (grade_status, is_correct) 序列算整体正确率（0–1，4 位小数）。

    无可统计作答返回 None，避免把「无数据」显示成「全错」。
    """
    counted = [item for item in answers if is_counted(item[0], item[1])]
    if not counted:
        return None
    return round(sum(1 for item in counted if item[1]) / len(counted), RATIO_DIGITS)


def scored_average(
    answers: Sequence[tuple[str | None, float | None, float]],
) -> float | None:
    """由 (grade_status, score, full_score) 序列算得分率均值（4 位小数）。"""
    ratios = [
        score / full
        for status, score, full in answers
        if status == GRADED and score is not None and full > 0
    ]
    if not ratios:
        return None
    return round(sum(ratios) / len(ratios), RATIO_DIGITS)
