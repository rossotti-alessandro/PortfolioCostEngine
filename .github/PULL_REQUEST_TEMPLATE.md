<!-- Protocol: AGENTS.md and docs/WORKFLOW.md. Keep the attribution block (if any) as the first lines. -->

## Summary

<!-- What changed and why, in one or two sentences. -->

**Story:** SC-___
**Type:** feat / fix / refactor / test / chore / docs / deps

## Change loop

- [ ] Verified the gap or reproduced the bug before writing code
- [ ] A test failed before the change and passes after (or N/A for docs/chore)
- [ ] CI green on the last commit (CI down: paste the last lines of `./scripts/local-gate.sh`)
- [ ] Story file updated in this PR: status, progress, Outcome, Branch & Commits

## Cross-cutting

- [ ] Only touched paths my story owns (or got the owner's OK in the story notes)
- [ ] Money: `Decimal` only, every figure keeps its evidence and status (`.claude/rules/finance.md`), or N/A
- [ ] Reading change: found and sure-but-wrong, before and after (`.claude/rules/extraction.md`), or N/A
- [ ] Changes a cost formula, a total, privacy, sign-in or a dependency: said here in one line, or N/A
- [ ] No client data, secrets or real names in code, fixtures, logs or screenshots
- [ ] Behaviour or decision change → spec / ADR updated in this PR, or N/A

**Issues found this session:** <!-- new story ids, or "none" -->

## Verification

<!-- Commands and output, screenshots (synthetic data only), how a reviewer reproduces it. -->
