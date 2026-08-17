# Labcoat Worker Brief

The coordinator fills this file before dispatching one experiment worker.

## Identity

- Experiment ID:
- Worker label:
- Workstream:
- Coordinator:
- Worktree / isolated checkout:
- Branch:
- Artifact directory: `notes/artifacts/<experiment-id>/`

## Experiment definition

- Class:
- Domain:
- Direction:
- Hypothesis / question:
- Expected observation:
- Intervention:
- Controls:
- Decision rule:

## Required lineage

```yaml
parents:
  - id:
    relation:
    reason:
```

## Ownership rules

You own only:

- this experiment note;
- this experiment artifact directory;
- this isolated worktree/branch.

Do not edit sibling experiment notes.
Do not edit `notes/README.md`.
Do not write into another experiment's artifact directory.
Do not merge your branch to canonical main yourself unless the coordinator explicitly assigned integration ownership.

## Completion contract

Return:

- experiment ID;
- final state;
- outcome;
- repository decision;
- branch/commit or patch snapshot;
- exact note path;
- artifact directory;
- tests/benchmarks run;
- one-sentence headline;
- any integration concern.

A branch-local `KEEP` means the experiment justifies retaining the implementation in this workstream. It is not automatic authorization to merge over competing siblings.
