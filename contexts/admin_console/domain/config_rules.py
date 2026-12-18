"""Pure whitelist and validation rules for FR-034 system configuration."""

from contexts.admin_console.domain.config_models import ConfigItem
from shared.common.exception.base import BadRequestError

# Whitelist of editable, non-sensitive parameters. API keys / secrets are
# deliberately excluded (FR-034: sensitive config must not be exposed in UI).
CONFIG_WHITELIST: tuple[ConfigItem, ...] = (
    ConfigItem("LLM_PROVIDER", "fake", "str", "LLM", "大模型提供商", options=("fake", "deepseek")),
    ConfigItem(
        "EMBEDDING_PROVIDER",
        "fake",
        "str",
        "Embedding",
        "向量化提供商",
        options=("fake", "dashscope", "bge_m3"),
    ),
    ConfigItem("TEACHING_TOP_K", "5", "int", "检索", "教学检索返回条数", 1, 100),
    ConfigItem("TEACHING_SCORE_THRESHOLD", "0.55", "float", "检索", "教学检索相似度阈值", 0.0, 1.0),
    ConfigItem("SALES_FAQ_SCORE_THRESHOLD", "0.5", "float", "检索", "营销问答相似度阈值", 0.0, 1.0),
    ConfigItem("PRACTICE_MIN_MINUTES", "45", "int", "练习与考试", "练习时长下限（分钟）", 1, 1440),
    ConfigItem("PRACTICE_MAX_MINUTES", "120", "int", "练习与考试", "练习时长上限（分钟）", 1, 1440),
    ConfigItem("PRACTICE_DAILY_LIMIT", "2", "int", "练习与考试", "每日练习次数上限", 0, 100),
    ConfigItem("EXAM_DAILY_LIMIT", "1", "int", "练习与考试", "每日考试次数上限", 0, 100),
    ConfigItem(
        "VIDEO_COMPLETED_PROGRESS_THRESHOLD",
        "80.0",
        "float",
        "练习与考试",
        "视频完成进度阈值（%）",
        0.0,
        100.0,
    ),
    ConfigItem("GENERATION_TIMEOUT_SECONDS", "90", "int", "练习与考试", "出题超时（秒）", 1, 600),
    ConfigItem("PDF_CHUNK_SIZE", "500", "int", "知识库", "PDF 分块大小", 1, 10000),
    ConfigItem("PDF_CHUNK_OVERLAP", "80", "int", "知识库", "PDF 分块重叠", 0, 1000),
    ConfigItem("SALES_FAQ_CHUNK_SIZE", "1200", "int", "知识库", "营销 FAQ 分块大小", 1, 10000),
)

_WHITELIST_MAP = {item.key: item for item in CONFIG_WHITELIST}


def get_whitelist() -> tuple[ConfigItem, ...]:
    return CONFIG_WHITELIST


def is_whitelisted(key: str) -> bool:
    return key in _WHITELIST_MAP


def validate_value(key: str, raw_value: str) -> str:
    """Validate and normalize a raw config value against its whitelist spec."""
    item = _WHITELIST_MAP.get(key)
    if item is None:
        raise BadRequestError(f"不支持配置参数: {key}")
    value = raw_value.strip()
    if not value:
        raise BadRequestError(f"配置参数 {key} 不能为空")
    if item.options:
        if value not in item.options:
            raise BadRequestError(f"配置参数 {key} 取值必须为: {', '.join(item.options)}")
        return value
    try:
        number = int(value) if item.value_type == "int" else float(value)
    except ValueError as exc:
        raise BadRequestError(f"配置参数 {key} 必须为{item.value_type}类型") from exc
    if item.minimum is not None and number < item.minimum:
        raise BadRequestError(f"配置参数 {key} 不能小于 {item.minimum}")
    if item.maximum is not None and number > item.maximum:
        raise BadRequestError(f"配置参数 {key} 不能大于 {item.maximum}")
    return str(number)


def validate_cross_field(values: dict[str, str]) -> None:
    """Cross-field constraints, e.g. practice min must be less than max."""
    lo = values.get("PRACTICE_MIN_MINUTES")
    hi = values.get("PRACTICE_MAX_MINUTES")
    if lo is not None and hi is not None and int(lo) >= int(hi):
        raise BadRequestError("练习时长下限必须小于上限")
