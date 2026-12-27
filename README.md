# ECO

An Event Count Optimizer for Compressed Log Archives

[One-page research brief](website/ECO.pdf) · [CLI optimizer](adaptive/optimizer.py) · [Rust reducer](src/lib.rs) · [C++ engine patch](native/clp-v0.14.1.patch)

ECO uses per-event counts and bounds to avoid scanning sealed archives. On 240 queries across six Loghub systems it reduced total CLI query time by 52.7% against native CLP-S, excluding index construction. Routing saved 1.5% compared with fixed batching using the same index. Earlier reports use the working title Archive Triage.

To build the interactive site, use Node.js 22 or newer. Run `npm ci` and `npm run build` inside `website`, then open `dist/index.html`. The build checks the recorded CLI timings and exact counts. Raw log corpora are excluded.

**[Native CLP-S experiment](native/README.md)** · [Results brief](native/Native%20CLP%20Study.pdf) · [C++ patch](native/clp-v0.14.1.patch). An in-process comparison on BGL, Spark and Thunderbird found no consistent gain beyond fixed two-level blocking.

**[Adaptive count queries on compressed logs](adaptive/README.md)** · [Two-page results](adaptive/Archive%20Triage%20-%20Adaptive%20Query%20Study.pdf) · [Query tool](adaptive/query.py). The earlier CLI study calibrates on Hadoop and tests on six other systems.

Start with the [two-page research study](layout_study/Archive%20Triage%20-%20Extended%20Study.pdf). The [follow-up benchmark](layout_study/OVERLAP.md) shows when filtering by a field or consulting a small index saves time, when it fails, and how to reproduce the results.

**[When can a log query skip an archive?](layout_study/README.md)** Read the [one-page study](layout_study/Archive%20Triage%20-%20Research%20Note.pdf) or [audit the results](layout_study/analyze.py). The study compares native CLP-S sizing, query conditions and physical grouping on the same inputs. It includes an interleaving control and a missing-field counterexample.

## Earlier experiments

The [resource-controlled research report](RESOURCE-REPORT.md) covers the next milestone. The [resource reproduction guide](resource/REPRODUCE.md) runs its experiments and checks the published observations.

The real-data milestone is available in [the progress report](PROGRESS.md). See [the lab reproduction guide](lab/REPRODUCE.md) to regenerate the archives, blinded controls, comparisons and figures. The instructions below still run the original eight-row baseline.

Read [the technical specification](SPECIFICATION.md) for the proposed system. This starter executes a real CLP search. It does not simulate CLP, train a diagnostic model or run the proposed Laravel application.

## Reproduce on Linux x86-64

Tested on Ubuntu 24.04 under WSL2 with Rust 1.88.0, Python 3 and the official [CLP core v0.14.1 release](https://github.com/y-scope/clp/releases/tag/v0.14.1). The starter has its own Cargo.lock. The Laravel skeleton has a separate toolchain requirement. The commands below assume curl, dpkg-deb, sha256sum, Cargo and a working C linker. Run from this directory. No database or system-wide CLP install is needed.

~~~bash
mkdir -p .local/clp
curl -fL https://github.com/y-scope/clp/releases/download/v0.14.1/clp-core_0.14.1-1_amd64.deb -o .local/clp/core.deb
echo 'b04653c8e4ccc6fcdbda37e1d8f626e2d0e9af2b8b54fa6dc00c629871a47a7f  .local/clp/core.deb' | sha256sum -c -
dpkg-deb -x .local/clp/core.deb .local/clp/root
cargo test --locked
cargo build --locked --release
python3 smoke.py .local/clp/root/usr/bin/clp-s --rust-bin target/release/archive-triage-baseline
~~~

The program compresses the fixture in a temporary directory. It checks the same three features against raw input, fused OR plus projection, projection over every row, and three individual pushed-down CLP counts. It also invokes the independent Rust binary for fused retrieval. Counts are ordered as timeout, dequeue and ack. The fixture includes an unrelated event and a missing event field. The expected counts are 3, 2 and 1. A mismatch, malformed query result or failed child exits nonzero. To test only the CLP contract without a Rust toolchain, omit the final --rust-bin argument.

The Rust executable can also run independently against an archive directory created with clp-s c. It takes two positional arguments, the path to the CLP executable and the archive directory. It prints JSON with the result and elapsed time. This starter accepts local trusted archives only. The Python harness is a bounded small-fixture verifier and buffers its output; use the streaming Rust reducer for the fused baseline. Production quotas, cancellation propagation and a generalized predicate catalog are specified future work.

The supplied smoke-result.json is an actual run, not a performance benchmark. Child CPU in the Python harness excludes parent-side Python reduction. Its wall clock for the Python variants covers the CLP invocation and stdout capture, whereas the Rust binary also measures its reducer. Do not compare those times as equivalent end-to-end plans. Cache state was uncontrolled, physical I/O unavailable and the archive is tiny. Different archive IDs, packaging bytes, binary hashes and timings are expected across builds or runs. Logical counts and the fixture hash are the reproducibility checks.
