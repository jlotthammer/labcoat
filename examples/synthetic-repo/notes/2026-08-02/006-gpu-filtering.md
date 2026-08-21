---
schema_version: 1
id: 2026-08-02-006
date: '2026-08-02'
state: COMPLETE
class: CONFIRMATORY
domain: kernel
direction: gpu-filtering
outcome: SUPPORTED
decision: KEEP
headline: Confirmatory shape sweep preserves 24–35% fused-kernel speedups across all
  prespecified cases.
tags:
- cuda
- confirmatory
parents:
- id: 2026-08-02-005
  relation: confirms
  reason: Prespecified confirmation of the exploratory fused-kernel result.
repository:
  branch: atlas-demo
  dirty_before: false
  pre_existing_changes: []
code_snapshot:
  commit: demo0006
  patch: null
code_refs:
- path: src/filter_kernel.cu
  symbol: fused_filter_pairs
  role: implementation
- path: benchmarks/bench_pipeline.py
  symbol: confirm_filter_matrix
  role: benchmark
- path: tests/test_filter_kernel.py
  symbol: test_fused_matches_reference
  role: correctness
artifacts:
- path: notes/artifacts/2026-08-02-006/results.csv
  kind: results
  description: Recorded experiment evidence.
summary_metrics:
- name: minimum_speedup
  baseline: 1.0
  result: 1.24
  unit: x
  direction: higher
---
# Experiment 006 — Confirmatory shape sweep preserves 24–35% fused-kernel speedups across all prespecified cases

## Prior work considered

`find.py --direction gpu-filtering` and `find.py --children-of 2026-08-02-005` surfaced `2026-08-02-005`, recorded under `parents` with the relation and reason for each. No other experiment covered this question.

## Hypothesis

The fused-kernel improvement generalizes across the prespecified production shape matrix.

## Expected observation

Every primary shape improves at least 15% and passes correctness.

## Experiment

Run the frozen shape matrix and correctness corpus.

### Controls

Frozen implementation, baseline, dtype, GPU, repetitions, metrics, and shapes.

### Decision rule

Support only if all primary shapes improve at least 15% and correctness passes.

### Repository state

Run from `demo0006`.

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

All eight shapes improve 24–35%; all correctness checks pass.

### Artifacts

See the structured artifact references in frontmatter.

## Interpretation

### Observation

The exploratory speedup persists across every prespecified case.

### Interpretation

Evidence supports adopting the fused kernel for the tested hardware target.

### Limitations

Cross-architecture validation remains future work.

## Outcome

SUPPORTED.

## Repository decision

KEEP.

## Next hypothesis

Challenge whether reduced precision can extend the gain without changing semantics.
