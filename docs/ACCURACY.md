# How accurate FeeLens is, and why

The page to quote from. The tables come from [`data/facts.json`](../data/facts.json); the full record of every run is
in [GOLD_SET](research/GOLD_SET.md) and [MODEL_FACTORY](research/MODEL_FACTORY.md).

## The numbers today

<!-- facts:numbers -->
| What | Result | Date | Note |
|---|---|---|---|
| Fees found on pages the app had never seen, each set read once | **89.4%** (3,206 of 3,586, 257 pages), 78 to 98% per set | 2026-12-24 | Each set was read by the version of the day. h18 labels were completed on 25 December; its first reading stays 458 of 487, so the pooled figure still stands. The second reading (523 of 553) is not fresh and is not mixed in. |
| Same 265 unseen pages: reader of 16 December, then the version of the day | 58.1%, then 90.6% | 2026-12-24 |  |
| Client statements: figures the app accepted that really are fees (set h17) | **21 of 41** | 2026-12-24 | h16 gave 109 of 245. A person checks every figure on a statement. |
| Figures the app would leave unchecked that are right (set h18, corrected labels) | 96.9% (377 of 389) | 2026-12-25 | Cost sheets 294 of 305, price lists 83 of 84, statements none left unchecked. h18 was already used, so this is not a fresh number. |
| Holdings found on public client reports and model portfolios, whole documents (sets h20 to h23, each read once) | **36.7%** [16.3, 57.1] (224 of 611, 28 documents); 43 of 270 read were wrong | 2026-12-26 | 60% on h20, 35% on h21, 24% on h22, 35% on h23: never quote one set alone. h23 has no client statement: seven student funds and one model portfolio. 24 of its 25 wrong holdings are in one German document. The date is still weak. |
| Holdings found on real valuations that wealth managers sent to institutional clients and on complete bank statements, whole documents (sets h25 to h39, each read once, no person) | **54.9%** [44.9, 64.3] (4150 of 7553, 103 documents); 914 of 5064 read were wrong | 2027-01-02 | By set: 80% on h25, 36% on h26, 63% on h27, 67% on h28, 31% on h29, 39% on h30, 45% on h31, 41% on h32, 71% on h33, 46% on h34, 43% on h35, 41% on h36, 74% on h37, 61% on h38, 80% on h39, each by the version of its day: never quote one set alone. 29 of 103 documents gave nothing right. 47 of the wrong ones are right amounts under a wrong name in one UBS statement, 89 are purchase lots in two statements (Wells Fargo, Raymond James), 35 are last year's list in one Italian report, 43 are fund balances and bank accounts in one city report, 117 come from three earlier quarters and the activity pages in one city fund's file, 35 are last year's values in one scan (all marked), 76 are trades not yet settled in one Italian pension fund's report, 72 are amounts printed in thousands in one Italian report, 57 are trades in one student fund's report, 74 are book values and totals in one city's list. 111 of the 914 wait in review. Holdings only proposed for a person to check (since SC-5.98) are not counted here. 24 documents in Italian (998 of 1,930 found), none from a Swiss bank. Never add it to the client number. |
| Holdings found in portfolios printed in yearly accounts of charities and foundations (set h24, read once) | 26.4% [0, 54.9] (137 of 518, 10 documents); 68.5% (355 of 518) after a person confirms the proposed columns | 2027-01-02 | Not bank statements, and only the pages that list securities were read: never add it to the client number. The second figure is after a person presses confirm on the columns the app proposes, without correcting them; 27 of its 134 wrong rows do not wait in review. |
| Holdings found on fund reports, whole documents (set h20) | 50.0% [0, 90.7] (83 of 166, 5 documents) | 2026-12-24 | Not a client document. Never add it to the client number. |
| Names and addresses hidden in outside documents never used for tuning | 87.7% (1,117 of 1,273) | 2026-12-24 |  |
| Labelled public pages with fees, and the fee figures on them, each page counted once | 859 pages, 20,376 figures | 2026-12-25 | Labels drafted by Claude; the human check of a random 10% is still open. Holdings are labelled apart, in data/gold/holdings. |
| Ongoing and transaction cost read right on digital fund KIDs | 88 of 88 | 2026-12-11 |  |
| Same 37 pages (569 fees) as worse copies, table model off | digital 84.2%, scan 81.7%, photo 77.5%, dark photo 63.3%, fax 60.5% | 2026-12-19 | These pages had been used to check earlier versions. Compare the copies with each other, not with other sets. |
<!-- /facts -->

