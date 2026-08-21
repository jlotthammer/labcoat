---
schema_version: 1
id: 2026-08-03-012
date: '2026-08-03'
state: COMPLETE
class: CONFIRMATORY
domain: systems
direction: end-to-end-performance
outcome: SUPPORTED
decision: KEEP
headline: Final prespecified benchmark confirms a 6.4x end-to-end speedup with exact
  outputs and improved stability.
tags:
- confirmatory
- end-to-end
parents:
- id: 2026-08-01-002
  relation: confirms
  reason: Confirms the retained cell-list contribution in the integrated system.
- id: 2026-08-02-006
  relation: confirms
  reason: Confirms the fused-kernel contribution end to end.
- id: 2026-08-02-008
  relation: confirms
  reason: Confirms numerical stability remains within tolerance.
- id: 2026-08-03-010
  relation: confirms
  reason: Confirms the SIMD scan benefit in the integrated workload.
- id: 2026-08-03-011
  relation: follow-up-to
  reason: Separates the internal performance claim from the unresolved paper target.
repository:
  branch: atlas-demo
  dirty_before: false
  pre_existing_changes: []
code_snapshot:
  commit: demo0012
  patch: null
code_refs:
- path: benchmarks/bench_pipeline.py
  symbol: confirm_end_to_end
  role: benchmark
- path: tests/test_pipeline.py
  symbol: test_pipeline_reference
  role: correctness
artifacts:
- path: notes/artifacts/2026-08-03-012/results.csv
  kind: results
  description: Recorded experiment evidence.
summary_metrics:
- name: end_to_end_speedup
  baseline: 1.0
  result: 6.4
  unit: x
  direction: higher
- name: output_mismatches
  baseline: 0
  result: 0
  unit: cases
  direction: lower
---
# Experiment 012 — Final prespecified benchmark confirms a 6

## Prior work considered

`find.py --direction end-to-end-performance` and `find.py --children-of 2026-08-01-002` surfaced `2026-08-01-002`, `2026-08-02-006`, `2026-08-02-008`, `2026-08-03-010`, `2026-08-03-011`, recorded under `parents` with the relation and reason for each. No other experiment covered this question.

## Hypothesis

The retained algorithmic, kernel, numerical, and SIMD changes jointly improve performance without changing required outputs.

## Expected observation

Frozen benchmark improves at least 5x with exact output parity and no numerical regression.

## Experiment

Run the prespecified end-to-end matrix against the original baseline.

### Controls

Frozen inputs, metrics, oracle, compiler, hardware, and retained implementations.

### Decision rule

Support only if speedup is at least 5x, mismatches are zero, and numerical tolerance passes.

### Repository state

Run from `demo0012`.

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

6.4x speedup, zero output mismatches, numerical tolerance passes.

### Artifacts

See the structured artifact references in frontmatter.

## Interpretation

### Observation

The integrated implementation meets every prespecified internal criterion.

### Interpretation

The retained changes form a coherent improved implementation despite the separate external reproduction gap.

### Limitations

Cross-platform performance remains untested.

## Outcome

SUPPORTED.

## Repository decision

KEEP.

## Next hypothesis

Cross-architecture portability is the next open direction.
