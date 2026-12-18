"""FR-034 system configuration center tests (D-38 override-file semantics)."""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from contexts.admin_console.domain.config_models import ConfigAuditRecord
from contexts.admin_console.domain.config_rules import (
    is_whitelisted,
    validate_cross_field,
    validate_value,
)
from contexts.admin_console.infrastructure.config_repository import EnvConfigStore
from shared.common.exception.base import BadRequestError
from shared.infrastructure.config import Settings
from shared.infrastructure.db.session import Session, get_session

BASE = "/api/v1/admin/config"
_TOUCHED_ENV_KEYS = ("PRACTICE_DAILY_LIMIT", "TEACHING_TOP_K", "DEEPSEEK_API_KEY")


@pytest.fixture(autouse=True)
def _isolate_runtime_env(monkeypatch):
    """Keep os.environ writes from leaking across tests (D-38)."""
    for key in _TOUCHED_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/admin/auth/login", json={"username": username, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['token']}"}


def test_config_rules_validation():
    assert is_whitelisted("PRACTICE_DAILY_LIMIT")
    assert is_whitelisted("SALES_FAQ_CHUNK_SIZE")
    assert not is_whitelisted("DEEPSEEK_API_KEY")  # 敏感字段不在白名单
    assert validate_value("PRACTICE_DAILY_LIMIT", " 5 ") == "5"
    assert validate_value("SALES_FAQ_CHUNK_SIZE", " 1200 ") == "1200"
    assert validate_value("TEACHING_SCORE_THRESHOLD", "0.7") == "0.7"
    assert validate_value("LLM_PROVIDER", "deepseek") == "deepseek"
    with pytest.raises(BadRequestError):
        validate_value("LLM_PROVIDER", "evil")
    with pytest.raises(BadRequestError):
        validate_value("PRACTICE_DAILY_LIMIT", "abc")
    with pytest.raises(BadRequestError):
        validate_value("PRACTICE_DAILY_LIMIT", "-1")
    with pytest.raises(BadRequestError):
        validate_value("TEACHING_SCORE_THRESHOLD", "2.0")
    with pytest.raises(BadRequestError):
        validate_cross_field({"PRACTICE_MIN_MINUTES": "100", "PRACTICE_MAX_MINUTES": "50"})
    validate_cross_field({"PRACTICE_MIN_MINUTES": "30", "PRACTICE_MAX_MINUTES": "60"})


def test_env_store_write_mirrors_environ_and_audits(admin_engine, tmp_path: Path):
    """Overrides persist to file + os.environ; secrets are never written."""
    override_file = tmp_path / "runtime_config.env"
    override_file.write_text("PRACTICE_DAILY_LIMIT=2\nTEACHING_TOP_K=5\n", encoding="utf-8")
    with Session(admin_engine) as session:
        store = EnvConfigStore(override_file, session)
        old = store.write_values({"PRACTICE_DAILY_LIMIT": "7", "EXAM_DAILY_LIMIT": "1"}, "admin")
        assert old == {"PRACTICE_DAILY_LIMIT": "2", "EXAM_DAILY_LIMIT": None}
        # D-38: mirrored into os.environ so the value takes effect immediately
        assert os.environ["PRACTICE_DAILY_LIMIT"] == "7"
        assert os.environ["EXAM_DAILY_LIMIT"] == "1"
        assert store.read_all()["PRACTICE_DAILY_LIMIT"] == "7"
        assert store.read_all()["EXAM_DAILY_LIMIT"] == "1"
        assert store.read_all()["TEACHING_TOP_K"] == "5"
        # persisted to the override file (survives container rebuild)
        text = override_file.read_text(encoding="utf-8")
        assert "PRACTICE_DAILY_LIMIT=7" in text
        assert "EXAM_DAILY_LIMIT=1" in text
        # secret key rejected at store level, never lands in file or environ
        with pytest.raises(BadRequestError):
            store.write_values({"DEEPSEEK_API_KEY": "sk-secret"}, "admin")
        assert "DEEPSEEK_API_KEY" not in text
        assert "DEEPSEEK_API_KEY" not in os.environ
        audit = store.list_audit()
        assert len(audit) == 2
        assert {a.config_key for a in audit} == {"PRACTICE_DAILY_LIMIT", "EXAM_DAILY_LIMIT"}
        assert all(isinstance(a, ConfigAuditRecord) for a in audit)


def test_env_store_environ_takes_precedence_over_file(admin_engine, tmp_path: Path):
    """Production env_file injects os.environ; that value must win (D-38)."""
    override_file = tmp_path / "runtime_config.env"
    override_file.write_text("TEACHING_TOP_K=5\n", encoding="utf-8")
    os.environ["TEACHING_TOP_K"] = "9"  # simulates docker env_file injection
    with Session(admin_engine) as session:
        store = EnvConfigStore(override_file, session)
        assert store.read_all()["TEACHING_TOP_K"] == "9"
        # a runtime write updates both layers, so the new value stays effective
        store.write_values({"TEACHING_TOP_K": "12"}, "admin")
        assert os.environ["TEACHING_TOP_K"] == "12"
        assert "TEACHING_TOP_K=12" in override_file.read_text(encoding="utf-8")


