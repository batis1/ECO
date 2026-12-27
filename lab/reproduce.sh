#!/bin/sh
# Run from the repository root after building release binaries and importing JSONL.
set -eu
: "${CLP_S:?Set CLP_S to the pinned CLP executable}"
: "${RAW_JSONL:?Set RAW_JSONL to the verified import}"
: "${OUT:?Set OUT to a fresh results directory}"
: "${STORE:?Set STORE to a fresh archive directory on a Linux filesystem}"
REDUCER=${REDUCER:-target/release/reduce}
mkdir "$OUT"
export PYTHONDONTWRITEBYTECODE=1
python3 lab/verify.py "$CLP_S" "$REDUCER" > "$OUT/checks.json"
python3 lab/bench.py "$CLP_S" "$REDUCER" "$RAW_JSONL" "$STORE" "$OUT/campaign"
python3 lab/gate.py "$CLP_S" "$REDUCER" "$RAW_JSONL" "$STORE" "$OUT/gate-final.jsonl"
python3 lab/memory.py "$CLP_S" "$REDUCER" "$STORE/171322-mixed" > "$OUT/memory.jsonl"
