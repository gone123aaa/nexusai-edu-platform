from shared.common.exception.base import BadRequestError
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.llm.deepseek import DeepSeekAdapter
from shared.infrastructure.llm.fake import FakeLLMAdapter
from shared.infrastructure.llm.port import LLMPort


def get_llm(settings: Settings | None = None) -> LLMPort:
    """Return an LLMPort implementation according to LLM_PROVIDER."""
    cfg = settings if settings is not None else get_settings()
    provider = cfg.llm_provider.strip().lower()
    if provider == "fake":
        return FakeLLMAdapter()
    if provider == "deepseek":
        return DeepSeekAdapter(
            api_key=cfg.deepseek_api_key,
            base_url=cfg.deepseek_base_url,
            model=cfg.deepseek_model,
            timeout_seconds=cfg.llm_timeout_seconds,
        )
    raise BadRequestError(f"不支持的 LLM_PROVIDER: {cfg.llm_provider}")
