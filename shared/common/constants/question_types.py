from enum import StrEnum


class QuestionType(StrEnum):
    """Canonical storage-layer question types (single source of truth; D-13)."""

    MULTI_CHOICE = "multi_choice"
    SHORT_ANSWER = "short_answer"
    SCENARIO = "scenario"
    CODE_FILL = "code_fill"


OBJECTIVE_QUESTION_TYPES: frozenset[QuestionType] = frozenset(
    {QuestionType.MULTI_CHOICE, QuestionType.CODE_FILL}
)

SUBJECTIVE_QUESTION_TYPES: frozenset[QuestionType] = frozenset(
    {QuestionType.SHORT_ANSWER, QuestionType.SCENARIO}
)

FRONTEND_QUESTION_TYPE: dict[QuestionType, str] = {
    QuestionType.MULTI_CHOICE: "indefinite",
    QuestionType.SHORT_ANSWER: "essay",
    QuestionType.SCENARIO: "scenario",
    QuestionType.CODE_FILL: "code",
}

STORAGE_QUESTION_TYPE: dict[str, QuestionType] = {
    frontend: storage for storage, frontend in FRONTEND_QUESTION_TYPE.items()
}


def to_frontend_question_type(qtype: QuestionType | str) -> str:
    """Convert a storage QuestionType (or raw string) to its frontend display key."""
    enum_val = qtype if isinstance(qtype, QuestionType) else QuestionType(qtype)
    return FRONTEND_QUESTION_TYPE[enum_val]
