---
name: labcoat
description: Explicitly requested Labcoat experiment tracking, notes, lineage, preregistration, and evidence. Do not activate for general coding or experimentation without a request.
disable-model-invocation: true
hooks:
  UserPromptSubmit:
    - hooks:
        - type: command
          command: python3
          args: ["${CLAUDE_PLUGIN_ROOT}/skills/labcoat/scripts/labcoat-stop-hook.py", "--mode", "inject"]
          timeout: 30
  Stop:
    - hooks:
        - type: command
          command: python3
          args: ["${CLAUDE_PLUGIN_ROOT}/skills/labcoat/scripts/labcoat-stop-hook.py", "--mode", "gate"]
          timeout: 120
---

# Labcoat

**Activation:** Opt in by invoking `/labcoat`, or by explicitly invoking a parent workflow (such as `/prof-tools`) that requests and follows Labcoat's protocol. Do not start Labcoat for general coding, debugging, profiling, or experiments simply because they are empirical. The Claude plugin registers annotation hooks when `/labcoat` is invoked, not at installation. Codex sets `allow_implicit_invocation: false` in `agents/openai.yaml`; in runtimes with a broken explicit-skill selector, manually read this file only after a direct request. A parent workflow that loads this file instead of invoking the skill must explicitly run the note validator and check outstanding annotations; it must not assume the session hooks are active. Standalone skill copies and other agent runtimes must run these checks themselves unless they install their own invocation-scoped hooks.

`notes/` and Git are the experiment record; the source tree holds the selected implementation. Write the smallest record that makes an experiment understandable and reproducible. Store measurements in artifacts, not duplicated prose. Labcoat owns experiment history; domain tools (such as `prof-tools`) own measurements and correctness checks.

## Before an experiment

1. Check existing human annotations in the active Labcoat notes repository immediately upon invocation (skill-scoped hooks register too late for the invocation prompt). Read repository instructions. Retrieve bounded summaries using `find.py --text "topic" --brief --limit 8`, `--code-ref "src/*"`, or `--lineage ID --depth 1`. Use `--summary` for a direction-level outcome count and `--json` for machine-readable records. Do not dump every note or grep the full history. Record queries and relevant IDs; open only pertinent evidence. Record causal `parents` links to pertinent experiments. Check conflicting prior evidence rather than assuming the newest result is right.
2. Establish the original code, inputs, environment, primary metric, baseline, and correctness contract. Distinguish pre-existing changes from the intervention. Confirm which checkout and compiled code actually run.
3. Classify the work as `EXPLORATORY`, `CONFIRMATORY`, or `REPRODUCTION`. For confirmation, freeze hypotheses, controls, evaluation inputs, and decision rules *before* collecting results. Exploration must not silently become confirmation.
4. Create a unique experiment ID and start a compact note from `templates/experiment-note.md`, or write a short JSON spec and run `scripts/note.py start <repo> --spec <spec.json>` (recommended). Use **one note per tested hypothesis**, not per seed, benchmark iteration, kernel configuration, or autotuning trial. Put repeated measurements in a structured artifact.
5. Commit the note as `ACTIVE`, with the hypothesis, expected observation, controls, and decision rule filled and `Results` empty, **before meaningful execution**. Commit completion separately. The Git history is the preregistration evidence; never rewrite it to make a late note appear preregistered. Labcoat reports this distinction for confirmatory and reproduction experiments.

`<skill-directory>` means the installed skill's directory. Vendored scripts run with `uv run <skill-directory>/scripts/<script>.py`; otherwise supply their documented dependencies. Keep experimental notes in a separate Git repository when the production source must remain clean (see `references/note-schema.md`); don't commit notes or experimental branches into the published source history.

## Run and record

- Control inputs, workload, tolerances, compilation, warmup, concurrency, and environment as relevant. Measure the **actual objective**, not merely an attractive microbenchmark. Check applicable footguns in `references/footguns.md`; do not trade correctness for speed without an explicit contract change.
- Save complete evidence once in the experiment's own `notes/artifacts/<id>/` namespace or at an immutable external URI. Reference reports, traces, checkpoints, and logs; do **not** transcribe them into the note. Give external artifacts a digest, pinned version, or immutable run identifier.
- Record a reconstructible `code_snapshot` (commit plus preserved patch when needed) for executed repository code, and `code_refs` for the meaningful implementation, harness, correctness oracle, and analysis. Record only decision-relevant `summary_metrics`, with units and direction.
- Keep the note concise: **Hypothesis** states the prediction; **Experiment** states the intervention, controls, and replay location; **Results** states the decisive observation and links to evidence; **Interpretation → Plain-language summary** says what it means, why the evidence supports it, and what decision changes. One coherent explanation is enough. Don't repeat metric tables or restate the same conclusion in several sections. Expand only for genuine uncertainty, confounding, or surprising results.
- If evidence disagrees with prior experiments, diagnose metric/input/code/environment differences and record a linked challenge or resolution. Do not edit old conclusions to erase conflicts.

## Finish

1. Verify **execution** (correct code and inputs ran), **integrity** (complete, non-stale artifacts), and **evidence** (correctness, comparator, uncertainty, limitations). For reproductions, compare with the specified target claim.
2. Finish the note with `outcome` (`SUPPORTED`, `REJECTED`, `INCONCLUSIVE`, `BLOCKED`) and `decision` (`KEEP`, `REVERT`, `PARTIAL`, `NONE`). Prefer `scripts/note.py finish <repo> --note <path> --result <result.json>`: it requires the prior ACTIVE Git commit and writes one observation and one interpretation. Describe the reasoning once in `Interpretation`; `KEEP` applies only to the experiment branch until integration.
3. Run `uv run <skill-directory>/scripts/validate.py --active-only`. Exit 1 means invalid, 2 means it could not check; neither is a pass. A pre-registration warning is historical evidence, not something to conceal.
4. Resolve each human annotation with a reply (`applied`, `declined`, or `acknowledged`); fold material guidance into the note. Session-scoped hooks enforce unresolved guidance only after explicit `/labcoat` invocation in the Claude plugin. Without those hooks, run the vendored annotation reader/checks yourself at each decision boundary and before completion; do not claim continuous mid-run enforcement.
5. Consolidate or revert experimental changes. Do not retain stale flags, duplicate paths, disabled implementations, or historical comments in production code. Git and Labcoat preserve failed attempts.

## Concurrent work and exceptional cases

For parallel workers, **read `references/orchestration.md` before dispatch**. Give each worker its own ID, note, artifacts, and isolated Git checkout; preserve separate writer ownership and have a coordinator integrate results. Workers must not update derived indexes or rewrite sibling notes. The source repository must not acquire exploratory history merely because worktrees live elsewhere.

For frontmatter rules and external evidence, consult `references/note-schema.md`. For domain-specific failure modes, consult `references/footguns.md`. For code changing Labcoat's parser, app, or visualizations, consult `references/visualization-contract.md`. Load only the reference needed for the task.

## Token-efficient tooling

`find.py` reads existing Labcoat notes and returns bounded structured digests; it creates no index or cache. `note.py` renders the existing frontmatter and compact prose deterministically from facts, without touching application code or making Git commits. Use the scripts from the installed skill directory. Preserve separate ACTIVE and COMPLETE notes commits, validate afterward, and never substitute summaries for raw evidence.
