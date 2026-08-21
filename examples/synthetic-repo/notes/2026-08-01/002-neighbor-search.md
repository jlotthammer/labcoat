---
schema_version: 1
id: 2026-08-01-002
date: '2026-08-01'
state: COMPLETE
class: EXPLORATORY
domain: algorithm
direction: neighbor-search
outcome: SUPPORTED
decision: KEEP
headline: Cell lists reduce N=100k runtime from 842 ms to 71 ms with exact neighbor
  parity.
tags:
- neighbor-search
- cell-list
parents:
- id: 2026-08-01-001
  relation: motivated-by
  reason: Baseline showed quadratic candidate enumeration dominated runtime.
repository:
  branch: atlas-demo
  dirty_before: false
  pre_existing_changes: []
code_snapshot:
  commit: demo0002
  patch: null
code_refs:
- path: src/neighbor_search.py
  symbol: cell_list_neighbors
  role: implementation
- path: tests/test_neighbor_search.py
  symbol: test_cell_list_matches_bruteforce
  role: correctness
- path: benchmarks/bench_neighbors.py
  symbol: benchmark
  role: benchmark
artifacts:
- path: notes/artifacts/2026-08-01-002/results.csv
  kind: results
  description: Recorded experiment evidence.
summary_metrics:
- name: runtime_n100k
  baseline: 842.0
  result: 71.0
  unit: ms
  direction: lower
- name: neighbor_mismatches
  baseline: 0
  result: 0
  unit: pairs
  direction: lower
---
# Experiment 002 — Cell lists reduce N=100k runtime from 842 ms to 71 ms with exact neighbor parity

## Prior work considered

`find.py --direction neighbor-search` and `find.py --children-of 2026-08-01-001` surfaced `2026-08-01-001`, recorded under `parents` with the relation and reason for each. No other experiment covered this question.

## Hypothesis

Fixed-width spatial cells will reduce candidate generation while preserving exact neighbors.

## Expected observation

N=100k should be at least 5x faster with zero mismatches against brute force.

## Experiment

Replace global pair enumeration with cell-local candidate generation.

### Controls

Same point clouds, cutoff, correctness oracle, and benchmark harness as experiment 001.

### Decision rule

Support if speedup is at least 5x with zero mismatches.

### Repository state

Run from `demo0002`.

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

N=100k runtime is 71 ms and all correctness cases match brute force.

### Artifacts

See the structured artifact references in frontmatter.

## Interpretation

### Observation

The cell-list path is 11.9x faster at N=100k with zero mismatches.

### Interpretation

Spatial binning removes the dominant algorithmic bottleneck in the tested regime.

### Limitations

Highly clustered distributions remain untested.

## Outcome

SUPPORTED.

## Repository decision

KEEP.

## Next hypothesis

Sorting particles by cell may further improve cache locality.
