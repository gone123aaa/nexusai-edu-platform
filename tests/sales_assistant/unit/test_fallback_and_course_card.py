import pytest

from contexts.sales_assistant.domain import rules
from contexts.sales_assistant.domain.models import FallbackReason


def test_fallback_texts_are_fixed_and_distinct() -> None:
    texts = {reason: rules.fallback_text(reason) for reason in FallbackReason}

    assert all(texts.values())
    assert len(set(texts.values())) == len(FallbackReason)
    assert "上架" in texts[FallbackReason.NO_MATCH_COURSES]
    assert "无法可靠回答" in texts[FallbackReason.FAQ_NO_CONFIDENCE]
    assert "手机号" in texts[FallbackReason.FAQ_NO_CONFIDENCE]
    assert "手机号" in texts[FallbackReason.NEED_CONTACT]
    assert "方向" in texts[FallbackReason.UNCLEAR_INTENT]


@pytest.mark.parametrize(
    ("duration_seconds", "expected_minutes"),
    [(0, 0), (30, 1), (431.019, 7), (5293.016, 88), (120, 2)],
)
def test_to_course_card_rounds_duration_minutes(
    duration_seconds: float, expected_minutes: int
) -> None:
    card = rules.to_course_card("c1", "示例课程", duration_seconds, "课程简介", None)

    assert card.course_id == "c1"
    assert card.duration_minutes == expected_minutes
    assert card.cover is None
    assert not hasattr(card, "price")
    assert not hasattr(card, "lesson_num")
