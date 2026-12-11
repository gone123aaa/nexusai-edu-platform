"""`LlmAttributionAdapter` 的适配器测试（Stub `LLMPort`）。

覆盖契约 §7：
- 合法 JSON 直接返回，并透传系统提示词、课程信息与错题题干；
- 解析 / 结构校验失败重试一次，仍失败抛 `ValueError`；
- LLM 不可用同样重试一次，仍不可用抛 `LLMUnavailableError`；
- 输出超长、缺字段、非对象都视为校验失败；
- 不编造数字：用户消息只包含调用方提供的课程信息。
"""

from pathlib import Path

import pytest

from contexts.learning_analytics.domain.ports import AttributionRequest
from contexts.learning_analytics.infrastructure.attribution_adapter import (
    LlmAttributionAdapter,
)
from shared.common.exception.base import LLMUnavailableError
from shared.infrastructure.llm.port import LLMResult

SYSTEM_PROMPT = "你是学情分析助手。"


class StubLLM:
    """按调用顺序返回预设结果；结果为异常时抛出。"""

    def __init__(self, outcomes: list[str | Exception]) -> None:
        self.outcomes = outcomes
        self.calls: list[dict] = []

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        response_format: dict | None = None,
    ) -> LLMResult:
        """记录调用参数并返回预设结果。"""
        self.calls.append(
            {
                "messages": messages,
                "temperature": temperature,
                "response_format": response_format,
            }
        )
        outcome = self.outcomes[len(self.calls) - 1]
        if isinstance(outcome, Exception):
            raise outcome
        return LLMResult(content=outcome)


def make_request(
    *,
    course_title: str = "第五模块",
    accuracy: float = 0.4286,
    stems: list[str] | None = None,
    graded_answer_count: int = 7,
) -> AttributionRequest:
    """构造一次归因请求。"""
    return AttributionRequest(
        course_id="c1",
        course_title=course_title,
        accuracy=accuracy,
        wrong_question_stems=stems if stems is not None else ["题干一", "题干二"],
        graded_answer_count=graded_answer_count,
    )


def make_adapter(outcomes: list[str | Exception]) -> tuple[LlmAttributionAdapter, StubLLM]:
    """组装被测适配器与 Stub。"""
    llm = StubLLM(outcomes)
    return LlmAttributionAdapter(llm, SYSTEM_PROMPT), llm


class TestSuccess:
    def test_returns_attribution_and_sends_full_context(self):
        adapter, llm = make_adapter(['{"attribution": "建议回看循环边界相关视频。"}'])

        text = adapter.attribute(make_request())

        assert text == "建议回看循环边界相关视频。"
        assert len(llm.calls) == 1
        call = llm.calls[0]
        assert call["temperature"] == 0.3
        assert call["response_format"] == {"type": "json_object"}
        assert call["messages"][0] == {"role": "system", "content": SYSTEM_PROMPT}
        user_message = call["messages"][1]["content"]
        assert "第五模块" in user_message
        assert "42.9%" in user_message
        assert "7" in user_message
        assert "题干一" in user_message
        assert "题干二" in user_message

    def test_parses_fenced_json_block(self):
        adapter, _ = make_adapter(['```json\n{"attribution": "建议针对错题加强练习。"}\n```'])

        assert adapter.attribute(make_request()) == "建议针对错题加强练习。"

    def test_strips_whitespace_around_attribution(self):
        adapter, _ = make_adapter(['{"attribution": "  建议回看视频。  "}'])

        assert adapter.attribute(make_request()) == "建议回看视频。"

    def test_empty_stems_prompt_says_none(self):
        adapter, llm = make_adapter(['{"attribution": "建议巩固基础。"}'])

        adapter.attribute(make_request(stems=[]))

        user_message = llm.calls[0]["messages"][1]["content"]
        assert "错题题干：无" in user_message

    def test_empty_title_uses_placeholder(self):
        adapter, llm = make_adapter(['{"attribution": "建议巩固基础。"}'])

        adapter.attribute(make_request(course_title=""))

        user_message = llm.calls[0]["messages"][1]["content"]
        assert "课程标题：（未提供）" in user_message


class TestRetryAndFailure:
    @pytest.mark.parametrize(
        "invalid",
        [
            "不是 JSON",
            "[]",
            '{"suggestion": "缺字段"}',
            '{"attribution": 123}',
            "",
        ],
    )
    def test_invalid_output_retries_then_succeeds(self, invalid: str):
        adapter, llm = make_adapter([invalid, '{"attribution": "重试后成功。"}'])

        assert adapter.attribute(make_request()) == "重试后成功。"
        assert len(llm.calls) == 2

    def test_invalid_output_twice_raises_value_error(self):
        adapter, llm = make_adapter(["不是 JSON", "仍然不是 JSON"])

        with pytest.raises(ValueError):
            adapter.attribute(make_request())

        assert len(llm.calls) == 2

    def test_overlong_attribution_is_rejected(self):
        adapter, llm = make_adapter(
            [
                '{"attribution": "' + "长" * 101 + '"}',
                '{"attribution": "' + "长" * 101 + '"}',
            ]
        )

        with pytest.raises(ValueError):
            adapter.attribute(make_request())

        assert len(llm.calls) == 2

    def test_llm_unavailable_retries_once_then_succeeds(self):
        adapter, llm = make_adapter(
            [LLMUnavailableError("超时"), '{"attribution": "重试后成功。"}']
        )

        assert adapter.attribute(make_request()) == "重试后成功。"
        assert len(llm.calls) == 2

    def test_llm_unavailable_twice_propagates(self):
        adapter, llm = make_adapter([LLMUnavailableError("超时"), LLMUnavailableError("仍然超时")])

        with pytest.raises(LLMUnavailableError):
            adapter.attribute(make_request())

        assert len(llm.calls) == 2


class TestPromptFile:
    def test_prompt_file_exists_and_declares_data_boundary(self):
        prompt_path = (
            Path(__file__).resolve().parents[3]
            / "contexts"
            / "learning_analytics"
            / "infrastructure"
            / "prompts"
            / "weak_point_attribution.md"
        )

        content = prompt_path.read_text(encoding="utf-8")

        assert content.strip()
        assert "数据" in content
        assert "JSON" in content
        assert "100" in content
