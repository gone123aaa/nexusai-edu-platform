"""Synchronous HTTP implementation of LLMPort for compatible vendor endpoints."""

import json
import re
from collections.abc import Iterator
from typing import Any
from urllib.parse import quote, urlsplit

import httpx

from shared.common.exception.base import BadRequestError, LLMUnavailableError
from shared.infrastructure.llm.port import LLMResult
from shared.infrastructure.llm.usage_recorder import UsageRecorder

OPENAI = "openai_compatible"
ANTHROPIC = "anthropic_messages"
GEMINI = "gemini_generate_content"
ALIASES = {
    "dashscope": "qwen",
    "glm": "zhipu",
    "kimi": "moonshot",
    "ark": "doubao",
    "claude": "anthropic",
    "google": "gemini",
    "openai_compatible": "custom",
}
BASES = {
    "deepseek": "https://api.deepseek.com/v1",
    "openai": "https://api.openai.com/v1",
    "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "zhipu": "https://open.bigmodel.cn/api/paas/v4",
    "moonshot": "https://api.moonshot.cn/v1",
    "doubao": "https://ark.cn-beijing.volces.com/api/v3",
    "siliconflow": "https://api.siliconflow.cn/v1",
    "ollama": "http://127.0.0.1:11434/v1",
    "vllm": "http://127.0.0.1:8000/v1",
    "custom": "",
    "anthropic": "https://api.anthropic.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
}
PROVIDERS = BASES.keys() | ALIASES.keys()


def strip_json_fences(text: str) -> str:
    cleaned = re.sub(r"^\s*<think>.*?</think>\s*", "", text, flags=re.I | re.S)
    match = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", cleaned, re.I | re.S)
    return match[1] if match else cleaned.strip()


