"""API tests for video resume progress, danmaku posting, and admin danmaku moderation."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.main import create_app
from api.routes.video import get_student_identity
from contexts.admin_console.infrastructure.auth_adapter import BcryptPasswordHasher
from shared.infrastructure.config import Settings
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models import AdminUser, VideoDanmaku, VideoPlayProgress  # noqa: F401
from shared.infrastructure.db.session import create_db_engine, get_session
from shared.infrastructure.external.mbz_identity import StudentIdentity


@pytest.fixture
def video_client(tmp_path: Path) -> Iterator[TestClient]:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'video_test.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as seed:
        hasher = BcryptPasswordHasher()
        for uid, username, pwd, role in (
            ("01945000-0000-7000-8000-000000000001", "admin", "Admin@123456", "admin"),
            ("01945000-0000-7000-8000-000000000002", "teacher", "Teacher@123456", "teacher"),
            ("01945000-0000-7000-8000-000000000003", "sales", "Sales@123456", "sales"),
        ):
            seed.add(
                AdminUser(
                    user_id=uid,
                    username=username,
                    password_hash=hasher.hash(pwd),
                    role=role,
                )
            )
        seed.commit()

    app = create_app(settings=Settings(_env_file=None))

    def _override_session() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    current_student = {"id": "stu-1", "nickname": "测试学员"}

    def _override_student() -> StudentIdentity:
        return StudentIdentity(
            student_id=current_student["id"],
            nickname=current_student["nickname"],
            is_vip=True,
        )

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[get_student_identity] = _override_student

    with TestClient(app) as client:
        client.current_student = current_student  # type: ignore[attr-defined]
        yield client
    engine.dispose()


def _admin_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/admin/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200
    token = resp.json()["data"]["token"]
    return {"Authorization": f"Bearer {token}"}


def test_video_progress_save_upsert_and_resume_ordering(video_client: TestClient) -> None:
    # Initial empty state
    r0 = video_client.get("/api/v1/video/progress", params={"courseId": "course-101"})
    assert r0.status_code == 200
    assert r0.json()["data"] == {"courseId": "course-101", "lastVideoId": None, "items": []}

    # Save progress for video A (5 minutes = 300s)
    r1 = video_client.put(
        "/api/v1/video/progress",
        json={
            "courseId": "course-101",
            "videoId": "vid-a",
            "positionSeconds": 300.5,
            "durationSeconds": 1200.0,
        },
    )
    assert r1.status_code == 200
    assert r1.json()["data"]["positionSeconds"] == 300.5

    # Upsert video A to 345s
    r2 = video_client.put(
        "/api/v1/video/progress",
        json={
            "courseId": "course-101",
            "videoId": "vid-a",
            "positionSeconds": 345.0,
            "durationSeconds": 1200.0,
        },
    )
    assert r2.status_code == 200
    assert r2.json()["data"]["positionSeconds"] == 345.0

    # Save progress for video B (more recent -> becomes lastVideoId)
    r3 = video_client.put(
        "/api/v1/video/progress",
        json={
            "courseId": "course-101",
            "videoId": "vid-b",
            "positionSeconds": 42.0,
            "durationSeconds": 600.0,
        },
    )
    assert r3.status_code == 200

    res = video_client.get("/api/v1/video/progress", params={"courseId": "course-101"})
    data = res.json()["data"]
    assert data["lastVideoId"] == "vid-b"
    assert len(data["items"]) == 2
    by_id = {item["videoId"]: item for item in data["items"]}
    assert by_id["vid-a"]["positionSeconds"] == 345.0
    assert by_id["vid-b"]["positionSeconds"] == 42.0

    # Different student has isolated progress
    video_client.current_student["id"] = "stu-2"  # type: ignore[attr-defined]
    other = video_client.get("/api/v1/video/progress", params={"courseId": "course-101"})
    assert other.json()["data"]["items"] == []


def test_video_progress_rejects_negative_position(video_client: TestClient) -> None:
    resp = video_client.put(
        "/api/v1/video/progress",
        json={
            "courseId": "course-101",
            "videoId": "vid-a",
            "positionSeconds": -5,
            "durationSeconds": 100,
        },
    )
    assert resp.status_code == 400


def test_video_progress_tracks_monotonic_max_progress_and_completion(
    video_client: TestClient,
) -> None:
    # Watch to 85% (850 / 1000)
    r1 = video_client.put(
        "/api/v1/video/progress",
        json={
            "courseId": "course-101",
            "videoId": "vid-c",
            "positionSeconds": 850.0,
            "durationSeconds": 1000.0,
        },
    )
    assert r1.status_code == 200
    assert r1.json()["data"]["maxProgress"] == 85.0

    # Seek backwards to 100s -> positionSeconds updates, maxProgress stays 85.0
    r2 = video_client.put(
        "/api/v1/video/progress",
        json={
            "courseId": "course-101",
            "videoId": "vid-c",
            "positionSeconds": 100.0,
            "durationSeconds": 1000.0,
        },
    )
    assert r2.status_code == 200
    assert r2.json()["data"]["positionSeconds"] == 100.0
    assert r2.json()["data"]["maxProgress"] == 85.0

    # Finish video: reset resume checkpoint to 0 with completed=True -> maxProgress becomes 100.0
    r3 = video_client.put(
        "/api/v1/video/progress",
        json={
            "courseId": "course-101",
            "videoId": "vid-c",
            "positionSeconds": 0.0,
            "durationSeconds": 1000.0,
            "completed": True,
        },
    )
    assert r3.status_code == 200
    assert r3.json()["data"]["positionSeconds"] == 0.0
    assert r3.json()["data"]["maxProgress"] == 100.0


def test_danmaku_create_list_and_validation(video_client: TestClient) -> None:
    # Create two danmaku out of time order
    r1 = video_client.post(
        "/api/v1/video/danmaku",
        json={
            "courseId": "course-101",
            "videoId": "vid-a",
            "content": "  注意力机制讲得很清楚！  ",
            "timeSeconds": 125.4,
            "color": "#ff6b6b",
            "mode": "top",
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()["data"]
    assert d1["content"] == "注意力机制讲得很清楚！"
    assert d1["color"] == "#FF6B6B"
    assert d1["mode"] == "top"
    assert d1["senderNickname"] == "测试学员"

    r2 = video_client.post(
        "/api/v1/video/danmaku",
        json={
            "courseId": "course-101",
            "videoId": "vid-a",
            "content": "打卡第一排",
            "timeSeconds": 12.0,
            "color": "#FFFFFF",
            "mode": "scroll",
        },
    )
    assert r2.status_code == 200

    listed = video_client.get("/api/v1/video/danmaku", params={"videoId": "vid-a"})
    assert listed.status_code == 200
    items = listed.json()["data"]["items"]
    assert len(items) == 2
    assert [i["content"] for i in items] == ["打卡第一排", "注意力机制讲得很清楚！"]

    # Invalid color & invalid mode & blank content
    bad_color = video_client.post(
        "/api/v1/video/danmaku",
        json={
            "courseId": "course-101",
            "videoId": "vid-a",
            "content": "hi",
            "timeSeconds": 1,
            "color": "red",
            "mode": "scroll",
        },
    )
    assert bad_color.status_code == 400

    bad_mode = video_client.post(
        "/api/v1/video/danmaku",
        json={
            "courseId": "course-101",
            "videoId": "vid-a",
            "content": "hi",
            "timeSeconds": 1,
            "color": "#FFFFFF",
            "mode": "floating",
        },
    )
    assert bad_mode.status_code == 400

    blank = video_client.post(
        "/api/v1/video/danmaku",
        json={
            "courseId": "course-101",
            "videoId": "vid-a",
            "content": "   ",
            "timeSeconds": 1,
        },
    )
    assert blank.status_code == 400


def test_admin_can_list_filter_and_delete_danmaku(video_client: TestClient) -> None:
    created = video_client.post(
        "/api/v1/video/danmaku",
        json={
            "courseId": "course-101",
            "videoId": "vid-a",
            "content": "违规广告弹幕",
            "timeSeconds": 30.0,
            "color": "#FFD43B",
            "mode": "bottom",
        },
    ).json()["data"]
    danmaku_id = created["id"]

    # Sales role is forbidden
    sales_headers = _admin_headers(video_client, "sales", "Sales@123456")
    forbidden = video_client.get("/api/v1/admin/danmaku", headers=sales_headers)
    assert forbidden.status_code == 403

    # Admin can list & filter by keyword
    admin_headers = _admin_headers(video_client, "admin", "Admin@123456")
    listed = video_client.get(
        "/api/v1/admin/danmaku",
        params={"videoId": "vid-a", "keyword": "广告"},
        headers=admin_headers,
    )
    assert listed.status_code == 200
    assert listed.json()["data"]["total"] == 1
    assert listed.json()["data"]["items"][0]["id"] == danmaku_id

    # Admin deletes the danmaku
    deleted = video_client.delete(
        f"/api/v1/admin/danmaku/{danmaku_id}",
        headers=admin_headers,
    )
    assert deleted.status_code == 200
    assert deleted.json()["data"]["deletedId"] == danmaku_id

    # Student no longer sees deleted danmaku
    after = video_client.get("/api/v1/video/danmaku", params={"videoId": "vid-a"})
    assert after.json()["data"]["items"] == []

    # Deleting again returns 404
    missing = video_client.delete(
        f"/api/v1/admin/danmaku/{danmaku_id}",
        headers=admin_headers,
    )
    assert missing.status_code == 404
