---
schema_version: 1
id: 2026-08-01-001
date: '2026-08-01'
state: COMPLETE
class: EXPLORATORY
domain: algorithm
direction: neighbor-search
outcome: SUPPORTED
decision: KEEP
headline: Baseline confirms quadratic candidate generation dominates runtime above
  N=50k.
tags:
- baseline
- neighbor-search
- complexity
parents: []
repository:
  branch: atlas-demo
  dirty_before: false
  pre_existing_changes: []
code_snapshot:
  commit: demo0001
  patch: null
code_refs:
- path: src/neighbor_search.py
  symbol: brute_force_neighbors
  role: implementation
- path: benchmarks/bench_neighbors.py
  symbol: benchmark
  role: benchmark
artifacts:
- path: notes/artifacts/2026-08-01-001/results.csv
  kind: results
  description: Recorded experiment evidence.
summary_metrics:
- name: runtime_n100k
  baseline: 842.0
  result: 842.0
  unit: ms
  direction: lower
---
# Experiment 001 — Baseline confirms quadratic candidate generation dominates runtime above N=50k

## Prior work considered

`find.py --list-directions` returned nothing and `find.py --text "neighbor"` returned no experiments. First experiment in this repository, which is why `parents` is empty rather than unfilled.

## Hypothesis

Pair enumeration is the dominant cost and exhibits quadratic scaling at production sizes.

## Expected observation

Doubling N should increase runtime by roughly fourfold in the measured regime.

## Experiment

Benchmark the existing brute-force implementation at increasing particle counts.

### Controls

Same machine, point distribution, cutoff, compiler, and benchmark harness.

### Decision rule

Near-quadratic scaling above N=50k supports the hypothesis.

### Repository state

Run from `demo0001`.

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

Runtime rises from 211 ms at N=50k to 842 ms at N=100k.

### Artifacts

See the structured artifact references in frontmatter.

## Interpretation

### Observation

Doubling N from 50k to 100k increases runtime almost fourfold.

### Interpretation

Candidate enumeration is the primary algorithmic optimization target.

### Limitations

Only uniform point clouds were tested.

## Outcome

SUPPORTED.

## Repository decision

KEEP.

## Next hypothesis

Spatial binning should reduce candidate generation toward linear scaling at fixed density.
