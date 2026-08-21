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


# --- opening source in an editor ---------------------------------------------


def test_open_in_editor_rejects_unsupported_editor():
    response = client().post(
        "/api/open-in-editor", params={"path": "src/neighbor_search.py", "editor": "emacs"}
    )
    assert response.status_code == 400


def test_open_in_editor_rejects_traversal():
    assert client().post("/api/open-in-editor", params={"path": "../../etc/passwd"}).status_code == 400


def test_open_in_editor_rejects_a_uri():
    """Only repo paths: the scheme is built here, so a URL must never be accepted."""
    assert client().post("/api/open-in-editor", params={"path": "s3://b/k"}).status_code == 400


def test_open_in_editor_404s_for_a_missing_path():
    assert client().post("/api/open-in-editor", params={"path": "nope.py"}).status_code == 404
