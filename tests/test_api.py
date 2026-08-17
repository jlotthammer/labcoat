from pathlib import Path

from fastapi.testclient import TestClient

from labcoat.app import create_app


FIXTURE_ROOT = Path(__file__).parent.parent / "examples" / "synthetic-repo"


def test_api_returns_graph_and_experiment_detail():
    client = TestClient(create_app(FIXTURE_ROOT))

    graph = client.get("/api/graph")
    assert graph.status_code == 200
    payload = graph.json()
    assert len(payload["nodes"]) == 13
    assert any(edge["relation"] == "confirms" for edge in payload["edges"])

    detail = client.get("/api/experiments/2026-08-02-006")
    assert detail.status_code == 200
    assert detail.json()["headline"].startswith("Confirmatory")


def test_api_returns_file_history():
    client = TestClient(create_app(FIXTURE_ROOT))
    response = client.get("/api/files")

    assert response.status_code == 200
    assert "src/neighbor_search.py" in response.json()
