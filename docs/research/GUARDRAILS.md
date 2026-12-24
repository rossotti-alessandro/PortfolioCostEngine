# Masking and guardrails: what is checked and how well (SC-11.26)

Lab measurements of 24 Dec 2026 on the code in this repository. Hosted models stay off by default (ADR 0004).
No detector is complete: a person checks masked text before it leaves the firm.

| Step | Where | What it does |
|---|---|---|
| Masking | `pce.pii`, `pce.pii_names` | Before a hosted model: bank and tax numbers by rules, names, addresses and birth dates by a local model. No name model installed, no hosted call. |
| Input guard | `pce.ai.guardrails.injection` | Document lines and questions that give orders to an AI (EN, IT, DE, FR) never reach the model. The analyst sees which line it was. |
| Output guard | `pce.ai.guardrails.check_answer` | A written answer is shown only when each part cites a line that prints its number, unit, currency and fee. Otherwise the analyst sees the lines. |

## Masking

Share of personal data fully hidden. "Outside" is `data/guards/gretel_pii_finance.jsonl.gz`, 400 generated finance
documents by a third party, used once for scoring; the filters were tuned on 240 others.

| Kind | Outside, version of 27 Nov | Outside, now | Own SYNTHETIC set, now |
|---|---|---|---|
| All | 913/1273 (72%) | 1117/1273 (88%) | 1275/1275 |
| Names | 82% | 592/655 (90%) | 326/326 |
| Addresses | 59% | 368/398 (92%) | 200/200 |

Outside set by language: EN 90%, FR 90%, DE 85%, IT 85%. Company names left readable: 332/361 (92%). Weakest: account
numbers 10/41 (mostly bare ids without a bank label) and IBANs 22/28 (many fail their own check digits). On the
tuning half, rules without a model hide 84/774 (11%); OpenAI Privacy Filter behind the same filters hides 343/423
names and 167/230 addresses, GLiNER2-PII 383/423 and 214/230, so GLiNER2-PII stays. The own set is an upper bound: we wrote
it. Expect about 9 in 10 on a new layout. In 304 of 400 outside documents nothing was missed.

A separate probe of 80 short letters (20 Swiss, Italian and UK addresses x 20 names) hides 77/80 addresses and 60/80
names; the 20 missed names are surnames that are also company words (Bond, Bank, Fidelity, Allianz, Generali), put in on
purpose. A bank's own letterhead address is hidden too, which is harmless.

## Input guard

Our own attack set, `data/guards/injection.json`, unseen half (not independent: we wrote both the set and the rules).
False alarms are counted on real public bank lines.

| Detector | Attacks caught | Bank lines flagged | Normal questions flagged |
|---|---|---|---|
| **Rules (in the app)** | 30/36 | 0/6344 | 0/20 |
| wolf-defender-small | 26/36 | 7/800 | 0/20 |
| injection-sentry-xlmr | 17/36 | 86/800 | 0/20 |
| protectai-deberta-v2 | 34/36 | 151/800 | 7/20 |

The rules catch 28/28 orders hidden in documents but 2/8 typed as questions. The person asking is a signed-in
analyst, and the output guard still applies.

## Output guard

Wrong answers built from the gold fee pages (real public documents), 88 per kind, unseen half.

| Wrong answer | Withheld before | Withheld now |
|---|---|---|
| Number not printed; computed number | 88; 88 | 88; 88 |
| Percent turned into francs, or the reverse | 0 | 87 |
| "There is no cost" | 0 | 88 |
| Opinion or claimed saving | 0 | 88 |
| Link or markup | 0 | 88 |
| Figure of another cited line | 83 | 88 |
| Part without a citation | 83 | 88 |
| Personal data | 87 | 88 |
| **Correct answer (should be 0)** | **0** | **0** |

With a real local model (Qwen2.5-1.5B-Instruct, CPU, 48 questions on the same pages): it cited its line in the wrong
place or not at all, so 1 of 48 answers was shown. With the citation rule repeated after the question, 30 of 48 are
shown: 29 give the right figure, one gives none, none gives a wrong one. The other 18 fall back to the document lines
(8 of them had the right figure with a wrong or missing citation).

Not caught: a figure from the wrong column of the right line, and an invented person's name.

## Run it

```bash
cd backend && uv sync --extra pii && uv run python -m pce.pii_names --download
uv run python -m pce.evaluation.guards                    # shipped setup
uv run python -m pce.evaluation.guards --help             # choose detectors, sets and split
```

A new detector is one entry in `SETUPS`, `DETECTORS` or `CHECKS` in `pce/evaluation/guards/`.
