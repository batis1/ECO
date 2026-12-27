# Archive Triage | Technical and research specification

Decision draft, 2 December 2026. **Implement the archive reader and strongest static strategy first.** Ship a research artifact that can recommend one scan, several adaptive questions, a precomputed summary, or abstention. An always-adaptive wizard would encode the answer before running the experiment.

## 1. Scope and empirical claim

Given an immutable archive snapshot, an incident window, a finite catalog of executable features and a hypothesis vocabulary, choose legal retrieval actions and return a calibrated service/fault diagnosis or abstention. The unit is a completed investigation. The algorithm diagnoses distinguishable hypotheses under a specified model. A high posterior is not proof of causation, and a matching error message is not a source-level root cause.

**Preregistered candidate hypothesis.** With disjoint service/time partitions, heterogeneous matched archive sizes and confusable symptoms that often separate after one cheap query, an overlap-aware policy will consume less mean investigation CPU at matched selective accuracy and coverage than the best validation-selected static strategy. Its advantage should disappear or reverse for high-overlap predicates on small warm archives with costly query startup. Use independent runs to test both directional predictions. CPU is the primary cost; device reads and elapsed time are separate secondary outcomes. Do not choose the metric on which the method happens to win.

**Suggested decision margins**, to freeze after a feasibility pilot and before test access: target at least 90% accuracy among answered cases and at least 75% coverage. Require the lower bound of a paired 95% interval for relative CPU savings to exceed 10% in the preregistered selective regime, with accuracy and coverage inferior by no more than two percentage points to the comparator. These are design choices, not results. If no method reaches the target, publish risk–coverage curves and label the primary claim unsupported. Compare against precomputation at several disclosed reuse counts. Distinguish prospective choice (select comparator on validation) from a hindsight lower envelope.

## 2. Source investigation and ownership

The code audit used public GitHub source, revision history, schemas and issue reports. Branch heads are evidence of development, not a compatibility promise. The only backend actually exercised for this draft was the official Linux CLP core v0.14.1. No Metalog deployment or Laravel runtime benchmark was run.

