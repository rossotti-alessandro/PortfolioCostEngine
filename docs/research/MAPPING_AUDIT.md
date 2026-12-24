# Fee mapping and categorisation audit

Date 2026-12-19, main e2d6a24 (SC-16.10). Lab check, Claude as reviewer (caveat: Claude also drafted the gold).
Re-run 2026-12-24 on main 80def29: still 223 / 1,270 labels typed, same wrong phrases; SC-5.49 stays open.

## Verdict

The taxonomy and the cost engine are sound (44 codes, 10 layers, inclusion graph, unknown ≠ 0; edge cases
tested). **The weak link is naming a figure's fee type.** `vocab.map_fee_label`, used by the finder, tariff
rows, Q&A and review, knows 11 of 44 codes, and its first-match order gives some wrong types. Typed parsers
(KID, ex-post, structured products, retrocessions, eCH-0196) set their own codes and are not affected.

## Measured

| Check | Result |
|---|---|
| Codes with a label pattern | 11 / 44 (33 missing: fund ongoing/entry/exit/performance, retrocessions, ticket, reporting, transfer, wrapper, spread, rebate, …) |
| Held-out gold labels (1,270) typed by label text | 223 (17.6%); 1,047 untyped |
| Random 80 gold labels, reviewed by hand | 12 right, 2 wrong, 36 untyped although the label names the type, 7 totals/examples (no type), 23 need the heading |
| Typed right among labels that name a type | 12 / 50 = **24%** |

Wrong or missed on plain phrases (all reproduced on main):

| Phrase | Gets | Should be |
|---|---|---|
| Custody fee incl. VAT / Depotgebühr inkl. MWST | VAT_ON_FEES | CUSTODY_FEE (VAT is checked first) |
| Custody fee foreign exchange bonds | FX_COMMISSION | CUSTODY_FEE |
| Fund subscription fee | PLATFORM_FIXED | FUND_SUBSCRIPTION_BANK |
| Garantie carte, commission forfaitaire | ALL_IN_FEE | not a portfolio fee |
| Rabatt auf Courtage | BROKERAGE | FEE_REBATE (sign!) |
| Verwahrung, Laufende Kosten, Ongoing charges, Retrocessioni, Trailer fees, Steuerauszug, Costi di ingresso, Performance fee, Ticket fee | none | CUSTODY_FEE, FUND_ONGOING, FUND_ONGOING, RETRO_RECEIVED, RETRO_RECEIVED, REPORTING_FEE, FUND_ENTRY_CHARGE, FUND_PERFORMANCE, TICKET_FEE |

## Impact

- Untyped finder figures stay `fee_mention`: never counted until a person accepts them. So the gap costs
  **automation and review time**, not wrong totals.
- Wrong types can hurt once accepted: a rebate typed as brokerage adds cost; custody typed as VAT lands in
  L9 tax, not L2.
- Document type is the second gap: 10 / 23 right on fresh set h5 (insurance FIB and ex-ante sheets).
- Strict-label scores in the factory (35-57% on h5) reflect the same weakness.

## Fix (story SC-5.49)

1. One label table generated from `fee_taxonomy.csv`: EN/DE/FR/IT terms for all 44 codes.
2. Most specific match wins, not first match; VAT/FX only when they are the head noun.
3. Negative terms (rebate, discount, guarantee, interest) and sign for rebates.
4. Gold gets a `fee_code` column; scorer reports type accuracy. Gate: ≥ 90% right on typed gold, 0 rebates as cost.
5. Document-type classifier: add insurance FIB and ex-ante cost sheet types (SC-5.49 follow-up).
