---
schema_version: 1
id: 2026-08-03-009
date: '2026-08-03'
state: COMPLETE
class: EXPLORATORY
domain: compiler
direction: simd-scan
outcome: BLOCKED
decision: REVERT
headline: Compiler auto-vectorization remains blocked by a loop-carried dependency.
tags:
- simd
- compiler
- blocked
parents:
- id: 2026-08-02-008
  relation: follow-up-to
  reason: CPU profiling after compensated summation identified the scan loop as a
    useful target.
repository:
  branch: atlas-demo
  dirty_before: false
  pre_existing_changes: []
code_snapshot:
  commit: demo0009
  patch: null
code_refs:
- path: src/simd_scan.cpp
  symbol: scan_candidates
  role: implementation
artifacts:
- path: notes/artifacts/2026-08-03-009/compiler.txt
  kind: log
  description: Recorded experiment evidence.
summary_metrics: []
---
# Experiment 009 — Compiler auto-vectorization remains blocked by a loop-carried dependency

## Prior work considered

`find.py --direction simd-scan` and `find.py --children-of 2026-08-02-008` surfaced `2026-08-02-008`, recorded under `parents` with the relation and reason for each. No other experiment covered this question.

## Hypothesis

Compiler auto-vectorization can accelerate the candidate scan without changing its API.

## Expected observation

Vectorizer diagnostics show a vectorized hot loop and benchmark speedup.

## Experiment

Restructure local expressions and compile with vectorization diagnostics.

### Controls

Same algorithm, inputs, compiler version, and optimization flags.

### Decision rule

BLOCKED if the compiler still reports an unavoidable loop-carried dependency.

### Repository state

Run from `demo0009`.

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

The compiler retains a loop-carried dependency and does not vectorize.

### Artifacts

See the structured artifact references in frontmatter.

## Interpretation

### Observation

No SIMD code is generated for the hot loop.

### Interpretation

Auto-vectorization is blocked; explicit algorithmic restructuring is needed.

### Limitations

Only the production compiler was considered.

## Outcome

BLOCKED.

## Repository decision

REVERT.

## Next hypothesis

A two-phase scan may remove the dependency.
