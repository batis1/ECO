# Archive Triage | Native CLP-S experiment

[Study](Native%20CLP%20Study.pdf) · [Results](summary.csv) · [Engine patch](clp-v0.14.1.patch) · [Persistent query driver](query.cpp)

## Scope

The patch targets YScope CLP v0.14.1 (355c7f969cf82f0c36021442e806cd51242197421). It registers Triage.cpp and Triage.hpp with the archive-reader target, adds ArchiveReader::append_triage and lets that reader access typed SchemaReader columns. A private Ninja build compiles this reader subset directly from the CLP tree. The CMake registration is included for upstream integration. The full upstream CMake build and stock KQL frontend were not rebuilt. Stock clp-s remains untouched and provides ingestion and independent spot checks. No upstream submission was made.

This is a persistent in-memory count operator for sealed flat records with numeric ordinal seq, event codes such as E168, and integer UTF-8 message size. It loads all archives once, checks for missing and duplicate positions and builds a projection and posting lists. It cannot handle updates or arbitrary KQL. Memory and preparation work matter. Never compare warm operator timings directly to the latency of starting clp-s.

## Protocol

Hadoop and OpenSSH were used to tune the first model. BGL and Spark were the first tests. Their mixed results informed the second design. **Thunderbird alone is fresh validation for the second design.** The executable, driver, seeds, data names and run count were frozen in validation/lock.json before measuring the new policy. Each corpus is used in full, in original structured CSV order, split every 131,072 rows. Loghub supplies event labels. A raw binary oracle of event IDs and lengths is emitted alongside the ingestion stream, separately from CLP. A shared ingestion bug could therefore affect both paths.

Each corpus gets 144 seeded cases, 24 for each of six window widths (256, 4096, 32768, 131072, 524288 and full length). Each event is selected from an anchor row in that window. Thresholds include the anchor length, one above it, 64, 128 and zero. All methods share event posting lists, binary-search interval bounds and exact shortcuts for absent events or thresholds outside the event length range. The benchmark pins one guest CPU, randomizes plan order, warms once and measures nine passes. Five new processes repeat the same cases and ordering. The reported time is the median across processes of the sum of per-case medians. Runs show timing variability, not independent datasets.

- D and I compare dense scans with indexed gathers. G uses a global density cutoff. A uses three calibrated window-width bins.
- P scans lengths stored in event order. B examines min/max bounds for each 256 consecutive event lengths. H samples up to 12 such blocks per query and uses calibrated cutoff and minimum size.
- C and S both check tiles of 32 blocks, then always scan the residual tile or always descend to blocks, respectively.
- T also checks tiles. When the threshold exceeds every block minimum and is at most every block maximum, every leaf would need inspection. T skips leaf tests and scans that tile directly. Otherwise it descends. The bound remains safe on partially covered tiles, though sometimes conservative.

The fixed comparator is the fastest of P, B, C and S by each dataset's median total. H and T are adaptive. Ratios above one favour T. The indexed times include dispatch but exclude file access, projection construction, parsing requests and returning responses. The array footprint includes all experimental representations, excluding maps, decoder workspace and allocator overhead. The prior Python CLI study has a different scope and different inputs.

## Verification and reproduction

Run from this directory with Python 3.12, NumPy and Matplotlib. To verify the saved trials without downloading data use `python3 -B audit.py`. The final CSV fields are repetition, query index, requested strategy, executed strategy, candidates, count, nanoseconds. Repetition -1 is warm-up. The initial folder preserves the original benchmark sources and first-stage results.

For the native driver use Ubuntu 24.04 x86-64 with gcc-13, libc development files, curl and Git. The local script extracts packages without system installation. The exact machine-specific binary hash may change. Use a clean working folder on a native Linux filesystem.

~~~bash
D=$(mktemp -d)
git clone --depth 1 --branch v0.14.1 https://github.com/y-scope/clp.git "$D/clp"
git -C "$D/clp" apply "$PWD/clp-v0.14.1.patch"
python3 local_packages.py "$D/dev"
python3 local_packages.py "$D/dev" libboost-url1.83-dev
git clone https://github.com/y-scope/ystdlib-cpp.git "$D/dev/ystdlib"
git -C "$D/dev/ystdlib" checkout 9ed78cd
git clone --depth 1 --branch v4.6.4 https://github.com/simdjson/simdjson.git "$D/dev/simdjson"
python3 build.py "$D/clp" "$D/dev" "$D/bin"
python3 download.py "$D/data"
~~~

Set CLP to the official v0.14.1 clp-s executable and preserve its package libraries. Use the shipped first-stage model for the second-stage comparison. Each run directory must be new.

~~~bash
python3 ingest.py "$D/data" "$CLP" BGL Spark Thunderbird
python3 validation.py "$D/data" "$D/bin/triage" "$D/results" freeze
for name in BGL Spark Thunderbird
do
    python3 validation.py "$D/data" "$D/bin/triage" "$D/results" "$name"
done
python3 verify.py "$D/data" "$D/bin/at-query" "$CLP" BGL Spark Thunderbird
"$D/bin/at-query" "$D/data/BGL.json" < sample.jsonl
~~~

The query driver accepts one JSON object per line. An inclusive one-based interval, event number and minimum content byte count are required. Supported plans are local, blocked, packed, tile_scan and tile_block. For trusted immutable manifests only. Use verify.py to check hashes first. The shipped summary and report use the recorded experiment.

For first-stage calibration use the same reader patch and run initial/build.py against a separate checkout and build directory. That builder installs its own initial sources into the checkout. Obtain the additional Hadoop.zip and OpenSSH.zip files from the same deposit, run ingest.py for both, then run experiment.py with train and test stages in order, passing the data directory, first-stage binary and a fresh output directory.

## Research sources

- [YScope CLP v0.14.1](https://github.com/y-scope/clp/releases/tag/v0.14.1) and [Wang et al., μSlope, OSDI 2024](https://www.usenix.org/conference/osdi24/presentation/wang-rui).
- [Loghub-2.0](https://github.com/logpai/Loghub-2.0), [Zenodo deposit](https://zenodo.org/records/8275861), Jiang et al., [A Large-Scale Evaluation for Log Parsing Techniques: How Far Are We?](https://doi.org/10.1145/3650212.3652123), ISSTA 2024. Logs are for academic and research use under the source terms. Raw logs are excluded.
