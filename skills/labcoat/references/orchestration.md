# Labcoat Multi-Agent Orchestration

Use this reference whenever two or more agents/workers may create experiments concurrently.

The goal is to preserve Labcoat's append-oriented evidence graph without introducing shared mutable bookkeeping.

## Core concurrency model

Parallel workers may share **history**, but they must not share **ownership**.

Each worker gets:

- one or more preallocated/collision-safe experiment IDs;
- one experiment note per experiment;
- one experiment-specific artifact directory;
- an isolated Git worktree/checkout for code-changing work;
- explicit parent IDs and a clear workstream;
- a coordinator-defined integration boundary.

Workers never edit another worker's experiment note.

Workers never update `notes/README.md` or any other shared derived index.

## Roles

### Coordinator

The coordinator owns:

- decomposition of independent hypotheses;
- dispatch briefs;
- required parent relationships;
- optional workstream labels;
- worktree/branch allocation;
- conflict avoidance;
- comparison of sibling results;
- integration decisions;
- regeneration of derived indexes if desired.

The coordinator does not rewrite a worker's historical observation or interpretation.

### Experiment worker

A worker owns:

- its assigned experiment note;
- its assigned artifact directory;
- its isolated code checkout/worktree;
- the evidence required to finish its experiment;
- transitions of its note from `ACTIVE` to `COMPLETE` or `ABANDONED`.

The worker returns evidence and branch/commit information to the coordinator.

## ID allocation

Preferred default for concurrent work:

```text
YYYY-MM-DD-<8 lowercase hex characters>
```

Use `scripts/new-experiment-id.py`.

Example:

```text
2026-08-13-a7f2c9d1
```

This removes the shared "next sequence number" problem.

Sequential IDs remain valid for existing histories or when one coordinator reserves all IDs before dispatch.

Never let parallel workers independently scan the notes tree and choose the next integer.

## Note ownership

Exactly one active writer owns an experiment note.

A worker may update its own note:

```text
ACTIVE -> COMPLETE
ACTIVE -> ABANDONED
```

Sibling workers may read and link to the note but must not edit it.

If ownership must be transferred:

1. stop/terminate the previous writer;
2. record the takeover in the note under `Orchestration`;
3. only then allow the new writer to continue.

Never use two simultaneous writers on one note.

## Optional orchestration metadata

For concurrent work, include:

```yaml
orchestration:
  writer: kernel-worker-a
  workstream: gpu-fusion
  coordinator: main-controller
```

These are descriptive labels, not global identities. Keep them stable for the duration of the experiment.

## Artifact ownership

Every experiment writes only under:

```text
notes/artifacts/<experiment-id>/
```

Examples:

```text
notes/artifacts/2026-08-13-a7f2c9d1/results.csv
notes/artifacts/2026-08-13-a7f2c9d1/profile.nsys-rep
notes/artifacts/2026-08-13-a7f2c9d1/run.patch
```

Never let sibling experiments share a writable output directory.

Evidence stored outside the repository (S3, MLflow, DVC, W&B, ...) is referenced
by URI in the note's `artifacts` list; the same ownership rule applies — one
experiment owns its remote namespace.

If an experiment consumes another experiment's artifact, treat the upstream artifact as read-only and reference it explicitly as an input.

## Annotation ownership

Human annotations follow the same one-writer rule as notes, applied to a pair of
files per experiment:

```text
notes/annotations/<experiment-id>.jsonl          human writes, agents read
notes/annotations/<experiment-id>.replies.jsonl  the note's owner writes
```

Neither side ever writes the other's file, so no locking is required and neither
can clobber the other. Resolution state is derived (annotation ids minus replied
ids) rather than stored, so there is no shared mutable field to contend over.

Only the worker that owns the experiment note replies to its annotations. A
sibling worker may read them but must not answer on another worker's behalf.

Hooks deliver annotations to a main session. A dispatched subagent may never load
this skill, so a coordinator that spawns workers is responsible for passing
outstanding annotations into the worker brief.

## Code isolation

For code-changing parallel experiments, give every worker an isolated Git worktree or equivalent checkout.

Recommended conceptual layout:

```text
coordinator
  |
  +-- worktree exp-a -> note A -> artifacts/A/
  +-- worktree exp-b -> note B -> artifacts/B/
  +-- worktree exp-c -> note C -> artifacts/C/
```

