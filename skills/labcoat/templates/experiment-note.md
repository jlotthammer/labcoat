---
schema_version: 1
id: YYYY-MM-DD-8hexid
date: YYYY-MM-DD
state: ACTIVE
class: EXPLORATORY
domain: algorithm
direction: short-direction-slug
headline: "Experiment in progress."
tags: []

parents: []

# Include for concurrent/multi-agent work.
orchestration:
  writer: single-agent
  workstream: default
  coordinator: single-agent

repository:
  branch: <branch>
  dirty_before: false
  pre_existing_changes: []

code_snapshot:
  commit: <commit>
  patch: null

code_refs: []

# Write generated evidence only under:
# notes/artifacts/<experiment-id>/
artifacts: []

summary_metrics: []
---

# Experiment — Short title

## Prior work considered

The search that was run and what it returned — the `labcoat find` queries and the
experiment ids they surfaced, or "none found". This is what makes a repeated
experiment diagnosable: whether the search missed it or the result was ignored.

## Hypothesis

State one falsifiable claim or explicit question.

## Expected observation

Define each metric in plain terms on first use — its scale, its direction, and
what a good and a bad value look like — so this section reads without subfield
knowledge.

**Supports:** What should be observed if the hypothesis is supported?

**Rejects:** What should be observed if the hypothesis is rejected?

## Experiment

Describe the intervention and comparison.

### Controls

State what is intentionally held fixed.

### Decision rule

State how the evidence will map to the outcome.

### Repository state

Record pre-existing modifications, the experiment changes, and the exact code snapshot used for meaningful runs.

### Code references

Explain the important `code_refs` when their role is not obvious.

### Configuration / environment

Record only details needed to interpret or replay the result.

### Commands / replay

```bash
# Exact meaningful commands, in execution order.
```

### Inputs

Identify the actual evaluated inputs, shapes, distributions, datasets/splits, checkpoints, seeds, manifests, revisions, or workloads.

## Results

Record what was observed. Put the decision-determining numbers in
`summary_metrics` and reference artifacts for the rest — Labcoat renders CSV and
JSON artifacts as tables. Do not transcribe machine-readable numbers into prose
tables here.

### Artifacts

All writable outputs for this experiment belong under:

```text
notes/artifacts/<experiment-id>/
```

Explain the important artifacts and what evidence each contains.

## Interpretation

### Plain-language summary

Answer all three in prose a competent colleague outside this subfield can follow.
No unexplained jargon, no bare metric names.

**What does this mean?** (Logic) The claim in plain terms.

**How do you know?** (Evidence) The specific measurement that forces that claim,
with its number and the comparison it is measured against.

**Why does it matter?** (Utility) What changes because of this — a decision, a
direction now closed off, a constraint on future work. If nothing changes, say so.

### Observation

State only what the measurements directly establish.

### Interpretation

State the explanation consistent with those observations.

### Limitations

State what prevents a stronger conclusion.

## Outcome

While active, leave this section unresolved.

When finishing, set frontmatter `state` to `COMPLETE` or `ABANDONED`, add `outcome`, and explain:

`SUPPORTED`, `REJECTED`, `INCONCLUSIVE`, or `BLOCKED`.

## Repository decision

When finishing, add frontmatter `decision` and explain exactly what survives:

`KEEP`, `REVERT`, `PARTIAL`, or `NONE` (no repository changes were made).

In concurrent work, `KEEP` is branch/workstream-local until integration.

## Next hypothesis

State the next discriminating question, if any.

## Orchestration

For concurrent work, record any ownership transfer, integration constraint, or worker-specific context needed to interpret the experiment. Do not use this section as a shared progress log.
