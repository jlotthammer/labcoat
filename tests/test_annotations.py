import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from labcoat import annotations as A
from labcoat.app import create_app

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_ROOT = ROOT / "examples" / "synthetic-repo"
HOOK = ROOT / "skills" / "labcoat" / "scripts" / "labcoat-stop-hook.py"
EXPERIMENT = "2026-08-01-001"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    target = tmp_path / "repo"
    shutil.copytree(FIXTURE_ROOT, target)
    return target


def write_lines(path: Path, *records: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records))


# --- derived open state -------------------------------------------------------


def test_open_is_derived_from_replies(repo: Path):
    first = A.append_annotation(repo, EXPERIMENT, "one")
    second = A.append_annotation(repo, EXPERIMENT, "two")
    A.append_reply(repo, EXPERIMENT, first.id, "applied")

    entry = A.read_experiment(repo, EXPERIMENT)
    assert [a.id for a in entry.open] == [second.id]
    assert [a.id for a in entry.resolved] == [first.id]
    assert entry.blocks_completion is True


@pytest.mark.parametrize("action", A.ACTIONS)
def test_any_action_resolves_including_declined(repo: Path, action: str):
    """Declining is the escape hatch: it resolves without claiming compliance."""
    annotation = A.append_annotation(repo, EXPERIMENT, "guidance")
    A.append_reply(repo, EXPERIMENT, annotation.id, action)
    assert A.read_experiment(repo, EXPERIMENT).blocks_completion is False


def test_multiple_replies_to_one_annotation(repo: Path):
    annotation = A.append_annotation(repo, EXPERIMENT, "guidance")
    A.append_reply(repo, EXPERIMENT, annotation.id, "acknowledged", "looking")
    A.append_reply(repo, EXPERIMENT, annotation.id, "applied", "done")

    entry = A.read_experiment(repo, EXPERIMENT)
    assert len(entry.resolved) == 1
    assert [r.action for r in entry.replies_for(annotation.id)] == ["acknowledged", "applied"]


def test_reply_arriving_before_its_annotation_is_reported_not_blocking(repo: Path):
    A.append_reply(repo, EXPERIMENT, "notyet", "applied")
    entry = A.read_experiment(repo, EXPERIMENT)
    assert entry.orphan_reply_ids == ("notyet",)
    assert entry.blocks_completion is False


def test_orphan_resolves_once_the_annotation_lands(repo: Path):
    A.append_reply(repo, EXPERIMENT, "later", "applied")
    write_lines(
        A.annotation_path(repo, EXPERIMENT),
        {"id": "later", "at": "x", "body": "arrived second", "scope": ""},
    )
    entry = A.read_experiment(repo, EXPERIMENT)
    assert entry.orphan_reply_ids == ()
    assert entry.blocks_completion is False


# --- failure semantics --------------------------------------------------------


