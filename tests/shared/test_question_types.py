import pytest

from shared.common.constants.question_types import (
    FRONTEND_QUESTION_TYPE,
    OBJECTIVE_QUESTION_TYPES,
    STORAGE_QUESTION_TYPE,
    SUBJECTIVE_QUESTION_TYPES,
    QuestionType,
    to_frontend_question_type,
)


def test_question_type_mappings_are_bijective() -> None:
    assert set(FRONTEND_QUESTION_TYPE.keys()) == set(QuestionType)
    assert len(STORAGE_QUESTION_TYPE) == len(QuestionType)
    for storage_type, frontend_type in FRONTEND_QUESTION_TYPE.items():
        assert STORAGE_QUESTION_TYPE[frontend_type] is storage_type
        assert to_frontend_question_type(storage_type) == frontend_type
        assert to_frontend_question_type(storage_type.value) == frontend_type


def test_objective_and_subjective_partitions_cover_all_types() -> None:
    assert OBJECTIVE_QUESTION_TYPES.isdisjoint(SUBJECTIVE_QUESTION_TYPES)
    assert OBJECTIVE_QUESTION_TYPES | SUBJECTIVE_QUESTION_TYPES == set(QuestionType)
    assert SUBJECTIVE_QUESTION_TYPES == {QuestionType.SHORT_ANSWER, QuestionType.SCENARIO}


def test_unknown_question_type_raises_value_error() -> None:
    with pytest.raises(ValueError):
        to_frontend_question_type("unknown_type")