Do not run competing code-changing experiments in one shared dirty checkout.

Read-only analysis workers may share a checkout when they do not mutate repository state or outputs.

## Dispatch contract

Before dispatching a worker, the coordinator provides:

- experiment ID;
- experiment class;
- direction;
- hypothesis/question;
- expected observation;
- intervention;
- controls;
- decision rule;
- required parent edges;
- worker/workstream label;
- worktree/branch path;
- artifact directory;
- expected return contract.

Use `templates/worker-brief.md`.

The worker may discover additional relevant parents, but it must not remove coordinator-required lineage without reporting the reason.

## Parallel siblings

Independent hypotheses may branch from the same parent:

```text
             +--> A
             |
parent ------+--> B
             |
             +--> C
```

This is normal Labcoat structure.

Each sibling produces its own outcome and branch-local `KEEP`/`REVERT`/`PARTIAL`.

A sibling `KEEP` means "retain this result as justified in this experiment's workstream," not "merge to canonical main immediately."

## Integration

When sibling results must be reconciled, prefer a new integration experiment rather than rewriting sibling notes.

Example:

```text
A --+
B --+--> integration experiment
C --+
```

The integration note can:

- compare sibling evidence;
- test combined behavior;
- select among implementations;
- establish the canonical repository decision;
- preserve the reasoning for why one branch was integrated.

This keeps branch-local evidence immutable and makes the integration decision explicit in lineage.

## Shared index policy

`notes/README.md` is derived.

Experiment workers must never edit it.

Choose one of:

1. do not keep a persistent index; use Labcoat/search;
2. coordinator regenerates the index after merging notes;
3. CI regenerates the index deterministically;
4. run `scripts/rebuild-index.py`.

If committed, treat `notes/README.md` as generated output.

Do not resolve concurrent note work by hand-merging several worker edits to the index.

## Landing concurrent notes

The safest landing order is:

1. merge/add parent notes that do not already exist;
2. merge/add child notes;
3. verify all parent IDs resolve;
4. regenerate any derived index;
5. run Labcoat validation;
6. only then integrate selected code branches.

If several independent valid notes land together, no ordering is required among siblings.

## Preserving pre-registration on landing

The proof that a hypothesis predated its result is the ordering of the note's
commits, so landing must not flatten it.

Squash-merging a worker's branch collapses the `ACTIVE` commit and the
`COMPLETE` commit into one, destroying the ordering evidence and leaving a note
indistinguishable from one backfilled at completion. Merge or rebase worker
branches so the note's own history survives, or the pre-registration guarantee
is workstream-local and does not reach the canonical branch.

This matters most in exactly the case Labcoat is built for: parallel workers
landing several experiments at once.

## Failure and recovery

### Worker crashes while note is ACTIVE

Leave the note `ACTIVE` if the worker may resume.

If abandoned, mark it `ABANDONED`, record the reason and any useful evidence, and preserve artifacts.

### Worker produces invalid note syntax

Do not mutate sibling notes to compensate.

Fix only the owning worker's note. Live Labcoat should retain the last valid graph until the note validates again.

### Parent has not landed yet

A child may exist temporarily in a worker branch, but do not merge it into the shared history until its parent IDs are resolvable.

### Two workers somehow choose the same ID

Do not merge either under an ambiguous identity.

Rename the not-yet-canonical experiment ID and its artifact namespace before landing. Never reuse an ID already present in shared history.

## Anti-patterns

Do not:

- allocate "next N" independently in parallel workers;
- let multiple workers update `notes/README.md`;
- let two writers edit one experiment note;
- share writable artifact directories;
- run competing code changes in one dirty checkout;
- treat worker `KEEP` as automatic mainline merge;
- rewrite sibling conclusions during integration;
- use inferred semantic similarity as lineage.

## Completion for a parallel batch

A parallel batch is complete when:

- every dispatched experiment is `COMPLETE`, `ABANDONED`, or explicitly still `ACTIVE`;
- all landed IDs are unique;
- all parent edges resolve;
- each note has one clear owner history;
- artifacts are namespaced;
- code-changing workers were isolated;
- sibling outcomes are preserved;
- any required integration decision is represented by an integration experiment or coordinator decision;
- derived indexes are regenerated, if used;
- shared history validates cleanly.
