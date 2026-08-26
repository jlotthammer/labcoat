"""Shared frontmatter reader for the vendored Labcoat scripts.

`find.py` and `validate.py` both need one thing: a real parse of note
frontmatter, including nested blocks like `parents`. This module is that parse,
once, so the two entry points cannot disagree about what a note says.

Deliberately independent of the `labcoat` package. The whole reason these
scripts are vendored with the skill is that a worker cannot be assumed to have
the app installed, so importing from it would defeat the purpose.

The vocabularies below mirror `src/labcoat/models.py`. That duplication is
intentional and mechanically checked -- see `tests/test_vendored_scripts.py`,
which fails if the two ever drift.
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Exit-code contract, shared by every vendored entry point so a caller can tell
# "invalid" from "could not check" without parsing output:
#   0 = checked, valid
#   1 = checked, invalid  -> a caller should block
#   2 = could not check   -> a caller should warn, not block
EXIT_OK = 0
EXIT_INVALID = 1
EXIT_UNAVAILABLE = 2

STATES = ("ACTIVE", "COMPLETE", "ABANDONED")
CLASSES = ("EXPLORATORY", "CONFIRMATORY", "REPRODUCTION")
OUTCOMES = ("SUPPORTED", "REJECTED", "INCONCLUSIVE", "BLOCKED")
DECISIONS = ("KEEP", "REVERT", "PARTIAL", "NONE")
RELATIONS = (
    "motivated-by",
    "follow-up-to",
    "confirms",
    "challenges",
    "reproduces",
    "extends",
    "compares-with",
    "resolves",
)
ROLES = (
    "implementation",
    "correctness",
    "benchmark",
    "harness",
    "config",
    "analysis",
    "interface",
)
PREREGISTERED_CLASSES = frozenset({"CONFIRMATORY", "REPRODUCTION"})

EXECUTED_EVIDENCE_KINDS = frozenset(
    {"results", "log", "profile", "trace", "checkpoint", "generated-data"}
)

# Mirrors models._URI_SCHEME. Anchored on purpose: a substring test for "://"
# accepts a filename that merely contains it, and a naive split("/")[0] check
# misses "s3://b/k" entirely because the first segment is "s3:".
_URI_SCHEME = re.compile(r"^(?P<scheme>[a-z][a-z0-9+.\-]*)://", re.IGNORECASE)


def is_uri(path: str) -> bool:
    """True when `path` is a URI reference rather than a repository-relative path."""
    return _URI_SCHEME.match(path) is not None


class Unavailable(Exception):
    """The check could not run. Distinct from the check failing."""


def require_yaml():
    """Import PyYAML, or explain precisely how to fix it.

    Two failure modes need different fixes, so they get different messages: a
    missing dependency is not the same problem as no network to fetch it.
    """
    try:
        import yaml  # noqa: PLC0415
    except ModuleNotFoundError as exc:
        raise Unavailable(
            "PyYAML is required to read note frontmatter.\n"
            "  With uv (resolves automatically, cached after first run):\n"
            "    uv run <script>\n"
            "  Without uv:\n"
            "    python3 -m pip install pyyaml\n"
            "  Offline with no cached wheel: install PyYAML from your package "
            "manager, or run these scripts on a machine that has it."
        ) from exc
    return yaml


@dataclass
class Note:
    path: Path
    relative: str
    frontmatter: dict
    sections: dict[str, str]

    @property
    def id(self) -> str:
        return str(self.frontmatter.get("id", ""))

    @property
    def state(self) -> str:
        return str(self.frontmatter.get("state", ""))

    @property
    def outcome(self) -> str:
        return str(self.frontmatter.get("outcome") or "")

    @property
    def decision(self) -> str:
        return str(self.frontmatter.get("decision") or "")

    @property
    def direction(self) -> str:
        return str(self.frontmatter.get("direction", ""))

    @property
    def headline(self) -> str:
        return str(self.frontmatter.get("headline", ""))

    @property
    def parent_ids(self) -> list[str]:
        parents = self.frontmatter.get("parents") or []
        if not isinstance(parents, list):
            return []
        return [str(p.get("id")) for p in parents if isinstance(p, dict) and p.get("id")]

    def searchable(self) -> str:
        """The same surface the browser search covers, so results match expectation."""
        parts = [
            self.id,
            self.headline,
            self.direction,
            str(self.frontmatter.get("domain", "")),
            " ".join(str(t) for t in (self.frontmatter.get("tags") or [])),
            " ".join(
                f"{r.get('path', '')} {r.get('symbol') or ''}"
                for r in (self.frontmatter.get("code_refs") or [])
                if isinstance(r, dict)
            ),
            " ".join(self.sections.values()),
        ]
        return " ".join(parts).lower()


@dataclass
class Corpus:
    notes: list[Note] = field(default_factory=list)
    unreadable: list[tuple[str, str]] = field(default_factory=list)

    @property
    def by_id(self) -> dict[str, Note]:
        return {n.id: n for n in self.notes if n.id}

    def children_of(self, experiment_id: str) -> list[Note]:
        """The reverse of `parents`. Derived on demand -- no index to go stale."""
        return [n for n in self.notes if experiment_id in n.parent_ids]


def _split_sections(body: str) -> dict[str, str]:
    sections: dict[str, str] = {}
    current: str | None = None
    buffer: list[str] = []
    for line in body.splitlines():
        if line.startswith("## "):
            if current is not None:
                sections[current] = "\n".join(buffer).strip()
            current = line[3:].strip()
            buffer = []
        elif current is not None:
            buffer.append(line)
    if current is not None:
        sections[current] = "\n".join(buffer).strip()
    return sections


def load(repository_root: Path | str) -> Corpus:
    """Read every note under notes/, skipping README and artifacts/.

    Mirrors the app's discovery rule (`notes/**/*.md`) so the two see the same
    corpus. Unreadable notes are collected, never skipped silently.
    """
    yaml = require_yaml()
    root = Path(repository_root).resolve()
    notes_root = root / "notes"
    if not notes_root.is_dir():
        raise Unavailable(f"{root}: no notes/ directory")

    corpus = Corpus()
    for path in sorted(notes_root.glob("**/*.md")):
        if path.name == "README.md" or "artifacts" in path.parts:
            continue
        relative = str(path.relative_to(root))
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            corpus.unreadable.append((relative, f"unreadable: {exc}"))
            continue
        if not text.startswith("---"):
            corpus.unreadable.append((relative, "missing YAML frontmatter"))
            continue
        parts = text.split("---", 2)
        if len(parts) < 3:
            corpus.unreadable.append((relative, "unterminated frontmatter"))
            continue
        try:
            frontmatter = yaml.safe_load(parts[1])
        except yaml.YAMLError as exc:
            corpus.unreadable.append((relative, f"invalid YAML: {exc}"))
            continue
        if not isinstance(frontmatter, dict):
            corpus.unreadable.append((relative, "frontmatter is not a mapping"))
            continue
        corpus.notes.append(
            Note(
                path=path,
                relative=relative,
                frontmatter=frontmatter,
                sections=_split_sections(parts[2]),
            )
        )
    return corpus


# --- annotations --------------------------------------------------------------
#
# Mirrors src/labcoat/annotations.py. Vendored for the same reason the rest of
# this module is: the hook that reads annotations every turn cannot assume the
# labcoat application is installed. Needs only json, so no dependency at all.

ANNOTATION_SUFFIX = ".jsonl"
REPLY_SUFFIX = ".replies.jsonl"


def annotations_dir(repository_root: Path | str) -> Path:
    return Path(repository_root) / "notes" / "annotations"


def _relative(path: Path, root: Path) -> str:
    """Repo-relative when possible, absolute otherwise, for readable messages."""
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def _read_jsonl(path: Path, root: Path) -> tuple[list[tuple[int, dict]], list[dict]]:
    if not path.is_file():
        return [], []
    records: list[dict] = []
    malformed: list[dict] = []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [], [{"path": _relative(path, root), "line": 0, "reason": f"unreadable: {exc}"}]
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            malformed.append({"path": _relative(path, root), "line": number, "reason": f"invalid JSON: {exc.msg}"})
            continue
        if not isinstance(record, dict):
            malformed.append({"path": _relative(path, root), "line": number, "reason": "expected a JSON object"})
            continue
        records.append((number, record))
    return records, malformed


def read_annotations(repository_root: Path | str) -> list[dict]:
    """Outstanding annotations per experiment, newest-last.

    "Open" is derived (annotation ids minus replied ids), never stored, matching
    the application. Unreadable lines are reported, never skipped: a line that
    cannot be parsed may be the most important instruction given.
    """
    root = Path(repository_root)
    directory = annotations_dir(root)
    if not directory.is_dir():
        return []

    experiments: set[str] = set()
    for path in directory.iterdir():
        if not path.is_file():
            continue
        if path.name.endswith(REPLY_SUFFIX):
            experiments.add(path.name[: -len(REPLY_SUFFIX)])
        elif path.name.endswith(ANNOTATION_SUFFIX):
            experiments.add(path.name[: -len(ANNOTATION_SUFFIX)])

    result = []
    for experiment_id in sorted(e for e in experiments if _SAFE_ANNOTATION_ID.match(e)):
        raw, malformed = _read_jsonl(directory / f"{experiment_id}{ANNOTATION_SUFFIX}", root)
        replies, bad = _read_jsonl(directory / f"{experiment_id}{REPLY_SUFFIX}", root)
        malformed += bad
        replied = {
            str(r.get("annotation_id")) for _, r in replies if r.get("annotation_id")
        }
        # A record with no usable id was being filtered out here and reported
        # nowhere, so the hook -- the half that actually enforces the rule --
        # silently dropped guidance the app flags as malformed.
        annotation_file = directory / f"{experiment_id}{ANNOTATION_SUFFIX}"
        open_items = []
        for number, record in raw:
            identifier = record.get("id")
            if not isinstance(identifier, str) or not identifier:
                malformed.append(
                    {
                        "path": _relative(annotation_file, root),
                        "line": number,
                        "reason": "missing id",
                    }
                )
                continue
            if identifier not in replied:
                open_items.append(record)
        if open_items or malformed:
            result.append(
                {
                    "experiment_id": experiment_id,
                    "open": open_items,
                    "malformed": malformed,
                }
            )
    return result


_SAFE_ANNOTATION_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def fail_unavailable(message: str) -> int:
    """Report an unrunnable check on stdout and return the warn code.

    stdout because that is what reaches an agent's context; a check that fails
    where nobody can see it is worse than one that fails loudly.
    """
    print(f"LABCOAT CHECK UNAVAILABLE: {message}")
    return EXIT_UNAVAILABLE
