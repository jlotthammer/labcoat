---
schema_version: 1
id: 2026-08-02-008
date: '2026-08-02'
state: COMPLETE
class: EXPLORATORY
domain: numerics
direction: numerical-stability
outcome: SUPPORTED
decision: KEEP
headline: Compensated accumulation reduces worst-case energy error 46x with a 2.3%
  CPU cost.
tags:
- numerics
- summation
parents:
- id: 2026-08-02-007
  relation: motivated-by
  reason: Boundary tests prompted a broader audit of numerical error sources rather
    than relaxing precision.
repository:
  branch: atlas-demo
  dirty_before: false
  pre_existing_changes: []
code_snapshot:
  commit: demo0008
  patch: null
code_refs:
- path: src/summation.py
  symbol: compensated_sum
  role: implementation
- path: tests/test_summation.py
  symbol: test_compensated_against_high_precision
  role: correctness
artifacts:
- path: notes/artifacts/2026-08-02-008/results.csv
  kind: results
  description: Recorded experiment evidence.
summary_metrics:
- name: max_abs_error
  baseline: 0.0046
  result: 0.0001
  unit: energy
  direction: lower
- name: runtime_overhead
  baseline: 0.0
  result: 0.023
  unit: fraction
  direction: lower
---
# Experiment 008 — Compensated accumulation reduces worst-case energy error 46x with a 2

## Prior work considered

`find.py --direction numerical-stability` and `find.py --children-of 2026-08-02-007` surfaced `2026-08-02-007`, recorded under `parents` with the relation and reason for each. No other experiment covered this question.

## Hypothesis

CPU accumulation order causes small energy drift and can be improved cheaply with compensated summation.

## Expected observation

Worst-case error falls at least 10x for less than 5% runtime overhead.

## Experiment

Replace naive scalar accumulation with compensated summation.

### Controls

Same input ordering, high-precision oracle, compiler, and corpus.

### Decision rule

Support if error improves at least 10x and overhead remains below 5%.

### Repository state

Run from `demo0008`.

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

Worst-case error falls 46x; CPU overhead is 2.3%.

### Artifacts

See the structured artifact references in frontmatter.

## Interpretation

### Observation

Compensation materially improves accuracy within the cost budget.

### Interpretation

The stability improvement is worth retaining independently of the rejected FP16 path.

### Limitations

Vectorized compensated variants were not benchmarked.

## Outcome

SUPPORTED.

## Repository decision

KEEP.

## Next hypothesis

Optimize another CPU hot loop without giving back numerical correctness.
