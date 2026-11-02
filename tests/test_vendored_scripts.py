"""The vendored skill scripts duplicate two things from the app on purpose.

They are vendored because a worker cannot be assumed to have `labcoat`
installed, which means the field vocabularies and the exit-code contract exist
in two places. Duplication is acceptable when it is mechanically checked; these
tests are that check, and they fail the moment the two drift.
"""

import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "labcoat" / "scripts"
VALIDATE = SCRIPTS / "validate.py"
FIND = SCRIPTS / "find.py"
CHECK_DEPS = SCRIPTS / "check-deps.sh"

sys.path.insert(0, str(SCRIPTS))
import _notes  # noqa: E402

from labcoat import models  # noqa: E402


@pytest.mark.parametrize(
    ("vendored", "canonical"),
    [
        (_notes.STATES, models.ExperimentState),
        (_notes.CLASSES, models.ExperimentClass),
        (_notes.OUTCOMES, models.ExperimentOutcome),
        (_notes.DECISIONS, models.RepositoryDecision),
        (_notes.RELATIONS, models.ParentRelation),
        (_notes.ROLES, models.CodeRole),
    ],
)
def test_vendored_vocabularies_match_the_models(vendored, canonical):
    """models.py is the source of truth; the vendored copy must not drift from it."""
    assert set(vendored) == set(canonical.__args__)


def test_executed_evidence_kinds_match():
    assert _notes.EXECUTED_EVIDENCE_KINDS == models.EXECUTED_EVIDENCE_KINDS


def test_preregistered_classes_match():
    assert _notes.PREREGISTERED_CLASSES == models.PREREGISTERED_CLASSES


def test_the_frontend_mirrors_preregistered_classes():
    """A third copy, because the badge decides what a human sees. Same rule."""
    import re

    source = (ROOT / "src" / "labcoat" / "static" / "app.js").read_text()
    match = re.search(r"PREREGISTERED_CLASSES = new Set\(\[([^\]]*)\]\)", source)
    assert match, "the frontend must declare PREREGISTERED_CLASSES"
    mirrored = {piece.strip().strip("'\"") for piece in match.group(1).split(",") if piece.strip()}
    assert mirrored == models.PREREGISTERED_CLASSES


def test_exit_code_contract_is_explicit():
    """Callers distinguish invalid from unrunnable by code alone, so pin the values."""
    assert (_notes.EXIT_OK, _notes.EXIT_INVALID, _notes.EXIT_UNAVAILABLE) == (0, 1, 2)
    # The application answers on the same contract: notes read and found
    # invalid are EXIT_INVALID, never EXIT_UNAVAILABLE.
    assert (models.EXIT_OK, models.EXIT_INVALID, models.EXIT_UNAVAILABLE) == (
        _notes.EXIT_OK,
        _notes.EXIT_INVALID,
        _notes.EXIT_UNAVAILABLE,
    )


@pytest.mark.parametrize(
    "path",
    [
        "s3://bucket/model.pt",
        "gs://bucket/x",
        "mlflow://run/abc",
        "https://example.org/r.html",
        "S3://Caps/x",
        "notes/artifacts/a/results.csv",
        "results.csv",
        "weird_name_with://in_the_middle.txt",
        "2fast://not-a-scheme",
    ],
)
def test_uri_detection_matches_the_app(path):
    """Behavioural parity, not string equality: a heuristic copy already got this
    wrong once, reporting an s3:// artifact as a missing local file."""
    assert _notes.is_uri(path) == models.is_uri(path)


def run(script: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(SCRIPTS)},
    )


def write_note(root: Path, body: str, name: str = "x.md") -> Path:
    target = root / "notes" / "2026-08-01"
    target.mkdir(parents=True, exist_ok=True)
    path = target / name
    path.write_text(body)
    return path


VALID = """---
schema_version: 1
id: x-1
date: 2026-08-01
state: COMPLETE
class: CONFIRMATORY
direction: d
headline: h
outcome: SUPPORTED
decision: NONE
---

## Hypothesis

h
"""


def test_validate_returns_zero_for_a_valid_note(tmp_path: Path):
    write_note(tmp_path, VALID)
    assert run(VALIDATE, str(tmp_path), "--skip-preregistration").returncode == 0


