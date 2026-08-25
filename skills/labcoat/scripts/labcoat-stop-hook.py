#!/usr/bin/env python3
"""Claude Code hook: enforce the checks that would otherwise be prose.

Two modes:

  --mode inject   print outstanding annotations so they enter the agent's context
  --mode gate     refuse turn completion while the record is unfinished

`gate` answers one question -- may this turn end? -- with two predicates:
unanswered human annotations, and a note that fails validation. Both existed as
rules before this hook; only the first was ever enforced, which is precisely the
asymmetry this closes.

Install `inject` on `SessionStart` and `UserPromptSubmit`, and `gate` on `Stop`.
`UserPromptSubmit` is the one that matters most: it is what makes an annotation
written mid-run land at the next turn boundary.

Stdlib only, and it never talks to the HTTP API -- the guarantee has to hold with
the Labcoat app closed. Annotations are read by the vendored
sibling module rather than an installed CLI, so the hook works wherever the
plugin is installed.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _notes  # noqa: E402  vendored sibling, never the installed application

BANNER = "LABCOAT HUMAN ANNOTATIONS - outstanding"
UNAVAILABLE = "LABCOAT CHECK UNAVAILABLE"


def repository_root() -> Path:
    # Claude Code exports the project directory to hooks; cwd is the fallback.
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())


def describe(entries: list[dict]) -> str:
    lines: list[str] = []
    for entry in entries:
        lines.append(f"Experiment {entry['experiment_id']}:")
        for annotation in entry.get("open", []):
            scope = f" [{annotation['scope']}]" if annotation.get("scope") else ""
            lines.append(f"  ({annotation.get('id')}){scope} {annotation.get('body', '')}")
        for bad in entry.get("malformed", []):
            lines.append(f"  ! UNREADABLE {bad['path']} line {bad['line']}: {bad['reason']}")
    return "\n".join(lines)


def query(root: Path) -> tuple[str | None, str]:
    """Return (rendered outstanding text, problem). Exactly one is meaningful.

    Reads the annotation files directly through the vendored reader. It used to
    shell out to `labcoat annotations`, which meant the hook depended on an
    application install the plugin does not provide -- and picked whatever
    `labcoat` happened to be first on PATH, including a dangling console script
    left behind by an uninstalled package.
    """
    try:
        entries = _notes.read_annotations(root)
    except Exception as exc:  # noqa: BLE001 - a hook must not raise into the harness
        return None, f"could not read annotations: {exc}"
    return describe(entries) if entries else "", ""


def validate_notes(root: Path) -> tuple[int, str]:
    """Run the vendored validator on notes this worker owns.

    Ownership follows worktree isolation, which the orchestration model already
    guarantees: whatever notes are modified in this working tree are ours.

    Honours the scripts' exit-code contract -- 0 valid, 1 invalid, 2 unrunnable --
    so an unrunnable check warns instead of blocking, while an actually invalid
    note blocks. Prefers `uv run`, which resolves the validator's one dependency
    automatically; falls back to the current interpreter, which works when PyYAML
    is already present.
    """
    script = Path(__file__).resolve().parent / "validate.py"
    if not script.is_file():
        return 2, f"validator not found at {script}"
    uv = shutil.which("uv")
    runner = [uv, "run", "--quiet", str(script)] if uv else [sys.executable, str(script)]
    try:
        finished = subprocess.run(
            [*runner, str(root), "--active-only"],
            capture_output=True,
            text=True,
            timeout=90,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return 2, f"could not run the validator: {exc}"
    return finished.returncode, (finished.stdout or finished.stderr).strip()


def unavailable_notice(problem: str) -> str:
    # Printed to stdout deliberately: stdout reaches the agent's context, so a
    # broken check is visible instead of silently losing the guarantee.
    return (
        f"{UNAVAILABLE}: {problem}.\n"
        "A check could not run, so its silence is not evidence of anything. "
        "Report this to the user."
    )


def already_blocked_this_turn() -> bool:
    """True when this Stop hook is the reason the agent is still running.

    Claude Code sets `stop_hook_active` for exactly this purpose. Blocking once
    puts the problem in the agent's context, which is the entire guarantee;
    blocking again on something it cannot resolve wedges the session, and a
    wedged session makes disabling the plugin the rational response -- trading a
    gate that sometimes nags for no gate at all.

    Read only in gate mode: `inject` runs on paths where stdin belongs to
    someone else (a `curl | bash` installer, a terminal).
    """
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return False
        return bool(json.loads(sys.stdin.read() or "{}").get("stop_hook_active"))
    except (ValueError, OSError):
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="labcoat-annotations-hook")
    parser.add_argument("--mode", choices=("inject", "gate"), required=True)
    args = parser.parse_args(argv)

    root = repository_root()
    if not (root / "notes").is_dir():
        return 0  # Not a Labcoat repository; nothing to say.

    body, problem = query(root)
    annotation_notice = None
    if body is None:
        # Fail loud but open: a wedged session with no explanation is worse than
        # a missed check, and the notice lands in context either way.
        annotation_notice = unavailable_notice(problem)
        body = ""

    if args.mode == "inject":
        if annotation_notice:
            print(annotation_notice)
        if body:
            print(f"{BANNER}:\n{body}\n")
            print(
                "Human guidance takes precedence over your current plan. Answer each "
                "annotation by appending a reply to "
                "notes/annotations/<experiment-id>.replies.jsonl with action applied, "
                "declined, or acknowledged. Declining is allowed; ignoring is not. "
                "Fold material guidance into the experiment note, citing the annotation id."
            )
        return 0

    # gate: block on either unanswered guidance or an invalid note.
    blockers: list[str] = []
    notices: list[str] = []
    if annotation_notice:
        notices.append(annotation_notice)
    if body:
        blockers.append(
            f"{BANNER} - unanswered human guidance:\n{body}\n\n"
            "Append a reply to notes/annotations/<experiment-id>.replies.jsonl with "
            "action applied, declined, or acknowledged for each id above. Unreadable "
            "lines must be reported to the user, not skipped."
        )

    code, report = validate_notes(root)
    if code == 1:
        blockers.append(f"LABCOAT NOTE VALIDATION FAILED:\n{report}")
    elif code != 0:
        notices.append(unavailable_notice(f"note validation could not run - {report}"))

    for notice in notices:
        print(notice)
    if not blockers:
        return 0

    if already_blocked_this_turn():
        # Said once already. Repeat it to stdout so it stays in context, but let
        # the turn end: whatever it is, this agent could not clear it.
        print(
            "\n\n".join(blockers)
            + "\n\nStill outstanding after a previous block. Allowing the turn to "
            "end so the session is not wedged -- report this to the user."
        )
        return 0

    print("\n\n".join(blockers), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
