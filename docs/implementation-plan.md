# Labcoat Implementation Plan

**Goal:** Build a local-first, read-only visual explorer that ingests Labcoat experiment notes and reconstructs reasoning lineage, chronological history, research directions, code history, evidence, and replay provenance.

**Architecture:** Labcoat notes remain canonical. Labcoat parses and validates the note schema into a normalized in-memory model, derives graph/file/direction indexes, exposes a small local JSON API, and renders a browser UI. The visualization layer is replaceable and must never become the authoritative store.

**Tech Stack:** Python 3.11+, Pydantic, PyYAML, FastAPI/Uvicorn, vanilla HTML/CSS/JavaScript, SVG, pytest.

## Global constraints

- Labcoat is read-only with respect to Labcoat notes.
- No database is required for v1.
- Explicit `parents` edges are the only causal/reasoning lineage.
- Semantic similarity or future embeddings must be visually labeled as derived.
- Code navigation uses repository-relative `code_refs`; historical replay uses `code_snapshot.commit + code_snapshot.patch`.
- The app must remain usable for algorithm, kernel, numerical, ML, systems, compiler, and reproduction experiments.
- V1 must run locally from an arbitrary repository containing `notes/`.

## Repository structure

```text
labcoat/
├── pyproject.toml
├── README.md
├── docs/
│   ├── implementation-plan.md
│   └── interface-spec.md
├── src/labcoat_atlas/
│   ├── __init__.py
│   ├── models.py
│   ├── parser.py
│   ├── store.py
│   ├── app.py
│   ├── cli.py
│   └── static/
│       ├── index.html
│       ├── styles.css
│       └── app.js
├── tests/
│   ├── test_parser.py
│   ├── test_store.py
│   └── test_api.py
└── examples/synthetic-repo/
    ├── notes/
    ├── src/
    ├── tests/
    └── benchmarks/
```

## Phase 1 — Labcoat ingestion contract

### Deliverable

A strict parser that converts one Labcoat note into an `ExperimentNote` while preserving the original note body and extracting major sections for UI inspection.

### Required behavior

1. Parse YAML frontmatter delimited by `---`.
2. Normalize YAML-native ISO date objects to strings.
3. Validate Labcoat lifecycle, class, outcome, decision, lineage relation, code-ref role, and metric-direction vocabularies.
4. Require `outcome` and `decision` for `COMPLETE` and `ABANDONED` notes while allowing them to remain unset for `ACTIVE` notes.
5. Preserve `note_path`, full body, and `##` sections.
6. Fail with note-specific validation messages rather than silently skipping malformed notes.

### Tests

- valid note parses metadata, code refs, metrics, and hypothesis section;
- complete note without outcome is rejected;
- non-Labcoat markdown without frontmatter is rejected.

## Phase 2 — Repository graph and derived indexes

### Deliverable

`AtlasStore` loads all experiment notes under `<repo>/notes`, validates cross-note relationships, and derives read-only projections.

### Derived data

- `by_id`: immutable experiment lookup;
- `children`: reverse index of child edges from canonical `parents`;
- `depth`: DAG depth for layout;
- `directions`: canonical human-defined direction groups;
- `files`: inverse index from code path to experiments;
- warnings for missing code refs, artifacts, or snapshot patches.

### Validation

- duplicate IDs are errors;
- unknown parent IDs are errors;
- lineage cycles are errors;
- missing referenced files are warnings, because historical repositories may legitimately lose generated artifacts.

### Tests

- synthetic corpus loads;
- child lineage is reconstructed without modifying parents;
- file histories invert `code_refs` correctly;
- unknown parents fail validation.

## Phase 3 — Normalized API and CLI

### Deliverable

A minimal local FastAPI application and CLI.

### CLI

```bash
labcoat validate /path/to/repo
labcoat export /path/to/repo -o labcoat.json
labcoat serve /path/to/repo --port 8765
```

### API

```text
GET /api/health
GET /api/graph
GET /api/experiments
GET /api/experiments/{id}
GET /api/files
GET /api/directions
GET /api/export
GET /api/source-link?path=...&editor=vscode
```

The API exposes normalized data only. It does not mutate notes or run experiments.

### Tests

- graph API includes all synthetic nodes and typed edges;
- detail API exposes complete experiment evidence;
- file API exposes code history.

## Phase 4 — Synthetic Labcoat corpus

### Deliverable

A self-contained demonstration repository that exercises the schema across domains rather than only ML.

### Scenario

