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
