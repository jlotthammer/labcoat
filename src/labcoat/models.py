from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator


# A URI scheme, per RFC 3986: letter then letters/digits/+/-/. before "://".
# Deliberately not an allow-list — tools invent their own (mlflow://, dvc://,
# wandb://) and a note may legitimately reference any of them.
_URI_SCHEME = re.compile(r"^(?P<scheme>[a-z][a-z0-9+.\-]*)://", re.IGNORECASE)


def is_uri(path: str) -> bool:
    """True when `path` is a URI reference rather than a repository-relative path."""
    return _URI_SCHEME.match(path) is not None

# Artifact kinds that assert code was executed, and therefore require a
# reconstructible code snapshot regardless of repository decision.
# Classes for which pre-registration is a meaningful claim. Exploratory work has
# no prespecified hypothesis to protect, so demanding one of it only trains
# people to ignore the warning.
# The exit-code contract every Labcoat checker answers on, vendored scripts
# included. Callers distinguish "your notes are wrong" from "I could not look"
# by code alone, so the two must never be swapped.
EXIT_OK = 0
EXIT_INVALID = 1
EXIT_UNAVAILABLE = 2

PREREGISTERED_CLASSES = frozenset({"CONFIRMATORY", "REPRODUCTION"})

EXECUTED_EVIDENCE_KINDS = frozenset(
    {"results", "log", "profile", "trace", "checkpoint", "generated-data"}
)


ExperimentClass = Literal["EXPLORATORY", "CONFIRMATORY", "REPRODUCTION"]
ExperimentState = Literal["ACTIVE", "COMPLETE", "ABANDONED"]
ExperimentOutcome = Literal["SUPPORTED", "REJECTED", "INCONCLUSIVE", "BLOCKED"]
RepositoryDecision = Literal["KEEP", "REVERT", "PARTIAL", "NONE"]
ParentRelation = Literal[
    "motivated-by",
    "follow-up-to",
    "confirms",
    "challenges",
    "reproduces",
    "extends",
    "compares-with",
    "resolves",
]
CodeRole = Literal[
    "implementation",
    "correctness",
    "benchmark",
    "harness",
    "config",
    "analysis",
    "interface",
]
MetricDirection = Literal["lower", "higher", "target", "neutral"]


class ParentLink(BaseModel):
    id: str
    relation: ParentRelation
    reason: str


class RepositoryContext(BaseModel):
    branch: str | None = None
    dirty_before: bool = False
    pre_existing_changes: list[str] = Field(default_factory=list)


class CodeSnapshot(BaseModel):
    commit: str
    patch: str | None = None


class CodeRef(BaseModel):
    path: str
    symbol: str | None = None
    role: CodeRole


class ArtifactRef(BaseModel):
    path: str
    kind: str
    description: str
    # Immutable identity for evidence the repository cannot hash itself.
    digest: str | None = None

    @property
    def scheme(self) -> str | None:
        """URI scheme when the path is a URI, else None."""
        match = _URI_SCHEME.match(self.path)
        return match.group("scheme").lower() if match else None

    # computed_field, not a bare property: the frontend branches on this, and a
    # plain property is silently dropped by model_dump().
    @computed_field
    @property
    def is_external(self) -> bool:
        """True when path is a URI (s3://, mlflow://, ...) rather than a repo-relative file."""
        return self.scheme is not None


class SummaryMetric(BaseModel):
    name: str
    baseline: float | int | str | None = None
    result: float | int | str | None = None
    unit: str = ""
    direction: MetricDirection = "neutral"


class ExperimentNote(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    schema_version: int
    id: str
    date: str
    state: ExperimentState
    experiment_class: ExperimentClass = Field(alias="class")
    domain: str
    direction: str
    outcome: ExperimentOutcome | None = None
    decision: RepositoryDecision | None = None
    headline: str
    tags: list[str] = Field(default_factory=list)
    parents: list[ParentLink] = Field(default_factory=list)
    repository: RepositoryContext
    code_snapshot: CodeSnapshot | None = None
    code_refs: list[CodeRef] = Field(default_factory=list)
    artifacts: list[ArtifactRef] = Field(default_factory=list)
    summary_metrics: list[SummaryMetric] = Field(default_factory=list)
    sections: dict[str, str] = Field(default_factory=dict)
    body: str = ""
    note_path: str = ""

    @model_validator(mode="after")
    def completed_notes_have_outcome(self) -> "ExperimentNote":
        if self.state in {"COMPLETE", "ABANDONED"}:
            if self.outcome is None:
                raise ValueError(f"{self.state} experiment requires outcome")
            if self.decision is None:
                raise ValueError(f"{self.state} experiment requires decision")
            # A repository disposition asserts code changes; those must be reconstructible.
            if self.decision != "NONE" and self.code_snapshot is None:
                raise ValueError(
                    f"decision {self.decision} requires code_snapshot; use decision NONE "
                    "for experiments that made no repository changes"
                )
            # NONE means "no repository changes to disposition", not "provenance
            # optional". Artifact kind alone cannot prove repository code ran --
            # profiling an external system yields results without it -- but naming
            # repository code_refs *and* holding executed evidence does: the note
            # points at code that defines the experiment while claiming nothing
            # reconstructible produced the numbers.
            if self.code_snapshot is None and self.code_refs:
                executed = sorted(
                    {a.kind for a in self.artifacts if a.kind in EXECUTED_EVIDENCE_KINDS}
                )
                if executed:
                    raise ValueError(
                        "code_snapshot is required when the note names repository code_refs "
                        f"and holds executed evidence (artifact kinds: {', '.join(executed)}); "
                        "decision NONE means no repository changes to keep, not that "
                        "provenance may be omitted"
                    )
        return self


class FileHistoryItem(BaseModel):
    experiment_id: str
    date: str
    role: str
    symbol: str | None
    outcome: ExperimentOutcome | None
    decision: RepositoryDecision | None
    headline: str


class GraphNode(BaseModel):
    id: str
    date: str
    state: ExperimentState
    experiment_class: ExperimentClass
    domain: str
    direction: str
    outcome: ExperimentOutcome | None
    decision: RepositoryDecision | None
    headline: str
    tags: list[str]
    depth: int


class GraphEdge(BaseModel):
    parent_id: str
    child_id: str
    relation: ParentRelation
    reason: str


class LabcoatGraph(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    directions: dict[str, list[str]]


class LabcoatExport(BaseModel):
    repository_root: str
    experiments: list[ExperimentNote]
    graph: LabcoatGraph
    files: dict[str, list[FileHistoryItem]]
    validation_warnings: list[str] = Field(default_factory=list)
    # Derived from git, never from frontmatter. None = unknowable, not "no".
    preregistration: dict[str, bool | None] = Field(default_factory=dict)
