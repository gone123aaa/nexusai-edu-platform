"""出题确定性规则（D-10 / D-11）。

只做确定性计算与校验，不调 LLM、不做 I/O。生产者二层 domain 仅依赖 shared 与
self_practice.domain.ports（import-linter 契约），禁止访问 self_practice 的其余层。
"""

from __future__ import annotations

import ast
import math
import re

from contexts.self_practice.domain.ports import QuestionCounts

# D-10 题量映射表：（字数上界不含, 不定项, 论述, 场景分析）。
# 场景分析固定 1（SRS FR-015）；代码填空从不定项扣除（D-11）。
# 上界为「不含」：D-10 中 1500–4000 为闭区间（含 4000），故第二档上界取 4001。
_COUNT_BANDS: tuple[tuple[float, int, int, int], ...] = (
    (1500, 10, 3, 1),  # < 1500
    (4001, 12, 4, 1),  # 1500 <= chars <= 4000
    (float("inf"), 15, 5, 1),  # > 4000
)

# D-11 代码填空占基础总题量的比例。
CODE_FILL_RATIO = 0.3

# 空位标记 ___(N)___。
_BLANK_RE = re.compile(r"___\((\d+)\)___")


def _base_counts(content_chars: int) -> tuple[int, int, int]:
    """按清洗后总字数返回 (不定项, 论述, 场景) 基础题量（D-10）。"""
    chars = max(0, content_chars)
    for upper, multi, essay, scenario in _COUNT_BANDS:
        if chars < upper:
            return multi, essay, scenario
    return 15, 5, 1  # 不可达兜底


def code_fill_quota(base_total: int) -> int:
    """代码填空数量：占总题量 30% 向下取整，至少 1（D-11）。"""
    return max(1, math.floor(base_total * CODE_FILL_RATIO))


def plan_counts(content_chars: int) -> QuestionCounts:
    """按清洗后总字数规划自主练习题量（D-10 + D-11）。

    代码填空名额从不定项中扣除，论述与场景不变，总题量保持 = 基础总题量。
    """
    multi, essay, scenario = _base_counts(content_chars)
    base_total = multi + essay + scenario
    code_fill = code_fill_quota(base_total)
    return QuestionCounts(
        multi_choice=multi - code_fill,
        short_answer=essay,
        scenario=scenario,
        code_fill=code_fill,
    )


def plan_chapter_exam_counts() -> QuestionCounts:
    """章节考试固定 20 不定项 + 5 论述 + 1 代码填空 + 1 场景（D-10 / FR-037）。"""
    return QuestionCounts(multi_choice=20, short_answer=5, scenario=1, code_fill=1)


def validate_code_fill(code: str, reference_answers: list[str]) -> bool:
    """校验代码块填空（D-11 确定性兜底）：

    1. 空位编号从 1 连续递增且与答案个数一一对应；
    2. 把参考答案按顺序填回每个空位后，Python 代码能通过 `ast.parse`。
    """
    positions = [int(m.group(1)) for m in _BLANK_RE.finditer(code)]
    if not positions:
        return False
    if positions != list(range(1, len(positions) + 1)):
        return False
    if len(positions) != len(reference_answers):
        return False

    # 按编号顺序取答案，不原地 pop 修改入参（保持纯函数）。
    answers = list(reference_answers)
    index = iter(answers)
    filled = _BLANK_RE.sub(lambda _m: str(next(index)), code)
    try:
        ast.parse(filled)
    except (SyntaxError, ValueError):
        return False
    return True
