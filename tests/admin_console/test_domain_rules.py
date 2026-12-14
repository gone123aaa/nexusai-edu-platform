"""Pure domain rule tests: role menus and conversation source isolation."""

from contexts.admin_console.domain.models import AdminRole
from contexts.admin_console.domain.rules import (
    allowed_sources_for_role,
    can_access_source,
    menus_for_role,
    to_identity,
)


def test_role_menus_follow_fr025() -> None:
    assert menus_for_role(AdminRole.ADMIN) == (
        "courses",
        "questions",
        "leads",
        "conversations",
        "analytics",
        "settings",
        "monitor",
    )
    assert menus_for_role(AdminRole.TEACHER) == (
        "courses",
        "questions",
        "conversations",
        "analytics",
    )
    assert menus_for_role(AdminRole.SALES) == ("leads", "conversations")


def test_source_isolation_follow_fr029() -> None:
    assert allowed_sources_for_role(AdminRole.ADMIN) == frozenset({"sales", "teaching"})
    assert allowed_sources_for_role(AdminRole.TEACHER) == frozenset({"teaching"})
    assert allowed_sources_for_role(AdminRole.SALES) == frozenset({"sales"})

    assert can_access_source(AdminRole.TEACHER, "teaching") is True
    assert can_access_source(AdminRole.TEACHER, "sales") is False
    assert can_access_source(AdminRole.SALES, "sales") is True
    assert can_access_source(AdminRole.SALES, "teaching") is False


def test_to_identity_derives_menus_from_role() -> None:
    identity = to_identity("u-1", "teacher", AdminRole.TEACHER)
    assert identity.user_id == "u-1"
    assert identity.role == AdminRole.TEACHER
    assert identity.menus == ("courses", "questions", "conversations", "analytics")
