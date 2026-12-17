from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
PROMPT_PATH = (
    REPO_ROOT
    / "contexts"
    / "teaching_assistant"
    / "infrastructure"
    / "prompts"
    / "teaching_answer.md"
)


def test_answer_prompt_allows_multi_fragment_synthesis_without_external_knowledge() -> None:
    prompt = PROMPT_PATH.read_text(encoding="utf-8")

    assert "全部课件片段" in prompt
    assert "合并后完整作答" in prompt
    assert "不能因为单个片段没有同时写全" in prompt
    assert "不得引入片段之外" in prompt
    assert "不能因一部分缺失而拒答整个问题" in prompt
    assert "模型内部记忆" in prompt
    assert "不编造" in prompt
    assert "没有逐字出现" in prompt
    assert "根据课件归纳" in prompt
    assert "只有归纳所需事实确实缺失时" in prompt


def test_answer_prompt_guides_weakness_aware_tutoring_without_treating_it_as_fact_source() -> None:
    prompt = PROMPT_PATH.read_text(encoding="utf-8")

    assert "学员近期薄弱画像" in prompt
    assert "不是课件知识点事实来源" in prompt
