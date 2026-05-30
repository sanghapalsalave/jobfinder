from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["provider"] == "sample"


def test_agent_search_endpoint():
    response = client.post(
        "/agent/search",
        json={
            "query": "backend python",
            "location": "Remote",
            "skills": ["python", "fastapi"],
            "experience_years": 4,
            "work_mode": "remote",
            "limit": 3,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["matches"]
    assert body["trace"]
    assert body["search_id"]


def test_search_history_endpoint():
    search_response = client.post(
        "/agent/search",
        json={
            "query": "python",
            "location": "Remote",
            "skills": ["python"],
            "experience_years": 2,
            "work_mode": "remote",
            "limit": 1,
        },
    )
    search_id = search_response.json()["search_id"]

    list_response = client.get("/searches")
    detail_response = client.get(f"/searches/{search_id}")

    assert list_response.status_code == 200
    assert any(item["id"] == search_id for item in list_response.json())
    assert detail_response.status_code == 200
    assert detail_response.json()["response"]["search_id"] == search_id
