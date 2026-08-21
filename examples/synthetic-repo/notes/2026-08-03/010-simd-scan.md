---
schema_version: 1
id: 2026-08-03-010
date: '2026-08-03'
state: COMPLETE
class: EXPLORATORY
domain: algorithm
direction: simd-scan
outcome: SUPPORTED
decision: KEEP
headline: Two-phase SIMD scan resolves the compiler block and improves throughput
  1.8x with exact parity.
tags:
- simd
- scan
- algorithm
parents:
- id: 2026-08-03-009
  relation: resolves
  reason: Two-phase decomposition removes the dependency that blocked auto-vectorization.
repository:
  branch: atlas-demo
  dirty_before: false
  pre_existing_changes: []
code_snapshot:
  commit: demo0010
  patch: null
code_refs:
- path: src/simd_scan.cpp
  symbol: scan_candidates_two_phase
  role: implementation
- path: tests/test_simd_scan.py
  symbol: test_scan_matches_scalar
  role: correctness
artifacts:
- path: notes/artifacts/2026-08-03-010/results.csv
  kind: results
  description: Recorded experiment evidence.
summary_metrics:
- name: throughput
  baseline: 1.0
  result: 1.8
  unit: x
  direction: higher
---
# Experiment 010 — Two-phase SIMD scan resolves the compiler block and improves throughput 1

## Prior work considered

`find.py --direction simd-scan` and `find.py --children-of 2026-08-03-009` surfaced `2026-08-03-009`, recorded under `parents` with the relation and reason for each. No other experiment covered this question.

## Hypothesis

Separating mask generation from prefix placement removes the dependency and enables SIMD speedup.

## Expected observation

Output matches scalar reference and throughput improves at least 1.3x.

## Experiment

Implement a two-phase mask/placement scan with SIMD-friendly mask generation.

### Controls

Same compiler, corpus, scalar oracle, and contract.

### Decision rule

Support if exact parity holds and throughput improves at least 1.3x.

### Repository state

Run from `demo0010`.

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

Throughput improves 1.8x with exact output parity.

### Artifacts

See the structured artifact references in frontmatter.

## Interpretation

### Observation

The explicit decomposition enables a robust SIMD gain.

### Interpretation

Algorithm restructuring rather than compiler hints resolves the vectorization barrier.

### Limitations

ARM SIMD remains untested.

## Outcome

SUPPORTED.

## Repository decision

KEEP.

## Next hypothesis

Test the combined retained improvements end to end.
