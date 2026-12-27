# When is a full scan cheaper?

[Two-page brief](Archive%20Triage%20-%20Extended%20Study.pdf) · [Initial study](README.md) · [Index comparison](overlap.jsonl) · [Routing comparison](policy.jsonl)

**Question.** How does the distribution of relevant records affect the choice between a field check, indexed retrieval and a full scan of compressed logs?

## Experiment

We held the input constant at 214,291,453 uncompressed bytes, with 18 CLP-S archives per layout. This smaller study uses the six original RCAEval Online Boutique captures with a shorter background prefix. The absolute latencies are not comparable to the first study. Each batch has two sequential investigations. We collect exact error counts by service, including zeros. A Python harness drives YScope CLP-S v0.14.1 and a Rust reducer on WSL2 with one guest CPU, a 96 MiB cgroup cap, zero swap and a 12 s deadline. Query order is randomized. All 105 batches began with zero resident archive pages in the Linux guest, and all matched the source oracle.

The starting layout has one archive per incident and twelve background archives. The first intervention moves twelve genuine frontend non-error records per incident into one, six or twelve background archives. Nothing is copied or dropped from the input. The second intervention instead moves the first twelve error records per incident into background archives. The artificial placement isolates the effect of overlap. It is deliberately favorable to an incident-keyed index. Real failures may have no incident ID when logs are ingested.

The service index stores the service names seen for each case per archive. The label index stores the distinct marks, without counts. Each selected archive starts a CLP process through the same Rust reducer. The two indexes share one catalog and all methods read it. The supervisor checks its digest, archive inventory, binary and incident data before the timed runs. These checks assume sealed files. If a catalog is incomplete, a zero count inferred from it is unsafe. Live updates require a validated snapshot or a complete scan.

## How field overlap changes retrieval

Median ms per batch. Each cell has three batches using three different pairs of incidents. These are descriptive medians, not repeated independent samples of general production performance.

| Background placement | Full scan | Field check | Service index | Label index |
|---|---:|---:|---:|---:|
| No incident records | 670 | 206 | 173 | 128 |
| Non-errors in 1 archive | 681 | 283 | 219 | 151 |
| Non-errors in 6 archives | 740 | 467 | 616 | 171 |
| Non-errors in 12 archives | 694 | 688 | 1,009 | 172 |
| Errors in 12 archives | 787 | 748 | 1,087 | 1,123 |

**Interpretation.** A small number of irrelevant records with the service field removed nearly all of the field check's advantage. The label index retained selectivity while the new records were non-errors. Once actual errors were widespread, scanning in one process per case beat separate launches. This last result could change with a persistent engine or a batched archive-selection interface.

## A routing rule and its limits

We next tested a simple rule chosen after the first comparison. Use a scoped query when exactly one archive qualifies. Otherwise run a full scan. We added three intermediate placements and ran fresh measurements for both endpoints. These share cases with the exploratory comparison. They are not independent validation.

| Candidate archives per case | Scan (ms) | Label index (ms) | One or scan (ms) |
|---:|---:|---:|---:|
| 1 | 655 | 130 | 167 |
| 2 | 672 | 220 | 684 |
| 4 | 669 | 367 | 691 |
| 7 | 709 | 600 | 721 |
| 13 | 716 | 1,022 | 703 |

The rule avoided excessive launches at 13 candidates but fell back too early for two, four and seven. These observations do not identify an optimal threshold. The one-candidate endpoint moves non-errors. The other four move errors. Small differences between runs taking the same path indicate timing variability.

Catalog construction used a separate pass over uncompressed input and cost 1.27 to 1.36 seconds in the first comparison. Its serialized size was 4,023 to 7,379 bytes. In the 12-archive non-error layout, roughly 1.30 s of preparation divided by 0.522 s saved per batch is about 2.5 batches. This excludes updates and the cost of generating the service marks. For widely dispersed errors there was no query saving to recover preparation cost.

## Strongest next test

Replace the artificial incident ID with time windows and ordinary service fields on an unseen application. Hold the label vocabulary fixed. Use a fixed number of candidates while varying archive size, then hold bytes fixed and vary candidate count. Compare process startup against persistent search and a service/time index. Charge index maintenance and invalidate metadata after late records or schema changes. A policy should beat the best fixed baseline on new workloads without a single incorrect count. Retain all timeouts and out-of-memory failures. Measure diagnostic accuracy separately.

## Reproduce

Use the [Linux input setup](README.md#reproduction), with CLP, D and R defined there. The following creates fresh layouts in new directories. Use an isolated Linux guest for the cgroup supervisor. Check the saved results without privileged execution via the last two commands, omitting the directory argument to analyze.py for the shipped data.

~~~bash
python3 layout_study/overlap.py "$CLP" "$D/store" "$D/blind" "$R/overlap"
python3 layout_study/overlap.py "$CLP" "$D/store" "$D/blind" "$R/extra" --extra
sudo python3 layout_study/run.py overlap "$CLP" "$D/reduce" "$D/blind" "$R/overlap" "$R/overlap.jsonl"
sudo python3 layout_study/run.py policy "$CLP" "$D/reduce" "$D/blind" "$R/overlap" "$R/policy.jsonl" --additional "$R/extra"
python3 layout_study/analyze.py "$R"
python3 layout_study/test_study.py
~~~

The stored manifests are [overlap](overlap-manifest.json) and [intermediate conditions](policy-manifest.json). All development took place outside the original sealed inputs. The new query modes require the matching catalogs created by overlap.py. Do not use them on the empty catalogs from the first study.
