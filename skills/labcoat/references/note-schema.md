# Labcoat Note Schema

This file defines the stable, machine-readable contract for Labcoat notes.

The frontmatter is also the input format for lineage reconstruction, visualization, search, replay, comparison, and future tooling such as Labcoat. Do not rename fields casually. Prefer additive schema evolution.

## Directory layout

```text
notes/
  YYYY-MM-DD/
    <experiment-id>-short-description.md
  artifacts/
    <experiment-id>/
      ...
  README.md  # optional derived index
```

`notes/README.md` is optional derived output. Experiment workers must never edit it.
If present, regenerate it from the notes with `scripts/rebuild-index.py`, Labcoat,
CI, or a single coordinator.

Recommended derived index columns:

```text
ID | Date | State | Class | Direction | Outcome | Decision | Headline | Note
```

## Canonical frontmatter

```yaml
---
schema_version: 1
id: 2026-08-13-003
date: 2026-08-13
state: COMPLETE
class: EXPLORATORY
domain: kernel
direction: attention-memory
outcome: SUPPORTED
decision: KEEP
headline: "Fused kernel reduced p50 latency 31% without changing outputs."
tags: [cuda, fusion, latency]

parents:
  - id: 2026-08-13-002
    relation: motivated-by
    reason: "Profiler showed launch overhead dominated at the target shapes."

repository:
  branch: perf/fused-attention
  dirty_before: true
  pre_existing_changes:
    - README.md

code_snapshot:
  commit: 0123456789abcdef
  patch: notes/artifacts/2026-08-13-003/run.patch

code_refs:
  - path: src/kernels/fused_attention.cu
    symbol: fused_attention_forward
    role: implementation
  - path: benchmarks/bench_attention.py
    symbol: benchmark_attention
    role: benchmark
  - path: tests/test_attention.py
    symbol: test_fused_matches_reference
    role: correctness

artifacts:
  - path: notes/artifacts/2026-08-13-003/nsys.qdrep
    kind: profile
    description: "Nsight Systems trace for the retained run."
  - path: notes/artifacts/2026-08-13-003/results.csv
    kind: results
    description: "Per-shape benchmark results."

summary_metrics:
  - name: p50_latency
    baseline: 1.82
    result: 1.25
    unit: ms
    direction: lower
  - name: max_abs_error
    baseline: 0
    result: 0
    unit: ""
    direction: lower
---
```

## Field semantics

### `schema_version`

Required integer for machine-readable compatibility.

Current version: `1`.

### `id`

Required, unique, immutable experiment identifier.

Existing sequential form remains valid:

```text
YYYY-MM-DD-NNN
```

For new concurrent work, prefer collision-resistant IDs:

```text
YYYY-MM-DD-<8 lowercase hex characters>
```

Generate one with `scripts/new-experiment-id.py`.

Do not renumber old experiments. Parallel workers must not independently scan
for and allocate the next integer.

### `date`

Date the experiment record began.

### `state`

Exactly one:

- `ACTIVE`
- `COMPLETE`
- `ABANDONED`

`ACTIVE` notes may omit `outcome` and `decision` while evidence is still being collected.

`COMPLETE` and `ABANDONED` notes must record both `outcome` and `decision`.

Use `ABANDONED` only when the experiment was deliberately stopped before normal completion. Explain why in the body and preserve any evidence learned.

### `class`

Exactly one:

- `EXPLORATORY`
- `CONFIRMATORY`
- `REPRODUCTION`

### `domain`

A short descriptive category used for navigation, not scientific inference.

Examples:

- `ml`
- `algorithm`
- `kernel`
- `numerics`
- `compiler`
- `systems`
- `database`
- `scientific-software`
- `reproduction`

This field is intentionally open-ended. Reuse repository vocabulary when possible.

### `direction`

Required stable slug for the broader line of inquiry.

Examples:

```text
optimizer-dynamics
memory-scaling
kernel-fusion
neighbor-search-complexity
numerical-stability
paper-figure-3-reproduction
```

Reuse an existing direction when the work belongs to the same question family. Create a
new one only when the broader line of inquiry changes. `direction` is free text, so a
typo silently creates a separate one-note cluster that `find.py --direction` will never
return; list what exists before choosing:

