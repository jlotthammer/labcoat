---
schema_version: 1
id: 2026-08-01-003
date: '2026-08-01'
state: COMPLETE
class: EXPLORATORY
domain: algorithm
direction: neighbor-search
outcome: INCONCLUSIVE
decision: REVERT
headline: Radix cell ordering helps dense inputs but regresses sparse workloads, leaving
  no robust gain.
tags:
- radix
- locality
parents:
- id: 2026-08-01-002
  relation: follow-up-to
  reason: Cell-list traversal became the dominant CPU neighbor-search cost.
repository:
  branch: atlas-demo
  dirty_before: false
  pre_existing_changes: []
code_snapshot:
  commit: demo0002
  patch: notes/artifacts/2026-08-01-003/run.patch
code_refs:
- path: src/neighbor_search.py
  symbol: radix_order_cells
  role: implementation
- path: benchmarks/bench_neighbors.py
  symbol: benchmark
  role: benchmark
artifacts:
- path: notes/artifacts/2026-08-01-003/results.csv
  kind: results
  description: Recorded experiment evidence.
- path: notes/artifacts/2026-08-01-003/run.patch
  kind: patch
  description: Exact uncommitted code used for the run.
summary_metrics:
- name: dense_runtime
  baseline: 71.0
  result: 58.0
  unit: ms
  direction: lower
- name: sparse_runtime
  baseline: 24.0
  result: 31.0
  unit: ms
  direction: lower
---
# Experiment 003 — Radix cell ordering helps dense inputs but regresses sparse workloads, leaving no robust gain

## Prior work considered

`find.py --direction neighbor-search` and `find.py --children-of 2026-08-01-002` surfaced `2026-08-01-002`, recorded under `parents` with the relation and reason for each. No other experiment covered this question.

## Hypothesis

Contiguous cell ordering will improve locality enough to reduce total CPU neighbor-search time.

## Expected observation

Both dense and sparse production-like workloads should improve.

## Experiment

Radix-sort particle indices by cell before traversal.

### Controls

Cell geometry, cutoff, correctness tests, compiler, and harness unchanged.

### Decision rule

KEEP only if both workload classes improve without correctness regressions.

### Repository state

Run from `demo0002` plus the preserved run patch.

### Code references

The structured frontmatter identifies the implementation, correctness, and benchmark symbols used by Labcoat navigation.

### Configuration / environment

Synthetic demonstration environment; all comparisons hold the relevant environment fixed.

### Commands / replay

```bash
labcoat validate .
# experiment-specific command would run here
```

### Inputs

Synthetic inputs representing the target workload for this experiment.

## Results

Dense runtime improves 71 to 58 ms; sparse runtime regresses 24 to 31 ms.

### Artifacts

See the structured artifact references in frontmatter.

## Interpretation

### Observation

The optimization helps one workload class and hurts another.

### Interpretation

Sorting overhead prevents a robust gain across the target distribution.

### Limitations

Incremental ordering strategies were not tested.

## Outcome

INCONCLUSIVE.

## Repository decision

REVERT.

## Next hypothesis

GPU filtering may now dominate the end-to-end runtime.
