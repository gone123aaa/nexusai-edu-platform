import json
from pathlib import Path

import bcrypt
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from scripts.init_db import seed_admin_users
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models.admin import AdminUser
from shared.infrastructure.db.session import create_db_engine

SEED_PATH = Path(__file__).resolve().parents[2] / "data" / "seed" / "admin_users.json"


def test_admin_users_seed_is_valid_and_covers_all_roles() -> None:
    payload = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    users = payload["users"]

    assert len(users) == 3
    assert {u["role"] for u in users} == {"admin", "teacher", "sales"}
    assert len({u["user_id"] for u in users}) == 3
    assert len({u["username"] for u in users}) == 3

    for user in users:
        password_hash = user["password_hash"]
        assert password_hash.startswith("$2b$")
        assert len(password_hash) == 60
        assert bcrypt.checkpw(b"definitely-wrong-password", password_hash.encode("utf-8")) is False


def test_seed_admin_users_is_idempotent(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'seed_test.db').as_posix()}"
    engine = create_db_engine(db_url)
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    try:
        inserted_1, skipped_1 = seed_admin_users(session_factory, SEED_PATH)
        assert (inserted_1, skipped_1) == (3, 0)

        with session_factory() as session:
            rows = list(session.scalars(select(AdminUser)).all())
            assert len(rows) == 3
            assert {r.username for r in rows} == {"admin", "teacher", "sales"}

        # Second run must skip existing accounts without error or overwrite
        inserted_2, skipped_2 = seed_admin_users(session_factory, SEED_PATH)
        assert (inserted_2, skipped_2) == (0, 3)
    finally:
        engine.dispose()
