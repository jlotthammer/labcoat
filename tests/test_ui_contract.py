from pathlib import Path

from fastapi.testclient import TestClient

from labcoat.app import create_app


ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "synthetic-repo"


def test_repository_file_endpoint_serves_artifacts_and_blocks_escape():
    client = TestClient(create_app(DEMO))

    response = client.get(
        "/api/file",
        params={"path": "notes/artifacts/2026-08-01-002/results.csv"},
    )
    assert response.status_code == 200
    assert "metric" in response.text

    escape = client.get("/api/file", params={"path": "../../etc/passwd"})
    assert escape.status_code == 400
