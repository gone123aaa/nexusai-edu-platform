"""FR-035 system monitoring endpoint tests."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text

from api.main import create_app
from shared.infrastructure.config import Settings
from shared.infrastructure.db.models import AdminTask
from shared.infrastructure.db.session import Session, get_session

BASE = "/api/v1/admin/monitor"


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/admin/auth/login", json={"username": username, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['token']}"}


def test_monitor_endpoints(admin_engine):
    app = create_app(settings=Settings(_env_file=None))

    def _override_session():
        with Session(admin_engine) as session:
            yield session

    app.dependency_overrides[get_session] = _override_session
    try:
        with TestClient(app) as client:
            admin = _login(client, "admin", "Admin@123456")

            resp = client.get(f"{BASE}/health", headers=admin)
            assert resp.status_code == 200, resp.text
            data = resp.json()["data"]
            assert "items" in data and isinstance(data["healthy"], bool)
            names = {i["name"] for i in data["items"]}
            assert "数据库" in names and "backend" in names

            resp = client.get(f"{BASE}/token-usage", headers=admin)
            assert resp.status_code == 200, resp.text
            assert "items" in resp.json()["data"]

            resp = client.get(f"{BASE}/tasks", headers=admin)
            assert resp.status_code == 200, resp.text
            assert "items" in resp.json()["data"]

            # seed an admin_task row and verify it shows up + logs endpoint
            import uuid

            with Session(admin_engine) as seed:
                seed.add(
                    AdminTask(
                        task_id=str(uuid.uuid4()),
                        task_type="config_change",
                        status="success",
                        detail={"configKey": "X", "newValue": "1", "logs": ["step1", "step2"]},
                    )
                )
                seed.commit()
            resp = client.get(f"{BASE}/tasks", headers=admin)
            tasks = resp.json()["data"]["items"]
            assert any(t["taskType"] == "config_change" for t in tasks)
            task_id = next(t["taskId"] for t in tasks if t["taskType"] == "config_change")
            resp = client.get(f"{BASE}/tasks/{task_id}/logs", headers=admin)
            assert resp.status_code == 200, resp.text
            assert resp.json()["data"]["logs"] == ["step1", "step2"]
    finally:
        app.dependency_overrides.clear()


def test_token_usage_filters_to_recent_days(admin_engine):
    """Token usage must exclude rows older than the requested day window."""
    with Session(admin_engine) as setup:
        setup.execute(
            text(
                "CREATE TABLE llm_usage ("
                "model TEXT NOT NULL, date TEXT NOT NULL, "
                "prompt_tokens INTEGER NOT NULL, completion_tokens INTEGER NOT NULL, "
                "call_count INTEGER NOT NULL)"
            )
        )
        today = datetime.now(UTC).date()
        setup.execute(
            text(
                "INSERT INTO llm_usage (model, date, prompt_tokens, completion_tokens, call_count) "
                "VALUES (:m, :d, :pt, :ct, :n)"
            ),
            [
                {
                    "m": "recent-model",
                    "d": today.isoformat(),
                    "pt": 100,
                    "ct": 50,
                    "n": 2,
                },
                {
                    "m": "stale-model",
                    "d": (today - timedelta(days=30)).isoformat(),
                    "pt": 999,
                    "ct": 999,
                    "n": 99,
                },
            ],
        )
        setup.commit()

    app = create_app(settings=Settings(_env_file=None))

    def _override_session():
        with Session(admin_engine) as session:
            yield session

    app.dependency_overrides[get_session] = _override_session
    try:
        with TestClient(app) as client:
            admin = _login(client, "admin", "Admin@123456")
            resp = client.get(f"{BASE}/token-usage?days=7", headers=admin)
            assert resp.status_code == 200, resp.text
            data = resp.json()["data"]
            assert data["connected"] is True
            models = {i["model"] for i in data["items"]}
            assert "recent-model" in models
            # 30 天前的数据必须被 WHERE date >= :since 过滤掉
            assert "stale-model" not in models
    finally:
        app.dependency_overrides.clear()


def test_monitor_role_guard(admin_engine):
    app = create_app(settings=Settings(_env_file=None))

    def _override_session():
        with Session(admin_engine) as session:
            yield session

    app.dependency_overrides[get_session] = _override_session
    try:
        with TestClient(app) as client:
            teacher = _login(client, "teacher", "Teacher@123456")
            sales = _login(client, "sales", "Sales@123456")
            assert client.get(f"{BASE}/health", headers=teacher).status_code == 403
            assert client.get(f"{BASE}/health", headers=sales).status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_monitor_tasks_filters_out_document_import_for_other_task_type(admin_engine):
    from contexts.admin_console.application.monitor_service import AdminMonitorService
    from contexts.admin_console.domain.models import AdminRole
    from shared.infrastructure.db.base import utcnow
    from shared.infrastructure.db.models import AdminTask

    class _FakeDocuments:
        def list_jobs(self, _role):
            return [
                {
                    "id": "job-1",
                    "status": "published",
                    "target": "teaching",
                    "filename": "doc.md",
                    "createdAt": "2026-12-14T00:00:00+00:00",
                    "publishedAt": "2026-12-14T00:01:00+00:00",
                }
            ]

    with Session(admin_engine) as session:
        session.add(
            AdminTask(
                task_id="cfg-1",
                task_type="config_change",
                status="success",
                detail={"configKey": "TEACHING_TOP_K"},
                started_at=utcnow(),
                finished_at=utcnow(),
            )
        )
        session.commit()

        service = AdminMonitorService(session, Settings(_env_file=None), _FakeDocuments())
        all_tasks = service.tasks(AdminRole.ADMIN, None)["items"]
        assert {item["taskType"] for item in all_tasks} == {"document_import", "config_change"}

        cfg_only = service.tasks(AdminRole.ADMIN, "config_change")["items"]
        assert [item["taskType"] for item in cfg_only] == ["config_change"]

        doc_only = service.tasks(AdminRole.ADMIN, "document_import")["items"]
        assert [item["taskType"] for item in doc_only] == ["document_import"]
