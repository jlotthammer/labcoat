from __future__ import annotations

import re
from pathlib import Path

import yaml
from pydantic import ValidationError

from .models import ExperimentNote


class NoteParseError(ValueError):
    pass


_FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", re.DOTALL)
_SECTION = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)


def _extract_sections(body: str) -> dict[str, str]:
    matches = list(_SECTION.finditer(body))
    sections: dict[str, str] = {}
    for i, match in enumerate(matches):
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        sections[match.group(1).strip()] = body[start:end].strip()
    return sections


def parse_note(path: Path, repository_root: Path | None = None) -> ExperimentNote:
    text = path.read_text(encoding="utf-8")
    match = _FRONTMATTER.match(text)
    if not match:
        raise NoteParseError(f"{path}: missing Labcoat YAML frontmatter")

    raw_frontmatter, body = match.groups()
    try:
        metadata = yaml.safe_load(raw_frontmatter)
    except yaml.YAMLError as exc:
        raise NoteParseError(f"{path}: invalid YAML frontmatter: {exc}") from exc

    if not isinstance(metadata, dict):
        raise NoteParseError(f"{path}: frontmatter must be a mapping")

    if "schema_version" not in metadata:
        raise NoteParseError(f"{path}: frontmatter missing schema_version")

    # `status` was renamed to `outcome`. Pydantic drops unknown keys, so a note
    # written before the rename would otherwise fail as "requires outcome",
    # which reads as a malformed note rather than a version mismatch. The
    # inverse skew -- a current note against an older labcoat -- produces
    # "requires status" from that older validator, so name both directions.
    if "status" in metadata and "outcome" not in metadata:
        raise NoteParseError(
            f"{path}: frontmatter uses `status:`, which was renamed to `outcome:`. "
            "Either rename the field in this note, or you are reading current notes "
            "with an older labcoat -- reinstall it: uv tool install --force "
            "git+https://github.com/jlotthammer/labcoat (uv tool upgrade is a no-op "
            "for a git-installed tool). "
            "An older labcoat reports the mirror image of this as "
            "'requires status'."
        )

    # PyYAML resolves ISO dates to datetime.date; normalize the public model to strings.
    if hasattr(metadata.get("date"), "isoformat"):
        metadata["date"] = metadata["date"].isoformat()

    root = repository_root or path.parent
    try:
        relative_path = path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        relative_path = path.as_posix()

    metadata["body"] = body.strip()
    metadata["sections"] = _extract_sections(body)
    metadata["note_path"] = relative_path

    try:
        return ExperimentNote.model_validate(metadata)
    except ValidationError as exc:
        messages = "; ".join(
            f"{'.'.join(str(part) for part in err['loc'])}: {err['msg']}"
            for err in exc.errors()
        )
        raise NoteParseError(f"{path}: {messages}") from exc
