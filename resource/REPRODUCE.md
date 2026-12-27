# Resource experiment

Run from the repository root on an isolated Linux x86-64 test VM with Python 3.12, Landlock, cgroup v2 cpu/memory/io, a writable cgroup namespace and at least two guest CPUs. The supervisor assumes a 4096-byte page. Use a native Linux file system and a fresh, world-traversable experiment directory. This harness is for fixed trusted programs. Do not give untrusted analysts root access or accept arbitrary query programs.

Use the pinned CLP package and Cargo instructions in the parent README. The analyst needs pandas, numpy, matplotlib, scikit-learn and pyarrow. No Python packages beyond the standard library are needed inside timed workers. Allow roughly 6 GiB for uncompressed inputs, temporary layouts and builds. Background downloads are about 215 MB total. Experimental archive storage is capped at 1 GiB.

```sh
export D=/var/tmp/archive-triage-experiment
mkdir -m 755 "$D"
cp -r .local/clp/root "$D/pkg"
cargo build --release --locked
cargo test --locked
cp target/release/reduce "$D/reduce"
cp -r resource "$D/code"
export CLP="$D/pkg/usr/bin/clp-s" TRIAGE_REDUCER="$D/reduce"
python resource/fetch.py "$D/inputs"
python resource/import_blind.py "$D/inputs" "$D/blind"
python resource/layout.py "$CLP" "$D/inputs" "$D/blind" "$D/store" > "$D/layouts.jsonl"
```

Verify the root cgroup has cpu, io and memory in cgroup.subtree_control. A VM administrator may enable the missing controllers. Use a disposable VM. The supervisor creates and removes fresh cgroups and drops query workers to uid 65534. The CLP binaries, worker code and physical layouts must be readable by that uid. Do not put the evaluator file, oracle files, named source Parquets or this repository's published results under a query-visible layout or the CLP installation. In this deployment, Linux exposed guest block accounting. Bare-metal disk counters require separate instrumentation.

```sh
sudo env TRIAGE_REDUCER="$TRIAGE_REDUCER" python3 "$D/code/campaign.py" "$CLP" "$D/store" "$D/run"
sudo python3 "$D/code/lifecycle.py" "$CLP" "$D/store" "$D/run"
sudo python3 "$D/code/controlled.py" "$CLP" "$D/control" "$D/run/correlation.jsonl"
sudo python3 "$D/code/ingest_summary.py" "$D/blind" "$D/run"
sudo env TRIAGE_REDUCER="$TRIAGE_REDUCER" python3 "$D/code/reshard.py" "$CLP" "$D/store" "$D/blind" "$D/layouts.jsonl" "$D/near32" "$D/run/reshape.jsonl"
sudo env TRIAGE_REDUCER="$TRIAGE_REDUCER" python3 "$D/code/confirm.py" "$CLP" "$D/near32" "$D/near-mixed.oracle" "$D/run"
sudo cp "$D/layouts.jsonl" "$D/run/"
sudo cp "$D/resource-evaluator.json" "$D/run/evaluator.json"
sudo chown -R "$(id -u):$(id -g)" "$D/run"
python resource/analysis.py "$D/run"
```

To audit the included data without CLP, run the following commands from the repository root. The first command reads the previous milestone and its independent rerun. The second rebuilds the figure and CSVs. The third checks all successful evidence against the independently computed intake counts.

```sh
python resource/audit.py results
python resource/analysis.py results/resource
python resource/test_evidence.py
python resource/details.py results/resource
```

For the original reproduction, follow the lab reproduction guide, including the separately pinned upstream evaluator. New archive UUIDs and timing values will differ. Keep independent runs in separate directories.

The published initial-sweep.jsonl is retained for audit. An argument-order bug supplied a boolean as the contract for 90 secondary conditions. Those 90 measurements are excluded and were rerun with explicit presence semantics. The other 221 rows were retained. trials.jsonl contains the corrected 311 conditions. A still earlier shakedown stopped after one recorded trial during cgroup teardown. The current supervisor kills residual descendants and waits for the group to clear. Both issues were harness defects. Neither counts as a query-engine failure.
