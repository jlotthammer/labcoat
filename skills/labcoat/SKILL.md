---
name: labcoat
description: Use when changing code, algorithms, kernels, configuration, data, numerical methods, execution, or environment to test a hypothesis, compare alternatives, reproduce a result, diagnose behavior, or make evidence-driven performance, correctness, scientific, ML, or systems improvements.
---

# Labcoat

## Principle

Treat experimental development as hypothesis testing.

`notes/` is the durable experimental record. The source tree contains the current best implementation. Git preserves old code; Labcoat notes preserve what was believed, tested, observed, and why the direction changed.

This applies equally to ML, algorithms, numerical methods, kernels, compilers, systems, APIs, scientific software, and performance engineering.

**REQUIRED REFERENCE:** Before creating or completing an experiment note, read `references/note-schema.md`.

`<skill-directory>` below is a placeholder, not a shell variable: substitute the
absolute path reported when this skill loads ("Base directory for this skill:
..."). Scripts ship with the skill, so they are always present there, including in
a plugin install where that path is inside the plugin cache.

These scripts need either `uv` (which resolves their one dependency
automatically) or PyYAML. Each one refuses to run with an explicit message
naming the fix, so a missing dependency fails loudly rather than silently
skipping a check.

For expensive, stochastic, distributed, performance-sensitive, numerical, or hardware-sensitive work, also read `references/footguns.md`.

When two or more agents/workers may perform experiments concurrently, **REQUIRED REFERENCE:** read `references/orchestration.md` before dispatching or starting work.

## Recover context first

Before changing anything:

1. Read the repository's project instructions (`CLAUDE.md`, `AGENTS.md`, or equivalent).
2. Search prior experiments with the vendored script, not by improvising greps:

   ```bash
   uv run <skill-directory>/scripts/find.py --text "<terms>"
   uv run <skill-directory>/scripts/find.py --direction <direction>
   uv run <skill-directory>/scripts/find.py --children-of <experiment-id>
   ```

   Record the queries you ran and the ids they returned under `Prior work
   considered`. That is what makes a repeated experiment diagnosable: whether the
   search missed it or the result was ignored. Results derive from the notes on
   disk, so there is nothing to regenerate and nothing that goes stale mid-batch.
3. Establish repository state and pre-existing changes.
4. Establish the baseline needed for a valid comparison.
5. Identify the existing experiment lineage. Do not repeat work because prior evidence is inconvenient to reconstruct.
6. Note which prior results the current hypothesis would contradict if it holds. See `Conflicting results are a finding`.

Never attribute pre-existing changes to the current experiment.

## Classify the experiment

Every meaningful experiment is one of:

- **EXPLORATORY** — search, diagnosis, hypothesis generation, cheap plausibility tests.
- **CONFIRMATORY** — prespecified validation of a claim that will drive a durable conclusion or decision.
- **REPRODUCTION** — reconstruction and evaluation of a prior paper, repository, benchmark, experiment, or claimed result.

Exploratory results may motivate a claim but cannot silently become confirmatory evidence.

Before a confirmatory run, freeze the hypothesis, primary metric, comparison, evaluation inputs, intervention, controls, replication, and decision rule.

For reproduction, define the target claim and acceptance criteria before implementation. Software executing successfully is not itself reproduction.

## Define the experiment before running

Record:

- experiment class
- broader research/engineering `direction`
- hypothesis or explicit question
- expected observation
- intervention
- controls/invariants
- decision rule
- explicit parent experiment(s), when prior evidence motivated this work

Prefer the smallest experiment that discriminates among competing explanations.

If multiple variables form one inseparable intervention, say so. Do not later attribute the result to one component.

### Performance experiments: threshold the cost, measure the speedup

Never write a decision rule like "keep if ≥20% faster" when that number came from
taste rather than a requirement — it is invented, and it decides for you. Gate on
cost instead: readability, correctness, a second code path, a new invariant
someone has to maintain. Report the speedup with its uncertainty; a 5% claim from
one run is not a 5% win.

Magnitude is a counterweight, not a gate. Costing nothing owes nothing — 5%
faster and still obvious is worth keeping. Costing comprehensibility owes a large
measured win, and must name the specific thing that got worse. A package-wide
refactor for 5% is a bad trade however real the 5% is.

A numeric threshold is legitimate when it comes from a requirement rather than
from preference: "does this reach the 2x needed for the latency budget?" is a
prespecified gate because the budget exists independently of the experiment. State
where the number came from, so a reader can tell the two apart.

## Create the experiment record

For every new experiment, start from `templates/experiment-note.md`. Populate its frontmatter and pre-experiment sections before meaningful execution begins. Do not invent a parallel note format.

Use `references/note-schema.md` for field semantics, allowed values, lineage relations, code snapshots, artifact references, and completion requirements.

## Experiment identity

Every experiment gets a unique immutable ID before meaningful work begins.

For new work, prefer collision-resistant IDs:

```text
YYYY-MM-DD-<8 lowercase hex characters>
```

Generate one with:

```bash
python <skill-directory>/scripts/new-experiment-id.py
```

Existing sequential IDs remain valid. In concurrent work, do not allocate IDs by scanning for "the next number" unless a single coordinator reserves all IDs before dispatch.

Each experiment owns exactly one artifact namespace:

```text
notes/artifacts/<experiment-id>/
```

Do not share artifact directories between experiments.

## Pre-registration is a commit, not an intention

Commit the note in `ACTIVE` state, with the hypothesis and expected observation
written and `Results` still empty, **before** meaningful execution begins.

Git is then the evidence that the hypothesis predates the result. Without it,
a note whose hypothesis sections were backfilled at completion is
indistinguishable from one written in advance — and for a `CONFIRMATORY`
experiment that distinction is the whole claim.

The checkable form is a pair of commits:

1. the note's first commit contains `state: ACTIVE` with an empty `Results`;
2. the commit flipping it to `COMPLETE` is a distinct, later commit.

This holds regardless of where evidence lives, including experiments whose
artifacts are external URIs or gitignored, so it does not depend on an
`artifacts/` directory ever being committed.

Be clear about what this buys: it makes backfilling costly and auditable, not
impossible. Someone determined to fake pre-registration still can. The point is
that honest work leaves proof and dishonest work leaves a trace.

### A missed pre-registration cannot be repaired

Once a result exists, nothing can commit its hypothesis ahead of it. So a note
that lands in one commit is marked "not pre-registered" permanently, in the app
and in `validate.py`'s warnings, derived from git rather than declared in
frontmatter.

Do not rewrite history to clear that mark. Rebasing an `ACTIVE` commit ahead of
the result makes the note indistinguishable from one you actually pre-registered
— which spends the only thing this record is for. The value of the corpus is
being able to tell, later, which of your own conclusions were predicted and
which were pattern-matched after the fact. Manufacture that once and the answer
is untrustworthy everywhere, including for the notes where you were honest.

The mark is not a failure to fix. It is a true statement about weaker evidence,
and it is supposed to stay. If the question still matters, pre-register a new
note now and link the old one as a parent.

### Keeping notes out of a published repository

A published package should not carry its experiment history, but gitignoring
`notes/` removes the only thing that proves pre-registration: an ignored file
cannot be committed `ACTIVE` first.

Give the notes their own repository and symlink them in:

```bash
git init ../<project>-experiments && mkdir ../<project>-experiments/notes
mv notes/* ../<project>-experiments/notes/ 2>/dev/null; rmdir notes
ln -s ../<project>-experiments/notes notes
echo notes >> .gitignore     # no trailing slash: a symlink is not a directory to git
```

Notes stay committable, in their own history, and never enter the package
repository. Commit the note there — `cd $(dirname $(readlink -f notes))` —
under the same two-commit rule.

The vendored scripts resolve the symlink and ask the notes repository about
ordering and ownership, so run them from either root.

## Experiment boundary

Create one note when a hypothesis/question is tested and the attempt produces evidence, including informative failure.

Continue the same note for mechanical fixes needed to execute that test.

Start a new note when the hypothesis, intervention, comparison, protocol, decision rule, or scientific/engineering question changes.

OOMs, numerical instability, dependency failures, compiler failures, incorrect outputs, unexpected scaling, performance regressions, violated assumptions, and irreproducibility count as evidence when they constrain the search space.

## Lifecycle

Every experiment has a lifecycle state:

- `ACTIVE` — work or evidence collection is still in progress.
- `COMPLETE` — evidence has been interpreted and the repository decision is recorded.
- `ABANDONED` — the experiment was intentionally stopped before normal completion; record why and preserve whatever evidence was learned.

Do not mark an experiment `COMPLETE` until the applicable evidence gates and record gate pass.

## Lineage is explicit

Every experiment has a stable ID and a stable `direction`.

When prior experiments motivate the current experiment, list them under `parents` using the controlled relations in `references/note-schema.md` and state why each parent matters.

Multiple parents are allowed.

Edges belong to the child note. Do not edit an old note merely to add a later child. Labcoat or other tooling can reconstruct children by reverse-indexing parent links.

Semantic clustering may be inferred later, but inferred similarity is never a substitute for explicit causal/reasoning lineage.

## Conflicting results are a finding

When a result disagrees with a related experiment, the disagreement is itself
evidence and gets recorded. Do not quietly proceed on whichever result is
convenient, and do not treat the newer one as correct because it is newer:
recency is not evidence.

First localize the conflict, because the two kinds resolve differently:

- **Observation vs observation** — something differed in what actually ran.
  Diagnose it before interpreting either result.
- **Interpretation vs interpretation** — the measurements are compatible and the
  explanations are not. No re-run is needed; argue it from the recorded evidence.

A prior note is concrete, so check rather than speculate. Its
`code_snapshot.commit` can be checked out, its `code_refs` read, its
`summary_metrics` compared name by name and unit by unit, its artifacts verified
by digest, and its pre-registration seen for what it is.

Candidate causes, cheapest to check first:

1. The metric, unit, or direction is defined differently in the two notes.
2. The inputs differ, or the data changed under a fixed path.
3. The prior protocol never recorded something that mattered.
4. Stochastic variance: too few replicates, unfixed seed, nondeterministic
   reduction order or kernel selection.
5. The implementation differed from what the note claims. This is checkable:
   check out the snapshot and read the code.
6. Environment drift: dependency, compiler, hardware, thread count.
7. The prior conclusion outran its evidence — a single run, selection across many
   comparisons, or an interpretation never pre-registered.

The most common answer is that the two experiments measured different things. The
next most common is that one of them is wrong.

Record the outcome as a new note linked with `challenges` or `resolves`, stating
which observation you now believe and why, and what would distinguish the
remaining explanations. Never edit the prior note to agree with you.

If the evidence does not settle it, say so: `INCONCLUSIVE` with the discrepancy
described is worth more than a resolution you cannot support. A challenge that
fails to overturn a prior result is also a finding — say that the prior result
survived and on what basis.

## Record code and evidence as navigable references

Determine touched files from repository state, not memory.

Keep distinct:

- pre-existing changes
- experiment changes
- generated artifacts

For files that materially define the intervention, correctness oracle, benchmark, configuration, or analysis, record a structured `code_ref` with repository-relative path, role, and symbol when useful.

For important logs, profiles, plots, checkpoints, generated data, traces, patches, and reports, record structured artifact references under the experiment's artifact namespace.

When a claim in the prose depends on a specific implementation, link it inline:
`[decision_rule](analysis/audit.py:decision_rule)`, so a reader can check the
logic against the claim.

Record the exact executed source tree with `code_snapshot`:

- `commit` is the commit on which the run was based.
- `patch` is a path to a preserved patch applied on top of that commit, or `null` if the run used the commit exactly.

`commit + patch` must be sufficient to reconstruct the code that produced the evidence.

## Evidence strength

The conclusion must not be stronger than the experiment.

Separate:

1. **run status** — did the intended experiment execute?
2. **observation** — what was measured?
3. **interpretation** — what explanation is consistent with it?
4. **outcome** — what does the evidence say about the hypothesis?

Outcome is exactly one of:

- `SUPPORTED`
- `REJECTED`
- `INCONCLUSIVE`
- `BLOCKED`

Repository decision is exactly one of:

- `KEEP`
- `REVERT`
- `PARTIAL`
- `NONE` — the experiment made no repository changes whose disposition matters

A successful command can reject a hypothesis. A failed command can support a prediction about failure behavior.

Every completed note must also state its evidence in plain language, under
`Interpretation` → `Plain-language summary`, answering three questions for a
competent colleague outside the subfield:

1. **What does this mean?** (Logic) — the claim, without jargon or bare metric names.
2. **How do you know?** (Evidence) — the specific measurement that forces it, with its number and its comparison.
3. **Why does it matter?** (Utility) — what decision, direction, or constraint changes. "Nothing changes" is a valid answer; say it explicitly.

It restates the evidence; it must not overstate the outcome or contradict `Observation` or `Limitations`.

State measurements by reference, not transcription. Put the few
decision-determining numbers in `summary_metrics` and cite the artifact for the
rest; a transcribed table can silently drift from the artifact it describes and
cannot be checked against it. Reserve prose for judgement: what a number means,
why it settles the question, what it does not establish.

Define a metric in plain terms on first use — its scale, its direction, and what
a good and a bad value look like — so the decision rule is readable without
subfield knowledge.

## Human guidance

A human may annotate an experiment while it is running. Annotations arrive as
append-only records at:

```text
notes/annotations/<experiment-id>.jsonl          human-owned, never write to it
notes/annotations/<experiment-id>.replies.jsonl  yours, append only
```

Human guidance takes precedence over your current plan. It is not a suggestion
to weigh against your own reasoning; it redirects the work.

Answer every annotation by appending a reply with an `action`:

- `applied` — the guidance changed what you did.
- `declined` — you did not follow it, with the reason in the reply body.
  Declining is legitimate; ignoring is not.
- `acknowledged` — read and understood, no action required.

An unanswered annotation blocks completion. So does an unreadable one: a line
that cannot be parsed may be the most important instruction you were given, so
report it to the human instead of skipping it.

**Fold material guidance into the note.** When an annotation changes the
hypothesis, protocol, or interpretation, write that into the note you own and
cite the annotation id. The annotation file is a transport, not the record. If
the reasoning behind a change lives only in an annotation, the note — which is
canonical — is incomplete.

Annotations are not a conversation. One annotation states one piece of guidance
and receives one settled reply.

## Keep / revert discipline

Every non-active experiment ends with an explicit repository decision.

- **KEEP** — the experiment's retained implementation is justified within that experiment's branch/workstream.
- **REVERT** — remove the experimental implementation; preserve knowledge in Git + notes.
- **PARTIAL** — retain only the explicitly justified subset and consolidate it.

In concurrent work, a worker's `KEEP` does **not** authorize an immediate merge to the canonical branch. Competing results are reconciled by the coordinator or a later integration experiment.

Never keep competing implementations, obsolete flags, duplicate configs, or commented-out branches "for reference."

Source comments explain the implementation that exists now, not the chronology that produced it.

## Shared derived files

Experiment workers write their own note and their own artifact namespace only.

`notes/README.md`, dashboards, summaries, and indexes are **derived views**, not experiment-owned state. Workers must not update them.

`scripts/rebuild-index.py` produces a **human-readable** table for people
browsing the repository. It is not a search tool and must not be used as one: it
carries no `parents` column, so it cannot answer lineage questions, and a worker
must never regenerate it mid-batch, which means it is stale exactly when a
parallel batch is running. Use `scripts/find.py` for anything an agent needs.

If a human-readable index is desired, regenerate it after note changes with:

```bash
python <skill-directory>/scripts/rebuild-index.py /path/to/repository
```

Labcoat may also derive the same index dynamically from the notes.

## Tooling and visualization compatibility

When implementing, modifying, or validating software that consumes Labcoat notes, builds lineage/index/search views, or otherwise projects experiment history, read `references/visualization-contract.md`.

Labcoat notes remain canonical. Visualizations, indexes, caches, embeddings, and other derived projections must not become authoritative experiment state.

## Evidence gates

Do not claim completion until all applicable gates pass:

1. **Execution** — verify the intended checkout, code path, configuration, inputs, compiled code, workers, and cache state actually ran.
2. **Integrity** — verify outputs are complete, valid, non-stale, non-overwritten, and associated with the intended run.
3. **Evidence** — verify baseline/comparison, metric definitions, controls, uncertainty, correctness checks, and artifacts support the stated conclusion.
4. **Reproduction** — when applicable, evaluate the predefined target claim and record departures from the source method.
5. **Record** — complete lifecycle state, lineage, code snapshot, code refs, artifacts, outcome, and repository decision.
6. **Human guidance** — every annotation on this experiment has a recorded reply. See below.

Gates 1-4 are claims about what ran and only you can attest to them. The record
gate is mechanical, so run it rather than asserting it:

```bash
uv run <skill-directory>/scripts/validate.py --active-only
```

Exit 0 valid, 1 invalid, 2 could not check. It checks field vocabularies, that
parent ids resolve, that artifact paths exist or carry a digest, and that a
decision implies a code snapshot. It is vendored with this skill so it works
without the `labcoat` application installed.

Pre-registration is reported as a warning and never fails the exit code. It is
the one finding no one can act on: by the time it can be evaluated, the ordering
it describes is already fixed. Do not try to clear it — see below.

Completion is evidence-based, not confidence-based.

## After every meaningful experiment

Before branching to the next question:

1. Verify what actually ran.
2. Capture results and artifacts before they can be overwritten.
3. Determine touched files from repository state.
4. Complete the structured note owned by this experiment.
5. Classify the outcome.
6. Decide `KEEP`, `REVERT`, or `PARTIAL` (or `NONE` if no repository changes were made).
7. Consolidate or revert the experiment's source tree/worktree.
8. Choose the next hypothesis from the evidence.

Do not update shared indexes from an experiment worker.
Do not accumulate an undocumented queue of completed experiments.