```bash
uv run path/to/labcoat/skills/labcoat/scripts/find.py --list-directions
```

There is no registry of directions. The groups shown by tooling are derived by grouping
notes on this field, so reusing a slug is the only thing that puts two experiments in
the same direction.

`direction` is canonical human organization. Labcoat may infer semantic clusters, but inferred clusters must remain visibly distinct from causal lineage.

### `outcome`

Outcome. Exactly one:

- `SUPPORTED`
- `REJECTED`
- `INCONCLUSIVE`
- `BLOCKED`

May be omitted while `state: ACTIVE`.

Required for `COMPLETE` and `ABANDONED`.

### `decision`

Repository decision. Exactly one:

- `KEEP`
- `REVERT`
- `PARTIAL`
- `NONE`

`NONE` asserts the experiment made no repository changes whose disposition
matters (observation, diagnosis, analysis of existing behavior). It is an
explicit claim, not a default — use it instead of omitting the field.

May be omitted while `state: ACTIVE`.

Required for `COMPLETE` and `ABANDONED`.

Any decision other than `NONE` requires a `code_snapshot`: you cannot
disposition code changes you cannot reconstruct.

### `headline`

One sentence summarizing the evidence, not merely the activity.

Good:

```text
Radix partitioning reduced wall time 2.4x at N>=1e6 while preserving exact output.
```

Bad:

```text
Tested radix partitioning.
```

Labcoat should use this for hover cards and compact indexes.

### `tags`

Cross-cutting search terms. Tags are not lineage and are not a substitute for `direction`.

## Lineage: `parents`

`parents` is a list because one experiment may be motivated by several earlier results.

Each parent edge has:

```yaml
- id: <experiment-id>
  relation: <controlled relation>
  reason: <one sentence>
```

Use one of:

- `motivated-by` — earlier evidence caused this question/intervention to be tried
- `follow-up-to` — direct continuation without a stronger semantic claim
- `confirms` — designed to validate an earlier exploratory result or claim
- `challenges` — designed to falsify or test an alternative to an earlier interpretation
- `reproduces` — attempts to reproduce an earlier experiment or external claim represented by that note
- `extends` — tests whether an earlier result generalizes to a new regime
- `compares-with` — sibling/control/comparator relationship
- `resolves` — intended to resolve an earlier `INCONCLUSIVE` or `BLOCKED` result

The relation is from the child experiment's perspective.

Do not add child links to historical notes. Outgoing edges are derived by reverse-indexing `parents`.

If no prior experiment motivated the work:

```yaml
parents: []
```

## Concurrent-work metadata: `orchestration`

Optional for single-agent work. Required by policy when multiple experiment
writers run concurrently.

```yaml
orchestration:
  writer: kernel-worker-a
  workstream: gpu-fusion
  coordinator: main-controller
```

These are descriptive labels used to make ownership visible. They are not
global identities.

Exactly one active writer owns a note. Ownership transfer requires the previous
writer to stop and the takeover to be recorded in the body.

## Repository context

`repository` describes the workspace around the experiment.

```yaml
repository:
  branch: perf/fused-attention
  dirty_before: true
  pre_existing_changes:
    - README.md
```

### `branch`

Branch used for the experiment.

### `dirty_before`

Whether unrelated/pre-existing working-tree changes existed before the experiment began.

### `pre_existing_changes`

Repository-relative paths already modified or untracked before this experiment, when relevant.

Never attribute these files to the experiment.

## Exact executed source tree: `code_snapshot`

```yaml
code_snapshot:
  commit: <commit>
  patch: <path-or-null>
```

This pair identifies the code that produced the evidence.

`code_snapshot` may be omitted only when the experiment executed no repository
code (a blocked experiment, a pure observation of external systems, a
hypothesis recorded before any run). Any conclusion based on executed
repository code requires a reconstructible snapshot, and any `decision` other
than `NONE` requires one — validation rejects the note otherwise. When in
doubt, record it.

