"""批改确定性规则（ports.md §4.2 / §4.3 / D-11）。

纯函数、无 I/O、无 LLM；主观题的 score 由 LLM 给出，但 threshold 判定在这里完成。
生产者二层 domain 仅依赖 shared 与 self_practice.domain.ports。
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal

# 主观题 is_correct 阈值（§4.3，本模块自定，记入 progress）。
SUBJECTIVE_THRESHOLD = 0.6
SCORE_DIGITS = "0.01"

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_code_answer(s: str) -> str:
    """逐空比对前的文本规范化（D-11 / §4.2）：

    1. strip 首尾空白；
    2. 连续空白折叠为单空格；
    3. 单引号 ↔ 双引号等价（统一为 "）；
    4. 大小写敏感（不做 lower/upper）。
    """
    collapsed = _WHITESPACE_RE.sub(" ", s.strip())
    return collapsed.replace("'", '"')


def grade_multi_choice(answer: list[int], reference: list[int]) -> tuple[float, bool]:
    """不定项判分：所选下标集合与正确答案完全一致得 1.0，否则 0.0（顺序无关，§4.3）。"""
    correct = set(answer) == set(reference) and len(answer) > 0
    return (1.0, True) if correct else (0.0, False)


def grade_code_fill(answer: list[str], reference: list[str]) -> tuple[float, bool]:
    """代码填空判分：逐空规范化后比对，按答对空数比例给分（ROUND_HALF_UP 2 位）。

    is_correct 仅当全部空位答对为 True；部分答对仍按比例给分（§4.3）。
    """
    if not reference:
        return 0.0, False
    hits = sum(
        1
        for a, r in zip(answer, reference, strict=False)
        if normalize_code_answer(a) == normalize_code_answer(r)
    )
    score = float(
        (Decimal(hits) / Decimal(len(reference))).quantize(
            Decimal(SCORE_DIGITS), rounding=ROUND_HALF_UP
        )
    )
    return score, hits == len(reference)


def subjective_is_correct(score: float) -> bool:
    """主观题 is_correct 判定：score >= 0.6（§4.3）。"""
    return score >= SUBJECTIVE_THRESHOLD