class UniversalLLMAdapter:
    def __init__(
        self,
        *,
        model: str,
        provider: str = "custom",
        api_key: str = "",
        base_url: str = "",
        protocol: str = "",
        supports_json_mode: bool = True,
        timeout_seconds: int = 90,
        is_local: bool = False,
        transport: httpx.BaseTransport | None = None,
        usage_recorder: UsageRecorder | None = None,
    ) -> None:
        name = provider.strip().lower()
        vendor = ALIASES.get(name, name)
        self.protocol = protocol.strip().lower() or {"anthropic": ANTHROPIC, "gemini": GEMINI}.get(
            vendor, OPENAI
        )
        if self.protocol not in (OPENAI, ANTHROPIC, GEMINI):
            raise BadRequestError("不支持的 LLM_PROTOCOL")
        base = (base_url.strip() or BASES.get(vendor, "")).rstrip("/")
        parsed = urlsplit(base)
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.query
            or parsed.fragment
            or parsed.username
        ):
            raise BadRequestError("请配置有效的 LLM_BASE_URL")
        loopback = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        if not api_key and not (is_local or loopback):
            raise LLMUnavailableError("未配置 LLM_API_KEY")
        if not model.strip():
            raise BadRequestError("未配置 LLM_MODEL")
        self.model = model.strip()
        self.supports_json_mode = supports_json_mode
        self.timeout = timeout_seconds
        self.transport = transport
        self._usage_recorder = usage_recorder
        self.headers = {}
        if self.protocol == OPENAI:
            if api_key:
                self.headers["Authorization"] = f"Bearer {api_key}"
            if not parsed.path:
                base += "/v1"
            self.endpoint = base.removesuffix("/chat/completions") + "/chat/completions"
        elif self.protocol == ANTHROPIC:
            self.headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
            self.endpoint = base.removesuffix("/messages").removesuffix("/v1") + "/v1/messages"
        else:
            self.headers = {"x-goog-api-key": api_key}
            base = base.split("/models/")[0].removesuffix("/models").removesuffix("/v1beta")
            self.endpoint = (
                base + "/v1beta/models/" + quote(self.model.removeprefix("models/"), safe="")
            )

    def _payload(
        self, messages: list[dict[str, str]], temperature: float | None, stream: bool
    ) -> tuple[str, dict[str, Any]]:
        options: dict[str, Any] = {} if temperature is None else {"temperature": temperature}
        if self.protocol == OPENAI:
            return self.endpoint, dict(options, model=self.model, messages=messages, stream=stream)
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        turns = [m for m in messages if m["role"] != "system"]
        if self.protocol == ANTHROPIC:
            return self.endpoint, dict(
                options,
                model=self.model,
                system=system,
                messages=turns,
                max_tokens=1024,
                stream=stream,
            )
        contents = [
            {
                "role": "model" if m["role"] == "assistant" else "user",
                "parts": [{"text": m["content"]}],
            }
            for m in turns
        ]
        body = {"contents": contents, "generationConfig": options}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        suffix = ":streamGenerateContent?alt=sse" if stream else ":generateContent"
        return self.endpoint + suffix, body

    def _parse(self, data: dict[str, Any]) -> LLMResult:
        usage = data.get("usage") or {}
        if self.protocol == OPENAI:
            text = data["choices"][0]["message"]["content"]
            counts = usage.get("prompt_tokens"), usage.get("completion_tokens")
        elif self.protocol == ANTHROPIC:
            text = "".join(
                block["text"] for block in data["content"] if block.get("type", "text") == "text"
            )
            counts = usage.get("input_tokens"), usage.get("output_tokens")
        else:
            text = _gemini_text(data)
            usage = data.get("usageMetadata") or {}
            counts = usage.get("promptTokenCount"), usage.get("candidatesTokenCount")
        if not isinstance(text, str) or not text.strip():
            raise LLMUnavailableError("大模型返回空回答")
        return LLMResult(text, int(counts[0] or 0), int(counts[1] or 0))

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> LLMResult:
        url, body = self._payload(messages, temperature, False)
        if response_format is not None and self.supports_json_mode:
            if self.protocol == OPENAI:
                body["response_format"] = response_format
            elif self.protocol == GEMINI and response_format.get("type") == "json_object":
                body["generationConfig"]["responseMimeType"] = "application/json"
        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport) as client:
                response = client.post(url, headers=self.headers, json=body)
                if (
                    response.status_code == 400
                    and "response_format" in body
                    and re.search(r"response[_ -]?format|json[_ -]?mode", response.text, re.I)
                ):
                    del body["response_format"]
                    response = client.post(url, headers=self.headers, json=body)
                response.raise_for_status()
                result = self._parse(response.json())
        except (httpx.HTTPError, ValueError, LookupError, TypeError, AttributeError) as exc:
            raise LLMUnavailableError("大模型调用失败，请稍后重试") from exc
        if self._usage_recorder is not None:
            self._usage_recorder(self.model, result.prompt_tokens, result.completion_tokens)
        if response_format is None:
            return result
        return LLMResult(
            strip_json_fences(result.content), result.prompt_tokens, result.completion_tokens
        )

    def stream(
        self, messages: list[dict[str, str]], *, temperature: float | None = None
    ) -> Iterator[str]:
        url, body = self._payload(messages, temperature, True)
        if self.protocol == OPENAI and self._usage_recorder is not None:
            body["stream_options"] = {"include_usage": True}
        prompt_tokens = 0
        completion_tokens = 0
        try:
            with (
                httpx.Client(timeout=self.timeout, transport=self.transport) as client,
                client.stream("POST", url, headers=self.headers, json=body) as response,
            ):
                response.raise_for_status()
                emitted = False
                for line in response.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    if not payload:
                        continue
                    event = json.loads(payload)
                    if "error" in event or event.get("type") == "error":
                        raise LLMUnavailableError("大模型返回流式错误")
                    if self.protocol == OPENAI:
                        usage = event.get("usage") or {}
                        if usage:
                            prompt_tokens = int(
                                usage.get("prompt_tokens", prompt_tokens) or prompt_tokens
                            )
                            completion_tokens = int(
                                usage.get("completion_tokens", completion_tokens)
                                or completion_tokens
                            )
                        choices = event.get("choices")
                        text = choices[0]["delta"].get("content") if choices else None
                    elif self.protocol == ANTHROPIC:
                        usage = event.get("usage") or event.get("message", {}).get("usage") or {}
                        if usage:
                            prompt_tokens = int(
                                usage.get("input_tokens", prompt_tokens) or prompt_tokens
                            )
                            completion_tokens = int(
                                usage.get("output_tokens", completion_tokens) or completion_tokens
                            )
                        if event.get("type") == "message_stop":
                            break
                        text = event.get("delta", {}).get("text")
                    else:
                        usage = event.get("usageMetadata") or {}
                        if usage:
                            prompt_tokens = int(
                                usage.get("promptTokenCount", prompt_tokens) or prompt_tokens
                            )
                            completion_tokens = int(
                                usage.get("candidatesTokenCount", completion_tokens)
                                or completion_tokens
                            )
                        text = _gemini_text(event) if event.get("candidates") else None
                    if text:
                        emitted = True
                        yield text
                if not emitted:
                    raise LLMUnavailableError("大模型返回空回答")
        except (httpx.HTTPError, ValueError, LookupError, TypeError, AttributeError) as exc:
            raise LLMUnavailableError("大模型流式调用失败，请稍后重试") from exc
        if self._usage_recorder is not None:
            self._usage_recorder(self.model, prompt_tokens, completion_tokens)


def _gemini_text(data: dict[str, Any]) -> str:
    parts = data["candidates"][0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))
