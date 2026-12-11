"""Shared fixtures for admin_console tests (isolated SQLite + seed accounts)."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.main import create_app
from contexts.admin_console.infrastructure.auth_adapter import BcryptPasswordHasher
from shared.infrastructure.config import Settings
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models import (  # noqa: F401  -- register tables
    AdminTask,
    AdminUser,
    ConversationMessage,
    Lead,
    PracticeQuestion,
)
from shared.infrastructure.db.session import create_db_engine, get_session

SEED_ACCOUNTS = (
    ("01945000-0000-7000-8000-000000000001", "admin", "Admin@123456", "admin"),
    ("01945000-0000-7000-8000-000000000002", "teacher", "Teacher@123456", "teacher"),
    ("01945000-0000-7000-8000-000000000003", "sales", "Sales@123456", "sales"),
)


@pytest.fixture
def admin_engine(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 'admin_test.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as seed:
        hasher = BcryptPasswordHasher()
        for user_id, username, password, role in SEED_ACCOUNTS:
            seed.add(
                AdminUser(
                    user_id=user_id,
                    username=username,
                    password_hash=hasher.hash(password),
                    role=role,
                )
            )
        seed.commit()
    yield engine
    engine.dispose()


@pytest.fixture
def admin_client(admin_engine) -> Iterator[TestClient]:
    app = create_app(settings=Settings(_env_file=None))

    def _override_session() -> Iterator[Session]:
        with Session(admin_engine) as session:
            yield session

    app.dependency_overrides[get_session] = _override_session
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def admin_token(admin_client: TestClient) -> str:
    response = admin_client.post(
        "/api/v1/admin/auth/login", json={"username": "admin", "password": "Admin@123456"}
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]["token"]


@pytest.fixture
def auth_headers(admin_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {admin_token}"}
