from __future__ import annotations

import shutil
import time
from pathlib import Path

from fastapi.testclient import TestClient

from labcoat.app import create_app


FIXTURE_ROOT = Path(__file__).parent.parent / "examples" / "synthetic-repo"
ACTIVE_ID = "2026-08-03-013"


def wait_for(predicate, timeout: float = 2.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = predicate()
        if last:
            return last
        time.sleep(0.03)
    raise AssertionError(f"condition did not become true; last={last!r}")


def make_repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    shutil.copytree(FIXTURE_ROOT, root)
    return root


def active_note(root: Path) -> Path:
    matches = list((root / "notes").glob(f"**/*{ACTIVE_ID[-3:]}*.md"))
    assert len(matches) == 1
    return matches[0]


def test_live_reload_updates_active_experiment_without_restart(tmp_path):
    root = make_repo(tmp_path)
    note_path = active_note(root)

    app = create_app(root, poll_interval=0.03, reload_debounce=0.01)
    with TestClient(app) as client:
        before = client.get(f"/api/experiments/{ACTIVE_ID}").json()
        assert before["state"] == "ACTIVE"

        text = note_path.read_text()
        text = text.replace("state: ACTIVE", "state: COMPLETE")
        text = text.replace(
            'headline: Cross-architecture validation is active on a second GPU target.',
            'headline: Second architecture preserves the fused-kernel speedup.',
        )
        text = text.replace("summary_metrics: []", """outcome: SUPPORTED\ndecision: KEEP\n\nsummary_metrics:\n  - name: kernel_speedup\n    baseline: 1.0\n    result: 1.31\n    unit: x\n    direction: higher""")
        note_path.write_text(text)

        updated = wait_for(
            lambda: (
                payload
                if (payload := client.get(f"/api/experiments/{ACTIVE_ID}").json()).get("state") == "COMPLETE"
                else None
            )
        )
        assert updated["outcome"] == "SUPPORTED"
        assert updated["decision"] == "KEEP"
        assert updated["headline"] == "Second architecture preserves the fused-kernel speedup."

        health = client.get("/api/health").json()
        assert health["revision"] >= 1
        assert health["reload_error"] is None


def test_invalid_live_edit_keeps_last_valid_store_then_recovers(tmp_path):
    root = make_repo(tmp_path)
    note_path = active_note(root)

    app = create_app(root, poll_interval=0.03, reload_debounce=0.01)
    with TestClient(app) as client:
        original = client.get(f"/api/experiments/{ACTIVE_ID}").json()
        original_text = note_path.read_text()

        note_path.write_text("---\nid: [broken\n---\n")

        error = wait_for(lambda: client.get("/api/health").json().get("reload_error"))
        assert "Invalid Labcoat notes" in error

        still_valid = client.get(f"/api/experiments/{ACTIVE_ID}").json()
        assert still_valid["headline"] == original["headline"]
        assert still_valid["state"] == "ACTIVE"

        recovered_text = original_text.replace(
            'headline: Cross-architecture validation is active on a second GPU target.',
            'headline: Recovered live note after an incomplete write.',
        )
        note_path.write_text(recovered_text)

        recovered = wait_for(
            lambda: (
                payload
                if (payload := client.get(f"/api/experiments/{ACTIVE_ID}").json()).get("headline")
                == "Recovered live note after an incomplete write."
                else None
            )
        )
        assert recovered["state"] == "ACTIVE"
        assert client.get("/api/health").json()["reload_error"] is None


def test_new_note_appears_live_as_new_lineage_node(tmp_path):
    root = make_repo(tmp_path)
    new_note = root / "notes" / "2026-08-03" / "014-small-shape-portability.md"

    app = create_app(root, poll_interval=0.03, reload_debounce=0.01)
    with TestClient(app) as client:
        assert len(client.get("/api/graph").json()["nodes"]) == 13

        new_note.write_text(
            """---
schema_version: 1
id: 2026-08-03-014
date: 2026-08-03
state: ACTIVE
class: EXPLORATORY
domain: kernel
direction: cross-architecture-portability
headline: "Small-shape portability follow-up is active."
tags: [cuda, portability]
parents:
  - id: 2026-08-03-013
    relation: extends
    reason: "Tests whether the portability result survives in launch-bound shapes."
repository:
  branch: demo
  dirty_before: false
  pre_existing_changes: []
code_snapshot:
  commit: demo0014
  patch: null
code_refs: []
artifacts: []
summary_metrics: []
---

# Experiment 014 — Small-shape portability

## Hypothesis

The retained fused-kernel behavior generalizes to small launch-bound shapes.

## Expected observation

The fused path remains faster without correctness mismatches.

## Experiment

Run the prespecified small-shape matrix on the second architecture.

### Controls

Use the same implementation and correctness oracle.

### Decision rule

Keep the direction active until the matrix completes.
"""
        )

        graph = wait_for(
            lambda: (
                payload
                if len((payload := client.get("/api/graph").json())["nodes"]) == 14
                else None
            )
        )
        assert any(node["id"] == "2026-08-03-014" for node in graph["nodes"])
        assert any(
            edge["parent_id"] == ACTIVE_ID and edge["child_id"] == "2026-08-03-014"
            for edge in graph["edges"]
        )
