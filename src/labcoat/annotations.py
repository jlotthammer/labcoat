"""Human-in-the-loop annotations on experiments.

Two append-only JSONL files per experiment, one writer each:

    notes/annotations/<experiment-id>.jsonl          human-owned
    notes/annotations/<experiment-id>.replies.jsonl  agent-owned

This mirrors Labcoat's existing one-writer-per-note rule rather than introducing
a second concurrency model. The agent never writes the human's file and the
human never writes the agent's, so neither can clobber the other.

"Open" is always derived (annotation ids minus replied ids), never stored: a
mutable status field would be a second authoritative state with its own
invalidation obligation.

This module deliberately imports nothing from the rest of Labcoat. It is read on
every agent turn by a hook, and loading the note store would parse every note in
the repository just to look at one directory.
"""

from __future__ import annotations

import json
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ANNOTATIONS_DIR = "annotations"
REPLY_SUFFIX = ".replies.jsonl"
ANNOTATION_SUFFIX = ".jsonl"

#: What an agent may do with an annotation. ``declined`` is the escape hatch:
#: it resolves an annotation without pretending it was applied.
ACTIONS = ("applied", "declined", "acknowledged")

#: Experiment ids appear in file paths, so they are constrained rather than
#: trusted. Matches the schema's date-hex and legacy date-integer forms without
#: hard-coding either.
_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class AnnotationError(Exception):
    """Invalid annotation input. Not raised for absent or malformed files."""


@dataclass(frozen=True)
class Annotation:
    id: str
    at: str
    body: str
    scope: str = ""

    def as_record(self) -> dict[str, str]:
        return {"id": self.id, "at": self.at, "body": self.body, "scope": self.scope}


@dataclass(frozen=True)
class Reply:
    annotation_id: str
    at: str
    action: str
    body: str = ""

    def as_record(self) -> dict[str, str]:
        return {
            "annotation_id": self.annotation_id,
            "at": self.at,
            "action": self.action,
            "body": self.body,
        }


@dataclass(frozen=True)
class Malformed:
    """A line that could not be read. Surfaced, never silently dropped."""

    path: str
    line: int
    reason: str


@dataclass(frozen=True)
class ExperimentAnnotations:
    experiment_id: str
    annotations: tuple[Annotation, ...] = ()
    replies: tuple[Reply, ...] = ()
    malformed: tuple[Malformed, ...] = ()

    @property
    def replied_ids(self) -> frozenset[str]:
        return frozenset(reply.annotation_id for reply in self.replies)

    @property
    def open(self) -> tuple[Annotation, ...]:
        replied = self.replied_ids
        return tuple(a for a in self.annotations if a.id not in replied)

    @property
    def resolved(self) -> tuple[Annotation, ...]:
        replied = self.replied_ids
        return tuple(a for a in self.annotations if a.id in replied)

    def replies_for(self, annotation_id: str) -> tuple[Reply, ...]:
        return tuple(r for r in self.replies if r.annotation_id == annotation_id)

    @property
    def orphan_reply_ids(self) -> tuple[str, ...]:
        """Replies referencing no known annotation.

        Reported for integrity but never blocking: a reply cannot lose human
        input, and a legitimate ordering race resolves itself once the
        annotation lands.
        """
        known = {a.id for a in self.annotations}
        return tuple(sorted({r.annotation_id for r in self.replies} - known))

    def as_payload(self) -> dict:
        """The single wire shape, shared by the CLI and the HTTP API.

        Both consumers previously built this dict independently, which is two
        representations of one contract and free to drift.
        """
        return {
            "experiment_id": self.experiment_id,
            "open": [a.as_record() for a in self.open],
            "resolved": [
                {**a.as_record(), "replies": [r.as_record() for r in self.replies_for(a.id)]}
                for a in self.resolved
            ],
            "malformed": [vars(m) for m in self.malformed],
            "orphan_reply_ids": list(self.orphan_reply_ids),
            "blocks_completion": self.blocks_completion,
        }

    @property
    def blocks_completion(self) -> bool:
        """Unanswered human input, or input we could not read at all."""
        return bool(self.open) or bool(self.malformed)


def validate_experiment_id(experiment_id: str) -> str:
    if not _SAFE_ID.match(experiment_id or ""):
        raise AnnotationError(f"unsafe experiment id: {experiment_id!r}")
    return experiment_id


def new_annotation_id() -> str:
    """Collision-resistant, matching the convention in new-experiment-id.py."""
    return secrets.token_hex(4)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def annotations_dir(repository_root: Path | str) -> Path:
    return Path(repository_root) / "notes" / ANNOTATIONS_DIR


def annotation_path(repository_root: Path | str, experiment_id: str) -> Path:
    validate_experiment_id(experiment_id)
    return annotations_dir(repository_root) / f"{experiment_id}{ANNOTATION_SUFFIX}"


def reply_path(repository_root: Path | str, experiment_id: str) -> Path:
    validate_experiment_id(experiment_id)
    return annotations_dir(repository_root) / f"{experiment_id}{REPLY_SUFFIX}"


