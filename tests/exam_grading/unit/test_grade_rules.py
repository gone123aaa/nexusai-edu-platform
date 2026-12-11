"""批改确定性规则单测（ports.md §4.2 / §4.3 / D-11）。

- normalize_code_answer：strip → 空白折叠 → 引号等价 → 大小写敏感；
- grade_multi_choice：所选下标集合与正确答案完全一致才 1.0，顺序无关；
- grade_code_fill：逐空比对、按比例给分（ROUND_HALF_UP 2 位）、仅全对 is_correct=True；
- subjective_is_correct：score >= 0.6。
"""

import pytest

from contexts.exam_grading.domain.grade_rules import (
    grade_code_fill,
    grade_multi_choice,
    normalize_code_answer,
    subjective_is_correct,
)


class TestNormalizeCodeAnswer:
    def test_strip_and_collapse_whitespace(self) -> None:
        assert normalize_code_answer("  a  b\n") == "a b"

    def test_quote_equivalence(self) -> None:
        assert normalize_code_answer("'hello'") == normalize_code_answer('"hello"')

    def test_case_sensitive(self) -> None:
        assert normalize_code_answer("Return") != normalize_code_answer("return")


class TestGradeMultiChoice:
    def test_exact_set_full_score(self) -> None:
        score, is_correct = grade_multi_choice(answer=[2, 0], reference=[0, 2])
        assert score == 1.0 and is_correct is True

    def test_partial_zero(self) -> None:
        score, is_correct = grade_multi_choice(answer=[0], reference=[0, 2])
        assert score == 0.0 and is_correct is False

    def test_extra_zero(self) -> None:
        score, is_correct = grade_multi_choice(answer=[0, 1, 2], reference=[0, 2])
        assert score == 0.0 and is_correct is False

    def test_empty_reference(self) -> None:
        score, is_correct = grade_multi_choice(answer=[], reference=[])
        assert score == 0.0 and is_correct is False


class TestGradeCodeFill:
    def test_all_correct(self) -> None:
        score, is_correct = grade_code_fill(answer=["a", "b"], reference=["a", "b"])
        assert score == 1.0 and is_correct is True

    def test_partial_scored_but_not_correct(self) -> None:
        score, is_correct = grade_code_fill(answer=["a", "wrong"], reference=["a", "b"])
        assert score == 0.5 and is_correct is False

    def test_none_correct(self) -> None:
        score, is_correct = grade_code_fill(answer=["x", "y"], reference=["a", "b"])
        assert score == 0.0 and is_correct is False

    def test_normalizes_before_compare(self) -> None:
        score, is_correct = grade_code_fill(answer=[" 'hi' "], reference=['"hi"'])
        assert score == 1.0 and is_correct is True

    def test_thirds_round_half_up(self) -> None:
        score, is_correct = grade_code_fill(answer=["a", "b", "x"], reference=["a", "b", "c"])
        assert score == 0.67 and is_correct is False

    def test_empty_reference(self) -> None:
        score, is_correct = grade_code_fill(answer=[], reference=[])
        assert score == 0.0 and is_correct is False


class TestSubjectiveIsCorrect:
    @pytest.mark.parametrize(
        ("score", "expected"),
        [(1.0, True), (0.6, True), (0.59, False), (0.0, False)],
    )
    def test_threshold(self, score: float, expected: bool) -> None:
        assert subjective_is_correct(score) is expected
