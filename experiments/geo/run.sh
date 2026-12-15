#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
py="${GEO_PYTHON:-data/geo-lab/venv/bin/python}"
out="${GEO_OUT:-data/geo-lab}"
args=(--fixture "${GEO_FIXTURE:-embeddings-service/benchmarks/nm-011/events.json}" --out "$out")
if [[ -n "${GEO_FEED:-}" ]]; then args+=(--feed "$GEO_FEED"); fi
for backend in gazetteer spacy; do
  "$py" experiments/geo/bench.py --backend "$backend" "${args[@]}"
done
"$py" experiments/geo/compare.py --out "$out"
if [[ "${MORDECAI:-0}" == 1 ]]; then
  "${MORDECAI_PYTHON:?Set MORDECAI_PYTHON}" experiments/geo/bench.py --backend mordecai "${args[@]}"
fi
