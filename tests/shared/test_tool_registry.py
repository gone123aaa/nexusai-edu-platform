from shared.infrastructure.tool_registry.registry import ToolRegistry


def test_tool_registry_isolates_by_context() -> None:
    registry = ToolRegistry()
    registry.register("sales_assistant", "search_faq", lambda q: q, description="FAQ")
    registry.register("teaching_assistant", "search_docs", lambda q: q, description="Docs")

    assert registry.get("sales_assistant", "search_faq") is not None
    assert registry.get("sales_assistant", "search_docs") is None
    assert len(registry.list_tools("sales_assistant")) == 1
    assert len(registry.list_tools("teaching_assistant")) == 1
    assert registry.list_tools("unknown_context") == []
