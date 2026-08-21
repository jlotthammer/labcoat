---
schema_version: 1
id: 2026-08-02-007
date: '2026-08-02'
state: COMPLETE
class: EXPLORATORY
domain: kernel
direction: gpu-filtering
outcome: REJECTED
decision: REVERT
headline: FP16 filtering is 18% faster but violates boundary-case correctness tolerances.
tags:
- cuda
- fp16
- correctness
parents:
- id: 2026-08-02-006
  relation: challenges
  reason: Tests whether more aggressive precision can extend the confirmed gain without
    changing semantics.
repository:
  branch: atlas-demo
  dirty_before: false
  pre_existing_changes: []
code_snapshot:
  commit: demo0006
  patch: notes/artifacts/2026-08-02-007/run.patch
code_refs:
- path: src/filter_kernel.cu
  symbol: fused_filter_pairs_fp16
  role: implementation
- path: tests/test_filter_kernel.py
  symbol: test_boundary_cases
  role: correctness
artifacts:
- path: notes/artifacts/2026-08-02-007/results.csv
  kind: results
  description: Recorded experiment evidence.
- path: notes/artifacts/2026-08-02-007/run.patch
  kind: patch
  description: Exact uncommitted code used for the run.
summary_metrics:
- name: p50_latency
  baseline: 1.25
  result: 1.02
  unit: ms
  direction: lower
- name: boundary_mismatches
  baseline: 0
  result: 37
  unit: cases
  direction: lower
---
# Experiment 007 — FP16 filtering is 18% faster but violates boundary-case correctness tolerances

## Prior work considered

`find.py --direction gpu-filtering` and `find.py --children-of 2026-08-02-006` surfaced `2026-08-02-006`, recorded under `parents` with the relation and reason for each. No other experiment covered this question.

## Hypothesis

FP16 arithmetic can preserve filtering semantics while improving throughput.

## Expected observation

Latency improves without any boundary-case mismatch.

## Experiment

Use FP16 distance arithmetic inside the fused kernel.

### Controls

Same shape matrix, launch configuration, and reference oracle.

### Decision rule

Any boundary mismatch rejects the intervention regardless of speedup.

### Repository state

Run from `demo0006` plus the preserved run patch.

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

Latency improves 18%, but 37 boundary classifications differ.

### Artifacts

See the structured artifact references in frontmatter.

## Interpretation

### Observation

FP16 is faster but changes required semantics near the cutoff.

### Interpretation

The performance gain is invalid under the correctness contract.

### Limitations

Mixed-precision alternatives were not explored.

## Outcome

REJECTED.

## Repository decision

REVERT.

## Next hypothesis

Audit numerical error sources without relaxing required semantics.
