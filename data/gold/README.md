# Held-out gold pages (SC-17.18)

Fee figures on 77 public pages from documents **no parser was tuned on**, one or two per document, chosen
so that every family FeeLens reads has gold: statements, ex-post cost reports, trade advices, mandate
contracts, Swiss, Italian and EU price lists, ex-ante cost disclosures, structured-product KIDs and term
sheets, insurance KIDs. The ocrbench pages (`data/specimens/ocrbench`) stay the regression floor; these
pages are the held-out test.

| File | What |
|---|---|
| `pages.json` | page id, source file, SHA-256, page, family, language (written by `tools/select.py`) |
| `fees.txt` | the labels, hand-drafted (`T|label|value`, rules in its header). Empty block = negative page |
| `fees.json` | `fees.txt` with a text-layer box per value (`tools/build.py`, same box finder as ocrbench) |
| `holdings/` | holdings, amounts, currencies and dates on 42 public statement pages, `practice.txt` and `held_out.txt` (SC-17.37), plus 17 new ones in `h18.txt` (SC-17.39) 17 in `h19.txt` and `h19_funds.txt` (SC-17.40) and 19 in `h20.txt` and `h20_funds.txt` (SC-17.42); scored by `pce.evaluation.holdings` |
| `statements.json` | holdings totals of public sample statements added by SC-9.14 |

Labels were drafted by Claude (claude-opus-5-5) on 2026-12-16 from the public PDFs read locally; Ale checks
a seeded random 10% (`python -m pce.evaluation.goldset --sample`). Source PDFs are third-party and not in
git: `python3 data/specimens/tools/fetch.py` or the project corpus folder. A page whose source hash changed
is skipped by the benchmarks, never scored against figures it no longer prints.

```bash
cd backend
uv run python ../data/gold/tools/select.py   # pick pages (only when adding documents)
uv run python ../data/gold/tools/build.py    # fees.txt -> fees.json
uv run python -m pce.evaluation.goldset      # coverage of every gold layer
uv run python -m pce.evaluation.factory --corpus gold
```

Synthetic families with no public specimen (Swiss ex-post cost reports, trade advices) are generated with
their gold by `pce.evaluation.realistic.documents`; every page says SYNTHETIC.
