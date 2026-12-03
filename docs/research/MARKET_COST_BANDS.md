# Market cost bands (SC-2.6)

Checked 2026-12-03. Data: [`data/reference/market_cost_bands.csv`](../../data/reference/market_cost_bands.csv).
Sources: [SOURCE_REGISTER.md](SOURCE_REGISTER.md), section "Market cost references". Engineering research, not advice.

## Answer

No public, citable source gives an **all-in** cost range (FEE_TAXONOMY layers L1 to L5) for Swiss or Italian
private-banking clients. FeeLens therefore keeps comparing a client's cost with the firm's proposal and with the
firm's own reviews only. It must not say "above the market range" for the all-in cost.

Two narrower references are usable, each only with its own label:

| Reference | What it covers | What it may support |
|---|---|---|
| ESMA 2026, UCITS ongoing charges by asset class (EU, 2020-2024) | Product layer L4 only | "Fund costs of 1.9% are above the EU average ongoing charges for equity UCITS (1.38%, ESMA 2026)" |
| moneyland.ch 2026, five cheapest published Swiss mandates by size | L1 mandate fee + L4 average TER, cheapest offers only | "Published Swiss mandates with an advisor start at CHF 7,500 a year on CHF 1m (moneyland.ch, Aug 2026)" |

Neither is a market range for the all-in cost. The ESMA averages leave out every service layer; the moneyland
tables list the cheapest offers, not the distribution, and leave out FX margin, exchange fees and stamp duty.

## Accepted references

### ESMA, Costs and Performance of EU Retail Investment Products 2025 (SRC-ESMA-CP-2026)

- ESMA50-1949966494-4065, published 3 March 2026, data 2015-2024, EU UCITS and PRIIPs.
- Ongoing charges, 5-year average 2020-2024 (table p.6): equity 1.38%, bond 0.87%, mixed 1.47%, equity ETF 0.22%.
- One-year 2024 (table MR-CP.4, p.12): equity 1.32%, bond 0.81%, mixed 1.44%.
- Structured retail products: median summary cost indicator 0.8% a year.
- Definition: ongoing charges of the fund (OCF), averaged across EU funds. Layer L4 only. The "total costs" row of
  the same table adds one-off entry and exit charges under an ESMA holding assumption; it is not used because the
  assumption differs from FEE_TAXONOMY's annualisation.
- Country split (Italy, Luxembourg) exists in the annex but was not read in this pass; not used.

### moneyland.ch, Swiss Asset Management Study 2026 (SRC-MONEYLAND-AM-2026)

- Published 27 August 2026 (author Dan Urner), 16 Swiss providers, published tariffs.
- Cost = flat mandate fee plus the average TER of the products used. Excludes FX conversion, exchange fees and
  stamp duty. Layers L1 + L4, without L2/L3 transaction costs.
- Tables list the five cheapest offers per category, in CHF a year:

| Portfolio | Without advisor (digital) | With advisor |
|---|---|---|
| CHF 100,000 | 450 - 630 | 910 - 1,480 |
| CHF 500,000 | 2,150 - 3,100 | 3,750 - 7,750 |
| CHF 1,000,000 | 4,100 - 6,200 | 7,500 - 15,500 |

- Use: the low end of published offers only. The "high" column is the fifth-cheapest offer, not the market top.
- No licence is stated; cite the figures as facts with the source and date, do not copy the tables into client output.

## Rejected or not usable

| Candidate | Reason |
|---|---|
| ESMA "total costs" row (equity 1.9%, bond 1.3%, mixed 2.0%) | Adds one-off charges spread over an ESMA holding period; different annualisation from FEE_TAXONOMY. |
| Consob, "Analisi delle principali caratteristiche del risparmio retail" (Dec 2024) | Not read: the site serves a bot challenge to automated fetches. Not circumvented. Owner: Ale, read in a browser. |
| Swiss private-banking all-in studies (consultancy and press figures of "1-2% all-in") | No sample, no year or no definition of what is included; marketing or press, not a study. |
| moneyland.ch 2021 study | Superseded by the 2026 edition. |

## What the scorecard may say

- Allowed: compare a client's **product layer** with the ESMA average for the same asset class, labelled
  "EU average fund costs, ESMA 2026".
- Allowed: say that published Swiss mandates **start** at the moneyland figure for a similar size.
- Not allowed: any "market range" or "above market" claim for the all-in cost, or a percentile.
- Not wired into the app in SC-2.6. Using a band in the scorecard is a separate story, and a finance-rule change.
