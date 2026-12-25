#!/usr/bin/env bash
# The canonical pre-PR gate. CI runs the same steps; a green local run quoted in the PR is the
# accepted substitute when CI is degraded.
#
# Usage: ./scripts/local-gate.sh [--fast] [backend|frontend]
#   --fast            what the pre-push hook runs: lint, types, frontend unit tests, and only the backend
#                     test files this branch changed. Never a substitute for the full gate before a merge.
#   backend|frontend  only that part (CI runs the two side by side)
#
# Steps:
#   1. backlog-lint            story frontmatter, ids, Done evidence
#      facts                   quoted numbers agree with data/facts.json
#   2. backend: ruff check + ruff format --check + pytest (whole files in parallel, one worker per CPU)
#   3. frontend: biome check + tsc -b + vitest + vite build + Playwright e2e (specs that need a
#      local pack or PCE_QA=1 skip themselves)
#   4. secret scan of the branch diff vs origin/main
# A branch that changes only docs, stories and agent rules runs 1 and 4.
# Prints "GATE PASSED" only when every step that ran is green.

set -uo pipefail
ROOT=$(git rev-parse --show-toplevel)
cd "$ROOT"
FAST=0
PART=all
for arg in "$@"; do
  case "$arg" in
    --fast) FAST=1 ;;
    backend | frontend) PART=$arg ;;
    *) echo "unknown argument: $arg" >&2; exit 2 ;;
  esac
done
git fetch --quiet origin main 2>/dev/null || true
# Committed, staged, unstaged and new files. Empty (a push to main) means: check everything.
CHANGED=$({ git diff --name-only origin/main...HEAD; git diff --name-only HEAD; git ls-files -o --exclude-standard; } | sort -u)
DOCS_ONLY=0
git merge-base origin/main HEAD >/dev/null 2>&1 && [ -n "$CHANGED" ] && ! grep -qvE '^(backlog|docs|\.claude|\.agents)/|^[^/]*\.md$' <<<"$CHANGED" && DOCS_ONLY=1
FAILED=()
step() { printf '\n── %s\n' "$1"; }
run() {
  local name=$1
  shift
  if "$@"; then echo "✓ $name"; else echo "✗ $name"; FAILED+=("$name"); fi
}

step "backlog"
run backlog-lint node scripts/backlog-lint.mjs
run facts node scripts/facts.mjs

step "backend"
if [ "$DOCS_ONLY" = "1" ]; then
  echo "• skipped: only docs, stories or rules changed"
elif [ "$PART" != "frontend" ]; then
  export UV_SYSTEM_CERTS=${UV_SYSTEM_CERTS:-1}
  (cd backend && uv sync --frozen --inexact -q) || FAILED+=("uv sync")
  run ruff-check bash -c "cd backend && uv run ruff check ."
  run ruff-format bash -c "cd backend && uv run ruff format --check ."
  if [ "$FAST" = "1" ]; then
    TESTS=$(grep -E '^backend/tests/(.*/)?test_[^/]*\.py$' <<<"$CHANGED" | while read -r f; do [ -f "$f" ] && echo "${f#backend/}"; done | tr '\n' ' ')
    [ -z "$TESTS" ] || run "pytest (changed files)" bash -c "cd backend && uv run pytest -n auto --dist loadfile -m 'not ocr and not docling' $TESTS || [ \$? -eq 5 ]" # 5: only OCR tests in there, CI runs them
  else
    command -v tesseract >/dev/null || echo "⚠ Tesseract is missing, OCR tests will fail: run ./scripts/bootstrap.sh"
    # loadfile: tests in one file share a database and rely on their order
    run pytest bash -c "cd backend && uv run pytest -n auto --dist loadfile"
  fi
fi

step "frontend"
if [ "$DOCS_ONLY" = "1" ]; then
  echo "• skipped: only docs, stories or rules changed"
elif [ "$PART" != "backend" ]; then
  (cd frontend && pnpm install --frozen-lockfile --silent) || FAILED+=("pnpm install")
  run biome bash -c "cd frontend && pnpm exec biome check ."
  run tsc bash -c "cd frontend && pnpm typecheck"
  run vitest bash -c "cd frontend && pnpm test --run"
  [ "$FAST" = "1" ] || run vite-build bash -c "cd frontend && pnpm build"
  [ "$FAST" = "1" ] || run e2e bash -c "cd frontend && pnpm exec playwright test --trace off --reporter=line"
fi

step "secrets"
HITS=$(git diff origin/main...HEAD -U0 -- . ':(exclude).githooks/*' ':(exclude)scripts/local-gate.sh' 2>/dev/null \
  | grep -E '^\+' | grep -vE '^\+\+\+' \
  | grep -nE 'sk-ant-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{32,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{36}|BEGIN[A-Z ]*PRIVATE KEY|eyJhbGciOiJ' || true)
if [ -n "$HITS" ]; then echo "✗ possible secret:"; echo "$HITS"; FAILED+=("secrets"); else echo "✓ secrets"; fi

echo
if [ ${#FAILED[@]} -eq 0 ]; then
  echo "GATE PASSED"
else
  echo "GATE FAILED: ${FAILED[*]}"
  exit 1
fi