The synthetic project optimizes a neighbor-processing pipeline:

1. establish an O(N²) baseline;
2. retain cell-list neighbor search;
3. reject a workload-sensitive radix ordering optimization;
4. profile a new GPU bottleneck;
5. retain a fused CUDA-style filtering kernel;
6. confirm the kernel across a prespecified shape matrix;
7. reject FP16 because it violates correctness despite speedup;
8. retain compensated summation for numerical stability;
9. record compiler auto-vectorization as blocked;
10. resolve it with a two-phase SIMD algorithm;
11. obtain an inconclusive external paper-performance reproduction;
12. confirm the internal end-to-end improvement with multi-parent evidence;
13. leave cross-architecture validation ACTIVE as the current frontier.

This corpus exercises every outcome class, every repository decision, multiple experiment classes, multi-parent lineage, preserved dirty patches, code refs, artifacts, summary metrics, and an active frontier.

## Phase 5 — Human inspection interface

### Default: reasoning lineage

Render explicit Labcoat edges as a directed graph. Organize rows by `direction` and columns by graph depth. Nodes deliberately contain little information: ID, domain, evidence headline, and outcome treatment.

Interactions:

- hover → evidence headline, class, direction, outcome, decision;
- click → evidence inspector;
- selected node → highlight adjacent reasoning edges;
- search/filter → dim or remove irrelevant experiments without rewriting lineage.

### Evidence inspector

Fixed semantic order:

1. experiment identity / class / domain / lifecycle;
2. hypothesis;
3. expected observation;
4. results and summary metrics;
5. observation / interpretation;
6. explicit parents and children with typed reasons;
7. code references;
8. exact replay snapshot;
9. artifacts.

### Timeline

Group experiments by date and retain outcome/class/direction metadata. This answers what happened chronologically even when lineage branches.

### Directions

Group by canonical Labcoat `direction`. This is human organization, not inferred causality.

### Files

Invert `code_refs` so a human can select a file and see every experiment that materially changed, tested, benchmarked, or analyzed it. Code refs can open the current repository path in an editor.

## Phase 6 — Verification and packaging

### Required verification

```bash
pytest -q
node --check src/labcoat_atlas/static/app.js
python -m labcoat_atlas.cli validate examples/synthetic-repo
python -m labcoat_atlas.cli export examples/synthetic-repo -o /tmp/labcoat.json
python -m labcoat_atlas.cli serve examples/synthetic-repo --port 8765
curl http://127.0.0.1:8765/api/health
```

Check that:

- all tests pass;
- JavaScript parses;
- the synthetic corpus validates without missing-ref warnings;
- exported JSON contains all experiments and edges;
- the web server serves both API and UI.

## V1 completion criteria

V1 is complete when a user can point Labcoat at a Labcoat repository and answer, without reading every note manually:

- What directions did we explore?
- Why did experiment B follow experiment A?
- Which hypotheses were supported, rejected, blocked, or unresolved?
- Which exploratory result received confirmation?
- What is still active?
- What evidence drove the current implementation?
- Which experiments touched a given file or symbol?
- Which exact code snapshot and artifacts produced a result?

## Post-v1 roadmap

### V1.1 — richer replay and historical code links

- resolve Git commits to historical blob URLs or local `git show` views;
- display preserved patches inline;
- render command/replay sections as copyable ordered steps;
- validate whether `code_snapshot` can actually be reconstructed.

### V1.2 — comparison workspace

- select sibling experiments or any 2–6 experiments;
- align summary metrics, config differences, touched files, and decision rules;
- make exploratory-vs-confirmatory provenance obvious.

### V1.3 — derived semantic landscape

- optional embeddings over hypotheses/interventions/results;
- cluster experiments into inferred regions;
- explicitly label every inferred relationship;
- never merge inferred edges with canonical `parents` lineage.

### V1.4 — frontier and design-rationale views

- "Why is the code this way?" collapse to the evidence chain leading to a retained implementation;
- active/open direction summaries;
- dead-end branches and unresolved contradictions;
- evidence-integrity checklist rather than a fake scalar quality score.

### V2 — scale and integration

Only after real repositories demonstrate the need:

- dedicated graph layout engine for thousands of experiments;
- filesystem watch/reload;
- IDE deep links for Cursor/VS Code and historical symbols;
- optional static-site export;
- optional Labcoat CLI/plugin helpers for `start`, `capture`, `finish`, and `audit`.

Labcoat should still remain a projection. Experiment truth stays in Labcoat notes and Git.
