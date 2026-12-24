# Workflow

The commands behind [AGENTS.md](../AGENTS.md).

```bash
git fetch origin && node scripts/backlog-board.mjs --ready && node scripts/claims-status.mjs
OWNER="<thread title>" AGENT_MODEL=claude-opus-5-6 SLUG=fee-ledger ./scripts/agent-start.sh claude SC-7.1
cd .claude/worktrees/claude-sc-7.1        # cloud session with a fixed branch: add NO_WORKTREE=1, stay put
# change loop; commit and push each unit
# close the story file: status Done, Outcome, Branch & Commits
git fetch origin && git merge origin/main && git push
# open the PR (template), wait for green CI, squash-merge
./scripts/agent-teardown.sh --yes <worktree | SC-7.1>
```

## Change loop

| Step | Done when |
|---|---|
| Pinpoint: reproduce, find file and line | the cause fits in one sentence |
| Test first | it fails for the right reason |
| Smallest fix | the test passes |
| Tests of the files you touched | green |
| Read your own diff | every line is needed |

## Checks

| Check | Runs | What |
|---|---|---|
| `local-gate.sh --fast` | every code push (hook) | lint, types, frontend unit tests, changed backend test files |
| `local-gate.sh` | CI, on every PR and on `main` | everything, backend and frontend side by side |

Docs, stories and rules alone skip the test steps. Run the full gate locally only when CI is down, and paste
its last lines in the PR. A fresh container needs `./scripts/bootstrap.sh` first (no Tesseract otherwise).

## Branches and commits

- `claude/sc-<id>-<slug>` from fresh `origin/main` (`codex/…`, `cursor/…`). Hooks: `./scripts/setup-hooks.sh` once.
- `<type>(<scope>): <subject>`, 72 characters at most. Types: feat fix refactor test chore docs perf deps ci
  build style revert.
- Fixed cloud branch: after each squash merge, `git fetch origin && git merge origin/main` before the next story.
- A runtime dependency gets its own `deps:` PR with the licence of every new package.
- Building on an unmerged PR: `BASE=origin/<branch>` with `agent-start.sh`, and say "stacked on #N" in the PR.
- Several PRs ready: merge one, then merge `origin/main` into the next.

## Rollback

Revert the squash commit with a `revert:` PR and reopen the story with the reason.
