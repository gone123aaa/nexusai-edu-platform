"""Deterministic business rules for the sales assistant (AGENTS.md §7).

Everything here is pure: no I/O, no LLM, no framework imports.
"""

from __future__ import annotations

import re
from dataclasses import replace

from contexts.sales_assistant.domain.models import (
    ChatTurn,
    ContactCandidate,
    ContactType,
    ConversationState,
    CourseCard,
    DirectionStep,
    FallbackReason,
    OptionLevel,
    SubjectNode,
    SubjectOption,
    SubjectSelection,
    SubjectTree,
)

# Short-term memory limits (D-33): 6 rounds max, 500 chars per turn, 2000 chars total.
MAX_TURNS = 12
MAX_TURN_CHARS = 500
MAX_HISTORY_CHARS = 2000
MAX_USER_MESSAGES = 6
MAX_COURSES = 5
MAX_COURSE_DESCRIPTION = 120

_PHONE_PATTERN = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_PHONE_FULL_PATTERN = re.compile(r"^1[3-9]\d{9}$")
_PHONE_ATTEMPT_PATTERN = re.compile(r"(?<!\d)\d{7,15}(?!\d)")
_WECHAT_PATTERN = re.compile(
    r"(?:微信|wechat|vx|v信|威信)\s*(?:id|号|账号)?\s*[:：]?\s*(?:是)?\s*"
    r"([A-Za-z][A-Za-z0-9_-]{5,19})",
    re.IGNORECASE,
)
_WECHAT_FULL_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{5,19}$")

_FALLBACK_TEXTS: dict[FallbackReason, str] = {
    FallbackReason.NO_MATCH_COURSES: (
        "这个分类下目前还没有上架的课程。为了不给你错误信息，我不会推荐其他课程。"
        "可以留个手机号或微信，让老师帮你确认最合适的方向。"
    ),
    FallbackReason.FAQ_NO_CONFIDENCE: (
        "根据现有资料，我无法可靠回答这个问题。"
        "你可以直接在这里留下手机号或微信号，我安排老师尽快联系你确认。"
    ),
    FallbackReason.NEED_CONTACT: "可以留个手机号或微信，我让老师尽快联系你。",
    FallbackReason.UNCLEAR_INTENT: (
        "我还没太理解你的问题。你想了解课程方向、课程内容，还是报名或学习相关的问题？"
    ),
}


def parse_subject_tree(raw: object) -> SubjectTree:
    """Validate the seed JSON and convert it into domain objects.

    Raises ValueError when the payload is structurally invalid; callers turn it
    into a user-facing internal error (never expose file paths).
    """
    if not isinstance(raw, dict):
        raise ValueError("分类树必须是 JSON 对象")

    subjects = raw.get("subjects")
    if not isinstance(subjects, list) or not subjects:
        raise ValueError("分类树缺少 subjects 数组")

    version = raw.get("version", 0)
    if isinstance(version, bool) or not isinstance(version, int) or version < 0:
        raise ValueError("version 必须是非负整数")

    updated_at = raw.get("updatedAt", "")
    if not isinstance(updated_at, str):
        raise ValueError("updatedAt 必须是字符串")

    seen: set[str] = set()
    roots = tuple(_parse_subject_node(item, seen, require_children=True) for item in subjects)
    return SubjectTree(roots=roots, version=version, updated_at=updated_at)


def _parse_subject_node(raw: object, seen: set[str], *, require_children: bool) -> SubjectNode:
    if not isinstance(raw, dict):
        raise ValueError("分类节点必须是对象")

    node_id = raw.get("id")
    if not isinstance(node_id, str) or not node_id.strip():
        raise ValueError("分类节点缺少 id")
    node_id = node_id.strip()
    if node_id in seen:
        raise ValueError(f"分类 id 重复: {node_id}")
    seen.add(node_id)

    title = raw.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ValueError(f"分类 {node_id} 缺少 title")

    description = raw.get("description", "")
    icon = raw.get("icon", "")
    if not isinstance(description, str) or not isinstance(icon, str):
        raise ValueError(f"分类 {node_id} 的 description/icon 必须是字符串")

    children = raw.get("children")
    if children is None:
        if require_children:
            raise ValueError(f"一级分类 {node_id} 缺少 children 数组")
        children = []
    if not isinstance(children, list):
        raise ValueError(f"分类 {node_id} 的 children 必须是数组")

    return SubjectNode(
        id=node_id,
        title=title.strip(),
        description=description,
        icon=icon,
        children=tuple(
            _parse_subject_node(child, seen, require_children=False) for child in children
        ),
    )


def find_root(tree: SubjectTree, key: str) -> SubjectNode | None:
    """Exact match by id or title; trimmed. Used to validate LLM slot hints."""
    normalized = (key or "").strip()
    if not normalized:
        return None
    for root in tree.roots:
        if root.id == normalized or root.title == normalized:
            return root
    return None


