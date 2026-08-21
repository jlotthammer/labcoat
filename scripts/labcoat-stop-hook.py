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
the Labcoat app closed. It shells out to `labcoat annotations` so the record
format has exactly one implementation.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

BANNER = "LABCOAT HUMAN ANNOTATIONS - outstanding"
UNAVAILABLE = "LABCOAT ANNOTATION CHECK UNAVAILABLE"


def repository_root() -> Path:
    # Claude Code exports the project directory to hooks; cwd is the fallback.
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())


def find_executable() -> str | None:
    """Locate a labcoat CLI.

    LABCOAT_BIN wins, because PATH resolution is genuinely ambiguous: an active
    virtualenv holding an older labcoat shadows a newer user-level install, and
    an older CLI cannot answer this query at all.
    """
    override = os.environ.get("LABCOAT_BIN")
    if override:
        return override if Path(override).is_file() else None
    return shutil.which("labcoat")


def query(root: Path) -> tuple[str | None, str]:
    """Return (rendered outstanding text, problem). Exactly one is meaningful.

    Uses the CLI's own text rendering rather than re-deriving it from JSON, so
    there is one renderer for outstanding guidance instead of two that can drift.
    Exit status carries the answer: 0 nothing outstanding, 1 something is, and
    anything else means the query itself failed.
    """
    executable = find_executable()
    if executable is None:
        return None, (
            "no labcoat executable found (checked LABCOAT_BIN, then PATH); "
            "set LABCOAT_BIN to the CLI you want the hook to use"
        )
    try:
        finished = subprocess.run(
            [executable, "annotations", str(root), "--format", "text", "--open"],
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"could not run `labcoat annotations`: {exc}"

    detail = (finished.stderr or finished.stdout or "").strip()
    if finished.returncode == 0:
        return "", ""
    if finished.returncode == 1:
        body = finished.stdout.strip()
        if body:
            return body, ""
        # Exit 1 with nothing to show is not the blocking signal; something else
        # went wrong and reporting "no annotations" would be a silent loss.
        return None, f"`labcoat annotations` reported outstanding work but printed nothing: {detail}"
    if "invalid choice: 'annotations'" in detail:
        return None, (
            f"{executable} is too old to report annotations; set LABCOAT_BIN to a "
            "current install (an active virtualenv often shadows the newer one)"
        )
    return None, f"`labcoat annotations` failed: {detail or finished.returncode}"


def validate_notes(root: Path) -> tuple[int, str]:
    """Run the vendored validator on notes this worker owns.

    Ownership follows worktree isolation, which the orchestration model already
    guarantees: whatever ACTIVE notes are modified in this working tree are ours.

    Honours the scripts' exit-code contract -- 0 valid, 1 invalid, 2 unrunnable --
    so an unrunnable check warns instead of blocking, while an actually invalid
    note blocks.
    """
    script = Path(__file__).resolve().parent.parent / "skills" / "labcoat" / "scripts" / "validate.py"
    if not script.is_file():
        return 2, f"validator not found at {script}"
    runner = [shutil.which("uv"), "run", "--quiet", str(script)] if shutil.which("uv") else [
        sys.executable, str(script)
    ]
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
        "Human annotations could not be checked, so absence of annotations is not "
        "meaningful right now. Report this to the user."
    )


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
    print("\n\n".join(blockers), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
