#!/usr/bin/env bash
# One command for every test and benchmark in the repo. No hosted model is called and no tokens are spent:
# every step is deterministic code, a local model on this machine, or stored answers.
#
# Usage: ./scripts/bench-pipeline.sh [tier ...]      (default: quick)
#   quick     lint + unit tests without OCR/Docling                                   (~2 min)
#   gate      the full pre-PR gate: lint, all backend tests, frontend checks, browser tests
#   accuracy  accuracy protocol, KID gold, realistic statements, factory on the gold pages
#   methods   the method factory on every frozen fresh set not yet scored (data/gold/fresh/*)
#   bench     every permutation in data/bench/factory.toml (PCE_BENCH_CONFIG) on its sets: one leaderboard
#   layout    layout bench on DocLayNet (when its pages are prepared in var/layout-bench)
#   public    FinTabNet / CORD bench (when var/public-bench holds them)
#   qa        browser QA tester + deterministic judge (when PCE_QA_PACK names a bundle)
#   perf      seconds per page and peak memory of the upload path on real gold pages
#   scorecard refresh the scorecard from the newest artifacts
#   all       every tier above, in that order
#
# Writes artifacts/pipeline/<UTC>/summary.md: one line per step with result, minutes and the last line of
# its output; full logs beside it. A step whose data or model is missing is SKIPPED with the reason.
# Exit 1 if any step that ran failed.

set -uo pipefail
ROOT=$(git rev-parse --show-toplevel)
cd "$ROOT"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
OUT="$ROOT/artifacts/pipeline/$STAMP"
mkdir -p "$OUT"
SUMMARY="$OUT/summary.md"
FAILED=0
export UV_SYSTEM_CERTS=${UV_SYSTEM_CERTS:-1}
printf '# Test and benchmark pipeline %s\n\n| Step | Result | Minutes | Last line |\n|---|---|---|---|\n' "$STAMP" >"$SUMMARY"

step() { # step <name> <command...>
  local name=$1
  shift
  local t0 log=$OUT/$name.log
  t0=$(date +%s)
  printf '\n── %s\n' "$name"
  if "$@" >"$log" 2>&1; then res=PASS; else res=FAIL; FAILED=1; fi
  local mins last
  mins=$(awk "BEGIN{printf \"%.1f\", ($(date +%s)-$t0)/60}")
  last=$(grep -v '^\s*$' "$log" | tail -1 | tr '|' '/' | cut -c1-140)
  echo "$res ($mins min): $last"
  printf '| %s | %s | %s | %s |\n' "$name" "$res" "$mins" "$last" >>"$SUMMARY"
}
skip() { echo "SKIP $1: $2"; printf '| %s | SKIP | 0 | %s |\n' "$1" "$2" >>"$SUMMARY"; }
py() { (cd backend && uv run python "$@"); }

tier_quick() {
  step backlog-lint node scripts/backlog-lint.mjs
  step ruff bash -c "cd backend && uv run ruff check . && uv run ruff format --check ."
  step unit-tests bash -c "cd backend && uv run pytest -q -m 'not ocr and not docling'"
}
tier_gate() { step local-gate ./scripts/local-gate.sh; }
tier_accuracy() {
  step accuracy-protocol py -m pce.evaluation
  if [ -d var/specimens ]; then
    step kid-gold py -m pce.evaluation.kid_gold
    step factory-gold py -m pce.evaluation.factory --corpus gold --conditions digital,scan,photo
  else
    skip kid-gold "no var/specimens (python3 data/specimens/tools/fetch.py)"
    skip factory-gold "no var/specimens"
  fi
  step realistic-statements py -m pce.evaluation.realistic
}
tier_methods() {
  local any=0
  for d in data/gold/fresh/*/; do
    [ -f "$d/pages.json" ] || continue
    local name
    name=$(basename "$d")
    any=1
    if [ -s "$d/runs.jsonl" ] && [ "${PCE_RESCORE:-0}" != "1" ]; then
      skip "methods-$name" "already scored once (runs.jsonl); a fresh set is run once. PCE_RESCORE=1 to override"
    elif [ ! -d "${PCE_FRESH_PDFS:-$d/pdf}" ]; then
      skip "methods-$name" "source PDFs missing (PCE_FRESH_PDFS or $d/pdf)"
    else
      step "methods-$name" py -m pce.evaluation.factory.methods --set "$name"
    fi
  done
  [ "$any" = 1 ] || skip methods "no frozen fresh set under data/gold/fresh"
}
tier_bench() {
  local cfg=${PCE_BENCH_CONFIG:-data/bench/factory.toml}
  if [ -f "$cfg" ]; then step bench py -m pce.evaluation.factory.bench --config "$ROOT/$cfg"; else skip bench "no $cfg"; fi
}
tier_layout() {
  if [ -d var/layout-bench ]; then step layout-bench py -m pce.evaluation.layout_bench run; else skip layout-bench "DocLayNet pages not prepared (var/layout-bench)"; fi
}
tier_public() {
  if [ -d var/public-bench ]; then step public-bench py -m pce.evaluation.public_bench run; else skip public-bench "FinTabNet/CORD not downloaded (var/public-bench)"; fi
}
tier_qa() {
  if [ -n "${PCE_QA_PACK:-}" ]; then
    local run=$OUT/qa
    step qa-browser bash -c "cd frontend && PCE_QA=1 PCE_QA_OUT=$run PCE_QA_CONFIGS=${PCE_QA_CONFIGS:-en-desktop} pnpm exec playwright test tests/e2e/qa-tester.spec.ts --trace off"
    step qa-judge py -m pce.evaluation.qa_judge "$run" --pack "$PCE_QA_PACK" --judge none
  else
    skip qa "PCE_QA_PACK not set (bundle with documents/ + bundle.json)"
  fi
}
tier_perf() { step perf-gold py -m pce.evaluation.perf --corpus gold; }
tier_scorecard() { step scorecard py -m pce.evaluation.scorecard --refresh; }

TIERS=("$@")
[ ${#TIERS[@]} -eq 0 ] && TIERS=(quick)
[ "${TIERS[0]}" = all ] && TIERS=(quick gate accuracy methods layout public qa perf scorecard)
for t in "${TIERS[@]}"; do
  if declare -F "tier_$t" >/dev/null; then "tier_$t"; else echo "unknown tier $t"; exit 2; fi
done

echo
cat "$SUMMARY"
echo "logs: $OUT"
[ "$FAILED" = 0 ] && echo "PIPELINE PASSED" || { echo "PIPELINE FAILED"; exit 1; }
