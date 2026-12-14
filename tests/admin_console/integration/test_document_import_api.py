"""Integration tests for admin PDF/Markdown upload, review, publish, and RAG retrieval."""

from __future__ import annotations

import json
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


def _build_client(
    tmp_path: Path, pdf_converter
) -> tuple[TestClient, Settings, FakeEmbeddings, AdminDocumentImportService]:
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
    return TestClient(app), settings, embeddings, service


def test_pdf_upload_review_publish_and_teaching_page_citation(tmp_path: Path) -> None:
    def _fake_converter(_cmd: str, _pdf: Path, output: Path) -> tuple[str, int]:
        md = f"{{0}}\n{SEP}\n第一页讲解梯度下降优化器\n\n{{1}}\n{SEP}\n第二页讲解反向传播链式法则"
        output.write_text(md, encoding="utf-8")
        return md, 2

    client, settings, embeddings, _service = _build_client(tmp_path, _fake_converter)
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

    client, settings, embeddings, _service = _build_client(tmp_path, _unused_converter)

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

    client, settings, embeddings, _service = _build_client(tmp_path, _flaky_converter)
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


def _upload_publish_md(
    client: TestClient, headers: dict, target: str, name: str, body: str
) -> dict:
    """Upload a Markdown doc and publish it; return the published job dict."""
    upload = client.post(
        f"/api/v1/admin/documents?target={target}",
        content=body.encode(),
        headers=headers | {"X-Document-Name": quote(name)},
    )
    assert upload.status_code == 200, upload.text
    job = upload.json()["data"]
    pub = client.post(
        f"/api/v1/admin/documents/{job['id']}/publish",
        json={"revision": job["revision"], "confirmed": True},
        headers=headers,
    )
    assert pub.status_code == 200, pub.text
    return pub.json()["data"]