def test_config_api_admin_can_update_and_read(admin_engine, tmp_path: Path):
    override_file = tmp_path / "runtime_config.env"
    override_file.write_text("PRACTICE_DAILY_LIMIT=2\n", encoding="utf-8")
    app = create_app(settings=Settings(_env_file=None))

    def _override_session():
        with Session(admin_engine) as session:
            yield session

    app.dependency_overrides[get_session] = _override_session

    from contexts.admin_console.interface.dependencies import get_runtime_config_path

    app.dependency_overrides[get_runtime_config_path] = lambda: str(override_file)
    try:
        with TestClient(app) as client:
            headers = _login(client, "admin", "Admin@123456")
            resp = client.get(BASE, headers=headers)
            assert resp.status_code == 200, resp.text
            items = {i["key"]: i for i in resp.json()["data"]["items"]}
            assert items["PRACTICE_DAILY_LIMIT"]["value"] == "2"
            assert items["PRACTICE_DAILY_LIMIT"]["source"] == "env"
            assert all("API_KEY" not in key for key in items)

            resp = client.put(BASE, json={"values": {"PRACTICE_DAILY_LIMIT": "9"}}, headers=headers)
            assert resp.status_code == 200, resp.text
            change = resp.json()["data"]["PRACTICE_DAILY_LIMIT"]
            assert change["oldValue"] == "2" and change["newValue"] == "9"
            assert "PRACTICE_DAILY_LIMIT=9" in override_file.read_text(encoding="utf-8")
            assert os.environ["PRACTICE_DAILY_LIMIT"] == "9"

            resp = client.get(BASE, headers=headers)
            items = {i["key"]: i for i in resp.json()["data"]["items"]}
            assert items["PRACTICE_DAILY_LIMIT"]["value"] == "9"
            audit = resp.json()["data"]["audit"]
            assert any(a["configKey"] == "PRACTICE_DAILY_LIMIT" for a in audit)

            # validation errors
            bad = client.put(BASE, json={"values": {"LLM_PROVIDER": "evil"}}, headers=headers)
            assert bad.status_code == 400
            bad = client.put(BASE, json={"values": {"DEEPSEEK_API_KEY": "x"}}, headers=headers)
            assert bad.status_code == 400
    finally:
        app.dependency_overrides.clear()


def test_config_api_role_guard(admin_engine, tmp_path: Path):
    override_file = tmp_path / "runtime_config.env"
    override_file.write_text("PRACTICE_DAILY_LIMIT=2\n", encoding="utf-8")
    app = create_app(settings=Settings(_env_file=None))

    def _override_session():
        with Session(admin_engine) as session:
            yield session

    app.dependency_overrides[get_session] = _override_session

    from contexts.admin_console.interface.dependencies import get_runtime_config_path

    app.dependency_overrides[get_runtime_config_path] = lambda: str(override_file)
    try:
        with TestClient(app) as client:
            teacher = _login(client, "teacher", "Teacher@123456")
            sales = _login(client, "sales", "Sales@123456")
            assert client.get(BASE, headers=teacher).status_code == 403
            assert client.get(BASE, headers=sales).status_code == 403
            assert (
                client.put(
                    BASE, json={"values": {"PRACTICE_DAILY_LIMIT": "3"}}, headers=teacher
                ).status_code
                == 403
            )
    finally:
        app.dependency_overrides.clear()


def test_document_import_service_rebuilds_on_chunk_config_change(monkeypatch, tmp_path: Path):
    from contexts.admin_console.interface.dependencies import (
        _cached_document_import_service,
        get_document_import_service,
    )
    from shared.infrastructure.config import get_settings

    monkeypatch.setenv("EMBEDDING_PROVIDER", "fake")
    monkeypatch.setenv("KNOWLEDGE_STORAGE_DIR", str(tmp_path / "knowledge"))
    monkeypatch.setenv("PDF_CHUNK_SIZE", "500")
    monkeypatch.setenv("PDF_CHUNK_OVERLAP", "80")
    get_settings.cache_clear()
    _cached_document_import_service.cache_clear()
    try:
        first = get_document_import_service(get_settings())
        assert first._settings.pdf_chunk_size == 500

        monkeypatch.setenv("PDF_CHUNK_SIZE", "800")
        monkeypatch.setenv("PDF_CHUNK_OVERLAP", "100")
        get_settings.cache_clear()

        second = get_document_import_service(get_settings())
        assert second is not first
        assert second._settings.pdf_chunk_size == 800
        assert second._settings.pdf_chunk_overlap == 100

        monkeypatch.setenv("SALES_FAQ_CHUNK_SIZE", "1500")
        get_settings.cache_clear()

        third = get_document_import_service(get_settings())
        assert third is not second
        assert third._settings.sales_faq_chunk_size == 1500
    finally:
        get_settings.cache_clear()
        _cached_document_import_service.cache_clear()
