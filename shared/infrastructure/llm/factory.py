from shared.common.exception.base import BadRequestError
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.llm.deepseek import DeepSeekAdapter
from shared.infrastructure.llm.fake import FakeLLMAdapter
from shared.infrastructure.llm.port import LLMPort
from shared.infrastructure.llm.universal import PROVIDERS, UniversalLLMAdapter
from shared.infrastructure.llm.usage_recorder import UsageRecorder, build_usage_recorder


def get_llm(settings: Settings | None = None) -> LLMPort:
    """Return an LLMPort implementation according to LLM_PROVIDER."""
    cfg = settings if settings is not None else get_settings()
    provider = cfg.llm_provider.strip().lower()
    if provider == "fake":
        return FakeLLMAdapter()
    if provider not in PROVIDERS:
        raise BadRequestError(f"不支持的 LLM_PROVIDER: {cfg.llm_provider}")
    recorder = build_usage_recorder(cfg)
    if provider == "deepseek" and not cfg.llm_protocol.strip():
        return DeepSeekAdapter(
            api_key=cfg.deepseek_api_key or cfg.llm_api_key,
            base_url=cfg.llm_base_url or cfg.deepseek_base_url,
            model=cfg.llm_model or cfg.deepseek_model,
            timeout_seconds=cfg.llm_timeout_seconds,
            usage_recorder=recorder,
        )
    return universal_from_settings(cfg, usage_recorder=recorder)


def universal_from_settings(
    cfg: Settings,
    *,
    usage_recorder: UsageRecorder | None = None,
) -> UniversalLLMAdapter:
    """The evaluator always uses HTTP, even for legacy DeepSeek profiles."""
    deepseek = cfg.llm_provider.strip().lower() == "deepseek"
    return UniversalLLMAdapter(
        provider=cfg.llm_provider,
        protocol=cfg.llm_protocol,
        api_key=cfg.llm_api_key or (cfg.deepseek_api_key if deepseek else ""),
        base_url=cfg.llm_base_url or (cfg.deepseek_base_url if deepseek else ""),
        model=cfg.llm_model or (cfg.deepseek_model if deepseek else ""),
        supports_json_mode=cfg.llm_supports_json_mode,
        timeout_seconds=cfg.llm_timeout_seconds,
        usage_recorder=usage_recorder,
    )
