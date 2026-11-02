"""Integration tests for the vendored compact retrieval and note-writing tools."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "skills/labcoat/scripts"


def run(path: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(TOOLS / path), *args], capture_output=True, text=True)


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], text=True,
                          capture_output=True, check=True).stdout.strip()


def setup(tmp_path: Path) -> tuple[Path, Path]:
    project = tmp_path / "project"
    project.mkdir()
    notes_repo = tmp_path / "experiments"
    (notes_repo / "notes").mkdir(parents=True)
    git(notes_repo, "init", "-q")
    git(notes_repo, "config", "user.name", "Test")
    git(notes_repo, "config", "user.email", "test@example.org")
    (project / "notes").symlink_to(notes_repo / "notes", target_is_directory=True)
    return project, notes_repo


def spec(**kw) -> dict:
    return {
        "direction": "kernel-fusion", "headline": "Fuse adjacent operations",
        "hypothesis": "Launch overhead contributes to runtime.",
        "expected": "Step latency falls with equal outputs.",
        "intervention": "Fuse two operations.",
        "controls": "Identical inputs and accuracy requirement.",
        "decision_rule": "Retain only a verified application improvement.",
        "prior_work": "find --text launch: none found",
        **kw,
    }


def make_active(project: Path, tmp_path: Path, **kwargs) -> Path:
    payload = tmp_path / "spec.json"
    payload.write_text(json.dumps(spec(**kwargs)))
    completed = run("note.py", "start", str(project), "--spec", str(payload))
    assert completed.returncode == 0, completed.stderr
    return Path(completed.stdout.strip())


def test_writer_requires_preregistration_and_keeps_compact_note(tmp_path: Path):
    project, history = setup(tmp_path)
    note = make_active(project, tmp_path)
    active = note.read_text()
    assert "state: ACTIVE" in active
    assert active.split("## Results", 1)[1].split("## Interpretation", 1)[0].strip() == ""
    result = tmp_path / "result.json"
    result.write_text(json.dumps({
        "outcome": "SUPPORTED", "decision": "NONE",
        "observation": "All 16 cases passed; runtime fell 12%.",
        "interpretation": "Removing a dispatch improved the application without changing outputs.",
        "summary_metrics": [{"name": "latency", "baseline": 100, "result": 88,
                             "unit": "ms", "direction": "lower"}],
    }))
    uncommitted = run("note.py", "finish", str(project), "--note", str(note), "--result", str(result))
    assert uncommitted.returncode != 0
    assert "commit" in uncommitted.stderr

    git(history, "add", "notes")
    git(history, "commit", "-qm", "Preregister experiment")
    completed = run("note.py", "finish", str(project), "--note", str(note), "--result", str(result))
    assert completed.returncode == 0, completed.stderr
    body = note.read_text()
    fm = yaml.safe_load(body.split("---", 2)[1])
    assert fm["state"] == "COMPLETE"
    assert fm["outcome"] == "SUPPORTED"
    assert fm["summary_metrics"][0]["result"] == 88
    assert body.count("All 16 cases") == 1
    assert body.count("Removing a dispatch") == 1
    assert "### Plain-language summary" in body

    invalid_again = run("note.py", "finish", str(project), "--note", str(note), "--result", str(result))
    assert invalid_again.returncode != 0


def test_find_brief_lineage_code_and_aggregate_without_full_notes(tmp_path: Path):
    project, history = setup(tmp_path)
    parent = make_active(project, tmp_path)
    parent_id = yaml.safe_load(parent.read_text().split("---", 2)[1])["id"]
    git(history, "add", "notes")
    git(history, "commit", "-qm", "Register parent")
    payload = tmp_path / "parent-result.json"
    payload.write_text(json.dumps({"outcome": "REJECTED", "decision": "NONE",
                                    "observation": "No latency change.",
                                    "interpretation": "Kernel launch was not exposed on the critical path."}))
    finished = run("note.py", "finish", str(project), "--note", str(parent), "--result", str(payload))
    assert finished.returncode == 0, finished.stderr
    git(history, "add", "notes")
    git(history, "commit", "-qm", "Conclude parent")
    child = make_active(project, tmp_path, headline="Optimize dataflow instead", parents=[{
        "id": parent_id, "relation": "motivated-by", "reason": "Kernel optimization failed"}],
        code_refs=[{"path": "src/kernels/core.cpp", "symbol": "reduce", "role": "implementation"}])
    child_id = yaml.safe_load(child.read_text().split("---", 2)[1])["id"]

    brief = run("find.py", str(project), "--brief", "--limit", "1")
    assert brief.returncode == 0, brief.stderr
    assert "1 of 2 experiments shown" in brief.stdout
    assert (child_id in brief.stdout) != (parent_id in brief.stdout)
    summary = run("find.py", str(project), "--summary")
    assert "2 experiments" in summary.stdout
    assert "kernel-fusion" in summary.stdout
    matched = run("find.py", str(project), "--code-ref", "src/kernels/*", "--ids-only")
    assert matched.stdout.strip() == child_id
    related = run("find.py", str(project), "--lineage", parent_id, "--depth", "1", "--json")
    data = json.loads(related.stdout)
    assert {entry["id"] for entry in data["experiments"]} == {parent_id, child_id}
    assert len(data["experiments"]) == 2


def test_writer_requires_snapshot_for_a_keep_decision(tmp_path: Path):
    project, history = setup(tmp_path)
    note = make_active(project, tmp_path)
    git(history, "add", "notes")
    git(history, "commit", "-qm", "Preregister")
    result = tmp_path / "keep.json"
    result.write_text(json.dumps({
        "outcome": "SUPPORTED", "decision": "KEEP",
        "observation": "Outputs matched.", "interpretation": "The code is faster.",
    }))
    rejected = run("note.py", "finish", str(project), "--note", str(note), "--result", str(result))
    assert rejected.returncode != 0
    assert "code_snapshot" in rejected.stderr
    assert "state: ACTIVE" in note.read_text()


def test_abandonment_preserves_reason(tmp_path: Path):
    project, history = setup(tmp_path)
    note = make_active(project, tmp_path)
    git(history, "add", "notes")
    git(history, "commit", "-qm", "Preregister")
    result = tmp_path / "abandoned.json"
    result.write_text(json.dumps({
        "state": "ABANDONED", "outcome": "BLOCKED", "decision": "NONE",
        "observation": "The target GPU was unavailable.",
        "interpretation": "No performance conclusion is possible.",
        "abandonment_reason": "Cluster allocation expired.",
    }))
    done = run("note.py", "finish", str(project), "--note", str(note), "--result", str(result))
    assert done.returncode == 0, done.stderr
    assert "state: ABANDONED" in note.read_text()
    assert "Cluster allocation expired." in note.read_text()
