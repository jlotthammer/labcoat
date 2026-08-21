from pathlib import Path

import pytest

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


def test_version_reports_the_running_source(capsys):
    """importlib.metadata records the version at install time and never updates,
    so it reports stale numbers for an editable install -- the one setup where the
    code is live. A neighbouring pyproject wins."""
    import tomllib

    from labcoat import cli

    root = Path(cli.__file__).resolve().parents[2]
    expected = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
    assert cli._version() == expected


def test_parse_note_names_the_status_rename(tmp_path):
    """A pre-rename note must not read as malformed; it is a version mismatch."""
    from labcoat.parser import NoteParseError, parse_note

    note = tmp_path / "x.md"
    note.write_text(
        "---\nschema_version: 1\nid: x-1\ndate: '2026-08-01'\nstate: COMPLETE\n"
        "class: EXPLORATORY\ndomain: d\ndirection: d\nheadline: h\n"
        "status: SUPPORTED\ndecision: NONE\nrepository:\n  branch: b\n---\n\n## Hypothesis\n\nh\n"
    )
    with pytest.raises(NoteParseError, match="renamed to `outcome:`"):
        parse_note(note)
