"""Integration tests for admin PDF/Markdown upload, review, publish, and RAG retrieval."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from fastapi.testclient import TestClient

from api.main import create_app
from contexts.admin_console.application.document_import_service import AdminDocumentImportService
from contexts.admin_console.domain.models import AdminRole
from contexts.admin_console.infrastructure.auth_adapter import JwtTokenIssuer
from contexts.admin_console.interface.dependencies import (
    get_document_import_service,
    get_jwt_secret,
)
from contexts.sales_assistant.infrastructure.faq_index import JsonFaqIndexRetriever
from contexts.teaching_assistant.domain.rules import to_source_item
from contexts.teaching_assistant.infrastructure.json_index import JsonKnowledgeRetriever
from shared.infrastructure.config import Settings
from shared.infrastructure.embeddings import FakeEmbeddings
from shared.infrastructure.knowledge import KnowledgeIndexPublisher, resolve_index_path

SEP = "-" * 48
SECRET = "test-admin-doc-import-secret-32-bytes-minimum"


def _auth_headers(role: AdminRole) -> dict[str, str]:
    token, _ = JwtTokenIssuer(SECRET, expire_minutes=60).issue(
        user_id=f"u-{role.value}",
        username=role.value,
        role=role.value,
    )
    return {"Authorization": f"Bearer {token}"}


def _build_client(tmp_path: Path, pdf_converter) -> tuple[TestClient, Settings, FakeEmbeddings]:
    settings = Settings(
        embedding_provider="fake",
        knowledge_storage_dir=str(tmp_path / "knowledge"),
        teaching_index_path=str(tmp_path / "teaching" / "vector_index.json"),
        sales_faq_index_path=str(tmp_path / "sales_faq_index.json"),
    )
    embeddings = FakeEmbeddings()
    publisher = KnowledgeIndexPublisher(embeddings=embeddings, settings=settings)
    service = AdminDocumentImportService(
        settings=settings,
        publisher=publisher,
        pdf_converter=pdf_converter,
        pdf_page_renderer=lambda _cmd, _pdf, _page: b"\x89PNG\r\n\x1a\nfake-png-bytes",
    )
    app = create_app()
    app.dependency_overrides[get_jwt_secret] = lambda: SECRET
    app.dependency_overrides[get_document_import_service] = lambda: service
    return TestClient(app), settings, embeddings


def test_pdf_upload_review_publish_and_teaching_page_citation(tmp_path: Path) -> None:
    def _fake_converter(_cmd: str, _pdf: Path, output: Path) -> tuple[str, int]:
        md = f"{{0}}\n{SEP}\n第一页讲解梯度下降优化器\n\n{{1}}\n{SEP}\n第二页讲解反向传播链式法则"
        output.write_text(md, encoding="utf-8")
        return md, 2

    client, settings, embeddings = _build_client(tmp_path, _fake_converter)
    headers = _auth_headers(AdminRole.ADMIN)

    # 1. Upload PDF to teaching target
    upload_resp = client.post(
        "/api/v1/admin/documents?target=teaching",
        content=b"%PDF-1.4\nfake-pdf-bytes",
        headers=headers | {"X-Document-Name": quote("深度学习基础.pdf")},
    )
    assert upload_resp.status_code == 200
    body = upload_resp.json()
    assert body["code"] == 0
    job_id = body["data"]["id"]

    # 2. Fetch job (BackgroundTasks already ran conversion in TestClient)
    detail = client.get(f"/api/v1/admin/documents/{job_id}", headers=headers).json()["data"]
    assert detail["status"] == "review"
    assert detail["pages"] == 2
    assert "第一页讲解梯度下降优化器" in detail["markdown"]

    # 2b. Fetch rendered PDF page PNG for side-by-side comparison
    page_img = client.get(f"/api/v1/admin/documents/{job_id}/pdf/pages/1", headers=headers)
    assert page_img.status_code == 200
    assert page_img.headers["content-type"] == "image/png"
    assert page_img.content.startswith(b"\x89PNG\r\n\x1a\n")
    out_of_range = client.get(f"/api/v1/admin/documents/{job_id}/pdf/pages/99", headers=headers)
    assert out_of_range.status_code == 404

    # 3. Edit draft with optimistic revision lock
    edited_md = detail["markdown"] + "\n补充：链式法则用于计算复合函数导数。"
    edit_resp = client.put(
        f"/api/v1/admin/documents/{job_id}/draft",
        json={"markdown": edited_md, "revision": detail["revision"]},
        headers=headers,
    )
    assert edit_resp.status_code == 200
    new_rev = edit_resp.json()["data"]["revision"]
    assert new_rev != detail["revision"]

    # 4. Confirm & publish
    pub_resp = client.post(
        f"/api/v1/admin/documents/{job_id}/publish",
        json={"revision": new_rev, "confirmed": True},
        headers=headers,
    )
    assert pub_resp.status_code == 200
    pub_data = pub_resp.json()["data"]
    assert pub_data["status"] == "published"
    assert pub_data["chunks"] == 2
    assert pub_data["totalChunks"] == 2

    # 5. Teaching retriever returns chunks with exact original PDF page numbers
    retriever = JsonKnowledgeRetriever(resolve_index_path("teaching", settings), embeddings)
    hits = retriever.search("第二页讲解反向传播链式法则", top_k=2)
    assert len(hits) == 2
    pages = {hit.chunk.page for hit in hits}
    assert pages == {1, 2}
    mapped = to_source_item(hits[0]).to_mapping()
    assert mapped["page"] in {1, 2}
    assert mapped["pageLabel"] in {"第 1 页", "第 2 页"}
    assert mapped["docId"] == detail["docId"]


def test_markdown_direct_upload_to_sales_hot_reloads_and_enforces_rbac(tmp_path: Path) -> None:
    def _unused_converter(_cmd: str, _pdf: Path, _output: Path) -> tuple[str, int]:
        raise AssertionError("Markdown 直传不应调用 Marker")

    client, settings, embeddings = _build_client(tmp_path, _unused_converter)

    # Teacher is forbidden from uploading to sales target
    forbidden = client.post(
        "/api/v1/admin/documents?target=sales",
        content="# 价格说明\n训练营学费 3980 元".encode(),
        headers=_auth_headers(AdminRole.TEACHER) | {"X-Document-Name": quote("price.md")},
    )
    assert forbidden.status_code == 403

    # Sales uploads Markdown directly -> immediately enters review status
    sales_headers = _auth_headers(AdminRole.SALES)
    upload = client.post(
        "/api/v1/admin/documents?target=sales",
        content="# 报名与退费\n开课 7 天内无理由全额退费。".encode(),
        headers=sales_headers | {"X-Document-Name": quote("refund.md")},
    )
    assert upload.status_code == 200
    job = upload.json()["data"]
    assert job["status"] == "review"
    assert job["fileType"] == "markdown"
    assert job["target"] == "sales"

    # Publish to sales FAQ index
    pub = client.post(
        f"/api/v1/admin/documents/{job['id']}/publish",
        json={"revision": job["revision"], "confirmed": True},
        headers=sales_headers,
    )
    assert pub.status_code == 200
    assert pub.json()["data"]["status"] == "published"

    # Verify JsonFaqIndexRetriever loads & hot-reloads on subsequent update
    faq_retriever = JsonFaqIndexRetriever(resolve_index_path("sales", settings), embeddings)
    hits1 = faq_retriever.search("开课 7 天内无理由全额退费", top_k=1)
    assert len(hits1) == 1
    assert "全额退费" in hits1[0].snippet

    # Upload a second Markdown and publish -> same retriever instance hot-reloads automatically
    upload2 = client.post(
        "/api/v1/admin/documents?target=sales",
        content="# 就业服务\n提供一对一简历精修与模拟面试。".encode(),
        headers=sales_headers | {"X-Document-Name": quote("career.md")},
    ).json()["data"]
    client.post(
        f"/api/v1/admin/documents/{upload2['id']}/publish",
        json={"revision": upload2["revision"], "confirmed": True},
        headers=sales_headers,
    )
    hits2 = faq_retriever.search("简历精修", top_k=5)
    assert len(hits2) == 2


def test_conversion_failure_keeps_existing_index_searchable(tmp_path: Path) -> None:
    calls = {"count": 0}

    def _flaky_converter(_cmd: str, _pdf: Path, output: Path) -> tuple[str, int]:
        calls["count"] += 1
        if calls["count"] == 1:
            md = f"{{0}}\n{SEP}\n稳定可用的第一份 PDF 课件内容"
            output.write_text(md, encoding="utf-8")
            return md, 1
        raise RuntimeError("Marker 进程崩溃")

    client, settings, embeddings = _build_client(tmp_path, _flaky_converter)
    headers = _auth_headers(AdminRole.ADMIN)

    # First PDF succeeds and publishes
    job1 = client.post(
        "/api/v1/admin/documents?target=teaching",
        content=b"%PDF-1.4\ngood-pdf",
        headers=headers | {"X-Document-Name": quote("good.pdf")},
    ).json()["data"]
    detail1 = client.get(f"/api/v1/admin/documents/{job1['id']}", headers=headers).json()["data"]
    client.post(
        f"/api/v1/admin/documents/{job1['id']}/publish",
        json={"revision": detail1["revision"], "confirmed": True},
        headers=headers,
    )

    # Second PDF fails conversion
    job2 = client.post(
        "/api/v1/admin/documents?target=teaching",
        content=b"%PDF-1.4\nbad-pdf",
        headers=headers | {"X-Document-Name": quote("bad.pdf")},
    ).json()["data"]
    detail2 = client.get(f"/api/v1/admin/documents/{job2['id']}", headers=headers).json()["data"]
    assert detail2["status"] == "conversion_failed"

    # Existing index remains searchable
    retriever = JsonKnowledgeRetriever(resolve_index_path("teaching", settings), embeddings)
    hits = retriever.search("稳定可用的第一份", top_k=3)
    assert len(hits) == 1
    assert hits[0].chunk.page == 1