- `commit` is always required for meaningful executed evidence.
- `patch: null` means the run used that commit exactly.
- If the run used uncommitted modifications, preserve them as a replayable patch and record its path.

The semantic rule is:

> checkout `commit`, then apply `patch` if non-null.

Do not rely on a prose description of an ephemeral dirty tree for important evidence.

## Navigable code: `code_refs`

Record source locations that materially define the experiment.

Each entry:

```yaml
- path: <repository-relative path>
  symbol: <function/class/kernel/test/section name or null>
  role: <role>
```

Supported roles:

- `implementation`
- `correctness`
- `benchmark`
- `harness`
- `config`
- `analysis`
- `interface`

Use symbols instead of fragile line numbers when possible.

Labcoat can navigate to the current file and, using `code_snapshot`, reconstruct the historical version.

Do not list every transitively imported file. Record files that define the intervention, oracle, benchmark, execution, configuration, or interpretation.

If a file was changed and later reverted during the experiment, mention it in the body when that version materially affected a run or conclusion.

## Artifacts

Structured references to evidence produced by the experiment.

Each experiment owns the writable namespace:

```text
notes/artifacts/<experiment-id>/
```

Parallel experiments must never share a writable artifact directory.

Each artifact:

```yaml
- path: <stable local path or external URI>
  kind: <kind>
  description: <short description>
```

`path` may be a repo-relative file or an external URI (`s3://...`, `mlflow://...`,
`dvc://...`, `wandb://...`, `https://...`). Large or remotely managed evidence
(checkpoints, tracked runs, datasets) should be referenced by URI rather than
copied under `notes/artifacts/`. Local paths are validated for existence;
external URIs are not, because the repository cannot resolve them.

That exemption is the reason external artifacts need `digest`:

```yaml
- path: s3://team-bucket/checkpoints/2026-08-13-003/model.pt
  kind: checkpoint
  description: "Retained fine-tuned checkpoint."
  digest: "sha256:9f2c…"        # or an ETag, or an immutable versioned URI
```

A local artifact can be hashed from the repository. A remote object cannot, and
remote storage is mutable: buckets get overwritten, tracking servers get pruned,
lifecycle rules delete. An external reference without an immutable identity
records *where* evidence lived, not *which* evidence it was. Give every external
artifact one of:

- `digest` — content hash or ETag,
- a version-pinned URI (`s3://bucket/key?versionId=…`),
- or an immutable run identifier (`mlflow://run/<run-id>/artifacts/...`).

Loading a note with an external artifact and no `digest` produces a validation
warning. It is a warning rather than an error because existing notes predate the
field, but treat it as a defect in new work.

Note also that external evidence has a retention lifetime independent of Git.
If evidence must survive indefinitely, keep it in the repository or record the
retention policy under `Configuration / environment`.

```yaml
- path: notes/artifacts/2026-08-13-003/results.csv
  kind: results
  description: "Per-shape benchmark results."
- path: s3://team-bucket/checkpoints/2026-08-13-003/model.pt
  kind: checkpoint
  description: "Retained fine-tuned checkpoint."
```

Common `kind` values:

- `results`
- `log`
- `plot`
- `profile`
- `trace`
- `checkpoint`
- `generated-data`
- `patch`
- `report`
- `manifest`

Do not enumerate thousands of shards. Record the manifest or containing directory.

## `summary_metrics`

Optional. Include only the 1–5 metrics that determine or summarize the decision.

Each metric:

```yaml
- name: latency
  baseline: 3.42
  result: 2.17
  unit: ms
  direction: lower
```

`direction` is one of:

- `lower`
- `higher`
- `target`
- `neutral`

This is a visualization/compare summary, not a replacement for raw results.

Do not force qualitative evidence into fake numbers.

## Required body

