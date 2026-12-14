"""End-to-end API tests: login, RBAC, source isolation, and all 10 endpoints."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from contexts.admin_console.domain.models import CourseItem, Page
from contexts.admin_console.interface.dependencies import get_course_service
from shared.common.exception.codes import ErrorCode
from shared.infrastructure.db.models import (
    AdminUser,  # noqa: F401
    ConversationMessage,
    Lead,
    PracticeQuestion,
)


def _token(client: TestClient, username: str, password: str) -> str:
    response = client.post(
        "/api/v1/admin/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["code"] == ErrorCode.SUCCESS
    return body["data"]["token"]


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_login_three_roles_and_me(admin_client: TestClient) -> None:
    expected = {
        "admin": (
            ["courses", "questions", "leads", "conversations", "analytics", "settings", "monitor"],
            "Admin@123456",
        ),
        "teacher": (["courses", "questions", "conversations", "analytics"], "Teacher@123456"),
        "sales": (["leads", "conversations"], "Sales@123456"),
    }
    for username, (menus, password) in expected.items():
        token = _token(admin_client, username, password)
        me = admin_client.get("/api/v1/admin/auth/me", headers=_hdr(token))
        assert me.status_code == 200, me.text
        data = me.json()["data"]
        assert data["role"] == username
        assert data["menus"] == menus


def test_login_bad_password_returns_40100(admin_client: TestClient) -> None:
    response = admin_client.post(
        "/api/v1/admin/auth/login", json={"username": "admin", "password": "wrong"}
    )
    assert response.status_code == 401
    assert response.json()["code"] == ErrorCode.UNAUTHORIZED


def test_missing_and_invalid_token_returns_40100(admin_client: TestClient) -> None:
    no_token = admin_client.get("/api/v1/admin/auth/me")
    assert no_token.status_code == 401
    assert no_token.json()["code"] == ErrorCode.UNAUTHORIZED

    bad = admin_client.get("/api/v1/admin/auth/me", headers=_hdr("not-a-jwt"))
    assert bad.status_code == 401
    assert bad.json()["code"] == ErrorCode.UNAUTHORIZED


def test_role_forbidden_matrix(admin_client: TestClient) -> None:
    sales = _token(admin_client, "sales", "Sales@123456")
    teacher = _token(admin_client, "teacher", "Teacher@123456")

    sales_courses = admin_client.get("/api/v1/admin/courses", headers=_hdr(sales))
    assert sales_courses.status_code == 403
    assert sales_courses.json()["code"] == ErrorCode.FORBIDDEN

    sales_questions = admin_client.get("/api/v1/admin/questions", headers=_hdr(sales))
    assert sales_questions.status_code == 403

    teacher_leads = admin_client.get("/api/v1/admin/leads", headers=_hdr(teacher))
    assert teacher_leads.status_code == 403
    assert teacher_leads.json()["code"] == ErrorCode.FORBIDDEN


def test_conversation_role_source_isolation(admin_client: TestClient, admin_engine) -> None:
    with Session(admin_engine) as session:
        session.add(
            ConversationMessage(
                message_id="m-teach",
                conversation_id="conv-teaching-001",
                user_id="2130590656793587714",
                role="assistant",
                message="答疑回答",
                source="teaching",
            )
        )
        session.add(
            ConversationMessage(
                message_id="m-sales",
                conversation_id="conv-sales-001",
                user_id="2130590656793587714",
                role="assistant",
                message="营销回答",
                source="sales",
            )
        )
        session.commit()

    teacher = _token(admin_client, "teacher", "Teacher@123456")
    sales = _token(admin_client, "sales", "Sales@123456")
    admin = _token(admin_client, "admin", "Admin@123456")

    teacher_list = admin_client.get("/api/v1/admin/conversations", headers=_hdr(teacher))
    assert teacher_list.json()["data"]["total"] == 1
    assert teacher_list.json()["data"]["items"][0]["source"] == "teaching"

    forbidden = admin_client.get("/api/v1/admin/conversations?source=sales", headers=_hdr(teacher))
    assert forbidden.status_code == 403
    assert forbidden.json()["code"] == ErrorCode.FORBIDDEN

    sales_list = admin_client.get("/api/v1/admin/conversations", headers=_hdr(sales))
    assert sales_list.json()["data"]["total"] == 1
    assert sales_list.json()["data"]["items"][0]["source"] == "sales"

    forbidden_detail = admin_client.get(
        "/api/v1/admin/conversations/conv-sales-001", headers=_hdr(teacher)
    )
    assert forbidden_detail.status_code == 403

    admin_list = admin_client.get("/api/v1/admin/conversations", headers=_hdr(admin))
    assert admin_list.json()["data"]["total"] == 2

    detail = admin_client.get("/api/v1/admin/conversations/conv-teaching-001", headers=_hdr(admin))
    assert detail.json()["data"]["messages"][0]["message"] == "答疑回答"


def test_questions_and_leads_endpoints(admin_client: TestClient, admin_engine) -> None:
    with Session(admin_engine) as session:
        session.add(
            PracticeQuestion(
                question_id="q-1001",
                video_id="1949536597392482306",
                course_id="1947866074820304898",
                question_type="multi_choice",
                content={"stem": "题干", "options": ["A", "B"]},
                reference_answer=[0],
                first_practice_id="pr-1",
            )
        )
        session.add(
            Lead(
                lead_id="lead-001",
                conversation_id="conv-sales-001",
                contact_type="phone",
                contact_value="13800138000",
                follow_status="new",
            )
        )
        session.commit()

    admin = _token(admin_client, "admin", "Admin@123456")

    qlist = admin_client.get("/api/v1/admin/questions", headers=_hdr(admin))
    assert qlist.json()["data"]["total"] == 1
    assert qlist.json()["data"]["items"][0]["questionType"] == "multi_choice"

    qdetail = admin_client.get("/api/v1/admin/questions/q-1001", headers=_hdr(admin))
    assert qdetail.json()["data"]["content"]["stem"] == "题干"

    bad_type = admin_client.get(
        "/api/v1/admin/questions?questionType=nonsense", headers=_hdr(admin)
    )
    assert bad_type.status_code == 400
    assert bad_type.json()["code"] == ErrorCode.BAD_REQUEST

    updated = admin_client.patch(
        "/api/v1/admin/questions/q-1001/status",
        json={"status": "deprecated"},
        headers=_hdr(admin),
    )
    assert updated.json()["data"]["status"] == "deprecated"

    leads = admin_client.get("/api/v1/admin/leads", headers=_hdr(admin))
    assert leads.json()["data"]["items"][0]["contactValue"] == "13800138000"

    followed = admin_client.patch(
        "/api/v1/admin/leads/lead-001/follow",
        json={"followStatus": "contacted", "followNote": "已联系"},
        headers=_hdr(admin),
    )
    assert followed.json()["data"]["followStatus"] == "contacted"


def test_courses_endpoint_with_fake_catalog(admin_client: TestClient) -> None:
    from contexts.admin_console.application.services import AdminCourseService

    class FakeCatalog:
        def list_courses(self, keyword, page, page_size):
            return Page(
                items=(
                    CourseItem(
                        course_id="1947866074820304898",
                        title="Transformer 热身赛",
                        subject_parent_id="1947865000000000001",
                        subject_id="1947865000000000011",
                        lesson_num=8,
                        duration_seconds=5293.016,
                        price=0.0,
                        cover="https://www.mbz-edu.cn/cover.png",
                    ),
                ),
                total=1,
                page=page,
                page_size=page_size,
            )

    fake_service = AdminCourseService(FakeCatalog())
    admin_client.app.dependency_overrides[get_course_service] = lambda: fake_service
    try:
        admin = _token(admin_client, "admin", "Admin@123456")
        response = admin_client.get("/api/v1/admin/courses", headers=_hdr(admin))
        assert response.json()["data"]["items"][0]["price"] == 0.0
        assert response.json()["data"]["items"][0]["courseId"] == "1947866074820304898"
    finally:
        admin_client.app.dependency_overrides.pop(get_course_service, None)
