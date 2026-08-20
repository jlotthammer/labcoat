from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from labcoat.app import create_app
from labcoat.models import ArtifactRef, is_uri

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "synthetic-repo"


def artifact(path: str, **kw) -> ArtifactRef:
    return ArtifactRef(path=path, kind=kw.pop("kind", "checkpoint"), description="x", **kw)


@pytest.mark.parametrize(
    "path",
    [
        "s3://bucket/model.pt",
        "gs://bucket/model.pt",
        "mlflow://run/abc/artifacts/model",
        "dvc://remote/data.csv",
        "wandb://entity/project/run",
        "https://example.org/report.html",
        "S3://Bucket/Caps.pt",
    ],
)
def test_uri_paths_are_external(path):
    assert artifact(path).is_external is True


@pytest.mark.parametrize(
    "path",
    [
        "notes/artifacts/2026-08-01-001/results.csv",
        "results.csv",
        "./nested/dir/file.json",
        "weird_name_with://in_the_middle.txt",
        "2fast://not-a-scheme",
    ],
)
def test_local_paths_are_not_external(path):
    """A scheme must start the string and begin with a letter, per RFC 3986."""
    assert artifact(path).is_external is False


def test_is_external_is_serialized_for_the_frontend():
    """A bare @property is dropped by model_dump, leaving the UI unable to branch."""
    dumped = artifact("s3://bucket/model.pt").model_dump(mode="json")
    assert dumped["is_external"] is True
    assert artifact("results.csv").model_dump(mode="json")["is_external"] is False


def test_scheme_is_lowercased():
    assert artifact("S3://Bucket/x.pt").scheme == "s3"
    assert artifact("results.csv").scheme is None


def test_digest_is_optional_and_round_trips():
    assert artifact("s3://b/k").digest is None
    assert artifact("s3://b/k", digest="sha256:abc").model_dump()["digest"] == "sha256:abc"


def test_is_uri_helper_matches_artifact_flag():
    for path in ("s3://b/k", "results.csv", "a://b"):
        assert is_uri(path) == artifact(path).is_external


def test_api_file_rejects_external_uris():
    client = TestClient(create_app(DEMO))
    response = client.get("/api/file", params={"path": "s3://bucket/model.pt"})
    assert response.status_code == 400
    assert "reference" in response.json()["detail"].lower()


def test_api_file_still_serves_local_artifacts():
    client = TestClient(create_app(DEMO))
    response = client.get(
        "/api/file", params={"path": "notes/artifacts/2026-08-01-002/results.csv"}
    )
    assert response.status_code == 200
