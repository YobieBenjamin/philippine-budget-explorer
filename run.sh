#!/usr/bin/env bash
# One command:  ./run.sh             download sources, build into output/, validate, publish to results/ and rebuild the static pages
#               ./run.sh --offline   rebuild from seed/ and data/raw/ only
#               ./run.sh --selftest  offline tests (readers, comparison, amendments, search engine, pages)
# Exit code 1 if the build fails its checks; results/ is then left untouched.
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then python3 -m venv .venv; fi
.venv/bin/python -c "import requests, ijson, openpyxl, xlrd, pdfplumber" 2>/dev/null || .venv/bin/python -m pip install -q -r requirements.txt
PY=.venv/bin/python
if [[ "${1:-}" == "--selftest" ]]; then
  $PY tests/test_pipeline.py
  if command -v node >/dev/null 2>&1; then node tests/search.test.js; else echo "node not found: search tests skipped"; fi
  exit 0
fi
ARGS=(); [[ "${1:-}" == "--offline" ]] && ARGS+=(--offline)
$PY pipeline/extract_amendments.py "${ARGS[@]+"${ARGS[@]}"}" || echo "amendments: reader failed (the budget build continues without new machine-read rows)"
$PY pipeline/build.py "${ARGS[@]+"${ARGS[@]}"}"
$PY pipeline/fiscal.py output
$PY pipeline/congress_versions.py output
$PY tests/test_output.py output
rm -rf results.new && cp -r output results.new && rm -rf results && mv results.new results
$PY pipeline/pages.py
echo "Published: $(python3 -c 'import json;m=json.load(open("results/meta.json"));print("GAA",m["gaa_years"],"NEP",m["nep_years"])')"