```markdown
# Experiment NNN — Short title

## Prior work considered

The search queries run and the ids returned, or "none found". Kept as body prose
rather than frontmatter deliberately: an agent that skipped the search can write
a plausible field just as easily, so this buys diagnosis of honest misses, not
enforcement.

## Hypothesis

A falsifiable claim or explicit question.

## Expected observation

What would support the hypothesis?
What would reject it?

## Experiment

What was changed or compared.

### Controls

What was intentionally held fixed.

### Decision rule

How evidence maps to an outcome.

### Repository state

- pre-existing modifications
- source/config changes made for this experiment
- exact snapshot used for meaningful runs

### Code references

Explain why each `code_ref` matters when that is not obvious.

### Configuration / environment

Only details needed to interpret or replay the result.

### Commands / replay

Exact meaningful commands, in execution order.

For multi-step workflows, give the minimum replay recipe from inputs to result.

### Inputs

The actual evaluated inputs: dataset/split, benchmark corpus, problem sizes,
shapes, distributions, checkpoints, structures, seeds, manifests, or revisions.

## Results

Observed evidence.

Decision-determining numbers belong in `summary_metrics`; everything else belongs
in an artifact and is rendered from it. Do not transcribe machine-readable
measurements into prose tables. For multiple runs/replicates, identify each run
and its output/artifact location.

### Artifacts

Explain important artifacts and what evidence each contains.

## Interpretation

### Plain-language summary

Required. Three questions, answered for a competent colleague outside the subfield:

- **What does this mean?** (Logic)
- **How do you know?** (Evidence)
- **Why does it matter?** (Utility)

### Observation

What the measurements directly establish.

### Interpretation

What explanation is consistent with those observations.

### Limitations

What prevents a stronger conclusion.

## Outcome

`SUPPORTED`, `REJECTED`, `INCONCLUSIVE`, or `BLOCKED`, with a short reason.

## Repository decision

`KEEP`, `REVERT`, `PARTIAL`, or `NONE`.

State exactly which code/config changes survive. Use `NONE` when the
experiment made no repository changes.

## Next hypothesis

The next discriminating question, if any.
```

For `state: ABANDONED`, add:

```markdown
## Abandonment reason

Why the experiment stopped and what evidence, if any, remains useful.
```

## Domain-specific provenance

The schema is domain-general. Add relevant details under `Configuration / environment`, `Inputs`, `Results`, and artifacts rather than inventing a new note format.

### Algorithm / data-structure experiments

Often record:

- correctness/reference oracle
- input sizes and distributions
- asymptotic regime being tested
- worst/average-case assumptions
- benchmark harness
- warmup/repetition method
- wall time / CPU time / allocation / memory
- determinism
- compiler/interpreter version when performance-sensitive

Do not claim an asymptotic improvement from a small fixed-size timing result.

### GPU / kernel experiments

Often record:

- GPU model and architecture
- driver/runtime/toolkit
- compiler and important flags
- dtype
- input shapes/strides/layouts
- launch geometry
- warmup count and measured repetitions
- explicit synchronization method
- correctness oracle and numerical tolerances
- latency/throughput
- memory traffic/bandwidth when relevant
- registers/shared memory/occupancy when relevant
- profiler trace
- clock/power state when materially relevant

Do not report asynchronous launch time as kernel latency.

### Numerical-method experiments

Often record:

- reference solution/oracle
- precision/dtype
- tolerance
- convergence criterion
- conditioning / problem regime
- step size/grid/order
- stability failures
- conservation/invariant errors
- error norm definition

Do not describe a faster method as an improvement if it silently changed the error criterion.

### ML experiments

Often record:

- dataset/split
- preprocessing
- model/checkpoint
- optimizer/schedule
- effective batch semantics
- seeds/replicates
- precision/distribution strategy
- primary metric and checkpoint-selection rule

Do not tune on the confirmatory evaluation set.

### Systems / compiler experiments

Often record:

- workload/input trace
- concurrency
- machine topology
- compiler/toolchain
- optimization flags
- affinity/threading
- cold/warm cache state
- resource limits
- throughput/latency distribution
- correctness/regression suite

Do not compare differently provisioned systems as though the code change alone caused the difference.

## Append-only history and migrations

Experiment conclusions are append-only.

Do not rewrite an old result or interpretation because later work changed the story. Add a new experiment that `challenges`, `resolves`, or otherwise links to the prior note.

A deliberate metadata-only migration may add missing structural fields needed for tooling, but it must not alter the historical observation, interpretation, outcome, or decision. Record substantial migrations separately.
