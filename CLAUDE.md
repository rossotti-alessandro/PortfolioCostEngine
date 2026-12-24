# FeeLens (repo PortfolioCostEngine): Claude Code instructions

How agents work together: @AGENTS.md
Commands: [docs/WORKFLOW.md](docs/WORKFLOW.md). Where each topic is decided:
[docs/SOURCES_OF_TRUTH.md](docs/SOURCES_OF_TRUTH.md) (it wins over every other doc).

An analyst at a Swiss wealth manager uploads a prospect's bank documents. FeeLens reads positions and every
cost with its evidence, flags what is missing, and compares the all-in yearly cost with a proposal. Any
bank, any manager; first client Safe Capital, Lugano. Owner: Ale.

**No source, no verified figure. Missing is never zero. No comparable service, no savings claim.**

## Stack (ADR 0001)

- `backend/`: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, `uv`, Ruff, pytest. Package `backend/src/pce`.
- `frontend/`: Vite, React, TypeScript strict, Tailwind v4, Recharts, PDF.js. `pnpm`, Biome, Vitest, Playwright.
- Reading documents (ADR 0003): pdfplumber, pypdfium2, RapidOCR, Tesseract, Docling (extra), openpyxl.
- Runs locally; no client data to external AI by default (ADR 0004).

## Commands

```bash
./scripts/bootstrap.sh                       # once per machine or fresh container
cd backend && uv run pytest tests/test_x.py  # while you work: only the files you touch
cd frontend && pnpm test --run && pnpm exec tsc --noEmit -p .
./scripts/local-gate.sh --fast               # the pre-push check, seconds
./scripts/local-gate.sh [backend|frontend]   # the full gate; CI runs it on every PR
node scripts/backlog-board.mjs --ready       # free stories
node scripts/claims-status.mjs               # who is on what
```

## Read before you touch

| Files | Read |
|---|---|
| Costs, fees, scenarios | `.claude/rules/finance.md`, `docs/research/FEE_TAXONOMY.md` |
| Documents, OCR, benchmarks, gold sets | `.claude/rules/extraction.md` |
| Uploads, logs, sign-in, external calls | `.claude/rules/privacy.md`, ADR 0004, `docs/app/SECURITY.md` |
| Screens | `.claude/rules/frontend.md`, `docs/design/DESIGN_SYSTEM.md` |
| Decks | `.claude/rules/deck.md` |
| Stories | `.claude/rules/task-lifecycle.md`, `backlog/TEMPLATE.md` |

## Never break

- Money and rates are `Decimal`, built from strings. No floats in `finance/`. A model never does arithmetic.
- Every fee has a status (`Measurement` in `backend/src/pce/finance/ledger.py`) and evidence: page and box,
  sheet and cell, or URL. An unknown amount is `None`, not `0`.
- No double counting: AMF inside OCF counts once (1.08%, not 1.83%). Wrap fees replace, not add.
- Tariffs apply only to their booking country and dates. Product costs match the exact ISIN and share class.
- Internal margin never appears in a client-facing payload (tested).
- Never `import ocrmypdf` in-process; call the CLI. Never add PyMuPDF (AGPL).
- No real client data in git, fixtures, logs, screenshots or prompts. Synthetic data says SYNTHETIC.
- App and decks in English and Italian, both in the same PR.

## Style

- **Replies to people:** skill `caveman`, level `lite`. Answer first, short full sentences. Full wording for
  security warnings and steps that cannot be undone. Never caveman in code, commits, PRs or docs.
- **Code and docs:** skill `ponytail`, level `full`. Smallest complete change, fewest words. The rules above win.
- **Review:** `ponytail-review` on your own diff before the PR.
- **Screens:** `frontend-design`, then `design-critique` on screenshots, `ux-copy`, `accessibility-review`.
- Skills live in `.agents/skills/` (symlinked into `.claude/skills/`), pinned in `skills-lock.json`.

## Code

- Python: type hints, Pydantic at every boundary, a module docstring. Domain errors subclass
  `pce.errors.PceError`; no bare `except`, no swallowed errors.
- TypeScript: strict, no `any`, no `@ts-ignore`. API types are hand-written in `frontend/src/lib/types.ts`:
  change them with the backend model. Every visible string goes through `t()`, Italian in `src/lib/it.ts`.
- Logic in pure functions; no business logic in API routes or React components.
- Comments say why, not what. TODOs name a story: `# TODO(SC-7.3): …`.
- New package: MIT, BSD, Apache-2.0, ISC, PSF or MPL-2.0 only. Model weights have their own licence: check it.
