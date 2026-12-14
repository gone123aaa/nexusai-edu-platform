"""Pure role/menu/source authorization rules for the admin console."""

from contexts.admin_console.domain.models import AdminIdentity, AdminRole

ALL_MENUS: tuple[str, ...] = (
    "courses",
    "questions",
    "leads",
    "conversations",
    "analytics",
    "settings",
    "monitor",
)

_ROLE_MENUS: dict[AdminRole, tuple[str, ...]] = {
    AdminRole.ADMIN: ALL_MENUS,
    AdminRole.TEACHER: ("courses", "questions", "conversations", "analytics"),
    AdminRole.SALES: ("leads", "conversations"),
}

_ROLE_SOURCES: dict[AdminRole, frozenset[str]] = {
    AdminRole.ADMIN: frozenset({"sales", "teaching"}),
    AdminRole.TEACHER: frozenset({"teaching"}),
    AdminRole.SALES: frozenset({"sales"}),
}


def menus_for_role(role: AdminRole) -> tuple[str, ...]:
    """Return the menu keys visible to a role (FR-025)."""
    return _ROLE_MENUS.get(role, ())


def allowed_sources_for_role(role: AdminRole) -> frozenset[str]:
    """Return the conversation sources a role may read (FR-029)."""
    return _ROLE_SOURCES.get(role, frozenset())


def can_access_source(role: AdminRole, source: str) -> bool:
    """Whether a role may read conversations of the given source."""
    return source in allowed_sources_for_role(role)


def to_identity(user_id: str, username: str, role: AdminRole) -> AdminIdentity:
    """Build an AdminIdentity with role-derived menus (single source of truth)."""
    return AdminIdentity(user_id=user_id, username=username, role=role, menus=menus_for_role(role))
