# FeeLens demo script (10 minutes)

Story SC-10.2, server kit SC-10.5. For showing FeeLens to Massimo or another wealth manager. SYNTHETIC data only: prospect
P-1042 and its banks, ISINs and amounts are invented. The figures below are what the app shows on main and
what the deck quotes (re-checked 2026-12-24, section 3).

## 1. Start

- **Private demo server (recommended)**: your own small server, HTTPS, sign-in, uploads kept between
  visits, fast enough for scans. One command: [deployment/demo-server/README.md](../deployment/demo-server/README.md).
  Give Massimo his own sign-in (Team & access) so Safe Capital can try it between meetings.
- **Render free plan**: open `https://feelens-demo.onrender.com`. On the free plan the first visit after 15
  minutes idle takes about a minute; open it before the meeting. The seeded prospects appear one to two
  minutes after a restart.
- **On your laptop** (no internet needed during the demo):
  `PCE_ADMIN_PASSWORD='a-long-password' docker compose up --build`, then `http://localhost:8000`, user
  `demo`. First build 5 to 10 minutes.

Sign in. The banner reads "SYNTHETIC demo data": say so out loud once.

## 2. Talk track

| # | Screen | Do | Say (one line) |
|---|---|---|---|
| 1 | Clients & pipeline (home) | Point at the list and the "needs you today" items | "Every prospect, from first contact to client, and what each one is waiting for." |
| 2 | Cost reviews → Prospect P-1042 | Open it. Header: CHF 4'300'000, 2 banks, "5 costs not determined" | "A Swiss client with two banks. FeeLens already says what it could not find." |
| 3 | Documents | Show the 11 documents and their status | "The analyst uploads what the client hands over: statements, cost reports, KIDs, price lists. Photos work too." |
| 4 | Check values | Open one value: the source page zooms to the exact line | "Every figure has its page and line. No source, no verified figure." |
| 5 | Costs | Read the big number, then the two lines under it | "Known cost today at least CHF 61'450, 1.43% a year. Only 40'160 is debited from the accounts; 21'290 sits inside fund prices, where the client never sees it." |
| 6 | Costs → Hidden costs | Point at "CHF 600 – 4'800 + 5 not estimated" | "Spreads and FX margins are estimated as a range, never added to the total. Unknown is never zero." |
| 7 | Costs → Documents to ask for | Click a bank's request letter | "What is missing becomes a letter for the client to sign, one per bank." |
| 8 | Compare | Same holdings: today 60'840 vs Safe Capital 54'320 | "Same funds, Safe Capital's tariff: at least CHF 6'520 a year less, switching paid back in 2.8 months." |
| 9 | Compare → new funds | Point at the "not like-for-like" note | "With cheaper funds the gap is 14'700, but that changes the portfolio, so we show it separately." |
| 10 | Report | "Ready to send?" list, then PDF in Italian | "The client gets this PDF in Italian or English. It shows only sourced figures; our margin and notes never appear. A senior reviewer approves it before it goes out." |
| 11 | Internal economics (lock, top right) | Switch role to senior in the account menu, open it | "Only seniors see what the mandate earns Safe Capital." |

**Live upload (2 minutes, after row 3 or at the end).** Use the ready pack: 2 SYNTHETIC statements from two banks
(one a phone photo, in Italian) and 14 real public fund KIDs.

1. Before the meeting: Cost reviews → New prospect, upload the folder `1-prima-fondi` (about a minute on a
   2-core server). Total: nothing yet, there are no positions.
2. In the meeting: drop the two files of `2-dal-vivo-estratti`. In about 15 seconds: 2 banks, 31 positions,
   CHF 3'464'370, and the annual cost with the fund costs already matched.
3. Say: "Two banks, one of them a photo. It reads them here, on this server, and every figure opens its page."

Two-bank figures (main `7d876ff`, 2026-12-24): at least CHF 63'874 a year (1.84%): 37'084 debited from the accounts,
26'789 inside fund prices. The statements print nine months of fees; FeeLens scales them to a year and says so
(SC-5.62). Same holdings with the test tariff: 62'754 today vs 54'337, CHF 8'417 a year less.

Close: "On real documents it had never seen, FeeLens reads most fees by itself; an analyst checks every figure
before a report goes out. The next step is a supervised pilot on a Safe Capital computer."

## 3. Figures: deck vs app (checked 2026-12-24)

App: main at `7d876ff` (first checked on `1f364d5` plus SC-10.5), Docker image behind Caddy with the demo-server kit (2 cores, 4 GB),
seeded P-1042, read through the API. Deck: `slides/source/build_deck.js`. Same values as on 2026-12-17; 24 review
points (15 before), hidden costs CHF 600 – 4'800 with 3 estimated and 5 not estimated, confidence score 55 "indicative"
before any value is checked.

| Figure | App | Deck | Same |
|---|---|---|---|
| Assets reviewed | CHF 4'300'000 | CHF 4.3m | yes |
| Known annual cost today | 61'449.60 (142.9 bps) | 61'450 / 61'449.60 | yes |
| Debited from accounts | 40'159.60 | 40'160 | yes |
| Inside fund prices | 21'290.00 | 21'290 | yes |
| Today, comparable (stamp duty out) | 60'839.60 | 60'840 | yes |
| Safe Capital, same holdings | 54'319.50 | 54'320 | yes |
| Annual saving, same holdings | at least 6'520.10 | at least 6'520 | yes |
| Switching cost / payback | 1'500 / 2.8 months | 1'500 / 2.8 months | yes |
| Saving with new funds (not like-for-like) | 14'700.10 | 14'700 | yes |
| Second prospect P-2077, known annual cost | 25'264.35 (138.7 bps) | not in deck | n/a |

If the synthetic spec changes, re-run this table: the numbers are pinned in `backend/tests/test_pipeline.py`.

## 4. If something goes wrong

- Sign-in says "login is disabled": `PCE_ADMIN_PASSWORD` is not set on the service.
- No prospects after a restart: wait two minutes for the seed.
- A scanned upload is slow on the Render free plan (one document at a time, about two minutes): use the digital
  statements of P-2077 for a live upload there. The private server reads a photo in about 15 seconds.
