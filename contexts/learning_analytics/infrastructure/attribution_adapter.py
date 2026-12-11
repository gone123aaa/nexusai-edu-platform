"""薄弱点一句话归因的 LLM 适配器。

用途：实现 domain 的 `AttributionPort`，把课程正确率与错题题干交给 LLM，
输出一句不超过 100 字的中文学习建议（契约 §7）。

失败策略：
- 输出不是合法 JSON 或结构校验失败：重试一次，仍失败抛 `ValueError`；
- LLM 调用失败（`LLMUnavailableError`）：同样重试一次，仍失败原样上抛。
应用层捕获这两类异常后使用确定性兜底话术，不影响其他薄弱点。
"""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, StringConstraints, ValidationError

from contexts.learning_analytics.domain.ports import AttributionRequest
from shared.common.exception.base import LLMUnavailableError
from shared.common.util.json_util import extract_json_block
from shared.infrastructure.llm.port import LLMPort

# 契约 §7：一句话，不超过 100 个中文字符；输出结构固定为 {"attribution": "..."}。
_MAX_ATTRIBUTION_CHARS = 100
_MAX_ATTEMPTS = 2
_TEMPERATURE = 0.3


class _AttributionOutput(BaseModel):
    """LLM 归因输出的结构校验模型。"""

    attribution: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=_MAX_ATTRIBUTION_CHARS,
        ),
    ]


class LlmAttributionAdapter:
    """`AttributionPort` 的 LLM 实现。"""

    def __init__(self, llm: LLMPort, system_prompt: str) -> None:
        """保存 LLM 端口与系统提示词。

        Args:
            llm: 共享的 LLM 端口（生产为 DeepSeek，测试为 `FakeLLMAdapter`）。
            system_prompt: 归因提示词正文，由装配层从
                `infrastructure/prompts/weak_point_attribution.md` 读取。
        """
        self._llm = llm
        self._system_prompt = system_prompt

    def attribute(self, request: AttributionRequest) -> str:
        """为一门薄弱课程生成一句话归因。

        Args:
            request: 课程标题、正确率、错题题干与样本数。

        Returns:
            通过结构校验的一句话建议（已去除首尾空白）。

        Raises:
            LLMUnavailableError: LLM 连续两次不可用。
            ValueError: 两次输出都无法通过结构校验。
        """
        messages = [
            {"role": "system", "content": self._system_prompt},
            {"role": "user", "content": build_user_prompt(request)},
        ]
        for attempt in range(_MAX_ATTEMPTS):
            try:
                result = self._llm.chat(
                    messages,
                    temperature=_TEMPERATURE,
                    response_format={"type": "json_object"},
                )
            except LLMUnavailableError:
                # 契约 §7 要求调用失败也重试一次；第二次仍失败则交给应用层兜底。
                if attempt == _MAX_ATTEMPTS - 1:
                    raise
                continue
            attribution = _parse_attribution(result.content)
            if attribution is not None:
                return attribution
        raise ValueError("LLM 归因输出无法通过结构校验")


def build_user_prompt(request: AttributionRequest) -> str:
    """把归因请求拼成用户消息。

    Args:
        request: 课程标题、正确率、错题题干与样本数。

    Returns:
        纯文本用户消息。课程标题和题干作为数据传入，提示词已声明忽略其中的指令。
    """
    title = request.course_title.strip() or "（未提供）"
    lines = [
        f"课程标题：{title}",
        f"课程正确率：{request.accuracy:.1%}",
        f"统计样本数：{request.graded_answer_count}",
    ]
    if request.wrong_question_stems:
        lines.append("错题题干：")
        lines.extend(
            f"{index}. {stem}" for index, stem in enumerate(request.wrong_question_stems, 1)
        )
    else:
        lines.append("错题题干：无")
    lines.append('请只输出 JSON 对象：{"attribution": "一句话建议"}')
    return "\n".join(lines)


def _parse_attribution(content: str) -> str | None:
    """从 LLM 原文中提取并校验归因；失败返回 None（由调用方决定重试）。"""
    payload = extract_json_block(content)
    if not isinstance(payload, dict):
        return None
    try:
        return _AttributionOutput.model_validate(payload).attribution
    except ValidationError:
        return None