| Source inspected | Implementation and changes | Decision for Archive Triage |
|---|---|---|
| [YScope organization](https://github.com/y-scope), [CLP workspace](https://github.com/y-scope/clp/tree/90b89523592a6173440a83e4e82dc93f5a09a04c), [archival benchmarks](https://github.com/y-scope/log-archival-bench) | CLP owns the representation, candidate record search and distributed execution. Recent [API polling refactor](https://github.com/y-scope/clp/commit/90b89523592a6173440a83e4e82dc93f5a09a04c) and [job recovery refactor](https://github.com/y-scope/clp/commit/5b3bffa540420db2bbc9e2e050bbe0cb3bef2875) matter for cancel/retry. [Issue 2754](https://github.com/y-scope/clp/issues/2754) concerns keeping task graphs paired with inputs. | Call the pinned CLI first. Optionally implement the [documented REST contract at this revision](https://github.com/y-scope/clp/blob/90b89523592a6173440a83e4e82dc93f5a09a04c/docs/src/_static/generated/api-server-openapi.json) for POST /query, POST /query/stream, job cancellation and results. Capability-test the actual deployed version. Do not write another CLP scheduler. |
| [Metalog](https://github.com/y-scope/metalog/tree/ae8c3b3cfda53f20fdd4918c71f8f44933ff2245) | Go metastore, MariaDB/MySQL metadata, lifecycle and consolidation. [Head change](https://github.com/y-scope/metalog/commit/ae8c3b3cfda53f20fdd4918c71f8f44933ff2245) moves storage initialization; the [preceding change](https://github.com/y-scope/metalog/commit/0698e8560714f34f891987e6ea84865bb4410ed3) separates Kafka sources from table configuration. No issue records returned by the scoped GitHub issue search during inspection. | Use optional read-only metadata; neither fork the metastore nor put it on the critical path for the first evaluation. See contract below. |
| [RCAEval](https://github.com/phamquiluan/RCAEval/tree/3c3e25f3f50a511beb777117b63ead4acb8fdf5a), [1.12.3 change](https://github.com/phamquiluan/RCAEval/commit/3c3e25f3f50a511beb777117b63ead4acb8fdf5a) | Case folders, telemetry readers and multiple baseline algorithms. [Issue 100](https://github.com/phamquiluan/RCAEval/issues/100) reports an export failure on case names; [102](https://github.com/phamquiluan/RCAEval/issues/102) asks about runtime and reproduction settings. These are reports, not independently reproduced defects. | Import from a pinned index with explicit fields; never parse an answer out of the directory name in planner code. Record telemetry access, hardware and timeouts for comparisons. |
| [Laravel Rust skeleton](https://github.com/laravel/rust/blob/af5a71e6cc376e17101377af2498388d3012c1b6/Cargo.toml) | Rust 2024 application library, declared Rust 1.99, framework 0.1 dependency and explicit feature selection. Recent [404 handling change](https://github.com/laravel/rust/commit/af5a71e6cc376e17101377af2498388d3012c1b6); [119](https://github.com/laravel/rust/issues/119) asks about self-contained binaries. | Pin the framework app and its toolchain independently of the starter CLI. Package CLP, assets and migrations explicitly. Do not promise a self-contained deployment solely from the Rust binary. |
| [Laravel framework crates](https://github.com/laravel/rust-framework/tree/3693a2dc291f2c0508ca3209cac50f0087fa7f05/crates) | Core/HTTP, database, queue, workflow and related crates are distinct. The [SQLite configuration change](https://github.com/laravel/rust-framework/commit/3693a2dc291f2c0508ca3209cac50f0087fa7f05) illustrates why busy timeouts and durability settings must be pinned. [Issue 506](https://github.com/laravel/rust-framework/issues/506) concerns typed frontend route actions. | Use documented routes, models, policies, queue jobs and Inertia. Own a versioned wire schema. Do not assume automatic frontend type generation or exactly-once workflow side effects. |

### Metalog as an optional cost-model input

The actual [metadata protobuf](https://github.com/y-scope/metalog/blob/ae8c3b3cfda53f20fdd4918c71f8f44933ff2245/proto/metadata.proto) lists tables, dimensions, aggregates and sketches. The [split protobuf](https://github.com/y-scope/metalog/blob/ae8c3b3cfda53f20fdd4918c71f8f44933ff2245/proto/splits.proto) defines SplitQueryService.StreamSplits, a server stream with projections, a validated metadata filter, optional sketch expression, cursor, limit and ordering. Returned fields include time bounds, record count, IR/archive locations and sizes, state, dimensions, typed aggregates and final statistics including truncation. [Engine source](https://github.com/y-scope/metalog/blob/ae8c3b3cfda53f20fdd4918c71f8f44933ff2245/query/engine.go) implements keyset paging and sketch checks; [sketch parsing](https://github.com/y-scope/metalog/blob/ae8c3b3cfda53f20fdd4918c71f8f44933ff2245/query/sketch.go) restricts expressions. This is an existing physical optimization layer.

Generate a read-only gRPC client from those pinned protos. Discover supported dimensions and aggregates before constructing filters. Map time ranges, known exact dimensions and compatible equality predicates conservatively. The metadata SQL fragment and record-level KQL are different languages. Unsupported record predicates must produce a superset of possible files. Group returned IR rows by the verified immutable archive identity before summing bytes: multiple records can point at one consolidated archive. Budget catalog calls, bytes and cursor traversal. A truncated/incomplete stream, expired data, stale mapping or unsupported sketch makes absence **unknown**. A positive Bloom test is not a match. Use sketches for pruning only after no-false-negative parity tests for the chosen mapping.

The candidate-set intersection and union help price shared scans. File size is a predictor, not measured I/O. A proven exact aggregate over the same immutable window may answer a feature, but this becomes a summary strategy and must be charged accordingly. No inspected interface returns diagnostic posterior probabilities, correlation between fault classes, a frozen global snapshot, or a cross-engine consistency guarantee. Materialize a versioned manifest of content hashes and eligible archives at ingestion. Reject changed objects, deduplicate consolidation transitions and fall back to unpruned full scope if metadata freshness cannot be established. Week-five go/no-go: compare every feature with metadata enabled and disabled, including missing sketches and partial consolidation. One wrong exclusion blocks optimization. Keep a simple local manifest as the mandatory baseline.

### Prior art and the residual question

* [SherLog](https://www.eecg.toronto.edu/~yuan/papers/asplos10-sherlog.pdf) uses code and sparse observations to constrain execution. [Log20](https://www.eecg.utoronto.ca/~yuan/papers/log20.pdf) optimizes uncertainty about program paths under an instrumentation budget. [Kairux and the inflection-point hypothesis](https://www.eecg.toronto.edu/~stumm/Papers/Zhang-sosp-19.pdf) employ comparable passing executions, reproduction and slicing. [Production failure analysis](https://www.usenix.org/system/files/conference/osdi14/osdi14-paper-yuan.pdf) motivates realistic fault handling. Archive Triage chooses evidence to read after logging. It lacks the inputs needed to reproduce source-level localization.
* [CLP](https://www.usenix.org/conference/osdi21/presentation/rodrigues) exploits repetition in text logs; [μSlope](https://www.usenix.org/conference/osdi24/presentation/wang-rui) groups semi-structured records by schema. Predicate overlap, layout and selected columns change costs. No new compression format is proposed. Selective decoding is not zero decompression.
* [Sequential design](https://statistics.stanford.edu/technical-reports/sequential-design-experiments), [active diagnosis](https://research.ibm.com/publications/real-time-problem-determination-in-distributed-systems-using-active-probing) and [decision-theoretic troubleshooting](https://www.microsoft.com/en-us/research/publication/decision-theoretic-troubleshooting/) already formalize choosing an informative next action. Here queries observe immutable historical evidence; they cannot repair or perturb the failed service.
* [Adaptive submodularity](https://arxiv.org/abs/1003.3967), [equivalence-class determination](https://proceedings.neurips.cc/paper_files/paper/2010/hash/1e6e0a04d20f50967c64dac2d639a577-Abstract.html) and [correlated noisy tests](https://proceedings.mlr.press/v54/chen17b.html) give useful objectives and guarantees under specific assumptions. Ordinary entropy gain with correlated evidence, nonadditive cost and cache state does not inherit them. Include edge-cutting or a decision-region baseline when a finite realization table and deterministic test outcomes are available.
* [Sellis on multi-query optimization](https://www.cs.cmu.edu/~natassa/courses/15-721/papers/sellis88.pdf) and [Roy et al. on common subexpression reuse](https://arxiv.org/abs/cs/9910021) already exploit shared work. The proposed contribution is a reproducible comparison between sharing physical archive work and preserving the option to stop early, at equal diagnostic risk. A new greedy ratio, another dashboard, or a wrapper around Metalog is not a novelty claim.

## 3. Mathematical model

Let H be a finite mutually exclusive label space. For multiple faults a label is a set of fault instances, capped at size two initially. Include healthy, and reserve a separately evaluated unknown outcome. An unknown class with no representative data cannot be assigned calibrated probabilities by naming it. Define priors from training frequencies or declared deployment priors, and report both. A latent realization Z contains nuisance conditions, presence of telemetry and the **joint** vector of possible query answers. For a fixed snapshot a query is observationally deterministic; uncertainty concerns which realization generated the incident. Across executions CPU/cache costs can still vary.

At time t the history h records actions, observed outcomes, errors and provenance. The physical state s records permitted archives, cached results, prior actions, remaining resource budget and concurrent load regime. Action a=(S,p) chooses a set of features S and physical plan p (singles, fused projected retrieval, precomputed lookup). Its preconditions may require a known identifier or an earlier answer. Let y be a vector of counts, bins or categorical outcomes, with no-match, censored and unavailable distinguished. For likelihood L(y|i,h,a), update

    b'(i) = b(i) L(y|i,h,a) / sum_j b(j) L(y|j,h,a).

Zero denominator triggers abstention/model-mismatch; no silent reset. In the first implementation maintain posterior weights over whole training realizations, marginalize to H, use explicit smoothing validated out of sample, and retain original probabilities for calibration. Model timeouts as observations only if their class dependence was validated; otherwise treat them as censored and charge cost. Avoid using inference-time access to a precomputed answer vector for the actual incident.

For histories with positive predictive probability, expected information gain in bits is

    G(S|h) = H(b) - sum_y P(y|h,S) H(b_y) = I(H;Y_S | h).
    G({i,j}|h) = G(i|h) + I(H;Y_j | h,Y_i).

The second term averages over answers to i. Duplicate predicates have zero additional gain. For a counterexample, let two independent fair observed bits X,Y define H=X XOR Y. Each alone has zero information about H, together they reveal one bit, and after X the marginal value of Y increases. A one-step policy with a positive query price quits immediately. Even independent diagnostic evidence can have shared physical costs. If two individually feasible plans read the same partition, cost of the pair can be much lower than the sum. Conversely a broad disjunction can destroy pruning and increase output; never force subadditivity. An information-maximizing question need not change the optimal *decision*, especially with asymmetric harms.

Define decision loss L(d,i), including an abstention cost, and Bayes risk R(b)=min_d sum_i b(i)L(d,i). Equal misclassification penalty 1 and abstention loss r imply choosing the best label only when 1-max(b) <= r under a calibrated closed-set model. Add quality gates for novelty, insufficient evidence and observed collection gaps. For multi-fault labels allow exact-set or weighted component loss but freeze the primary loss before testing. The alternative myopic score is expected reduction in R per cost.

With finite horizon T, discrete remaining budget B and a known generative model, an exact oracle is

    V(h,s,B,t) = min( R(b_h),
      min_legal_a E[ lambda · C + V(h+a+y, s', B-C, t-1) | h,s,a ] ).
    V(...,0 steps) = R(b_h).

Costs C are vectors (CPU, device bytes, elapsed time, optional price); normalize units before scalarization. Use one primary cost plus constraints for the main evaluation; sweep explicit prices or budgets for Pareto frontiers. Pareto dominance requires no worse risk/coverage. Exact DP assumes a finite answer space, legal actions, transition probabilities and cost bounds. Enforce hard budgets with conservative upper bounds or cancellation/time quotas; predictive p95 is not a hard bound. Uninterruptible work and cleanup can overshoot: record overruns and reserve cleanup capacity. Expected-budget experiments are separate. DP on training realizations can check solver correctness on tiny instances, not bound achievable test accuracy under model misspecification.

**Algorithms to implement in order.** (1) Fused retrieval with local one-pass aggregates. (2) Fixed and single-query greedy policies. (3) Exhaustive recursion with memoization on small instances, e.g. up to eight queries and two/three answer bins; enumerate all feasible bundles to compute optimality gaps for the discretized model. (4) Generate bounded pair/triple bundles from archive overlap plus a few low-overlap control pairs, keeping singleton and full-fusion candidates. Rank by joint expected utility per fitted incremental cost. Two-step lookahead values stopping, switch to fused completion when it dominates. Bound beam width, candidate count and planning time; charge planning CPU. Include XOR-like pairs without individual gain in the candidate pool. No approximation guarantee is claimed. (5) Only if data warrant it, calibrate more complex cost models or extend search depth. Avoid reinforcement learning until a simple cost model fails in a characterized way.

    while budget remains:
        validate snapshot, evidence watermarks and access scope
        obtain legal singleton, overlap bundle, residual fused and stop actions
        estimate joint answer distributions using training-only model
        estimate incremental physical costs and score expected loss plus cost
        choose action; persist plan, bounds, forecast and model revision
        if stop: emit best supported decision or abstain; finish
        execute against archive; meter planner, metadata and execution separately
        commit actual answer and charged attempts; update belief once
    emit decision or abstention according to the same terminal rule

Initial cost model: fit nonnegative coefficients for process/RPC startup, candidate archives, deduplicated candidate bytes, projected fields, predicted matched rows and cache/load strata. Use monotone piecewise fits only if cross-validation warrants them. Predict CPU and elapsed time separately. Fit union work from measured bundles, including broad-OR penalties. Record predicted/actual ratios, signed bias by layout and interval coverage. Optimistic cost estimates must not look like performance gains.

## 4. Architecture and persistence

    public browser -> Laravel Rust web -> investigation DB + durable job
                                              |
    research CLI ----------------------> investigation runner
                                              |
                               pure diagnostic crate (no SQL or HTTP)
                                   |                     |
                          catalog/cost adapter       archive executor
                          local manifest first       CLP CLI first
                          Metalog optional            CLP HTTP optional
                                   |                     |
                                immutable dataset / archive manifest
    oracle + split registry -> offline evaluator only -> publishable report

The runner owns state transitions and metering, the engine owns decisions, CLP owns physical search, Metalog owns file discovery, Laravel owns human access and collaboration. The evaluator alone can read labels. Live fault injection runs in a separate disposable fixture, never in a customer's cluster. Local CLI runs the same runner without the web tier.

**Proposed internal Rust interfaces** (our contracts, not vendor APIs):

~~~rust
trait Policy {
    fn decide(&self, state: &Investigation, offers: &[Offer]) -> Decision;
}
trait ObservationModel {
    fn outcomes(&self, history: &History, bundle: &Bundle) -> OutcomeDistribution;
}
trait CostModel {
    fn predict(&self, bundle: &Bundle, layout: &CatalogView, state: &PhysicalState) -> CostRange;
}
// Async at the runner boundary. The pure policy never opens an archive.
// Catalog::candidates(scope, predicate) -> CompleteSuperset | Incomplete(reason)
// Archive::execute(snapshot, physical_plan, limits, cancel) -> stream of event/aggregate rows
// Reducer::finish(completion_status) -> ExactEvidence | CensoredEvidence | Failed
~~~

The predicate AST initially supports exact service and event class, half-open integer time windows, AND/OR and integer counts. Render vendor KQL from whitelisted fields and typed literals, never an arbitrary client expression. Include half-open boundary tests. A feature has canonical ID, supported input schemas, scope and answer bins. Physical alternatives may answer the same feature; require differential parity including duplicates and overlapping predicates. A single matching row can contribute to several features. Do not deduplicate identical log messages. When aggregating split results, deduplicate archive *identities*. Provenance distinguishes these two operations.

**Tables and exchanges** (all IDs opaque, all times explicitly UTC or monotonic offsets):

| Record | Required fields and invariants |
|---|---|
| dataset_version | owner, content hash, schema/unit version, archive manifest hash, catalog revision, time bounds, permission scope. Immutable after sealing. |
| run | id, dataset_version, tenant, suspect vocabulary/model/policy revisions, seed, symptom window, budget JSON, state, row_version, terminal decision, created_at. Unique client idempotency key per tenant. |
| step | (run_id, step_no) unique, prior hash, canonical feature IDs, plan hash, predicted costs, reason, posterior and decision loss. Never update posterior twice for a retried step. |
| attempt | step FK, attempt number, worker lease/fencing token, engine version, exit/status, exact argv or rendered request sans secrets, backend job ID, started/finished, measured resource vector and measurement provenance. Retain aborted/duplicate attempts and charge their cost. |
| evidence | attempt FK, outcome state, typed values, completeness and watermarks, source archive IDs, result hash and optional redacted examples. Only one accepted attempt per step. Failed and partial queries cannot become exact zero. |
| run_event | per-run monotonic sequence, event type, payload hash. Clients poll after sequence for resumable display. |
| external artifacts | read-only archive files; manifests and metrics keyed by digest. Oracle labels, injectors and original paths in a separate namespace with separate credentials. No code path from web/planner to labels before verdict. |

Lifecycle: draft, queued, running, completed/abstained/failed/canceled. Commit the job/outbox and run together. Workers claim leases, validate tenant and version, heartbeat, persist each attempt before execution, and atomically accept evidence plus the next posterior. The first valid fenced commit wins. If CLP finishes before a worker crash, resume by backend job ID where supported or rerun the read-only query. Mark indeterminate resource cost missing or bounded, never zero. Cancel first at admission, then propagate to child/process group or verified REST cancellation. A run cannot complete while silently orphaning work. Apply global and per-tenant permits, capped output, wall timeout, memory quotas and separate compute pool. Share cached results only across identical permission scopes, snapshot, predicate semantics and completeness. Disable research cross-run caching unless explicitly under test.

**Configuration.** First reproducible environment is Linux, pinned core DEB or container digest, release-mode Rust, SQLite for single-user work. Proposed Compose roles: web, worker, PostgreSQL for shared runs, fixture, isolated evaluator. CLP core can run as a subprocess inside the worker container; mount archives read-only and a bounded private scratch volume read/write. Later profiles add Metalog + MariaDB and deployed CLP HTTP. Pin toolchains, CPU/memory limits, locale, time zone, log volume and image digests. Deny worker egress except authorized backends. Local-only ingestion by default. Separate the fault fixture from the benchmark machine. No hosted deployment is required for independent replication.

## 5. Research protocol

**Inputs.** (A) Small queue fixture with a gateway, dispatcher and worker. Inject backlog, delayed acknowledgment, missing dispatch, a log exporter gap and a healthy workload. Combine pairs with distinct seeds. Keep an independent transition journal and apply recovery/removal of the intervention to validate the label. Use identical public symptoms for at least two causes. (B) [RCAEval RE2/RE3](https://github.com/phamquiluan/RCAEval) with logs and independently known service labels; [example distribution](https://huggingface.co/datasets/phamquiluan/RCAEval/tree/main/re2ob_checkoutservice_cpu_1) includes Parquet. RE1 is not a log dataset. Do not manufacture multi-fault ground truth from concatenated public incidents. (C) [YScope archive harness](https://github.com/y-scope/log-archival-bench) for scale and layout; its throughput corpus is not a diagnosis oracle.

**Blind design.** An ingestion process assigns random case IDs, removes filenames, injection flags, stack labels from harness messages, and paths revealing service/fault identity; preserve ordinary service names on actual logs. Manually audit suspicious high-information features and test a label-only/metadata-only classifier. Identical symptom-window acquisition rules for all methods; if an oracle supplies onset, label that easier experiment and repeat with a blind symptom detector. Split by entire run, fault configuration and time/version, not events. Train likelihood, vocab, costs and query orders on training only; tune cutoffs on validation; lock a hashed protocol and manifests before unseen test. Hold out one fault family for unknown detection and one workload for transfer. Test independently induced multi-fault interactions rather than assuming likelihood products. Provide a negative control with permuted labels.

**Strongest static competitors.** Validate the fastest equivalent among OR + projection + local aggregation, one broad projection + local aggregation, per-feature CLP pushdown counts, batched/parallel legal scans within the same cap, or an engine-native multiaggregate if its exact version supports it. Match window, semantics, data and output. Let a static planner exploit the same Metalog candidate sets, warmed cache and indexes as the adaptive policy. A static schedule may stop when the common decision rule is satisfied; a fused plan cannot receive free knowledge of the incident answer. Select static plans using deployment-visible metadata, not a hidden per-test oracle. Include always-stop/majority, random feasible, expert runbook, validation-optimized fixed order, ordinary gain, cost-aware single greedy, joint bundles, and exact policy on tractable cases. Compare with a materialized feature table charged for construction, refresh, reads, storage and invalidation. Report cost per investigation at 1, 10, 100 and a measured break-even reuse count. Changing compression settings is another experimental factor, not a free boost.

| Factor | Controlled contrast | How to interpret |
|---|---|---|
| Evidence | single vs joint faults; redundant, complementary, ambiguous; missing at random vs service-wide collection loss | Score exact fault set and component precision/recall; publish errors and abstentions by cause. Blind injection of irrelevant evidence should not substantially change decisions. |
| Layout | same records stored time-first, service-first and mixed; vary archive size and independently sampled background data | Measure ingest and archive bytes, duplicate metadata, deduplicated candidate bytes, actual storage reads. Charge repartitioning outside the online path. |
| Selectivity and sharing | change candidate partition overlap independently of row match rate where possible; sweep output width | Report both quantities. Low returned row count does not demonstrate low scan cost. Include rare rows scattered over every archive. |
| Physical conditions | fresh isolated cache, verified warm, CLI versus persistent service; controlled extra latency in separately marked simulation | Measure real startup and include it. A sleep-induced delay establishes sensitivity only. Keep database/broker and catalog warmness explicit. |
| Load and budget | fixed single run, then open arrival rates under equal caps, burst/recovery, small to generous budgets | Count offered/completed/late/failed, queue age, throttling and p99. Multiple sessions sharing pages can reverse single-user findings. |
| Priors and uncertainty | prior shifts, novel faults, correlated missingness, deliberately identical observations | Calibration (Brier/log loss), reliability plot, risk–coverage curve, false confidence, inability to identify two indistinguishable classes. |

**Metrics and instrumentation.** Wall clock spans from admission through decision and separately queue wait/metadata/planning/CLP/aggregation. CPU in dedicated Linux cgroup v2 cpu.stat, memory.peak for peak group memory, io.stat device read bytes with log/cache devices identified; record baseline, deltas and I/O type. For remote storage instrument actual request/response byte counters and range requests at the object store. Distinguish logical bytes traversed, bytes served, physical device reads and result payload. Under warm cache device read bytes may legitimately be zero. Unsupported counters are null. On concurrent shared backends label cohort-level totals; do not divide them into purportedly exact per-run values. Record p50/p95/p99, precision of timers and all dropped or canceled investigations. Accuracy among answered, coverage of eligible cases, false positives on healthy, expected loss, and calibrated abstention all belong on the first results page. Analyze complete pairs including failures, do not discard expensive misdiagnoses.

Block by incident and host; randomize order, repeat warm/cold conditions and report dispersion. Bootstrap across independent cases with all repeats for a case clustered; sibling seeds from one base incident are not independent. Estimate needed sample size from pilot paired variance. If the public set is underpowered, report interval width and do not claim equivalence. Freeze diagnostic error/coverage matching on validation. Report total cost per correct diagnosis, not just cost conditional on success. Ablate Metalog, bundle overlap, joint likelihoods, lookahead, stopping and cache reuse individually; include metadata retrieval and training costs. Verify oracle equality before performance tests.

## 6. What Laravel Rust would have to demonstrate

Use three production-mode arms: (A) Laravel Rust call into the native crate, (B) Laravel PHP/Octane with a persistent external Rust runner over a local socket, (C) Axum calling the same crate. All use identical Rust binary/library revision, model, query schedule, CLP executable/archive, auth scope, database durability, telemetry and responses. Do not spawn a new engine per PHP request. Keep framework workers plus engine within one fixed resource allocation. Add Axum and Laravel Rust with the identical socket transport in a diagnostic fourth/fifth arm to separate IPC topology from framework costs.

1. Measure policy-only at fixed histories without CLP; compare a direct crate call, socket transport, and each web entry. Include serialization bytes, encode/decode CPU, allocations sampled via profiling and socket round-trip time. No reuse of unmetered predecoded histories in one arm.
2. Replay fixed answer-independent query plans against CLP. This isolates control-plane overhead from different planner choices. Then run full independent investigations to expose queueing and recovery. Keep client load open-loop on another host, measure sustainable completed investigations/s under the same p99/error target and equal resource budgets.
3. Record idle/peak whole-stack memory, CPU by process, wall-time components, saturation and startup/restart. Audit packaging: binaries, services, internal protocol versions, migrations, health checks, deploy order, rollback and a killed-job recovery drill. Seniority and language familiarity confound “development speed.” Time-box the same small feature changes (tenant visibility, cancel, reproduce report), randomize their order if possible, retain diffs/tests, and present solo timings as case-study evidence only.
4. Credit CLP for compressed search, the pure crate for decision quality, and the web stack only for differences that survive the matched-engine controls. A tie with Axum plus fewer integration steps is a reasonable engineering result. A negligible difference from Octane invalidates a runtime marketing claim.

## 7. Interactive investigation

Start at a failed request on a small service map, with ground truth sealed. Show two competing explanations, one remaining budget and the next available evidence questions. Selecting a question first shows its predicted cost and why its answers could distinguish candidates. Execution streams a status event, then adds the actual answer, measured cost, source records and posterior change to a timeline. Indicate whether the user observed a causal dependency from fixture instrumentation, a timestamp association or an inferred link. Never animate a guessed edge as an observed event.

An archive inspector shows actual files, compressed sizes and time ranges from the sealed manifest. If Metalog is enabled, distinguish returned splits, distinct archive files and candidate bytes; display measured physical I/O only when instrumented. Show a branch for manual play, adaptive and best static on the same immutable workload. A fork restores investigation state, not OS cache or the failing production service. For a fair cold comparison run isolated copies or serialize with a verified reset. Permit changes to fault profile, budget, layout and query strategy; changes that alter data create a new snapshot. Over-budget, unsupported metadata, incomplete evidence, empty results and worker failure have distinct UI states.

Implement React/Inertia with typed props and an SVG service topology derived from the measured workload. Use keyboard-selectable evidence rows, text equivalents for edge states, and a table for exact values. Poll our own /runs/{id}/events?after=N before adding push transport. Proposed app routes: POST /runs, POST /runs/{id}/steps with idempotency key + expected state version, POST /runs/{id}/cancel, POST /runs/{id}/fork, GET /runs/{id}/manifest. Enforce policy on every dataset and run. Reveal truth only after terminal decision via evaluator-approved export. Download redacted JSONL attempts/evidence, protocol hash, dataset fetch recipe and CLI replay command. Stored runs display “recorded”; the page never substitutes synthetic performance counters during a live run.

## 8. Implementation order, tests and release gates

**Artifact today.** Cargo.toml, Cargo.lock, src/main.rs, fixtures/events.jsonl, smoke.py and smoke-result.json implement and verify a limited baseline: one Rust reducer, one actual projected CLP query, and comparisons with broad projection, separate count pushdowns and a raw oracle. No adaptive planner, probability estimates, Metalog server, hosted UI, multi-fault data, or Laravel benchmark has been implemented. The test uses eight synthetic records and an uncontrolled WSL cache. Its timing is useful for debugging only.

**Target repository** (starter CLI migrates to apps/triage-cli):

~~~text
apps/triage-cli/           headless run, replay, import, verify and export
apps/triage-web/           Laravel Rust routes, policies, models, queue jobs, React
apps/comparators/          Axum and PHP/Octane using the same protocol
crates/domain/             time units, predicates, features, hypotheses, outcomes
crates/inference/          realization model, calibration, abstention, oracle tests
crates/planner/            baselines, exact DP, overlap bundles, bounded lookahead
crates/archive/            raw oracle, CLI, optional REST, normalization
crates/catalog/            local manifest and optional Metalog protobuf client
crates/runner/             leases, evidence commits, cancellation, resource metering
fixtures/                  failure controls and blinded export; evaluator-only labels
experiments/               frozen splits, training scripts, cost models, analysis
deploy/                    pinned images, profiles, quotas and reproducibility guide
~~~

| Week | Prioritized deliverable | Independently checkable acceptance criterion |
|---|---|---|
|1|Baseline first. Extend the starter to time-windowed incident counts; implement broad, fused and scalar paths, raw oracle, pinned CLI and public case import. | All equivalent strategies match oracle on multi-archive, missing-field, duplicate, null and boundary fixtures and one blinded RCAEval case. Save artifacts; compare only after passing. |
|2|Two confusable faults + healthy + collection-loss control. Freeze labeling, input manifests, fixed order, reusable summaries, metering and permission boundaries. | A second person reproduces one case from hashes. Oracle labels inaccessible to the runner. Demonstrate two faults with same symptom and a case where logs cannot separate them. |
|3|Pure engine, joint model, risk/coverage stopping, exact toy policy, greedy singles and bounded bundles. | Verify Bayes normalization and calibration split; XOR, duplicate evidence, shared scan, terminal risk and infeasible-budget tests. Approximation compared against exact DP on small instances. |
|4|Cost calibration, concurrent runner and optional catalog spike. Fault injection during commit/cancel and stale-catalog tests. | Raw vs CLP and pruned vs unpruned exact parity. Bind attempt fencing and metrics to manifests. If Metalog is unavailable use local manifests and report that arm missing. |
|5|Minimal Laravel investigation UI, blinded manual/automatic playback and three matched framework arms. | Download a completed run and reproduce evidence/decision without the web app. CI checks role separation, replay idempotence, missing metrics and cancellation. |
|6|Lock the unseen corpus. Run blocked comparisons, ablations, negative controls and independent reproduction. Publish figures, failures and compatibility matrix. | Report matched coverage/accuracy and costs, caveats and predeclared decision. If underpowered, release feasibility findings and harness; no superiority claim. |

Deployment and replication instructions start in README.md. Proposed release CI has cheap pure tests on every change, pinned CLP differential tests on Linux, optional containerized catalog contract tests, and scheduled controlled-machine benchmarks. Seeded property tests cover AST rendering, monotone candidate supersets, duplicate counting and posteriors with unknown outcomes. Golden tests preserve the difference between absent, zero, error and unfinished results. Test process death before/after durable evidence commit, tenant isolation, exhausted disk, cancellation races, cache invalidation and duplicate deliveries. Pin inputs by hash, store host/kernel/filesystem and toolchain in each research manifest, publish raw samples and analysis scripts. Reproducing a posterior within numeric tolerance is a deterministic test; reproducing timing means comparing distributions.

## 9. Research decision

**Continue** if evidence parity and leakage checks pass, diagnostics meet the frozen coverage/accuracy gate and joint planning beats the validation-selected strongest static competitor by the stated margin in the predicted regime on independent incidents. A repeatable crossover under opposite regimes, with explained physical counters, is publishable evidence even without a universal win.

**Modify** if archive startup dominates (compare persistent service and reuse), calibration fails under drift (expand abstention or narrow the claimed domain), or summary lookup dominates at realistic reuse (recommend materialization with adaptive fallback for uncached questions). Keep each alternate analysis explicitly exploratory until independently revalidated.

**Abandon the algorithmic claim** if the best static approach dominates across representative regimes after tuning, apparent savings disappear when metadata/planning is charged, the candidate selector excludes true records, the incidence labels leak, or improved apparent accuracy comes only from abstaining more. Retain the differential query suite, measured metadata adapter and anonymized reproducibility format as open-source deliverables.

A systems engineer should challenge the physical metric, semantic equivalence of the fused competitor, cases selected for the learner, cost paid before the incident, and whether an archive contains evidence of the causal fault at all. The minimum for a technical report is one real reproducible backend and an honest crossover or negative result with uncertainty. For a workshop claim require at least two distinct workload sources, strong static/summary baselines, blind splits, independent reproduction, and ablations separating storage effects from planning. A future research direction is jointly pricing evidence at production, archive and diagnosis time under drift. No inference about Professor Yuan's personal assessment or publication acceptance follows from alignment alone.
