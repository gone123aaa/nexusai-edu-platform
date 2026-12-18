import os
from collections.abc import MutableMapping
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# D-38: FR-034 non-sensitive business parameter whitelist allowed in storage/runtime_config.env.
# Secrets (API_KEY, SECRET, PASSWORD, DATABASE_URL, etc.) are strictly excluded.
RUNTIME_CONFIG_WHITELIST: frozenset[str] = frozenset(
    {
        "LLM_PROVIDER",
        "EMBEDDING_PROVIDER",
        "TEACHING_TOP_K",
        "TEACHING_SCORE_THRESHOLD",
        "SALES_FAQ_SCORE_THRESHOLD",
        "PRACTICE_MIN_MINUTES",
        "PRACTICE_MAX_MINUTES",
        "PRACTICE_DAILY_LIMIT",
        "EXAM_DAILY_LIMIT",
        "VIDEO_COMPLETED_PROGRESS_THRESHOLD",
        "GENERATION_TIMEOUT_SECONDS",
        "PDF_CHUNK_SIZE",
        "PDF_CHUNK_OVERLAP",
        "SALES_FAQ_CHUNK_SIZE",
    }
)
DEFAULT_RUNTIME_CONFIG_PATH = Path("storage/runtime_config.env")


def parse_runtime_config_env(content: str) -> dict[str, str]:
    """Parse KEY=VALUE lines and keep only whitelisted non-sensitive business keys."""
    overrides: dict[str, str] = {}
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        clean_key = key.strip()
        if clean_key not in RUNTIME_CONFIG_WHITELIST:
            continue
        clean_value = value.strip()
        if (
            len(clean_value) >= 2
            and clean_value[0] == clean_value[-1]
            and clean_value[0] in {"'", '"'}
        ):
            clean_value = clean_value[1:-1]
        overrides[clean_key] = clean_value
    return overrides


def apply_runtime_config_overrides(
    override_path: Path | None = None,
    *,
    environ: MutableMapping[str, str] | None = None,
) -> dict[str, str]:
    """Load whitelisted runtime overrides into environ so saved admin changes survive restart.

    Effective priority for the 14 whitelisted keys:
    explicit Settings(...) kwargs > storage/runtime_config.env > initial os.environ > defaults.
    """
    path = override_path if override_path is not None else DEFAULT_RUNTIME_CONFIG_PATH
    if not path.is_file():
        return {}
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    overrides = parse_runtime_config_env(content)
    target = environ if environ is not None else os.environ
    for key, value in overrides.items():
        target[key] = value
    return overrides


class Settings(BaseSettings):
    """Centralized application settings loaded from environment / .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "dev"
    database_url: str = "sqlite:///./storage/mbz.db"
    cors_origins: str = "http://localhost:5173"

    # Memory / Cache (D-34: in_memory for dev/test, redis for multi-worker prod)
    memory_backend: str = "in_memory"
    redis_url: str = "redis://localhost:6379/0"

    # LLM
    llm_provider: str = "fake"
    llm_protocol: str = ""
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = ""
    llm_supports_json_mode: bool = True
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    deepseek_model: str = "deepseek-chat"
    llm_timeout_seconds: int = 60

    # Embeddings & Vector Store
    embedding_provider: str = "fake"
    dashscope_api_key: str = ""
    bge_m3_model_path: str = "./models/bge-m3"
    milvus_uri: str = "./storage/milvus.db"
    teaching_top_k: int = 5
    teaching_score_threshold: float = 0.55
    sales_faq_score_threshold: float = 0.5

    # Local PDF / Markdown Knowledge Ingestion
    marker_command: str = "./models/marker-pdf/Scripts/marker_single.exe"
    knowledge_storage_dir: str = "./storage/knowledge"
    teaching_index_path: str = "./storage/teaching/vector_index.json"
    sales_faq_index_path: str = "./storage/sales_faq_index.json"
    pdf_chunk_size: int = 500
    pdf_chunk_overlap: int = 80
    sales_faq_chunk_size: int = 1200

    # External mbz-edu.cn
    mbz_base_url: str = "https://www.mbz-edu.cn"
    mbz_timeout_seconds: int = 10
    mbz_identity_cache_seconds: int = 300

    # Self practice & exam rules
    practice_min_minutes: int = 45
    practice_max_minutes: int = 120
    practice_daily_limit: int = 2
    exam_daily_limit: int = 1
    video_completed_progress_threshold: float = 80.0
    generation_timeout_seconds: int = 90

    # Admin auth
    admin_jwt_secret: str = ""
    admin_jwt_expire_minutes: int = 480

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    if not os.environ.get("PYTEST_CURRENT_TEST"):
        apply_runtime_config_overrides()
    return Settings()
