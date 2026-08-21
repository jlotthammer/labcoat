---
schema_version: 1
id: 2026-08-03-011
date: '2026-08-03'
state: COMPLETE
class: REPRODUCTION
domain: reproduction
direction: paper-benchmark-reproduction
outcome: INCONCLUSIVE
decision: PARTIAL
headline: The rebuilt pipeline matches correctness but reaches 92% of the paper's
  reported throughput.
tags:
- reproduction
- benchmark
parents:
- id: 2026-08-01-002
  relation: extends
  reason: Uses the retained cell-list algorithm.
- id: 2026-08-02-006
  relation: extends
  reason: Uses the confirmed fused GPU filtering path.
- id: 2026-08-03-010
  relation: extends
  reason: Uses the retained two-phase SIMD scan.
repository:
  branch: atlas-demo
  dirty_before: false
  pre_existing_changes: []
code_snapshot:
  commit: demo0011
  patch: null
code_refs:
- path: benchmarks/bench_pipeline.py
  symbol: reproduce_paper_target
  role: benchmark
- path: tests/test_pipeline.py
  symbol: test_pipeline_reference
  role: correctness
artifacts:
- path: notes/artifacts/2026-08-03-011/results.csv
  kind: results
  description: Recorded experiment evidence.
summary_metrics:
- name: throughput_fraction_of_paper
  baseline: 1.0
  result: 0.92
  unit: fraction
  direction: target
---
# Experiment 011 — The rebuilt pipeline matches correctness but reaches 92% of the paper's reported throughput

## Prior work considered

`find.py --direction paper-benchmark-reproduction` and `find.py --children-of 2026-08-01-002` surfaced `2026-08-01-002`, `2026-08-02-006`, `2026-08-03-010`, recorded under `parents` with the relation and reason for each. No other experiment covered this question.

## Hypothesis

The reconstructed pipeline can reproduce the paper's throughput within plus or minus 5% while preserving correctness.

## Expected observation

Throughput ratio lies between 0.95 and 1.05 and correctness passes.

## Experiment

Run the reconstructed paper-matched benchmark using retained components.

### Controls

Paper-matched problem size and documented settings; departures recorded explicitly.

### Decision rule

Support only if correctness passes and throughput lies within plus or minus 5%.

### Repository state

Run from `demo0011`.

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

Correctness passes; throughput reaches 92% of the reported value.

### Artifacts

See the structured artifact references in frontmatter.

## Interpretation

### Observation

The implementation is close but outside the prespecified reproduction tolerance.

### Interpretation

The capability is substantially reproduced but the external performance claim remains unresolved.

### Limitations

Exact original compiler and GPU clock behavior are unavailable.

## Outcome

INCONCLUSIVE.

## Repository decision

PARTIAL.

## Next hypothesis

Confirm internal end-to-end improvement separately from the external reproduction gap.
