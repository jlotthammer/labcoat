---
schema_version: 1
id: 2026-08-02-005
date: '2026-08-02'
state: COMPLETE
class: EXPLORATORY
domain: kernel
direction: gpu-filtering
outcome: SUPPORTED
decision: KEEP
headline: Fusing distance and compaction cuts filter latency from 1.82 ms to 1.25
  ms with zero mismatches.
tags:
- cuda
- fusion
- latency
parents:
- id: 2026-08-02-004
  relation: motivated-by
  reason: Profiling identified GPU filtering as the largest remaining component.
repository:
  branch: atlas-demo
  dirty_before: false
  pre_existing_changes: []
code_snapshot:
  commit: demo0005
  patch: null
code_refs:
- path: src/filter_kernel.cu
  symbol: fused_filter_pairs
  role: implementation
- path: tests/test_filter_kernel.py
  symbol: test_fused_matches_reference
  role: correctness
- path: benchmarks/bench_pipeline.py
  symbol: benchmark_filter
  role: benchmark
artifacts:
- path: notes/artifacts/2026-08-02-005/results.csv
  kind: results
  description: Recorded experiment evidence.
summary_metrics:
- name: p50_latency
  baseline: 1.82
  result: 1.25
  unit: ms
  direction: lower
- name: mismatches
  baseline: 0
  result: 0
  unit: cases
  direction: lower
---
# Experiment 005 — Fusing distance and compaction cuts filter latency from 1

## Prior work considered

`find.py --direction gpu-filtering` and `find.py --children-of 2026-08-02-004` surfaced `2026-08-02-004`, recorded under `parents` with the relation and reason for each. No other experiment covered this question.

## Hypothesis

Combining distance calculation and compaction into one kernel will reduce memory traffic and launch overhead.

## Expected observation

Median latency should improve at least 20% with reference-equivalent outputs.

## Experiment

Fuse the two kernels while preserving the output contract.

### Controls

Same inputs, dtype, synchronization, oracle, warmup, and repetitions.

### Decision rule

Support if p50 improves at least 20% and correctness passes.

### Repository state

Run from `demo0005`.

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

p50 latency improves from 1.82 to 1.25 ms with zero mismatches.

### Artifacts

See the structured artifact references in frontmatter.

## Interpretation

### Observation

Latency improves 31% with unchanged outputs on the tested corpus.

### Interpretation

Fusion removes enough intermediate traffic and launch overhead to justify adoption.

### Limitations

Only one GPU architecture was measured.

## Outcome

SUPPORTED.

## Repository decision

KEEP.

## Next hypothesis

Confirm the improvement across a prespecified shape matrix.