Intervals are 95%, over documents. All documents are public. Swiss and Italian client statements are almost absent,
because banks do not publish them. The pilot is the first real test there.

## Which method is most accurate

<!-- facts:methods -->
Set h7: 38 new pages, 930 fees, 19 December 2026. Every row read the same pages.

| Method | Fees found | Sure but wrong |
|---|---|---|
| **FeeLens: rules, table model and learned column linker** (in the app) | 93.2% [88.6, 97.0] | 2 |
| Weighted vote of six readers | 92.9% | 4 |
| Rules and table model, plus what a grid reader adds | 92.7% | 2 |
| Rules and table model | 90.6% | 3 |
| Learned fusion with an error limit | 90.2% | 3 |
| Page read as a scan, plus the linker | 89.0% | 7 |
| Rules alone | 80.1% | 9 |

Measured on other pages, so not in the ranking:

| Method | Result | Compared with | Pages | Decision |
|---|---|---|---|---|
| Hosted vision model reads the page (Fable 5.2) | 98.4% [96.6, 99.7] | FeeLens of that day 63.6% | 37 public pages, 569 fees, 17 December | Not used: client pages would leave the building, and that needs a privacy decision (ADR 0004) |
| Hosted vision model reads the page (Opus 5.5) | 92.1% [84.7, 97.5] | FeeLens of that day 63.6% | same 37 pages | Not used, same reason |
| Local vision model reads the page (Qwen3-VL 4B) | 51.9% | FeeLens rules 83.1% on the whole set | 14 of the 41 pages of set h5, 19 December | Rejected: weaker, and about 270 seconds a page |
| Local vision model reads the page (GLM-OCR 0.9B) | 25.4% | FeeLens of that day 67.0% | 34 pages, 1,445 fees, 18 December | Rejected: weaker, and 173 seconds a page |
| AI agent checks each fee (Qwen3.5 4B) | +2.4 points [0.5, 6.2] right among unchecked | FeeLens rules without the agent | sets h15 to h18, 24 December | Left out: it stopped 87 good figures to catch 26 wrong ones. Run before the h18 labels were completed |
<!-- /facts -->

- **The app's own chain is the best local method we measured:** rules for page layout, a table model, and a small
  learned model that links a number to its column title.
- The first three rows are too close to separate. The app's was kept because it is as good, makes few confident
  mistakes and shows the box of every number. The other rows combine readers from before the last rule update.
- 684 combinations of 8 readers were scored, 217 with distinct results. None beat the app.
- A large hosted model reads single pages better. It is not used: client pages would leave the building.

## How it is measured

1. Pages the app has never seen, from public bank and insurance documents. Each page is labelled from its
   picture: every fee, its number and its name.
2. The app reads the set **once**. A fee counts as found only with the right number and a matching name.
3. The set then joins the practice pages, and the next claim needs a new set. Every set so far is used.

Weak point: the labels were drafted by Claude. Ale's check of a random 10% is still open.

## Why each further point is hard

- **Reading digits is no longer the problem, naming them is.** On 34 new pages of 18 December, 27% of fees had
  the right number under the wrong name or context; only 6% were not read at all.
- **Rules do not carry over to new layouts.** One round took practice pages from 95.5 to 96.8%, and new pages from 93.2
  to 93.3%. Two later rounds for client statements gained almost nothing on new pages.
- **More models do not help much.** Combining readers stopped paying, and a local vision model needs minutes a page.
- **Statements mix fees with everything else:** balances, prices, trades. There, finding the fee is easier than
  leaving out what is not one.
- **New test documents are running out.** One search opened 60 public files to find 7 usable client reports.

What can move the numbers next: real client statements read on Safe Capital's own computer, then a privacy decision on
hosted models. More rules for public pages are the weakest lever.
