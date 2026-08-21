---
schema_version: 1
id: 2026-08-03-013
date: '2026-08-03'
state: ACTIVE
class: EXPLORATORY
domain: kernel
direction: cross-architecture-portability
headline: Cross-architecture validation is active on a second GPU target.
tags:
- cuda
- portability
- active
parents:
- id: 2026-08-03-012
  relation: extends
  reason: Tests whether the confirmed integrated gains generalize beyond the original
    GPU architecture.
repository:
  branch: atlas-demo
  dirty_before: false
  pre_existing_changes: []
code_snapshot:
  commit: demo0012
  patch: null
code_refs:
- path: src/filter_kernel.cu
  symbol: fused_filter_pairs
  role: implementation
- path: benchmarks/bench_pipeline.py
  symbol: confirm_filter_matrix
  role: benchmark
artifacts: []
summary_metrics: []
---
# Experiment 013 — Cross-architecture validation

## Prior work considered

`find.py --direction cross-architecture-portability` and `find.py --children-of 2026-08-03-012` surfaced `2026-08-03-012`, recorded under `parents` with the relation and reason for each. No other experiment covered this question.

## Hypothesis

The retained fused-kernel and integrated performance gains generalize to a second GPU architecture.

## Expected observation

Correctness should pass and the fused kernel should retain a meaningful speedup over the unfused baseline.

## Experiment

Run the frozen kernel and end-to-end shape matrix on the second hardware target.

### Controls

Keep inputs, dtype, correctness oracle, and metric definitions fixed while changing hardware.

### Decision rule

The experiment remains ACTIVE until all prespecified shapes are collected.

## Results

Evidence collection is in progress.

## Interpretation

### Observation

No complete observation yet.

### Interpretation

No conclusion yet.

### Limitations

The run matrix is incomplete.

## Outcome

Pending while ACTIVE.

## Repository decision

Pending while ACTIVE.

## Next hypothesis

Depends on the completed cross-architecture matrix.