def test_delete_published_teaching_doc_removes_index_and_local_files(tmp_path: Path) -> None:
    def _unused(_cmd, _pdf, _output):  # pragma: no cover - markdown path never converts
        raise AssertionError("不应调用 Marker")

    client, settings, embeddings, _service = _build_client(tmp_path, _unused)
    headers = _auth_headers(AdminRole.ADMIN)
    job = _upload_publish_md(
        client, headers, "teaching", "向量课件.md", "# 注意力机制\n讲解 Self-Attention 的原理"
    )
    job_id = job["id"]
    index_path = resolve_index_path("teaching", settings)
    retriever = JsonKnowledgeRetriever(index_path, embeddings)
    assert len(retriever.search("Self-Attention 的原理", top_k=5)) == 1

    resp = client.delete(f"/api/v1/admin/documents/{job_id}", headers=headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["id"] == job_id
    assert data["target"] == "teaching"
    assert data["removedFromIndex"] is True
    assert data["removedChunks"] >= 1
    assert data["remainingChunks"] == 0

    # Job disappears from the list
    items = client.get("/api/v1/admin/documents?target=teaching", headers=headers).json()["data"][
        "items"
    ]
    assert all(i["id"] != job_id for i in items)
    # Local import dir + markdown draft are gone
    storage = Path(settings.knowledge_storage_dir)
    assert not (storage / "teaching" / "imports" / job_id).exists()
    assert not list((storage / "teaching" / "markdown").glob(f"*{job_id[:8]}*.md"))
    # Index file survives with a legal empty structure; retriever returns nothing, no 500
    assert index_path.is_file()
    payload = json.loads(index_path.read_text(encoding="utf-8"))
    assert payload["items"] == [] and payload["version"] == 1
    assert retriever.search("Self-Attention 的原理", top_k=5) == []


def test_delete_published_sales_doc_keeps_other_doc_searchable(tmp_path: Path) -> None:
    def _unused(_cmd, _pdf, _output):  # pragma: no cover
        raise AssertionError("不应调用 Marker")

    client, settings, embeddings, _service = _build_client(tmp_path, _unused)
    headers = _auth_headers(AdminRole.SALES)
    _upload_publish_md(client, headers, "sales", "退费政策.md", "# 退费政策\n开课7天内全额退费")
    remove = _upload_publish_md(
        client, headers, "sales", "就业服务.md", "# 就业服务\n提供简历精修与模拟面试"
    )
    faq = JsonFaqIndexRetriever(resolve_index_path("sales", settings), embeddings)
    assert any("简历精修" in h.snippet for h in faq.search("简历精修", top_k=5))
    assert any("全额退费" in h.snippet for h in faq.search("全额退费", top_k=5))

    resp = client.delete(f"/api/v1/admin/documents/{remove['id']}", headers=headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["removedFromIndex"] is True
    assert data["remainingChunks"] >= 1

    # The removed doc's content is gone; the other doc stays searchable.
    assert not any("简历精修" in h.snippet for h in faq.search("简历精修", top_k=5))
    assert any("全额退费" in h.snippet for h in faq.search("全额退费", top_k=5))


def test_delete_unpublished_draft_does_not_touch_published_index(tmp_path: Path) -> None:
    def _unused(_cmd, _pdf, _output):  # pragma: no cover
        raise AssertionError("不应调用 Marker")

    client, settings, embeddings, _service = _build_client(tmp_path, _unused)
    headers = _auth_headers(AdminRole.ADMIN)
    published = _upload_publish_md(
        client, headers, "teaching", "同名课件.md", "# 已入库\n这份内容来自已发布文档"
    )
    # A never-published draft with the SAME filename but different docId
    upload = client.post(
        "/api/v1/admin/documents?target=teaching",
        content="# 草稿\n这份内容来自未发布同名草稿".encode(),
        headers=headers | {"X-Document-Name": quote("同名课件.md")},
    )
    draft = upload.json()["data"]
    assert draft["status"] == "review"
    assert draft["docId"] != published["docId"]

    resp = client.delete(f"/api/v1/admin/documents/{draft['id']}", headers=headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["removedFromIndex"] is False
    assert data["removedChunks"] == 0
    assert data["remainingChunks"] is None

    # Published same-named doc remains in the index; the draft was never added.
    retriever = JsonKnowledgeRetriever(resolve_index_path("teaching", settings), embeddings)
    indexed_text = " ".join(h.chunk.text for h in retriever.search("文档", top_k=20))
    assert "已发布文档" in indexed_text
    assert "未发布同名草稿" not in indexed_text


def test_delete_document_rbac_not_found_and_conflict(tmp_path: Path) -> None:
    def _unused(_cmd, _pdf, _output):  # pragma: no cover
        raise AssertionError("不应调用 Marker")

    client, settings, embeddings, service = _build_client(tmp_path, _unused)
    admin = _auth_headers(AdminRole.ADMIN)
    teacher = _auth_headers(AdminRole.TEACHER)
    sales = _auth_headers(AdminRole.SALES)
    teaching_job = _upload_publish_md(client, admin, "teaching", "课件.md", "# 课件\n教学内容")
    sales_job = _upload_publish_md(client, sales, "sales", "FAQ.md", "# FAQ\n价格说明")

    # teacher cannot delete sales; sales cannot delete teaching
    assert (
        client.delete(f"/api/v1/admin/documents/{sales_job['id']}", headers=teacher).json()["code"]
        == 40300
    )
    assert (
        client.delete(f"/api/v1/admin/documents/{teaching_job['id']}", headers=sales).json()["code"]
        == 40300
    )
    # Non-existent job
    assert (
        client.delete(
            "/api/v1/admin/documents/ffffffffffffffffffffffffffffffff", headers=admin
        ).json()["code"]
        == 40400
    )
    # Conflict while a job is active
    service._active_job_id = sales_job["id"]
    try:
        conflict = client.delete(f"/api/v1/admin/documents/{sales_job['id']}", headers=admin)
        assert conflict.status_code == 409
        assert conflict.json()["code"] == 40900
    finally:
        service._active_job_id = None
