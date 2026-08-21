from pathlib import Path

from fastapi.testclient import TestClient

from labcoat.app import create_app


FIXTURE_ROOT = Path(__file__).parent.parent / "examples" / "synthetic-repo"


def test_api_returns_graph_and_experiment_detail():
    client = TestClient(create_app(FIXTURE_ROOT))

    graph = client.get("/api/graph")
    assert graph.status_code == 200
    payload = graph.json()
    assert len(payload["nodes"]) == 14
    assert any(edge["relation"] == "confirms" for edge in payload["edges"])

    detail = client.get("/api/experiments/2026-08-02-006")
    assert detail.status_code == 200
    assert detail.json()["headline"].startswith("Confirmatory")


def test_api_returns_file_history():
    client = TestClient(create_app(FIXTURE_ROOT))
    response = client.get("/api/files")

    assert response.status_code == 200
    assert "src/neighbor_search.py" in response.json()


def test_serve_defaults_to_loopback():
    """Labcoat has no authentication, so the default must never be routable."""
    from labcoat.cli import _parser

    args = _parser().parse_args(["serve"])
    assert args.host == "127.0.0.1"


def test_serve_warns_when_bound_off_loopback(monkeypatch, capsys, tmp_path):
    """A non-loopback bind exposes file reads, annotation writes and a process
    spawn, so it must be visible rather than silent."""
    import uvicorn

    from labcoat import cli

    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: None)
    repo = tmp_path / "notes" / "2026-08-01"
    repo.mkdir(parents=True)
    (repo / "n.md").write_text(
        "---\nschema_version: 1\nid: x-1\ndate: '2026-08-01'\nstate: ACTIVE\n"
        "class: EXPLORATORY\ndomain: d\ndirection: d\nheadline: h\n"
        "repository:\n  branch: b\n---\n\n## Hypothesis\n\nh\n"
    )

    cli.main(["serve", str(tmp_path), "--host", "0.0.0.0"])
    assert "exposes this repository to the network" in capsys.readouterr().err

    cli.main(["serve", str(tmp_path)])
    assert "exposes this repository" not in capsys.readouterr().err
