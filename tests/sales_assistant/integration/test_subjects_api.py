from fastapi.testclient import TestClient


def test_subjects_returns_tree_array_without_auth(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/sales/subjects")

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0
    data = body["data"]
    assert isinstance(data, list)
    assert [item["title"] for item in data] == ["人工智能", "前端开发", "后端开发", "数据库开发"]
    assert sum(len(item["children"]) for item in data) == 11
    assert data[0]["id"] == "1934275035996008450"
    assert data[0]["icon"] == "Cpu"
    assert data[0]["children"][0]["id"] == "2114657204919508994"
    assert response.headers["X-Trace-Id"] == body["traceId"]


def test_subjects_ignores_token_header_and_is_public(api_client: TestClient) -> None:
    anonymous = api_client.get("/api/v1/sales/subjects")
    with_token = api_client.get("/api/v1/sales/subjects", headers={"X-Mbz-Token": "any-token"})

    assert anonymous.status_code == 200
    assert with_token.status_code == 200
    assert anonymous.json()["data"] == with_token.json()["data"]
