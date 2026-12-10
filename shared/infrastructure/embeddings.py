import hashlib
import math
from threading import Lock
from typing import Protocol

from shared.common.exception.base import BadRequestError, InternalError
from shared.infrastructure.config import Settings, get_settings


class EmbeddingsPort(Protocol):
    """Unified text embedding interface for sales FAQ and teaching RAG."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class FakeEmbeddings:
    """Deterministic unit-normalized fake embeddings for offline tests (default provider)."""

    def __init__(self, dimension: int = 32) -> None:
        self._dimension = dimension

    def _encode(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        raw = [((digest[i % len(digest)] / 255.0) * 2.0 - 1.0) for i in range(self._dimension)]
        norm = math.sqrt(sum(v * v for v in raw)) or 1.0
        return [v / norm for v in raw]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._encode(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._encode(text)


class DashScopeEmbeddings:
    """Lazy wrapper around DashScope online text embeddings (optional dependency)."""

    def __init__(self, api_key: str, model: str = "text-embedding-v3") -> None:
        if not api_key:
            raise BadRequestError("未配置 DASHSCOPE_API_KEY")
        self._api_key = api_key
        self._model = model

    def _call(self, texts: list[str]) -> list[list[float]]:
        try:
            import dashscope
        except ImportError as exc:
            raise InternalError("未安装可选依赖 dashscope") from exc
        resp = dashscope.TextEmbedding.call(
            model=self._model,
            input=texts,
            api_key=self._api_key,
        )
        if getattr(resp, "status_code", None) != 200:
            raise InternalError("DashScope 向量化调用失败")
        items = resp.output["embeddings"]
        return [item["embedding"] for item in sorted(items, key=lambda x: x["text_index"])]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return self._call(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._call([text])[0]


class BgeM3Embeddings:
    """Lazy-loaded local BGE-M3 embedding model (loaded once per process)."""

    def __init__(self, model_path: str) -> None:
        self._model_path = model_path
        self._model: object | None = None
        self._lock = Lock()

    def _get_model(self) -> object:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    try:
                        from sentence_transformers import SentenceTransformer
                    except ImportError as exc:
                        raise InternalError("未安装可选依赖 sentence-transformers") from exc
                    self._model = SentenceTransformer(self._model_path)
        return self._model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._get_model()
        vectors = model.encode(texts, normalize_embeddings=True)  # type: ignore[attr-defined]
        return [vec.tolist() for vec in vectors]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


_cache_lock = Lock()
_embeddings_cache: dict[tuple[str, str, str], EmbeddingsPort] = {}


def get_embeddings(settings: Settings | None = None) -> EmbeddingsPort:
    """Return a process-wide singleton EmbeddingsPort according to EMBEDDING_PROVIDER."""
    cfg = settings if settings is not None else get_settings()
    provider = cfg.embedding_provider.strip().lower()
    cache_key = (provider, cfg.bge_m3_model_path, cfg.dashscope_api_key)
    with _cache_lock:
        if cache_key in _embeddings_cache:
            return _embeddings_cache[cache_key]
        instance: EmbeddingsPort
        if provider == "fake":
            instance = FakeEmbeddings()
        elif provider == "dashscope":
            instance = DashScopeEmbeddings(api_key=cfg.dashscope_api_key)
        elif provider == "bge_m3":
            instance = BgeM3Embeddings(model_path=cfg.bge_m3_model_path)
        else:
            raise BadRequestError(f"不支持的 EMBEDDING_PROVIDER: {cfg.embedding_provider}")
        _embeddings_cache[cache_key] = instance
        return instance


def reset_embeddings_cache() -> None:
    with _cache_lock:
        _embeddings_cache.clear()