def test_malformed_line_blocks_and_is_never_silently_dropped(repo: Path):
    path = A.annotation_path(repo, EXPERIMENT)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"id":"ok","at":"x","body":"real","scope":""}\n{"id":"bad", TRUNCATED\n')

    entry = A.read_experiment(repo, EXPERIMENT)
    assert len(entry.open) == 1
    assert len(entry.malformed) == 1
    assert entry.malformed[0].line == 2
    assert entry.blocks_completion is True, "unreadable human input must not be ignored"


def test_annotation_without_id_is_malformed_not_skipped(repo: Path):
    write_lines(A.annotation_path(repo, EXPERIMENT), {"body": "no id here"})
    entry = A.read_experiment(repo, EXPERIMENT)
    assert entry.annotations == ()
    assert "missing id" in entry.malformed[0].reason


def test_absent_annotations_directory_is_not_an_error(repo: Path):
    entry = A.read_experiment(repo, EXPERIMENT)
    assert entry.blocks_completion is False
    assert A.experiment_ids(repo) == ()


def test_blank_lines_are_ignored(repo: Path):
    path = A.annotation_path(repo, EXPERIMENT)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n{"id":"a","at":"x","body":"b","scope":""}\n\n')
    entry = A.read_experiment(repo, EXPERIMENT)
    assert len(entry.annotations) == 1
    assert entry.malformed == ()


@pytest.mark.parametrize("bad", ["../etc/passwd", "a/b", "", ".hidden", "-x"])
def test_unsafe_experiment_ids_are_rejected(bad: str):
    with pytest.raises(A.AnnotationError):
        A.validate_experiment_id(bad)


def test_empty_annotation_body_is_rejected(repo: Path):
    with pytest.raises(A.AnnotationError):
        A.append_annotation(repo, EXPERIMENT, "   ")


def test_unknown_reply_action_is_rejected(repo: Path):
    with pytest.raises(A.AnnotationError):
        A.append_reply(repo, EXPERIMENT, "x", "ignored")


# --- append durability --------------------------------------------------------


def test_appends_accumulate_and_round_trip(repo: Path):
    bodies = [f"guidance {n}" for n in range(5)]
    for body in bodies:
        A.append_annotation(repo, EXPERIMENT, body, scope="protocol")
    entry = A.read_experiment(repo, EXPERIMENT)
    assert [a.body for a in entry.annotations] == bodies
    assert {a.scope for a in entry.annotations} == {"protocol"}
    assert len({a.id for a in entry.annotations}) == 5, "ids must not collide"


def test_writers_use_separate_files(repo: Path):
    """The one-writer-per-file rule is what makes concurrent use safe."""
    annotation = A.append_annotation(repo, EXPERIMENT, "guidance")
    A.append_reply(repo, EXPERIMENT, annotation.id, "applied")
    assert A.annotation_path(repo, EXPERIMENT) != A.reply_path(repo, EXPERIMENT)
    assert A.annotation_path(repo, EXPERIMENT).read_text().count("\n") == 1
    assert A.reply_path(repo, EXPERIMENT).read_text().count("\n") == 1


def test_annotation_files_are_not_parsed_as_notes(repo: Path):
    """notes/ is globbed for *.md, so .jsonl files must stay invisible to the store."""
    from labcoat.store import LabcoatStore

    before = len(LabcoatStore.load(repo).experiments)
    A.append_annotation(repo, EXPERIMENT, "guidance")
    assert len(LabcoatStore.load(repo).experiments) == before


# --- hot-path constraint ------------------------------------------------------


def test_annotations_module_does_not_import_the_store():
    """Read on every agent turn; loading the store would parse every note."""
    source = (ROOT / "src" / "labcoat" / "annotations.py").read_text()
    for forbidden in ("from .store", "import store", "from .models", "from .app"):
        assert forbidden not in source, f"annotations.py must stay standalone: {forbidden}"


# --- CLI ----------------------------------------------------------------------


def cli(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "labcoat.cli", *args],
        capture_output=True,
        text=True,
        cwd=cwd,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
    )


def test_cli_reports_open_annotations_without_a_server(repo: Path):
    A.append_annotation(repo, EXPERIMENT, "check the harness")
    finished = cli("annotations", str(repo), "--format", "json")
    assert finished.returncode == 0
    payload = json.loads(finished.stdout)
    assert payload["blocking"] is True
    assert payload["experiments"][0]["open"][0]["body"] == "check the harness"


def test_cli_open_flag_sets_exit_status(repo: Path):
    assert cli("annotations", str(repo), "--open").returncode == 0
    annotation = A.append_annotation(repo, EXPERIMENT, "guidance")
    assert cli("annotations", str(repo), "--open").returncode == 1
    A.append_reply(repo, EXPERIMENT, annotation.id, "declined")
    assert cli("annotations", str(repo), "--open").returncode == 0


def test_cli_can_target_one_experiment(repo: Path):
    A.append_annotation(repo, EXPERIMENT, "one")
    A.append_annotation(repo, "2026-08-01-002", "two")
    payload = json.loads(
        cli("annotations", str(repo), "--experiment", EXPERIMENT, "--format", "json").stdout
    )
    assert [e["experiment_id"] for e in payload["experiments"]] == [EXPERIMENT]