def _read_lines(path: Path, root: Path) -> tuple[list[tuple[int, dict]], list[Malformed]]:
    """Parse a JSONL file, collecting unreadable lines rather than skipping them.

    Each record carries the line it came from. Callers report defects against it,
    and a number that counts surviving records instead of file lines points the
    reader at the wrong line -- losing human input quietly is the exact failure
    this module exists to prevent.
    """
    if not path.is_file():
        return [], []
    records: list[tuple[int, dict]] = []
    malformed: list[Malformed] = []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [], [Malformed(_relative(path, root), 0, f"unreadable: {exc}")]
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            malformed.append(Malformed(_relative(path, root), number, f"invalid JSON: {exc.msg}"))
            continue
        if not isinstance(record, dict):
            malformed.append(Malformed(_relative(path, root), number, "expected a JSON object"))
            continue
        records.append((number, record))
    return records, malformed


def _relative(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def read_experiment(repository_root: Path | str, experiment_id: str) -> ExperimentAnnotations:
    root = Path(repository_root)
    validate_experiment_id(experiment_id)
    malformed: list[Malformed] = []

    raw, bad = _read_lines(annotation_path(root, experiment_id), root)
    malformed.extend(bad)
    annotations: list[Annotation] = []
    for number, record in raw:
        identifier = record.get("id")
        if not isinstance(identifier, str) or not identifier:
            malformed.append(
                Malformed(_relative(annotation_path(root, experiment_id), root), number, "missing id")
            )
            continue
        annotations.append(
            Annotation(
                id=identifier,
                at=str(record.get("at", "")),
                body=str(record.get("body", "")),
                scope=str(record.get("scope", "")),
            )
        )

    raw_replies, bad = _read_lines(reply_path(root, experiment_id), root)
    malformed.extend(bad)
    replies: list[Reply] = []
    for number, record in raw_replies:
        target = record.get("annotation_id")
        if not isinstance(target, str) or not target:
            malformed.append(
                Malformed(_relative(reply_path(root, experiment_id), root), number, "missing annotation_id")
            )
            continue
        replies.append(
            Reply(
                annotation_id=target,
                at=str(record.get("at", "")),
                action=str(record.get("action", "")),
                body=str(record.get("body", "")),
            )
        )

    return ExperimentAnnotations(
        experiment_id=experiment_id,
        annotations=tuple(annotations),
        replies=tuple(replies),
        malformed=tuple(malformed),
    )


def experiment_ids(repository_root: Path | str) -> tuple[str, ...]:
    """Experiment ids that have an annotation or reply file. Absent dir is normal."""
    directory = annotations_dir(repository_root)
    if not directory.is_dir():
        return ()
    found: set[str] = set()
    for path in directory.iterdir():
        if not path.is_file():
            continue
        if path.name.endswith(REPLY_SUFFIX):
            found.add(path.name[: -len(REPLY_SUFFIX)])
        elif path.name.endswith(ANNOTATION_SUFFIX):
            found.add(path.name[: -len(ANNOTATION_SUFFIX)])
    return tuple(sorted(identifier for identifier in found if _SAFE_ID.match(identifier)))


def read_all(repository_root: Path | str) -> tuple[ExperimentAnnotations, ...]:
    return tuple(
        read_experiment(repository_root, identifier)
        for identifier in experiment_ids(repository_root)
    )


def _append(path: Path, record: dict[str, str]) -> None:
    # One line, one write() call: atomic enough on a local filesystem at these
    # record sizes, and both writers own distinct files so they never contend.
    # ponytail: single-write append, add an flock if remote filesystems matter.
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)


def append_annotation(
    repository_root: Path | str,
    experiment_id: str,
    body: str,
    scope: str = "",
) -> Annotation:
    if not body or not body.strip():
        raise AnnotationError("annotation body must not be empty")
    annotation = Annotation(
        id=new_annotation_id(), at=utc_now(), body=body.strip(), scope=scope.strip()
    )
    _append(annotation_path(repository_root, experiment_id), annotation.as_record())
    return annotation


def append_reply(
    repository_root: Path | str,
    experiment_id: str,
    annotation_id: str,
    action: str,
    body: str = "",
) -> Reply:
    if action not in ACTIONS:
        raise AnnotationError(f"action must be one of {', '.join(ACTIONS)}; got {action!r}")
    if not annotation_id:
        raise AnnotationError("annotation_id is required")
    reply = Reply(
        annotation_id=annotation_id, at=utc_now(), action=action, body=body.strip()
    )
    _append(reply_path(repository_root, experiment_id), reply.as_record())
    return reply


def render_text(items: tuple[ExperimentAnnotations, ...]) -> str:
    """Human/agent-readable rendering of everything still outstanding."""
    lines: list[str] = []
    for entry in items:
        if not entry.blocks_completion:
            continue
        lines.append(f"Experiment {entry.experiment_id}:")
        for annotation in entry.open:
            scope = f" [{annotation.scope}]" if annotation.scope else ""
            lines.append(f"  - ({annotation.id}){scope} {annotation.body}")
        for bad in entry.malformed:
            lines.append(f"  ! UNREADABLE {bad.path}:{bad.line} — {bad.reason}")
        if entry.orphan_reply_ids:
            lines.append(f"  ? replies to unknown annotations: {', '.join(entry.orphan_reply_ids)}")
    return "\n".join(lines)