def find_child(root: SubjectNode, key: str) -> SubjectNode | None:
    normalized = (key or "").strip()
    if not normalized:
        return None
    for child in root.children:
        if child.id == normalized or child.title == normalized:
            return child
    return None


def find_child_anywhere(tree: SubjectTree, key: str) -> tuple[SubjectNode, SubjectNode] | None:
    """Find a unique (root, child) by id/title across the whole tree.

    Used when the classifier names a second-level position without its parent;
    duplicated titles are treated as ambiguous and ignored.
    """
    normalized = (key or "").strip()
    if not normalized:
        return None
    matches = [
        (root, child)
        for root in tree.roots
        for child in root.children
        if child.id == normalized or child.title == normalized
    ]
    return matches[0] if len(matches) == 1 else None


def apply_hints(
    tree: SubjectTree,
    state: ConversationState,
    parent_hint: str | None,
    child_hint: str | None,
) -> ConversationState:
    """Fold classifier slot hints into the conversation state.

    Unknown hints are ignored (ask again), never guessed. Changing the parent
    clears the previously selected child and prevents a stale child hint from
    reverting the switch. A child hint may name a unique second-level position
    directly when no new parent was chosen in the same turn.
    """
    parent_id = state.parent_id
    child_id = state.child_id
    parent_changed = False

    if parent_hint:
        root = find_root(tree, parent_hint)
        if root is not None and root.id != parent_id:
            parent_id = root.id
            child_id = None
            parent_changed = True

    if child_hint:
        parent = _root_by_id(tree, parent_id) if parent_id else None
        child = find_child(parent, child_hint) if parent is not None else None
        if child is not None:
            child_id = child.id
        elif not parent_changed:
            found = find_child_anywhere(tree, child_hint)
            if found is not None:
                parent, child = found
                parent_id, child_id = parent.id, child.id

    if parent_id != state.parent_id or child_id != state.child_id:
        return replace(state, parent_id=parent_id, child_id=child_id, last_courses=())
    return replace(state, parent_id=parent_id, child_id=child_id)


def next_step(state: ConversationState) -> DirectionStep:
    if not state.parent_id:
        return DirectionStep.ASK_PARENT
    if not state.child_id:
        return DirectionStep.ASK_CHILD
    return DirectionStep.READY


def selection_for(tree: SubjectTree, state: ConversationState) -> SubjectSelection | None:
    if not state.parent_id or not state.child_id:
        return None
    parent = _root_by_id(tree, state.parent_id)
    if parent is None:
        return None
    child = find_child(parent, state.child_id)
    if child is None:
        return None
    return SubjectSelection(
        parent_id=parent.id,
        parent_title=parent.title,
        child_id=child.id,
        child_title=child.title,
    )


def intent_direction_for(tree: SubjectTree, state: ConversationState) -> str:
    """Best-known direction label for lead persistence (child first, then parent)."""
    selection = selection_for(tree, state)
    if selection is not None:
        return selection.child_title
    if state.parent_id:
        parent = _root_by_id(tree, state.parent_id)
        if parent is not None:
            return parent.title
    return ""


def build_options(tree: SubjectTree, state: ConversationState) -> tuple[SubjectOption, ...]:
    if not state.parent_id:
        return tuple(
            SubjectOption(id=root.id, title=root.title, level=OptionLevel.PARENT)
            for root in tree.roots
        )
    if not state.child_id:
        parent = _root_by_id(tree, state.parent_id)
        if parent is None:
            return ()
        return tuple(
            SubjectOption(id=child.id, title=child.title, level=OptionLevel.CHILD)
            for child in parent.children
        )
    return ()


def detect_contacts(text: str) -> tuple[ContactCandidate, ...]:
    """Deterministically extract phone / WeChat candidates from user text.

    Contact extraction is a structured pattern match, not intent understanding:
    it never guesses and only returns what literally appears in the message.
    """
    content = text or ""
    matches: list[tuple[int, ContactCandidate]] = []
    for match in _PHONE_PATTERN.finditer(content):
        matches.append((match.start(), ContactCandidate(ContactType.PHONE, match.group(0))))
    for match in _WECHAT_PATTERN.finditer(content):
        matches.append((match.start(1), ContactCandidate(ContactType.WECHAT, match.group(1))))
    matches.sort(key=lambda item: item[0])

    seen: set[tuple[ContactType, str]] = set()
    result: list[ContactCandidate] = []
    for _, candidate in matches:
        key = (candidate.contact_type, candidate.contact_value)
        if key in seen:
            continue
        seen.add(key)
        result.append(candidate)
    return tuple(result)


