---
schema_version: 1
id: 2026-08-03-7c4e9a12
date: '2026-08-03'
state: COMPLETE
class: EXPLORATORY
domain: systems
direction: end-to-end-performance
outcome: SUPPORTED
decision: NONE
headline: Production traces confirm the retained pipeline is bound by ingest, not by
  neighbor search.
tags:
- observation
- production
- profiling
parents:
- id: 2026-08-03-012
  relation: motivated-by
  reason: The retained end-to-end pipeline needed confirmation against real traffic
    rather than the benchmark corpus.
repository:
  branch: atlas-demo
  dirty_before: false
  pre_existing_changes: []
code_refs: []
artifacts:
- path: s3://atlas-demo-traces/2026-08-03/ingest-profile.parquet
  kind: profile
  description: Production request traces sampled over 24 hours.
  digest: sha256:4f1c9a02bd7e5511aa38c0f2e6b41d9c7a05e83bb1d24f6708c9ea3517d0b642
- path: mlflow://run/9f2c1a44bd7e/artifacts/latency-breakdown.json
  kind: results
  description: Stage latency breakdown produced by the observability pipeline.
  digest: etag:"d41d8cd98f00b204e9800998ecf8427e"
summary_metrics:
- name: ingest_share_of_p95
  baseline: 0.35
  result: 0.71
  unit: fraction
  direction: higher
---

# Experiment 2026-08-03-7c4e9a12 — Where production latency actually goes

## Prior work considered

`find.py --direction end-to-end-performance` returned `2026-08-03-012`, and
`find.py --children-of 2026-08-03-012` returned nothing, so no observation of the
retained pipeline existed yet. `find.py --text "production"` returned no
experiments.

## Hypothesis

The retained pipeline's tail latency in production is dominated by ingest rather
than by neighbor search, contrary to what the benchmark corpus suggested.

## Expected observation

**Supports:** ingest accounts for a clear majority of p95 latency in production
traces.

**Rejects:** neighbor search remains the dominant stage, meaning the benchmark
corpus was representative after all.

## Experiment

Purely observational. No repository code was changed, written, or executed: the
traces come from the existing observability pipeline and the breakdown was
computed by that pipeline, not by anything in this tree.

This is what `decision: NONE` is for — there is no code whose disposition needs
recording. Because no `code_refs` are named, `code_snapshot` is legitimately
absent; a note that pointed at repository code while holding executed evidence
would be required to carry one.

Both artifacts live outside the repository and carry a `digest`, since remote
storage is mutable and a bare URI would record where the evidence lived rather
than which evidence it was.

## Results

Ingest accounts for 0.71 of p95 latency, against 0.35 in the benchmark corpus.
Neighbor search is the second stage at 0.14. See the artifacts for the
per-stage breakdown.

## Interpretation

### Plain-language summary

**What does this mean?** (Logic) The slow part in production is getting data in,
not searching it. The benchmark suggested the opposite.

**How do you know?** (Evidence) Real request traces over 24 hours put ingest at
71% of the slowest 5% of requests, versus 35% on the benchmark corpus.

**Why does it matter?** (Utility) Further optimization of neighbor search would
buy little in production. It redirects the next experiment toward ingest, and it
means the benchmark corpus is not representative of real traffic.

### Observation

Production p95 attribution differs materially from the benchmark corpus: ingest
0.71 versus 0.35, with neighbor search second at 0.14.

### Interpretation

The benchmark corpus under-represents payload size and arrival burstiness, so it
overstates the share attributable to search.

### Limitations

Twenty-four hours of one deployment. No causal intervention was performed, so
this establishes attribution under current conditions and not what would happen
if ingest were changed.

## Outcome

**SUPPORTED** — ingest dominates production tail latency.

## Repository decision

**NONE** — nothing in the repository was changed, so there is no disposition to
record. The observation is the entire contribution.

## Next hypothesis

Whether batching at the ingest boundary reduces p95 without raising p50, which
would be a code-changing experiment and therefore carries a real decision.
