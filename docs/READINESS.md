# Production readiness: go-live gates and pilot protocols

Status on 2026-12-24 (SC-11.35). What only Ale or Safe Capital can do: [GO_LIVE.md](GO_LIVE.md). Engineering
assessment, not legal advice: a Swiss lawyer and Safe Capital's compliance officer confirm the legal points.
Update this page in the same PR as any change to a gate. Earlier versions are in git.

## 1. Verdict

**The software is ready for a supervised pilot. Real client data waits for two things: where it runs (G3) and
the signatures (G9).**

- FeeLens *assists* an analyst. It does not produce figures nobody checks: on client statements only about half
  of the figures it accepts are fees, and it finds few of the holdings on real public statements (section 3).
  So in the pilot the review setting is "strict" and section 5 is mandatory.
- Largest open risk: holdings and total assets on real statements. A new reader is in work.

## 2. Go-live gates

| # | Gate | Owner | Status 2026-12-24 |
|---|---|---|---|
| G1 | Reading stack merged | Engineering | **Closed** 2026-11-12 |
| G2 | Accuracy on real statements measured | Engineering | **Measured, weak** (section 3). Swiss client statements only in the pilot. Covered by strict review |
| G3 | Where the pilot runs: Safe Capital machine (recommended) or Swiss host | Ale + Safe Capital | **Open decision** |
| G4 | Named users, two-step sign-in, roles | Engineering | **Closed** 2026-11-25 (SC-11.12, SC-11.7) |
| G5 | Delete a client and everything derived | Engineering | **Closed** 2026-11-25 (SC-11.11); one document and data export (SC-11.25); a restored backup deletes them again (SC-11.33) |
| G6 | Encrypted storage, tested restore, retention | Engineering | **Built and drilled** 2026-12-24 on the real kit, SYNTHETIC data (SC-11.33). One walkthrough on the pilot machine left |
| G7 | Activity log of views, downloads, exports, deletions | Engineering | **Closed** 2026-11-25 (SC-11.8) |
| G8 | No way out for client content | Engineering | **Closed**: one guarded exit (SC-11.5), outside AI off, client report hides bank numbers (SC-11.14), masking and guardrails (SC-11.26) |
| G9 | Impact assessment, consent text, processing record, agreement signed | Safe Capital, lawyer | **Open**. Full drafts ready in the project document "FeeLens privacy pack" |

Also done: known holes in libraries checked every week (SC-11.34), an update that fails undoes itself, the app
runs without root rights (SC-11.33), client list in milliseconds with 300 clients (SC-11.32).

