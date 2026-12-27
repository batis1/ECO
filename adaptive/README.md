# Archive Triage | Adaptive count queries on compressed logs

[Two-page research brief](Archive%20Triage%20-%20Adaptive%20Query%20Study.pdf) · [Optimizer](optimizer.py) · [Primary results](heldout/summary.csv) · [Frequency-weighted results](stress/summary.csv)

## Research question

For exact counts over fixed log archives, how much work can per-event statistics eliminate, and how much more can a routing policy save? Archive Triage uses the unmodified [YScope CLP core v0.14.1](https://github.com/y-scope/clp/releases/tag/v0.14.1) JSON CLI. This is an independent external optimizer with a restricted query interface. The original research group did not develop or endorse this experiment.

## Main result

Six systems, 1,663,548 rows, 240 query cases and 6,000 timed executions across five methods. Every count matched the source. Each cell below sums the median of five elapsed times per query, with workloads weighted by the number of query cases. A lower time is better.

| Method | Balanced 96 (ms) | Frequency-weighted 144 (ms) | Combined (ms) |
|---|---:|---:|---:|
| Native single archive | 2,551.70 | 3,969.86 | 6,521.56 |
| Native 16 archives | 1,586.44 | 2,408.37 | 3,994.80 |
| Prune impossible archives, batch remaining | 1,511.19 | 2,437.24 | 3,948.43 |
| Exact statistics, fixed batch | 651.56 | 1,265.03 | 1,916.59 |
| Exact statistics, adaptive routing | 640.53 | 1,247.35 | 1,887.88 |

**Interpretation.** The adaptive method took 52.7% less query time than the stronger native baseline. It won 215 of 240 individual cases. The fixed strategy with the same aggregates took only 1.5% more time. On HealthApp and Mac the fixed strategy was faster overall. Of the 240 cases, 96 were answered entirely by metadata. Restricting to the 144 cases still requiring CLP gives 2,479.55 ms native versus 1,886.72 ms adaptive, a 1.31x ratio. Choosing those cases based on the adaptive plan is a descriptive analysis.

The two major confounders are CLI startup and the explicit extra index. The index is especially helpful when a process launch is avoided. The comparison establishes a result for warm, repeated counts on these immutable inputs. It does not establish an advantage for interactive full-text search, streaming ingestion, a persistent daemon or root-cause diagnosis. The static aggregate baseline is a serious competitor. Neither summary indexes nor partition pruning are claimed as new inventions.

## Exactness and system design

The source schema is a projection of each full structured CSV into event code, content, UTF-8 content length, and one-based ordinal in original row order. Treating ordinals as Unix seconds provides a **synthetic** clock. Native CLP gets the same time pruning opportunity via `--timestamp-key seq` and millisecond `--tge` and `--tle` bounds. This does not measure natural incident time. Event IDs are supplied by the dataset and require no label prediction. Each query selects one exact event code, an inclusive ordinal interval and a minimum byte length.

Each of 16 contiguous, near-equal-row partitions has a dictionary keyed by event with count, first and last matching ordinal, and minimum and maximum content length. For a sealed event group:

1. An absent code, disjoint interval or insufficient maximum length contributes zero.
2. If the interval covers both ordinal bounds and the minimum observed length meets the threshold, add the group count exactly.
3. Every other group remains unresolved. Search only unresolved archives, or discard partial counts and execute one native full query. The partitions are disjoint, so the known and unresolved contributions cannot overlap.

The [policy](heldout/policy.json) chooses metadata for zero residuals, native archive selection for one, one batch of temporary symlinks for two to seven and native full search for eight or more. Temporary directory creation and cleanup are timed. The threshold and single-archive option were selected on Hadoop alone from ten configurations. Some cutoffs can tie. The chosen threshold is conditional on this host and layout. It is a calibrated deterministic rule, with no online updates. The alternative fixed aggregate baseline always sends unresolved archives as one batch.

Trusted sealed manifests bind the engine, index and every archive by content. Each session checks the inventory and hashes before timing. Missing or corrupt metadata falls back to native search. Missing or changed archives fail closed. The session assumes no writers. The benchmark checks file identity and modification metadata around each paired block. Index validity depends on the trusted build, normalized schema and immutable inputs. Live systems would need atomic snapshot changes, late-record handling and independent validation. Per-query CLI execution errors abort the benchmark.

## Evaluation design

Hadoop is reserved for calibration. OpenStack, HPC, ZooKeeper, HealthApp, Mac and OpenSSH are distinct source systems from one collection. The 16 balanced queries per system use common, middle-ranked and rare events in wide and narrow intervals, plus four additional common-event queries with size filters. For the secondary sensitivity test, 24 seeded random row anchors per system select the event and a 1%, 25%, 50% or 100% interval. Half use the anchor's byte length as a threshold. The second workload reuses the same corpora and frozen rule. It is not a new set of six independent systems. No production query traces were available.

All timed comparisons use one guest CPU on WSL2, one warm-up per method per dataset and workload, randomized query and method order and five repetitions. The cache is not cleared. The base benchmark does not impose a memory limit. Count checks use CSV-derived answers separate from the optimizer. Raw files include warm-ups (rep -1), which are excluded from reported times. The primary query sets, code and policy were sealed before the first held-out run. The later occurrence test reused that policy without refitting.

The [96 MiB replay](pressure.jsonl) covered the same 240 cases once each for both native and adaptive modes within a shared cgroup, with swap disabled. It measured 4,047.26 ms native and 1,894.48 ms adaptive. The shared peak reached the limit without an OOM kill. This is a feasibility check, not a separate memory comparison. Additional live boundary probes checked 216 engine or plan outputs against raw rows. The tests exercise 4,000 randomized partition problems with and without the aggregate shortcut.

Index creation across the six datasets took 436.86 ms excluding CSV conversion and CLP compression. The serialized index cost 0.44% to 12.28% of the compressed shards. Charging the one-time index creation against the entire combined workload gives about 1.72x instead of 2.12x. Per-dataset break-even estimates are in the summary CSVs. They assume this workload repeats, equal base ingestion and no updates. Initial metadata verification, node startup and event annotation were outside the timed path. The effective comparison would change if charging for those operations.

The report resamples whole application totals with replacement, enumerating all 46,656 ordered samples of six out of six. Its central percentile ranges illustrate sensitivity, with limited precision from six systems. Multiple cases per application and repeated queries are correlated. Avoid treating all executions as independent. The fixed comparison range includes equality.

## Reproduction

Use a clean Linux x86-64 directory, Python 3.12 and the [official core package](https://github.com/y-scope/clp/releases/tag/v0.14.1). Retain its full directory of libraries. The controller requires curl and Python's standard library. Only report generation requires Matplotlib. The optional capped replay uses systemd and delegated cgroup v2 memory control. Run commands below from the folder containing this README. All output folders for fresh measurements should be new. Keep generated archives on a native Linux filesystem.

Verify the shipped experiment without network or binaries:

~~~bash
python3 -B test_optimizer.py
python3 -B audit.py
python3 -B report.py
~~~

For a fresh campaign:

~~~bash
D=$(mktemp -d)
curl -fLsS https://github.com/y-scope/clp/releases/download/v0.14.1/clp-core_0.14.1-1_amd64.deb -o "$D/core.deb"
printf 'b04653c8e4ccc6fcdbda37e1d8f626e2d0e9af2b8b54fa6dc00c629871a47a7f  %s\n' "$D/core.deb" | sha256sum -c -
dpkg-deb -x "$D/core.deb" "$D/pkg"
CLP="$D/pkg/usr/bin/clp-s"
python3 -B fetch.py "$D"
python3 -B prepare.py "$CLP" "$D" Hadoop OpenStack HPC Zookeeper HealthApp Mac OpenSSH
python3 -B workload.py "$D"
python3 -B benchmark.py train "$D" "$CLP" "$D/results"
python3 -B benchmark.py test "$D" "$CLP" "$D/results"
python3 -B stress.py "$D" "$CLP" "$D/stress"
python3 -B audit.py "$D/results" "$D/stress"
python3 -B boundaries.py "$D" "$CLP"
python3 -B query.py "$D/Hadoop" "$CLP" E168 149396 179993 --min-size 77 --policy "$D/results/policy.json" --verify
systemd-run --user --scope -q -p MemoryMax=96M -p MemorySwapMax=0 python3 -B pressure.py "$D" "$CLP" "$D/pressure.jsonl"
~~~

The standalone example returns 5,027. For the historical report keep the stored files and original code bytes. The renderer uses the stored results and study-specific prose. Fresh measurements should be read from the regenerated summary CSVs. Each result row includes elapsed microseconds, metadata contribution, plan and correctness. Catalog and build costs are in dataset JSON files. Settling an ambiguous result requires more than repeating the same workload.

## Prior work and next experiment

- [Loghub-2.0 repository](https://github.com/logpai/Loghub-2.0) and [Zenodo deposit](https://zenodo.org/records/8275861). Zhihan Jiang et al., [A Large-Scale Evaluation for Log Parsing Techniques: How Far Are We?](https://doi.org/10.1145/3650212.3652123), ISSTA 2024. Use the logs under their research and citation terms. No raw log files are bundled.
- [CLP, OSDI 2021](https://www.usenix.org/conference/osdi21/presentation/rodrigues), [μSlope, OSDI 2024](https://www.usenix.org/conference/osdi24/presentation/wang-rui) and [CLP-S JSON documentation](https://docs.yscope.com/clp/main/user-docs/core-clp-s.html). The engine is unchanged.

The next discriminating experiment is to eliminate process startup with a persistent worker, measure ingestion and mixed update costs, and use natural timestamps from independent deployments. Compare against fixed partition summaries and a conventional covering index at matched storage budgets. Freeze those baselines and the query mix before testing. Retain adaptive routing only if its advantage survives these controls.
