# Labcoat Contract

Labcoat notes are designed so a read-only visualization layer can be regenerated entirely from `notes/` plus repository history.

## Canonical vs derived information

Canonical:

- experiment IDs
- lifecycle state
- explicit parent edges and relation/reason
- direction
- class
- domain
- outcome
- repository decision
- headline
- code snapshot
- code refs
- artifact refs
- summary metrics
- note body

Derived by visualization tooling:

- child edges, by reverse-indexing `parents`
- semantic clusters/embeddings
- branch summaries
- current-frontier summaries
- file-centric experiment histories
- inferred relationships

Derived relationships must never be rendered as though they were explicit causal lineage.

## Minimum graph node

Each experiment node should be constructible from:

```text
id
date
state
class
domain
direction
status
decision
headline
tags
```

For `ACTIVE` notes, `status` and `decision` may be absent.

## Minimum explicit graph edge

Each edge comes from a child's `parents` entry:

```text
parent_id
child_id
relation
reason
```

## Current frontier

Labcoat should define the current frontier primarily from `state: ACTIVE` plus unresolved branch structure.

Do not infer "active" from recency alone.

## Code navigation

`code_refs` should permit:

- current repository navigation by relative path
- symbol-level navigation when supported by the editor
- historical navigation by reconstructing `code_snapshot.commit + code_snapshot.patch`

Line numbers are intentionally not canonical because they drift.

## Replay

A replay view should combine:

- `code_snapshot`
- code refs
- commands
- inputs
- configuration/environment
- artifacts
- results

Replay means reconstructing what was executed, not merely opening the current version of the repository.

## Projection rule

Labcoat must remain a projection.

It should not become the authoritative store for experiment state. If the Labcoat visualization is deleted, it must be possible to regenerate it from Labcoat notes and repository history.


## Concurrent ingestion

Labcoat treats each experiment note as an independently owned canonical record.

`notes/README.md` is not canonical input and may be absent. Labcoat derives index
views directly from experiment notes.

For concurrent writers:

- sibling notes may arrive independently;
- experiment IDs must remain unique;
- child edges are valid only when parent IDs resolve;
- artifacts remain experiment-namespaced;
- malformed in-progress writes must not replace the last valid projection.

Labcoat may display `orchestration.writer`, `workstream`, and `coordinator` as
provenance, but these fields do not create lineage edges.
