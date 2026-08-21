---
schema_version: 1
id: 2026-08-02-004
date: '2026-08-02'
state: COMPLETE
class: EXPLORATORY
domain: kernel
direction: gpu-filtering
outcome: SUPPORTED
decision: KEEP
headline: Profiling shows distance filtering now accounts for 46% of end-to-end time.
tags:
- cuda
- profiling
parents:
- id: 2026-08-01-002
  relation: motivated-by
  reason: Removing CPU candidate-generation cost exposed GPU filtering as the next
    bottleneck.
repository:
  branch: atlas-demo
  dirty_before: false
  pre_existing_changes: []
code_snapshot:
  commit: demo0004
  patch: null
code_refs:
- path: src/filter_kernel.cu
  symbol: filter_pairs
  role: implementation
- path: benchmarks/bench_pipeline.py
  symbol: benchmark_pipeline
  role: benchmark
artifacts:
- path: notes/artifacts/2026-08-02-004/profile.txt
  kind: profile
  description: Recorded experiment evidence.
summary_metrics:
- name: filter_fraction
  baseline: 0.46
  result: 0.46
  unit: fraction
  direction: lower
---
# Experiment 004 — Profiling shows distance filtering now accounts for 46% of end-to-end time

## Prior work considered

`find.py --direction gpu-filtering` and `find.py --children-of 2026-08-01-002` surfaced `2026-08-01-002`, recorded under `parents` with the relation and reason for each. No other experiment covered this question.

## Hypothesis

The optimized CPU path shifts the bottleneck to GPU distance filtering.

## Expected observation

Filtering should consume more than 35% of end-to-end runtime.

## Experiment

Profile the full pipeline after adopting cell lists.

### Controls

Same N=100k workload and canonical cell-list implementation.

### Decision rule

Support if filtering exceeds 35% of wall time.

### Repository state

Run from `demo0004`.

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

Filtering accounts for 46% of wall time.

### Artifacts

See the structured artifact references in frontmatter.

## Interpretation

### Observation

GPU filtering is the largest remaining measured component.

### Interpretation

Kernel work is now a higher-value target than more CPU micro-optimization.

### Limitations

One GPU architecture was profiled.

## Outcome

SUPPORTED.

## Repository decision

KEEP.

## Next hypothesis

Fuse distance calculation and compaction to reduce launch and memory traffic.
