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

For `ACTIVE` notes, `outcome` and `decision` may be absent.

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

## External artifacts

An artifact `path` may be a URI rather than a repository-relative file. The
serialized `is_external` flag on each artifact distinguishes the two.

Renderers must:

- never resolve an external artifact through the repository file endpoint — it is
  a reference, not a file the repository can serve;
- link only schemes a client can actually follow (`http`, `https`), and present
  others (`s3`, `mlflow`, `dvc`, `wandb`, …) as selectable text;
- show `digest` when present, and mark an external artifact without one as
  unverified, because remote storage is mutable;
- not treat an unresolvable external reference as a missing artifact.

## Evidence rendering

Measurements live in artifacts, not in note prose. A viewer is expected to render
CSV and JSON artifacts as tables directly from the file, and to render a
directory artifact as a browsable listing rather than a missing file.

This is what keeps the note honest: a rendered table cannot disagree with the
artifact it came from, whereas a transcribed one can.

Renderers should also treat a note-body link whose target is a repository-relative
source path, optionally `path:symbol`, as a code reference that opens in an
editor, rather than as a web link.

## Note body markdown

Note bodies are Markdown. Any tool that renders them must support at least the
subset below, because experiment records legitimately need it and silently
mangling evidence is worse than not rendering it.

Required support:

- ATX headings, `#` through `######`
- fenced code blocks, with an optional language tag, rendered verbatim
- unordered and ordered lists, including indented nesting
- GitHub-flavoured pipe tables, including the alignment row (`---`, `:---`, `---:`, `:---:`)
- inline code, bold, italic, and links
- blockquotes

Tables are not optional. Results, gate evaluations, and per-replicate summaries
are inherently tabular, and a renderer that drops table structure turns a
measurement table into an unreadable run of delimiters.

Renderer requirements:

- Escape note text before applying inline rules. Note bodies are untrusted input;
  a note must never be able to inject markup or script into a viewer.
- Restrict link targets to relative paths and the `http`, `https`, and `mailto`
  schemes. Render other schemes as plain text.
- Normalise ragged table rows to the header width rather than dropping cells.
- Prefer degrading to escaped plain text over emitting broken structure.

Authors should keep to this subset. Constructs outside it — raw HTML, reference
links, footnotes, definition lists, nested tables — may not survive projection
and must not be load-bearing for an experiment's evidence.

Sections are delimited by `##` headings, so headings inside a section body must
start at `###`.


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
