from __future__ import annotations

from collections import defaultdict, deque
from pathlib import Path

from .models import (
    LabcoatExport,
    LabcoatGraph,
    ExperimentNote,
    FileHistoryItem,
    GraphEdge,
    GraphNode,
)
from .parser import NoteParseError, parse_note
from .preregistration import derive


class LabcoatValidationError(ValueError):
    """The notes were found and are wrong."""


class LabcoatUnavailableError(LabcoatValidationError):
    """There was nothing to check -- not a Labcoat repository at all.

    A subclass so existing handlers still catch it, but a distinct type because
    the two mean opposite things to a caller: one says fix your notes, the other
    says you pointed me somewhere that has none.
    """


class LabcoatStore:
    def __init__(self, repository_root: Path, experiments: list[ExperimentNote]):
        self.repository_root = repository_root.resolve()
        self.experiments = sorted(experiments, key=lambda x: (x.date, x.id))
        self.by_id = self._index_ids()
        self.children = self._build_children()
        self.depth = self._build_depths()
        self.directions = self._build_directions()
        self.files = self._build_files()
        self._warnings: list[str] | None = None
        self._preregistration: dict[str, bool | None] | None = None

    @classmethod
    def load(cls, repository_root: Path | str) -> "LabcoatStore":
        root = Path(repository_root).resolve()
        notes_root = root / "notes"
        if not notes_root.is_dir():
            raise LabcoatUnavailableError(f"{root}: expected notes/ directory")

        notes: list[ExperimentNote] = []
        failures: list[str] = []
        for path in sorted(notes_root.glob("**/*.md")):
            if path.name == "README.md" or "artifacts" in path.parts:
                continue
            try:
                notes.append(parse_note(path, root))
            except NoteParseError as exc:
                failures.append(str(exc))

        if failures:
            raise LabcoatValidationError("Invalid Labcoat notes:\n" + "\n".join(failures))
        if not notes:
            raise LabcoatUnavailableError(f"{notes_root}: no Labcoat experiment notes found")
        return cls(root, notes)

    def _index_ids(self) -> dict[str, ExperimentNote]:
        index: dict[str, ExperimentNote] = {}
        for note in self.experiments:
            if note.id in index:
                raise LabcoatValidationError(f"duplicate experiment id: {note.id}")
            index[note.id] = note
        return index

    def _build_children(self) -> dict[str, list[str]]:
        children: dict[str, list[str]] = {note.id: [] for note in self.experiments}
        for note in self.experiments:
            for link in note.parents:
                if link.id not in self.by_id:
                    raise LabcoatValidationError(
                        f"experiment {note.id} references unknown parent {link.id}"
                    )
                children[link.id].append(note.id)
        for values in children.values():
            values.sort()
        return children

    def _build_depths(self) -> dict[str, int]:
        indegree = {note.id: len(note.parents) for note in self.experiments}
        depth = {note.id: 0 for note in self.experiments}
        queue = deque(sorted(i for i, n in indegree.items() if n == 0))
        visited = 0

        while queue:
            current = queue.popleft()
            visited += 1
            for child in self.children[current]:
                depth[child] = max(depth[child], depth[current] + 1)
                indegree[child] -= 1
                if indegree[child] == 0:
                    queue.append(child)

        if visited != len(self.experiments):
            raise LabcoatValidationError("experiment lineage contains a cycle")
        return depth

    def _build_directions(self) -> dict[str, list[str]]:
        grouped: dict[str, list[str]] = defaultdict(list)
        for note in self.experiments:
            grouped[note.direction].append(note.id)
        return dict(sorted(grouped.items()))

    def _build_files(self) -> dict[str, list[FileHistoryItem]]:
        grouped: dict[str, list[FileHistoryItem]] = defaultdict(list)
        for note in self.experiments:
            for ref in note.code_refs:
                grouped[ref.path].append(
                    FileHistoryItem(
                        experiment_id=note.id,
                        date=note.date,
                        role=ref.role,
                        symbol=ref.symbol,
                        outcome=note.outcome,
                        decision=note.decision,
                        headline=note.headline,
                    )
                )
        for items in grouped.values():
            items.sort(key=lambda item: (item.date, item.experiment_id))
        return dict(sorted(grouped.items()))

    @property
    def warnings(self) -> list[str]:
        if self._warnings is None:
            self._warnings = self._build_warnings()
        return self._warnings

    @property
    def preregistration(self) -> dict[str, bool | None]:
        """Experiment id -> was the hypothesis committed before the result.

        Lazy for the same reason `warnings` is: it shells out to git, and the
        UI bootstrap should not wait on it.
        """
        if self._preregistration is None:
            self._preregistration = derive(
                self.repository_root / "notes",
                {n.id: self.repository_root / n.note_path for n in self.experiments},
            )
        return self._preregistration

    def _build_warnings(self) -> list[str]:
        warnings: list[str] = []
        for note in self.experiments:
            for ref in note.code_refs:
                if not (self.repository_root / ref.path).exists():
                    warnings.append(f"{note.id}: missing code ref {ref.path}")
            for artifact in note.artifacts:
                if artifact.is_external:
                    # Remote evidence cannot be existence-checked here, and remote storage
                    # is mutable, so the reference must carry its own immutable identity.
                    if not artifact.digest:
                        warnings.append(
                            f"{note.id}: external artifact {artifact.path} has no digest; "
                            "remote storage is mutable, so this reference may not identify "
                            "the object this run produced"
                        )
                elif not (self.repository_root / artifact.path).exists():
                    warnings.append(f"{note.id}: missing artifact {artifact.path}")
            patch = note.code_snapshot.patch if note.code_snapshot else None
            if patch and not (self.repository_root / patch).exists():
                warnings.append(f"{note.id}: missing code snapshot patch {patch}")
        return warnings

    def graph(self) -> LabcoatGraph:
        nodes = [
            GraphNode(
                id=note.id,
                date=note.date,
                state=note.state,
                experiment_class=note.experiment_class,
                domain=note.domain,
                direction=note.direction,
                outcome=note.outcome,
                decision=note.decision,
                headline=note.headline,
                tags=note.tags,
                depth=self.depth[note.id],
            )
            for note in self.experiments
        ]
        edges = [
            GraphEdge(
                parent_id=link.id,
                child_id=note.id,
                relation=link.relation,
                reason=link.reason,
            )
            for note in self.experiments
            for link in note.parents
        ]
        return LabcoatGraph(nodes=nodes, edges=edges, directions=self.directions)

    def export(self, *, include_derived: bool = True) -> LabcoatExport:
        """`include_derived=False` omits everything that shells out or touches
        the filesystem, which is what the UI bootstrap wants."""
        return LabcoatExport(
            repository_root=str(self.repository_root),
            experiments=self.experiments,
            graph=self.graph(),
            files=self.files,
            validation_warnings=self.warnings if include_derived else [],
            preregistration=self.preregistration if include_derived else {},
        )