# --- hook ---------------------------------------------------------------------


def load_hook():
    spec = importlib.util.spec_from_file_location("annotations_hook", HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_hook_needs_no_labcoat_cli(repo: Path, tmp_path: Path):
    """Annotations are read by the vendored sibling module.

    The hook used to shell out to `labcoat annotations`, which the plugin does
    not install -- and which resolved to whatever `labcoat` was first on PATH,
    including a dangling console script from an uninstalled package.
    """
    A.append_annotation(repo, EXPERIMENT, "try k=17", scope="protocol")
    finished = subprocess.run(
        [sys.executable, str(HOOK), "--mode", "inject"],
        capture_output=True,
        text=True,
        # No labcoat, no uv: PATH deliberately minimal.
        env={"HOME": os.environ["HOME"], "PATH": "/usr/bin:/bin",
             "CLAUDE_PROJECT_DIR": str(repo), "PYTHONPATH": str(ROOT / "src")},
    )
    assert finished.returncode == 0
    assert "try k=17" in finished.stdout


def test_hook_body_comes_from_the_cli_renderer(repo: Path, tmp_path: Path):
    """One renderer: the hook must not re-derive the outstanding text itself."""
    A.append_annotation(repo, EXPERIMENT, "do this", scope="protocol")
    path = A.annotation_path(repo, EXPERIMENT)
    path.write_text(path.read_text() + '{"id":"bad", TRUNCATED\n')

    finished = run_hook("inject", repo, shim(tmp_path))
    assert "(do this" not in finished.stdout  # not a bespoke format
    assert "do this" in finished.stdout
    assert "UNREADABLE" in finished.stdout, "malformed lines must reach the agent"


def test_hook_treats_empty_blocking_output_as_a_failure(repo: Path, tmp_path: Path):
    """Exit 1 with nothing printed is not the blocking signal; do not call it clean."""
    liar = tmp_path / "liar"
    liar.write_text("#!/bin/sh\nexit 1\n")
    liar.chmod(0o755)
    finished = run_hook("gate", repo, liar)
    assert finished.returncode == 0
    assert "UNAVAILABLE" in finished.stdout


def shim(tmp_path: Path) -> Path:
    """A `labcoat` stand-in, so the hook exercises its real subprocess path."""
    path = tmp_path / "labcoat-shim"
    path.write_text(
        "#!/bin/sh\n"
        f'exec "{sys.executable}" -m labcoat.cli "$@"\n'
    )
    path.chmod(0o755)
    return path


def run_hook(mode: str, repo: Path, binary: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(HOOK), "--mode", mode],
        capture_output=True,
        text=True,
        env={
            **os.environ,
            "CLAUDE_PROJECT_DIR": str(repo),
            "LABCOAT_BIN": str(binary),
            "PYTHONPATH": str(ROOT / "src"),
        },
    )


def test_hook_gate_blocks_then_clears(repo: Path, tmp_path: Path):
    binary = shim(tmp_path)
    assert run_hook("gate", repo, binary).returncode == 0

    annotation = A.append_annotation(repo, EXPERIMENT, "try k=17")
    blocked = run_hook("gate", repo, binary)
    assert blocked.returncode == 2, "an open annotation must stop completion"
    assert annotation.id in blocked.stderr

    A.append_reply(repo, EXPERIMENT, annotation.id, "declined", "out of scope")
    assert run_hook("gate", repo, binary).returncode == 0


def test_hook_inject_puts_annotations_in_context(repo: Path, tmp_path: Path):
    A.append_annotation(repo, EXPERIMENT, "try k=17", scope="protocol")
    finished = run_hook("inject", repo, shim(tmp_path))
    assert finished.returncode == 0
    assert "try k=17" in finished.stdout
    assert "precedence" in finished.stdout


