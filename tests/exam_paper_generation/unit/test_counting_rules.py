"""出题确定性规则单测（D-10 / D-11）。

- plan_counts：按清洗后总字数映射题量，代码填空约占总题量 30%（向下取整、至少 1），
  名额从不定项扣除，论述与场景不变（数值口径见 decisions.md D-10/D-11）。
- plan_chapter_exam_counts：章节考试固定 20/5/1/1。
- validate_code_fill：空位从 1 连续编号、答案数一一对应、Python 代码填回后 ast.parse 通过。
"""

import pytest

from contexts.exam_paper_generation.domain.counting_rules import (
    code_fill_quota,
    plan_chapter_exam_counts,
    plan_counts,
    validate_code_fill,
)
from contexts.self_practice.domain.ports import QuestionCounts


class TestPlanCounts:
    @pytest.mark.parametrize(
        ("chars", "expected"),
        [
            (0, QuestionCounts(multi_choice=6, short_answer=3, scenario=1, code_fill=4)),
            (1499, QuestionCounts(multi_choice=6, short_answer=3, scenario=1, code_fill=4)),
            (1500, QuestionCounts(multi_choice=7, short_answer=4, scenario=1, code_fill=5)),
            (4000, QuestionCounts(multi_choice=7, short_answer=4, scenario=1, code_fill=5)),
            (4001, QuestionCounts(multi_choice=9, short_answer=5, scenario=1, code_fill=6)),
            (10000, QuestionCounts(multi_choice=9, short_answer=5, scenario=1, code_fill=6)),
        ],
    )
    def test_counts_by_char_band(self, chars: int, expected: QuestionCounts) -> None:
        assert plan_counts(chars) == expected

    def test_total_preserved_after_code_fill_deduction(self) -> None:
        # 代码填空从不定项扣，总题量不变（D-11 例：12+4+1=17 → 7+4+1+5=17）
        counts = plan_counts(2000)
        assert (
            counts.multi_choice + counts.short_answer + counts.scenario + counts.code_fill
        ) == 17

    def test_negative_chars_treated_as_smallest_band(self) -> None:
        assert plan_counts(-1) == plan_counts(0)


class TestCodeFillQuota:
    def test_at_least_one(self) -> None:
        assert code_fill_quota(1) == 1

    def test_floor_30_percent(self) -> None:
        assert code_fill_quota(17) == 5  # floor(17*0.3)=5
        assert code_fill_quota(14) == 4  # floor(14*0.3)=4
        assert code_fill_quota(21) == 6  # floor(21*0.3)=6


class TestChapterExamCounts:
    def test_fixed_20_5_1_1(self) -> None:
        assert plan_chapter_exam_counts() == QuestionCounts(
            multi_choice=20, short_answer=5, scenario=1, code_fill=1
        )


class TestValidateCodeFill:
    def test_valid_python_fill(self) -> None:
        code = "def add(a, b):\n    return ___(1)___ + b\n"
        answers = ["a"]
        assert validate_code_fill(code, answers) is True

    def test_contiguous_numbering(self) -> None:
        code = "x = ___(1)___\ny = ___(2)___\n"
        assert validate_code_fill(code, ["1", "2"]) is True

    def test_gap_in_numbering(self) -> None:
        # 空位编号 1、3 不连续 → 失败
        code = "x = ___(1)___\ny = ___(3)___\n"
        assert validate_code_fill(code, ["1", "2"]) is False

    def test_answer_count_mismatch(self) -> None:
        code = "x = ___(1)___\ny = ___(2)___\n"
        assert validate_code_fill(code, ["1"]) is False

    def test_no_blank(self) -> None:
        assert validate_code_fill("x = 1\n", []) is False

    def test_syntax_error_after_fill(self) -> None:
        # 填回后语法不合法 → 失败
        code = "def f(:\n    return ___(1)___\n"
        assert validate_code_fill(code, ["1"]) is False

    def test_does_not_mutate_answer_input(self) -> None:
        # P0 反馈：不要用 pop(0) 原地改入参（应保持纯函数）。
        code = "x = ___(1)___\ny = ___(2)___\n"
        answers = ["1", "2"]
        validate_code_fill(code, answers)
        assert answers == ["1", "2"]