def test_validate_returns_one_for_a_bad_vocabulary(tmp_path: Path):
    write_note(tmp_path, VALID.replace("outcome: SUPPORTED", "outcome: MAYBE"))
    finished = run(VALIDATE, str(tmp_path), "--skip-preregistration")
    assert finished.returncode == 1
    assert "MAYBE" in finished.stdout


def test_validate_returns_two_when_it_cannot_check(tmp_path: Path):
    finished = run(VALIDATE, str(tmp_path))
    assert finished.returncode == 2, "no notes/ is unrunnable, not invalid"
    assert "UNAVAILABLE" in finished.stdout


def test_validate_rejects_unresolvable_parent(tmp_path: Path):
    write_note(
        tmp_path,
        VALID.replace(
            "decision: NONE\n",
            "decision: NONE\nparents:\n  - id: ghost\n    relation: extends\n    reason: r\n",
        ),
    )
    finished = run(VALIDATE, str(tmp_path), "--skip-preregistration")
    assert finished.returncode == 1
    assert "ghost" in finished.stdout


def test_validate_requires_digest_on_external_artifacts(tmp_path: Path):
    write_note(
        tmp_path,
        VALID.replace(
            "decision: NONE\n",
            "decision: NONE\nartifacts:\n  - path: s3://b/k\n    kind: checkpoint\n    description: d\n",
        ),
    )
    finished = run(VALIDATE, str(tmp_path), "--skip-preregistration")
    assert finished.returncode == 1
    assert "digest" in finished.stdout


def test_unreadable_note_fails_rather_than_being_skipped(tmp_path: Path):
    write_note(tmp_path, VALID)
    write_note(tmp_path, "no frontmatter here\n", name="broken.md")
    finished = run(VALIDATE, str(tmp_path), "--skip-preregistration")
    assert finished.returncode == 1
    assert "broken.md" in finished.stdout


def test_find_filters_and_reports_ids(tmp_path: Path):
    write_note(tmp_path, VALID)
    write_note(tmp_path, VALID.replace("id: x-1", "id: x-2").replace("direction: d", "direction: other"), name="y.md")
    finished = run(FIND, str(tmp_path), "--direction", "other", "--ids-only")
    assert finished.returncode == 0
    assert finished.stdout.split() == ["x-2"]


def test_find_derives_children_without_an_index(tmp_path: Path):
    write_note(tmp_path, VALID)
    write_note(
        tmp_path,
        VALID.replace("id: x-1", "id: x-2").replace(
            "decision: NONE\n",
            "decision: NONE\nparents:\n  - id: x-1\n    relation: extends\n    reason: r\n",
        ),
        name="y.md",
    )
    finished = run(FIND, str(tmp_path), "--children-of", "x-1", "--ids-only")
    assert finished.stdout.split() == ["x-2"]


def test_scripts_declare_their_dependency_inline():
    """PEP 723 metadata is what lets `uv run` provision without a setup step."""
    for script in (VALIDATE, FIND):
        text = script.read_text()
        assert "# /// script" in text, f"{script.name} lacks PEP 723 metadata"
        assert 'dependencies = ["pyyaml"]' in text