def validate_contact(contact_type: ContactType | str, value: str) -> bool:
    try:
        normalized_type = ContactType(contact_type)
    except ValueError:
        return False
    text = (value or "").strip()
    if normalized_type is ContactType.PHONE:
        return bool(_PHONE_FULL_PATTERN.match(text))
    return bool(_WECHAT_FULL_PATTERN.match(text))


def extract_valid_contacts(text: str) -> tuple[ContactCandidate, ...]:
    """Return only validated phone / WeChat candidates from user text."""
    return tuple(
        contact
        for contact in detect_contacts(text)
        if validate_contact(contact.contact_type, contact.contact_value)
    )


def has_invalid_phone_attempt(text: str) -> bool:
    """Detect phone-like digit sequences that are not valid 11-digit mobiles."""
    content = text or ""
    candidates = _PHONE_ATTEMPT_PATTERN.findall(content)
    if not candidates:
        return False
    return not any(_PHONE_FULL_PATTERN.match(num) for num in candidates)


def fallback_text(reason: FallbackReason | str) -> str:
    try:
        normalized = FallbackReason(reason)
    except ValueError as exc:
        raise ValueError(f"未知的兜底原因: {reason}") from exc
    return _FALLBACK_TEXTS[normalized]


def to_course_card(
    course_id: str,
    title: str,
    duration_seconds: float,
    description: str = "",
    cover: str | None = None,
) -> CourseCard:
    """Map external course facts to the only shape allowed in LLM context."""
    minutes = 0
    if duration_seconds and duration_seconds > 0:
        minutes = max(1, round(duration_seconds / 60))
    return CourseCard(
        course_id=str(course_id),
        title=title,
        duration_minutes=minutes,
        description=description,
        cover=cover,
    )


def direction_prompt(tree: SubjectTree, state: ConversationState) -> str:
    """Deterministic question for the current classification step (no LLM)."""
    if next_step(state) is DirectionStep.ASK_CHILD:
        parent = _root_by_id(tree, state.parent_id or "")
        if parent is not None:
            titles = "、".join(child.title for child in parent.children)
            return f"「{parent.title}」下有几个方向：{titles}。你想了解哪一个？"
    titles = "、".join(root.title for root in tree.roots)
    return f"你好！我可以帮你了解课程方向。你想学哪一块：{titles}？"


def remember_user_message(
    state: ConversationState, message: str, *, limit: int = MAX_USER_MESSAGES
) -> ConversationState:
    """Append a user turn to short-term memory (D-33)."""
    updated = append_turn(state, "user", message)
    if limit == MAX_USER_MESSAGES:
        return updated
    recent = updated.recent_user_messages[-limit:] if limit > 0 else ()
    return replace(updated, recent_user_messages=recent)


def remember_assistant_message(state: ConversationState, message: str) -> ConversationState:
    """Append an assistant turn to short-term memory (D-33)."""
    return append_turn(state, "assistant", message)


def append_turn(state: ConversationState, role: str, text: str) -> ConversationState:
    """Append one bilateral turn, enforcing the window and size limits."""
    if role not in {"user", "assistant"}:
        raise ValueError(f"不支持的 turn role: {role}")
    normalized = _clip_text(text, MAX_TURN_CHARS)
    if not normalized:
        return state
    turns: tuple[ChatTurn, ...] = (*state.recent_turns, ChatTurn(role=role, text=normalized))
    while len(turns) > MAX_TURNS or _history_chars(turns) > MAX_HISTORY_CHARS:
        turns = turns[1:]
        if not turns:
            break
    user_messages = tuple(turn.text for turn in turns if turn.role == "user")[-MAX_USER_MESSAGES:]
    return replace(state, recent_turns=turns, recent_user_messages=user_messages)


def remember_courses(
    state: ConversationState, courses: tuple[CourseCard, ...] | list[CourseCard]
) -> ConversationState:
    """Remember the last recommended courses for follow-up reference resolution."""
    selected: list[CourseCard] = []
    seen: set[str] = set()
    for course in courses:
        if course.course_id in seen:
            continue
        seen.add(course.course_id)
        selected.append(
            replace(course, description=_clip_text(course.description, MAX_COURSE_DESCRIPTION))
        )
        if len(selected) >= MAX_COURSES:
            break
    if not selected:
        return state
    return replace(state, last_courses=tuple(selected))


def _clip_text(text: str, limit: int) -> str:
    normalized = (text or "").strip()
    if len(normalized) <= limit:
        return normalized
    return normalized[: limit - 1].rstrip() + "…"


def _history_chars(turns: tuple[ChatTurn, ...]) -> int:
    return sum(len(turn.text) for turn in turns)


def _root_by_id(tree: SubjectTree, root_id: str) -> SubjectNode | None:
    for root in tree.roots:
        if root.id == root_id:
            return root
    return None
