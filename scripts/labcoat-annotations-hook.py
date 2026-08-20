#!/usr/bin/env python3
"""Claude Code hook: surface human annotations and block completion on unanswered ones.

Two modes:

  --mode inject   print outstanding annotations so they enter the agent's context
  --mode gate     refuse turn completion while annotations are unanswered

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
    if body is None:
        # Fail loud but open: a wedged session with no explanation is worse than
        # a missed check, and the notice lands in context either way.
        print(unavailable_notice(problem))
        return 0

    if not body:
        return 0

    if args.mode == "inject":
        print(f"{BANNER}:\n{body}\n")
        print(
            "Human guidance takes precedence over your current plan. Answer each "
            "annotation by appending a reply to "
            "notes/annotations/<experiment-id>.replies.jsonl with action applied, "
            "declined, or acknowledged. Declining is allowed; ignoring is not. "
            "Fold material guidance into the experiment note, citing the annotation id."
        )
        return 0

    # gate: exit 2 is the blocking convention, with stderr fed back to the agent.
    print(
        f"{BANNER} - cannot finish while these are unanswered:\n{body}\n\n"
        "Append a reply to notes/annotations/<experiment-id>.replies.jsonl with "
        "action applied, declined, or acknowledged for each id above. Unreadable "
        "lines must be reported to the user, not skipped.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
