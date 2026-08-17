from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


ExperimentClass = Literal["EXPLORATORY", "CONFIRMATORY", "REPRODUCTION"]
ExperimentState = Literal["ACTIVE", "COMPLETE", "ABANDONED"]
ExperimentStatus = Literal["SUPPORTED", "REJECTED", "INCONCLUSIVE", "BLOCKED"]
RepositoryDecision = Literal["KEEP", "REVERT", "PARTIAL"]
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
    status: ExperimentStatus | None = None
    decision: RepositoryDecision | None = None
    headline: str
    tags: list[str] = Field(default_factory=list)
    parents: list[ParentLink] = Field(default_factory=list)
    repository: RepositoryContext
    code_snapshot: CodeSnapshot
    code_refs: list[CodeRef] = Field(default_factory=list)
    artifacts: list[ArtifactRef] = Field(default_factory=list)
    summary_metrics: list[SummaryMetric] = Field(default_factory=list)
    sections: dict[str, str] = Field(default_factory=dict)
    body: str = ""
    note_path: str = ""

    @model_validator(mode="after")
    def completed_notes_have_outcome(self) -> "ExperimentNote":
        if self.state in {"COMPLETE", "ABANDONED"}:
            if self.status is None:
                raise ValueError(f"{self.state} experiment requires status")
            if self.decision is None:
                raise ValueError(f"{self.state} experiment requires decision")
        return self


class FileHistoryItem(BaseModel):
    experiment_id: str
    date: str
    role: str
    symbol: str | None
    status: ExperimentStatus | None
    decision: RepositoryDecision | None
    headline: str


class GraphNode(BaseModel):
    id: str
    date: str
    state: ExperimentState
    experiment_class: ExperimentClass
    domain: str
    direction: str
    status: ExperimentStatus | None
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
