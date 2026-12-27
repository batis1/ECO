# Reproduce the real-data milestone

Start at the repository root. Use the pinned CLP core package, checksum and Cargo commands in the parent README. Keep the extracted package directory structure: copying only clp-s omits its packaged OpenSSL runtime. Build all binaries with cargo build --release --locked. The measurement environment used Ubuntu 24.04 / WSL2, GNU time, Linux x86-64 and Landlock. Put the executable and archive store on a Linux filesystem when benchmarking. Verified toolchain Rust 1.88.0 and Cargo.lock. Python 3.12 standard library drives the Linux campaign. Import used PyArrow 24.0.0 and figures used Matplotlib 3.10.8. Linux /proc and posix_fadvise are required. Do not run with Python assertions disabled.

~~~bash
python3 -m venv .venv
. .venv/bin/activate
pip install pyarrow==24.0.0 matplotlib==3.10.8
cargo test --locked
cargo build --release --locked
mkdir -p local-data
python lab/import_case.py local-data/source.parquet local-data/case01.jsonl
export CLP_S="$PWD/.local/clp/root/usr/bin/clp-s"
export RAW_JSONL="$PWD/local-data/case01.jsonl"
export REDUCER="$PWD/target/release/reduce"
export STORE="$PWD/local-data/store-v1"
export OUT="$PWD/local-data/run-v1"
sh lab/reproduce.sh
python lab/figures.py "$OUT"
~~~

Run directories must be fresh. The importer downloads one pinned Parquet file and verifies its SHA-256 before converting. The source timestamp remains integer Unix seconds. All three original fields, duplicates, Unicode and row order survive the JSONL conversion. Physical sharding changes output order, so the archive round-trip invariant is identical full-record multisets; no claim about global order after retrieval. Each generated manifest hashes every archive file and the ordered canonical input. CLP generates new archive IDs per ingest, so physical hashes identify one sealed run, not a universally reproducible byte layout. The trusted harness checks file hashes outside timed trials and the inventory inside them. Use a read-only snapshot on a multiuser deployment. Hash checks are not access control.

The trusted import and evaluation programs see source names. The experiment algorithms receive neutral paths and queryable telemetry only; the real-data retrieval window is the full record interval or its first eighth. No injection timestamp, oracle trace, or source filename is a predictor. The controlled investigator has no tool or shell interface. It receives three exact counts on stdin, clears inherited environment, and uses Linux Landlock to deny file reads, enumeration and execution. Its inputs are checked against a fixed schema; the evaluator reads the journal only after the prediction. This is isolation for this fixed program, not a general hostile-code sandbox. The published checks file contains **post-evaluation** truth and must never be served as investigator input.

## Optional upstream parity test

Pin the upstream RCAEval checkout to commit 3c3e25f3f50a511beb777117b63ead4acb8fdf5a, install its dependencies and put that checkout on PYTHONPATH. This optional reference arm was executed with Python 3.12, NumPy 2.3.5, pandas 2.3.3 and scikit-learn 1.8.0. Use the pinned Hugging Face revision from import_case.py and fetch metrics.parquet and inject_time.txt from the same source directory as logs.parquet. The script verifies hashes for all three. Run:

~~~bash
python lab/upstream_check.py local-data/source.parquet local-data/metrics.parquet local-data/inject_time.txt local-data/upstream-run
~~~

This invokes upstream export, CaseToolkit.rank_anomalies (BARO on metrics), search_logs, the prediction reader, trajectory reader and evaluator. The upstream case ID is local to this single-case export. Never merge it with full-suite results using its numeric suffix. lab/rcaeval_bridge.py accepts an existing official task directory, whitelists candidate services, and writes compatible service ranks plus per-case JSONL trajectories. Default task_view strips inject_time and the onset-derived standard_window. The separate known-onset reference explicitly uses both. Empty ranks encode no prediction for downstream custom selective-risk analysis; upstream coverage conventions should not be taken as the abstention rate.

## Outputs

campaign/trials.jsonl contains every main trial. gate-final.jsonl contains the outcome-dependent activity experiment and its strongest native distinct baseline. checks.json includes actual fixture evidence and post-run labels. memory.jsonl is a separate sampled memory pass. Re-running figures.py derives both summary CSVs and the two-panel figure. results/pilot and results/gate.jsonl retain earlier exploratory campaigns. The empty top-level trials.jsonl records an initialization attempt in which no trials completed. Do not pool exploratory and final runs. The historical execution used the same component commands directly across Windows import, WSL measurement and Windows plotting; the shell recipe puts these steps on Linux.
