# Labcoat Experiment Footguns

Check the sections relevant to the experiment before accepting a conclusion.

## Invalid comparison

- no measured baseline
- several uncontrolled interventions
- changed dataset, corpus, split, checkpoint, shapes, or workload
- changed preprocessing
- changed metric definition
- changed correctness tolerance
- changed hardware, precision, thread count, world size, or effective batch semantics
- different benchmark harness or warmup

## Wrong code actually running

- stale process, worker, daemon, notebook, or server
- editable install/import resolves to another checkout
- container has older source
- compiled extension/kernel was not rebuilt
- build cache reused stale objects
- configuration override did not apply
- benchmark exercises another code path
- feature flag is not enabled
- cache returns a result without executing the intervention

Verify the intervention at the executed code path.

## Performance measurement errors

- timing asynchronous GPU work without synchronization
- measuring compilation/JIT in one arm but not another
- inadequate warmup
- too few repetitions
- CPU frequency/thermal state differs materially
- GPU clocks/power state differs materially
- concurrent jobs contend for resources
- input transfer included in one arm but excluded in another
- reporting only the best run
- benchmark is below timer/noise resolution
- optimizing a microbenchmark that does not represent the target workload

## Numerical/correctness errors

- speedup comes from lower precision or looser tolerance
- approximate algorithm silently changes semantics
- reference/oracle is itself wrong
- edge cases absent from correctness corpus
- NaN/Inf ignored
- nondeterministic failures treated as noise
- invariant/conservation violation not checked
- overflow/underflow regime differs

Performance is irrelevant if required correctness changed.

## Stochastic self-deception

- definitive conclusion from one noisy run
- unrecorded seed changes
- repeatedly rerunning until favorable
- selecting metric/checkpoint after inspection
- silently excluding crashed seeds or outliers
- changing confirmatory protocol after seeing data
- tuning on evaluation data

Match replication to claim strength.

## Artifact/output corruption

- new run overwrites old output
- concurrent writers share output path
- partial failure leaves plausible files
- stale checkpoint or stale result evaluated
- interrupted run treated as complete
- artifact path does not identify which run produced it
- logs are rotated/deleted before note completion

Capture evidence before it can disappear.

## External evidence

- remote object overwritten in place, so the URI now resolves to different evidence
- bucket lifecycle rule or tracking-server pruning deleted the artifact
- unversioned URI recorded, so the run that produced it is unidentifiable
- credentials or network absent at read time, so the reference cannot be checked
- remote retention shorter than the useful life of the conclusion
- local and remote copies diverge and the note does not say which was evaluated

An artifact the repository cannot verify needs an immutable identity: a digest,
a versioned URI, or an immutable run ID. Record it when the note is written, not
when someone later needs it.

## Environment drift

- dependency resolver changes versions
- compiler/runtime/CUDA changes
- hidden environment variable affects behavior
- scheduler changes resources
- different CPU/GPU topology
- changed distributed world size
- changed cache state
- changed container image

Record relevant differences rather than dumping the entire machine.

## Data/evaluation leakage

- train/validation/test membership changes
- evaluation data influences tuning
- duplicated/related examples cross splits
- preprocessing fitted on evaluation data
- benchmark subset changes between experiments
- corpus generation changes

Treat evaluation inputs as part of the experiment.

## Algorithmic benchmarking traps

- fixed-size speedup presented as asymptotic improvement
- favorable input distribution hides worst-case behavior
- benchmark excludes preprocessing/setup that dominates real use
- baseline implementation is artificially weak
- optimized implementation uses a different algorithmic contract
- memory complexity ignored
- benchmark scales one dimension while real workloads scale another

## Kernel-specific traps

- asynchronous timing
- hidden host-device copies
- tensor layout differs between arms
- compilation/autotuning included selectively
- kernel dispatch picks a different specialization
- launch geometry not recorded
- occupancy used as a goal rather than evidence
- isolated kernel improves while end-to-end runtime does not
- register pressure/spills change at untested shapes
- correctness checked only at one dtype/shape

## Resource/process leakage

Inspect relevant jobs/processes before expensive or performance-sensitive runs when they may contend for GPUs, CPUs, memory, ports, caches, files, or scheduler resources.

Do not kill unrelated work.

Record contention if it may have affected the evidence.

## Historical clutter

Do not leave:

- `foo_old`, `foo_new`, `foo_v2`
- abandoned experiment-selection flags
- commented-out implementations
- long comments explaining failed approaches
- duplicate config paths for superseded experiments
- temporary profiling code presented as architecture

Once evidence selects a direction, consolidate. Git + `notes/` preserve history.


## Multi-agent / subagent footguns

- two workers independently allocate the same sequential experiment ID
- multiple workers edit `notes/README.md`
- two writers mutate one ACTIVE note
- sibling experiments share an artifact/output directory
- competing implementations use one dirty checkout
- one worker overwrites another worker's patch or profile
- `KEEP` is interpreted as permission to merge immediately
- coordinator rewrites sibling conclusions instead of creating integration lineage
- child note lands before an unknown parent and shared history becomes invalid
- orchestration relies on conversation memory instead of durable IDs/briefs

Use `references/orchestration.md` for the concurrency contract.
