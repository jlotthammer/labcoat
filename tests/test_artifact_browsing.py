from pathlib import Path

from fastapi.testclient import TestClient

from labcoat.app import create_app

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "synthetic-repo"


def client() -> TestClient:
    return TestClient(create_app(DEMO))


def test_directory_artifact_returns_a_listing_not_404():
    """The schema tells authors to record a containing directory, so it must browse."""
    response = client().get("/api/file", params={"path": "notes/artifacts/2026-08-01-002"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["kind"] == "directory"
    assert any(entry["name"] == "results.csv" for entry in payload["entries"])


def test_directory_listing_entries_are_repo_relative_and_refetchable():
    listing = client().get("/api/file", params={"path": "notes/artifacts/2026-08-01-002"}).json()
    child = next(e for e in listing["entries"] if not e["is_dir"])
    assert not child["path"].startswith("/")
    assert client().get("/api/file", params={"path": child["path"]}).status_code == 200


def test_directories_sort_before_files():
    listing = client().get("/api/file", params={"path": "notes/artifacts"}).json()
    kinds = [entry["is_dir"] for entry in listing["entries"]]
    assert kinds == sorted(kinds, reverse=True)


def test_missing_path_is_still_404():
    assert client().get("/api/file", params={"path": "notes/artifacts/nope"}).status_code == 404


def test_directory_listing_cannot_escape_the_repository():
    assert client().get("/api/file", params={"path": "../.."}).status_code == 400