def test_scripts_do_not_import_the_app():
    """Vendored means vendored; importing labcoat defeats the reason they exist."""
    for script in (VALIDATE, FIND, SCRIPTS / "_notes.py"):
        tree = ast.parse(script.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("labcoat"):
                raise AssertionError(f"{script.name} imports labcoat")
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("labcoat"), f"{script.name} imports labcoat"


def test_dependency_gate_exits_two_not_one():
    """Exit 1 from an injected command is treated as a normal result and injected;
    only >= 2 aborts the skill invocation, so the gate must never exit 1."""
    text = CHECK_DEPS.read_text()
    assert "exit 2" in text
    assert "exit 1" not in text
    assert os.access(CHECK_DEPS, os.X_OK), "gate must be executable"


def test_find_lists_directions_with_counts(tmp_path: Path):
    """`direction` is free text with a reuse convention, so authors need to see
    what already exists in order to reuse it."""
    write_note(tmp_path, VALID)
    write_note(tmp_path, VALID.replace("id: x-1", "id: x-2"), name="b.md")
    write_note(tmp_path, VALID.replace("id: x-3", "id: x-3").replace("direction: d", "direction: other"), name="c.md")
    finished = run(FIND, str(tmp_path), "--list-directions")
    assert finished.returncode == 0
    assert "direction(s) across" in finished.stdout
    assert "other" in finished.stdout


def test_validate_warns_on_a_near_duplicate_direction(tmp_path: Path):
    """A typo silently creates a one-note cluster that --direction never returns."""
    write_note(tmp_path, VALID.replace("direction: d", "direction: kernel-fusion"))
    write_note(tmp_path, VALID.replace("id: x-1", "id: x-2").replace("direction: d", "direction: kernel-fusion"), name="b.md")
    write_note(tmp_path, VALID.replace("id: x-1", "id: x-3").replace("direction: d", "direction: kernel-fussion"), name="c.md")
    finished = run(VALIDATE, str(tmp_path), "--skip-preregistration")
    assert "kernel-fussion" in finished.stdout
    assert finished.returncode == 0, "a suspected typo warns; it must not block"


def test_validate_does_not_warn_on_a_genuinely_new_direction(tmp_path: Path):
    write_note(tmp_path, VALID.replace("direction: d", "direction: kernel-fusion"))
    write_note(tmp_path, VALID.replace("id: x-1", "id: x-2").replace("direction: d", "direction: kernel-fusion"), name="b.md")
    write_note(tmp_path, VALID.replace("id: x-1", "id: x-3").replace("direction: d", "direction: numerical-stability"), name="c.md")
    finished = run(VALIDATE, str(tmp_path), "--skip-preregistration")
    assert "warning:" not in finished.stdout


# --- plugin-bundled hooks -----------------------------------------------------


def test_labcoat_hooks_are_opt_in():
    """The installed plugin must not inject or gate unrelated agent sessions."""
    import json
    import yaml

    for path in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
        manifest = json.loads((ROOT / path).read_text())
        assert "hooks" not in manifest
    skill = (ROOT / "skills/labcoat/SKILL.md").read_text()
    frontmatter = yaml.safe_load(skill.split("---", 2)[1])
    assert frontmatter["disable-model-invocation"] is True
    codex = yaml.safe_load((ROOT / "skills/labcoat/agents/openai.yaml").read_text())
    assert codex["policy"]["allow_implicit_invocation"] is False
    hooks = frontmatter["hooks"]
    assert set(hooks) == {"UserPromptSubmit", "Stop"}
    assert hooks["Stop"][0]["hooks"][0]["args"][-1] == "gate"


def test_bundled_hook_commands_point_at_files_that_exist():
    """${CLAUDE_PLUGIN_ROOT} resolves to the plugin root, so the tail of each
    command must be a real path relative to this repository."""
    import json
    import re

    spec = json.loads((ROOT / "hooks" / "labcoat-hooks.json").read_text())
    events = spec["hooks"]
    assert set(events) == {"SessionStart", "UserPromptSubmit", "Stop"}

    seen_modes = set()
    for event, entries in events.items():
        for entry in entries:
            for hook in entry["hooks"]:
                command = hook["command"]
                relative = re.search(r"\$\{CLAUDE_PLUGIN_ROOT\}/([^\"]+)", command)
                assert relative, f"{event}: command does not use CLAUDE_PLUGIN_ROOT"
                target = ROOT / relative.group(1)
                assert target.is_file(), f"{event}: {relative.group(1)} does not exist"
                seen_modes.add((event, command.rsplit("--mode ", 1)[1]))

    assert ("Stop", "gate") in seen_modes, "Stop must gate, not merely inject"
    assert ("UserPromptSubmit", "inject") in seen_modes, "mid-run guidance needs UserPromptSubmit"


def test_vendored_annotation_reader_matches_the_app(tmp_path: Path):
    """The hook reads annotations without the app installed, so the two readers
    must agree on what counts as open."""
    from labcoat import annotations as app_annotations

    directory = tmp_path / "notes" / "annotations"
    directory.mkdir(parents=True)
    (directory / "x-1.jsonl").write_text(
        '{"id":"a","at":"t","body":"one","scope":""}\n'
        '{"id":"b","at":"t","body":"two","scope":"protocol"}\n'
    )
    (directory / "x-1.replies.jsonl").write_text(
        '{"annotation_id":"a","at":"t","action":"declined","body":""}\n'
    )

    app = app_annotations.read_experiment(tmp_path, "x-1")
    vendored = _notes.read_annotations(tmp_path)

    assert [a.id for a in app.open] == [r["id"] for r in vendored[0]["open"]]
    assert app.blocks_completion is bool(vendored[0]["open"] or vendored[0]["malformed"])


def test_vendored_annotation_reader_reports_malformed_like_the_app(tmp_path: Path):
    from labcoat import annotations as app_annotations

    directory = tmp_path / "notes" / "annotations"
    directory.mkdir(parents=True)
    (directory / "x-1.jsonl").write_text('{"id":"ok","body":"real"}\n{"id":"bad", TRUNC\n')

    app = app_annotations.read_experiment(tmp_path, "x-1")
    vendored = _notes.read_annotations(tmp_path)
    assert len(app.malformed) == len(vendored[0]["malformed"]) == 1
    assert app.blocks_completion and vendored[0]["malformed"]


def test_hook_does_not_shell_out_to_the_labcoat_cli():
    """Shelling out would depend on an install the plugin never provides, and
    would pick whatever `labcoat` is first on PATH -- including a dangling shim."""
    source = (SCRIPTS / "labcoat-stop-hook.py").read_text()
    assert '"annotations"' not in source, "hook must not invoke the CLI's annotations command"
    assert "LABCOAT_BIN" not in source, "no CLI to select any more"
    assert "_notes.read_annotations" in source


# --- release consistency ------------------------------------------------------


VERSION_SOURCES = {
    ".claude-plugin/plugin.json": r'"version":\s*"([^"]+)"',
    ".codex-plugin/plugin.json": r'"version":\s*"([^"]+)"',
    "desktop/src-tauri/Cargo.toml": r'^version\s*=\s*"([^"]+)"',
    "desktop/src-tauri/tauri.conf.json": r'"version":\s*"([^"]+)"',
    "pyproject.toml": r'^version\s*=\s*"([^"]+)"',
    "src/labcoat/app.py": r'version="([^"]+)"',
    # The lock files carry the version too, and nothing regenerates them on a
    # version-only bump -- they sat three releases behind before this line.
    "uv.lock": r'^name = "labcoat"\nversion = "([^"]+)"',
    "desktop/src-tauri/Cargo.lock": r'^name = "labcoat-desktop"\nversion = "([^"]+)"',
}


def test_every_version_string_agrees():
    """Versions are kept in lockstep on purpose: the desktop app bundles the
    Python package and the plugin ships the skill documenting both, so they share
    code and release together. Lockstep was a habit maintained by hand across eight
    package and lock files; this makes it an invariant.
    """
    import re

    found = {}
    for relative, pattern in VERSION_SOURCES.items():
        text = (ROOT / relative).read_text()
        match = re.search(pattern, text, re.MULTILINE)
        assert match, f"no version found in {relative}"
        found[relative] = match.group(1)

    distinct = set(found.values())
    assert len(distinct) == 1, f"version strings disagree: {found}"


def test_vendored_and_application_readers_agree_on_malformed_annotations(tmp_path):
    """The hook is the half that enforces the rule, and it silently dropped a
    record with no usable id -- filtered out of `open`, reported nowhere -- while
    the application flagged it. Same input, same verdict."""
    from labcoat import annotations as application

    path = application.annotation_path(tmp_path, "x-1")
    path.parent.mkdir(parents=True)
    path.write_text(
        '{"id":"good","at":"","body":"keep me"}\n'
        "\n"
        '{"at":"","body":"no id"}\n'
        "{ truncated\n"
    )

    theirs = _notes.read_annotations(tmp_path)[0]
    ours = application.read_experiment(tmp_path, "x-1")

    # Which line carries which defect, not the order the two passes found them.
    theirs_found = sorted((m["line"], m["reason"]) for m in theirs["malformed"])
    ours_found = sorted((m.line, m.reason) for m in ours.malformed)
    assert theirs_found == ours_found
    assert [line for line, _ in ours_found] == [3, 4], "line numbers must index the file"
    assert ours_found[0][1] == "missing id"
    assert ours_found[1][1].startswith("invalid JSON")
    assert [r["id"] for r in theirs["open"]] == [a.id for a in ours.open] == ["good"]
