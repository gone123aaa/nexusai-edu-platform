import math
from pathlib import Path

import pytest
from sqlalchemy import text

from shared.common.exception.base import BadRequestError
from shared.infrastructure.config import Settings
from shared.infrastructure.db.session import create_db_engine, init_db, reset_db_state
from shared.infrastructure.embeddings import (
    FakeEmbeddings,
    get_embeddings,
    reset_embeddings_cache,
)


def test_sqlite_engine_and_init_db(tmp_path: Path) -> None:
    db_file = tmp_path / "nested" / "test.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        init_db(engine)
        assert db_file.exists()
        with engine.connect() as conn:
            assert conn.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        engine.dispose()
        reset_db_state()


def test_fake_embeddings_deterministic_normalized_and_singleton() -> None:
    reset_embeddings_cache()
    try:
        cfg = Settings(_env_file=None, embedding_provider="fake")
        e1 = get_embeddings(cfg)
        e2 = get_embeddings(cfg)
        assert e1 is e2
        assert isinstance(e1, FakeEmbeddings)

        v1 = e1.embed_query("Transformer 注意力机制")
        v2 = e1.embed_query("Transformer 注意力机制")
        assert v1 == v2
        assert math.isclose(math.sqrt(sum(x * x for x in v1)), 1.0, rel_tol=1e-6)

        docs = e1.embed_documents(["doc A", "doc B"])
        assert len(docs) == 2
        assert docs[0] != docs[1]

        bad = Settings(_env_file=None, embedding_provider="unsupported")
        with pytest.raises(BadRequestError):
            get_embeddings(bad)
    finally:
        reset_embeddings_cache()


def test_bge_m3_prefers_onnx_backend_when_onnx_files_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import shared.infrastructure.embeddings as emb_mod

    (tmp_path / "onnx").mkdir()
    (tmp_path / "onnx" / "model.onnx").write_bytes(b"fake")
    (tmp_path / "tokenizer.json").write_text("{}", encoding="utf-8")

    created: list[Path] = []

    class _StubOnnxEncoder:
        def __init__(self, model_dir: Path) -> None:
            created.append(model_dir)

        def encode(self, texts: list[str]) -> list[list[float]]:
            return [[1.0] + [0.0] * 1023 for _ in texts]

    monkeypatch.setattr(emb_mod, "_OnnxBgeM3Encoder", _StubOnnxEncoder)
    reset_embeddings_cache()
    try:
        cfg = Settings(
            _env_file=None,
            embedding_provider="bge_m3",
            bge_m3_model_path=str(tmp_path),
        )
        emb = get_embeddings(cfg)
        vec = emb.embed_query("为什么 Transformer 需要多头注意力？")
        assert len(vec) == 1024
        assert created == [tmp_path]
    finally:
        reset_embeddings_cache()
