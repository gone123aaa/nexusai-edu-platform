import hashlib
import math
from pathlib import Path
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


class _OnnxBgeM3Encoder:
    """ONNX Runtime BGE-M3 dense encoder aligned with DenseEncoder (1024-dim L2-normalized)."""

    def __init__(self, model_dir: Path) -> None:
        try:
            import numpy as np
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise InternalError("未安装可选依赖 onnxruntime / tokenizers / numpy") from exc

        self._np = np
        self._tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        self._tokenizer.no_truncation()
        pad_id = self._tokenizer.token_to_id("<pad>")
        self._tokenizer.enable_padding(pad_id=pad_id, pad_token="<pad>")

        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self._session = ort.InferenceSession(
            str(model_dir / "onnx" / "model.onnx"),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )

    def encode(self, texts: list[str]) -> list[list[float]]:
        if not texts or any(not text.strip() for text in texts):
            raise BadRequestError("向量化文本不能为空")
        rows = self._tokenizer.encode_batch(texts)
        lengths = [sum(row.attention_mask) for row in rows]
        if max(lengths) > 8192:
            raise BadRequestError("输入长度超出 BGE-M3 最大 token 限制（8192）")
        inputs = {
            "input_ids": self._np.array([row.ids for row in rows], dtype=self._np.int64),
            "attention_mask": self._np.array(
                [row.attention_mask for row in rows], dtype=self._np.int64
            ),
        }
        vectors = self._session.run(["sentence_embedding"], inputs)[0]
        if vectors.shape != (len(texts), 1024) or not self._np.allclose(
            self._np.linalg.norm(vectors, axis=1), 1.0, atol=1e-4
        ):
            raise InternalError("BGE-M3 ONNX 输出向量维度或归一化校验失败")
        return [vec.tolist() for vec in vectors]


class BgeM3Embeddings:
    """Lazy-loaded local BGE-M3 embedding model (ONNX preferred, SentenceTransformer fallback)."""

    def __init__(self, model_path: str) -> None:
        self._model_path = model_path
        self._backend: str | None = None
        self._model: object | None = None
        self._lock = Lock()

    def _get_model(self) -> tuple[str, object]:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    model_dir = Path(self._model_path)
                    onnx_file = model_dir / "onnx" / "model.onnx"
                    tokenizer_file = model_dir / "tokenizer.json"
                    if onnx_file.is_file() and tokenizer_file.is_file():
                        self._model = _OnnxBgeM3Encoder(model_dir)
                        self._backend = "onnx"
                    else:
                        try:
                            from sentence_transformers import SentenceTransformer
                        except ImportError as exc:
                            raise InternalError(
                                "未找到 ONNX 权重（onnx/model.onnx），"
                                "且未安装 sentence-transformers"
                            ) from exc
                        self._model = SentenceTransformer(self._model_path)
                        self._backend = "sentence_transformers"
        return self._backend or "onnx", self._model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        backend, model = self._get_model()
        if backend == "onnx":
            return model.encode(texts)  # type: ignore[attr-defined]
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
