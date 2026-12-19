---
id: SC-1.9
title: Gate runs the browser tests; testing rules match the repo and add the QA judge
status: "Done"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-1.9-gate-e2e-qa-rules"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/145"
created_date: "2026-12-16 17:59"
updated_date: "2026-12-16 18:31"
labels:
  - infra
  - docs
dependencies: [] # merge after SC-9.13 (QA_JUDGE.md is on its branch)
parent_task_id: SC-1
priority: P1
paths_owned:
  - scripts/local-gate.sh
  - .github/workflows/ci.yml
  - .claude/rules/testing.md
  - .claude/rules/frontend.md
spec_ref: docs/research/QA_JUDGE.md
rule_refs: [".claude/rules/testing.md"]
---

> **One-liner**: The 48 Playwright tests ran in no gate and no CI job, while testing.md said the full gate runs them; the full gate and CI now run them, and the rules say when the SC-9.13 QA judge must run.

## Description

### Context
Audit 2026-12-16 (thread "Verify FeeLens works with LLM-judge QA", Ale: "do we have proper rules?"):
- `.claude/rules/testing.md` says E2E runs in `local-gate.sh` (full); the script runs Biome, tsc, Vitest and the build, never Playwright. CI runs the same script, so no browser test has ever gated a merge. On main 71344d9 the suite passes (37 passed, 11 skipped for missing packs, 5.1 min), so it can gate today.
- testing.md lists `backend/tests/unit` and `backend/tests/integration`; neither exists (tests are flat in `backend/tests`).
- No rule says when to look at the screens as a whole: the QA tester and judge (SC-9.13) found 14 confirmed issues on a green suite.

### User Flow Impact
None in the app. Agents and CI: a red browser test blocks the merge; a page or client-PDF change carries a QA check table.

### Performance / Efficiency Impact
Full gate +5 min (browser suite); `--fast` and the pre-push hook unchanged. CI +5-7 min (Chromium install + suite), timeout 25 -> 40 min.

### Proposed Approach
1. `local-gate.sh`: full mode runs `pnpm exec playwright test --trace off`; `--fast` skips it.
2. `ci.yml`: install Chromium for Playwright, timeout 40 min.
3. testing.md: tiers as they are; QA judge tier with when and how; judge findings become stories only after confirmation on the screenshot.
4. frontend.md § 11 checklist: QA checks for the pages touched.

### Risks & Follow-ups
- Two e2e flakes seen on 2026-12-16 when the outside FX lookup timed out (demo load). If CI turns flaky, mock the FX source in the E2E server (follow-up story), do not skip tests.
- Rule 4 shared contracts (`scripts/**`, `.github/**`, `.claude/**`): this story alone touches them now.

## Acceptance Criteria

- [x] #1 `./scripts/local-gate.sh` (full) runs the Playwright suite and fails when a browser test fails; `--fast` does not run it.
- [x] #2 CI installs Chromium and passes on this PR with the browser suite in it.
- [x] #3 testing.md tiers match the repo; the QA judge tier says when to run it and what goes in the PR.

## Implementation Notes

## Outcome

- **Status**: done
- CI on PR #145 (head e163a18) 2026-12-16: gate job green with the Playwright step in it.
- Full gate on this branch 2026-12-16: e2e step 37 passed (1.8 min), GATE PASSED. `--fast` unchanged.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-1.9-gate-e2e-qa-rules | 9e9118f | 2026-12-16 | gate + CI run Playwright, testing tiers, QA judge tier |