def test_hook_reports_loudly_when_validation_cannot_run(repo: Path, tmp_path: Path):
    """Fails open so a broken check cannot wedge a session, but says so on stdout,
    which is what reaches the agent's context."""
    finished = subprocess.run(
        [sys.executable, str(HOOK), "--mode", "gate"],
        capture_output=True,
        text=True,
        # No uv and no PyYAML, so the validator genuinely cannot run.
        env={"HOME": os.environ["HOME"], "PATH": "/usr/bin:/bin",
             "CLAUDE_PROJECT_DIR": str(repo)},
    )
    assert finished.returncode == 0
    assert "UNAVAILABLE" in finished.stdout


def test_hook_is_silent_outside_a_labcoat_repository(tmp_path: Path):
    finished = run_hook("gate", tmp_path, shim(tmp_path))
    assert finished.returncode == 0
    assert finished.stdout == ""


# --- HTTP ---------------------------------------------------------------------


def test_post_appends_and_returns_derived_state(repo: Path):
    client = TestClient(create_app(repo))
    response = client.post(
        f"/api/annotations/{EXPERIMENT}", json={"body": "check baseline", "scope": "protocol"}
    )
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["open"]) == 1
    assert payload["blocks_completion"] is True
    assert A.annotation_path(repo, EXPERIMENT).is_file()


def test_post_rejects_unknown_experiment(repo: Path):
    client = TestClient(create_app(repo))
    assert client.post("/api/annotations/not-a-note", json={"body": "x"}).status_code == 404
    assert not A.annotations_dir(repo).exists(), "a rejected id must not create files"


def test_post_rejects_empty_body(repo: Path):
    client = TestClient(create_app(repo))
    assert client.post(f"/api/annotations/{EXPERIMENT}", json={"body": ""}).status_code == 422


@pytest.mark.parametrize("path", ["../../etc/passwd", "..", "a/b"])
def test_get_rejects_traversal_shaped_ids(repo: Path, path: str):
    client = TestClient(create_app(repo))
    assert client.get(f"/api/annotations/{path}").status_code in (404, 400)


def test_get_exposes_replies_alongside_resolved(repo: Path):
    annotation = A.append_annotation(repo, EXPERIMENT, "guidance")
    A.append_reply(repo, EXPERIMENT, annotation.id, "applied", "done")
    payload = TestClient(create_app(repo)).get(f"/api/annotations/{EXPERIMENT}").json()
    assert payload["open"] == []
    assert payload["resolved"][0]["replies"][0]["action"] == "applied"
    assert payload["blocks_completion"] is False


# --- the gate must not wedge a session ----------------------------------------


def run_gate(repo: Path, stdin: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(HOOK), "--mode", "gate"],
        input=stdin,
        capture_output=True,
        text=True,
        env={"HOME": os.environ["HOME"], "PATH": "/usr/bin:/bin",
             "CLAUDE_PROJECT_DIR": str(repo), "PYTHONPATH": str(ROOT / "src")},
    )


def test_gate_blocks_the_first_time(repo: Path):
    A.append_annotation(repo, EXPERIMENT, "answer me", scope="protocol")

    finished = run_gate(repo, json.dumps({"stop_hook_active": False}))
    assert finished.returncode == 2
    assert "answer me" in finished.stderr


def test_gate_relents_once_it_has_already_blocked(repo: Path):
    """Claude Code sets stop_hook_active so a hook cannot wedge a session.

    Blocking once puts the problem in context, which is the whole guarantee.
    Blocking on something the agent cannot resolve -- a pre-registration that
    can no longer be performed, say -- would leave disabling the plugin as the
    only exit, trading an occasional nag for no enforcement at all.
    """
    A.append_annotation(repo, EXPERIMENT, "answer me", scope="protocol")

    finished = run_gate(repo, json.dumps({"stop_hook_active": True}))
    assert finished.returncode == 0
    # Still said out loud, just no longer blocking.
    assert "answer me" in finished.stdout
    assert "report this to the user" in finished.stdout


def test_gate_blocks_when_stdin_carries_nothing(repo: Path):
    """Absent input must not be read as 'already blocked'."""
    A.append_annotation(repo, EXPERIMENT, "answer me", scope="protocol")

    assert run_gate(repo, "").returncode == 2
    assert run_gate(repo, "not json at all").returncode == 2
