from contexts.sales_assistant.domain import rules
from contexts.sales_assistant.domain.models import (
    ConversationState,
    DirectionStep,
    OptionLevel,
    SubjectTree,
)


def test_initial_state_asks_for_parent(tree: SubjectTree) -> None:
    state = ConversationState(conversation_id="c1")
    assert rules.next_step(state) is DirectionStep.ASK_PARENT
    assert rules.selection_for(tree, state) is None


def test_apply_parent_hint_moves_to_child_step(tree: SubjectTree) -> None:
    state = rules.apply_hints(tree, ConversationState("c1"), "人工智能", None)

    assert (state.parent_id, state.child_id) == ("1", None)
    assert rules.next_step(state) is DirectionStep.ASK_CHILD


def test_unknown_parent_hint_keeps_state(tree: SubjectTree) -> None:
    state = rules.apply_hints(tree, ConversationState("c1"), "不存在的方向", None)
    assert state.parent_id is None


def test_apply_child_hint_when_parent_is_known(tree: SubjectTree) -> None:
    state = rules.apply_hints(
        tree, ConversationState("c1", parent_id="1"), None, "大模型算法开发岗"
    )

    assert state.child_id == "12"
    assert rules.next_step(state) is DirectionStep.READY

    selection = rules.selection_for(tree, state)
    assert selection is not None
    assert selection.parent_title == "人工智能"
    assert selection.child_title == "大模型算法开发岗"


def test_child_hint_resolves_unique_parent(tree: SubjectTree) -> None:
    state = rules.apply_hints(tree, ConversationState("c1"), None, "大模型算法开发岗")

    assert (state.parent_id, state.child_id) == ("1", "12")
    assert rules.next_step(state) is DirectionStep.READY


def test_unknown_child_hint_is_ignored(tree: SubjectTree) -> None:
    state = rules.apply_hints(tree, ConversationState("c1"), None, "不存在的岗位")
    assert (state.parent_id, state.child_id) == (None, None)


def test_changing_parent_clears_child(tree: SubjectTree) -> None:
    state = ConversationState("c1", parent_id="1", child_id="11")
    updated = rules.apply_hints(tree, state, "前端开发", None)

    assert (updated.parent_id, updated.child_id) == ("2", None)


def test_build_options_parent_then_child_then_empty(tree: SubjectTree) -> None:
    parent_options = rules.build_options(tree, ConversationState("c1"))
    assert [option.id for option in parent_options] == ["1", "2"]
    assert all(option.level is OptionLevel.PARENT for option in parent_options)

    child_options = rules.build_options(tree, ConversationState("c1", parent_id="1"))
    assert [option.id for option in child_options] == ["11", "12"]
    assert all(option.level is OptionLevel.CHILD for option in child_options)

    ready = ConversationState("c1", parent_id="1", child_id="11")
    assert rules.build_options(tree, ready) == ()