Not needed for one firm on one machine: several servers (SC-11.2), Microsoft 365 sign-in, PostgreSQL (tested and ready if a
firm's IT asks for it, SC-11.41).

The public demo (`feelens-demo.onrender.com`) is **never** used for client documents. It still ran the old
branch without sign-in when last checked: GO_LIVE.md part A.

## 3. Accuracy evidence

App on `main`, public pages never seen before, each set run once, to 2027-01-02. All numbers and methods:
[ACCURACY.md](ACCURACY.md).

| Measure | Result |
|---|---|
| Fees found on new pages | 89.4% (3,206 of 3,586, sets h11 to h18), 78 to 98% per set |
| Client statements | 79 to 95% of fees found; of the figures accepted, 109 of 245 (h16) and 21 of 41 (h17) are fees |
| Holdings on public client reports and model portfolios | 36.7% found (224 of 611, 28 documents, sets h20 to h23); 43 of the 270 read were wrong |
| Holdings on real manager reports and complete bank statements | 51.7% found (2,709 of 5,240, 64 documents, sets h25 to h34), 95% interval 39 to 65%; 350 of the 3,059 read were wrong, all but two not flagged. Seventeen of the 64 documents gave no right holding. The check against the printed total warns on some partly read documents, not on all. 13 documents in Italian (531 of 1,252 found), none from a Swiss bank |
| Holdings in yearly accounts of charities and foundations (not bank statements) | 26.4% found (137 of 518, 10 documents, set h24); 68.5% (355 of 518) once a person confirms the columns the app proposes, with 134 of 489 rows wrong, 107 of them waiting in review |
| Scans and photos, held-out set | scan 81.7%, photo 77.5%, fax 60.5% |
| Realistic SYNTHETIC statements | 100%: lab data, not a claim for real documents |

The pilot gives the first real error rate on Swiss and Italian client statements.

## 4. Pilot protocol (SC-11.1)

Purpose: measure accuracy and time on real documents while no unchecked figure reaches a client.

1. **Before**: gates G1 to G9 closed; the analysts named; the prospect's written consent on file (G9 text).
2. **Scope**: the first 10 prospects, or 3 months, whichever comes first. Only documents the prospect handed
   over for this purpose. No upload from personal devices or e-mail forwarding chains.
3. **Run**: upload, let FeeLens extract, then the analyst follows section 5 for every figure. The analyst
   records each correction in the app (the review action keeps before, after and who).
4. **Measure per prospect** (pilot report `docs/PILOT_REPORT.md`, numbers only, no client names): figures
   extracted, figures corrected, figures missed and added by hand, AUM difference before and after review,
   all-in cost difference before and after review, analyst minutes.
5. **Acceptance to widen use** (proposal for Ale): on 10 consecutive prospects, after review, zero wrong
   figures in any client report; before review, the all-in annual cost within 5% of the reviewed figure on at
   least 8 of 10 and AUM within 1% on all 10; analyst time per prospect under 2 hours. Miss any one: keep the
   pilot supervised and file stories for the causes.
6. **Stop the pilot** at once on any data incident (section 6) or any wrong figure found in a report already
   given to a prospect.

## 5. Analyst review protocol (every report, pilot and after)

FeeLens assists; the analyst signs. The review setting is "strict": every unconfirmed line asks for a person.

1. Holdings first: compare the list with the statement line by line and add what is missing. The printed total
   and FeeLens's AUM must agree; a reconciliation alarm is resolved before anything else.
2. Every figure that feeds the all-in cost is opened from the cost page and checked against its source crop:
   confirm, correct, or mark unknown. Unknown stays unknown; never type 0 for a missing fee.
3. Every review point and missing-document request is answered or left visibly open in the report.
4. Product costs: OCF and AMF come from the KID of the exact ISIN and share class. AMF inside OCF counts once.
5. A second person (four eyes) checks the total, the saving and the comparison basis before approval. The
   approval records who approved the snapshot.
6. Only the approved snapshot is given to the prospect. Internal margin and analyst notes never appear in it
   (enforced by tests; check the PDF anyway during the pilot).

## 6. Data handling and incident procedure

Applies to every real document from the first upload. Engineering notes; Safe Capital's own policies win.

- **Intake**: documents arrive only from the prospect, for this analysis, with consent on file. Store only in
  FeeLens, not in mailboxes, shared drives or chat. Never in git, issues, screenshots, or prompts to any AI
  service (`.claude/rules/privacy.md`). Support questions use synthetic copies.
- **Access**: named users only (G4). Leavers are removed the same day.
- **Retention**: delete 90 days after the meeting when no mandate follows (proposal in ADR 0004; Safe Capital
  sets the number). On request, delete at once (G5) and confirm to the prospect.
- **Incident** (lost device, wrong recipient, unauthorised access, data on the public demo, a leak found in a
  log): (1) stop use and preserve the audit log; (2) tell Ale and Safe Capital's compliance officer the same
  day; (3) scope who and what from the audit log; (4) Safe Capital decides on notification: the FADP requires
  notifying the FDPIC as soon as possible when the breach is likely to cause a high risk to the persons
  concerned (art. 24 FADP, to confirm with counsel), and FINMA or the supervisory organisation may also need
  to be informed; (5) write a short incident note (facts, cause, fix) without personal data.

## 7. Decisions needed

| # | Decision | Who | Unblocks |
|---|---|---|---|
| D1 | Pilot on a Safe Capital machine or a Swiss host; Microsoft 365 or not | Ale + Safe Capital | G3 |
| D2 | Who owns and signs the impact assessment, consent text, retention period | Safe Capital | G9 |
| D3 | Swiss lawyer to check the privacy pack | Ale + Safe Capital | G9 |
| D4 | Pilot acceptance thresholds in section 4.5 | Ale + Safe Capital | start of the pilot |
| D5 | Lock the public demo: two secrets and branch `main` | Ale | demo safety |
| D6 | FINMA licence and supervisory organisation: manual register check before any deck claims it | Ale | decks |
