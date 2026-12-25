# Go-live checklist

Status 2026-12-24 (SC-11.35). What is left before FeeLens is used, split by who must act. Engineering
items are tracked as stories; this page lists the steps that only Ale or Safe Capital can take, because they
need a dashboard login, a secret, a decision or a signature. Gate detail and the pilot protocol:
[READINESS.md](READINESS.md). Install guide for the pilot machine: [app/PILOT_INSTALL.md](app/PILOT_INSTALL.md).
Engineering assessment, not legal advice.

There are two separate things to put live:

| | Public demo | Supervised pilot (real client documents) |
|---|---|---|
| Where | Render free plan, `feelens-demo.onrender.com` | A Safe Capital machine (recommended) or a Swiss host |
| Data | SYNTHETIC only, forever | Real prospect documents, with written consent |
| Data survives a restart | No (ephemeral disk) | Yes (encrypted volume, nightly backup) |
| Ready on main | Yes: smoke test 15/15 on 2026-12-06 | Code yes; needs the decisions below |

## A. Public demo on Render (about 5 minutes, Ale)

Alternative that avoids every free-plan limit below: your own small server with one command,
[deployment/demo-server/README.md](../deployment/demo-server/README.md) (SC-10.5, SYNTHETIC data only).

The service still deploys branch `claude/project-thread-steqtm` (the 6 November build, no sign-in). Main has
sign-in, roles, the CRM, the cost engine and the EN/IT report. The Render connector cannot change the branch
or create secrets, so these steps are in the dashboard (Render → `feelens-demo`):

1. **Environment** → Add `PCE_SECRET_KEY`, press **Generate**. Never paste it anywhere else.
2. **Environment** → Add `PCE_ADMIN_PASSWORD`: press **Generate** (then copy it from the dashboard into a
   password manager) or type a long one. `PCE_ADMIN_USERNAME` is already `ale`.
3. **Environment** → Add `PCE_FOUR_EYES` = `0`, so one person can approve a report in the demo.
4. **Settings** → **Branch** → `main`. Save. Render rebuilds (about 5 minutes).
5. Tell the thread "done": the deploy is checked with `smoke_live.py` (sign in, seeded prospects, upload,
   EN/IT report, viewer cannot upload, internal margin hidden).

Known limits of the free plan: sleeps after 15 minutes idle (first visit takes about a minute), and every
restart wipes uploads and named users (the seeded SYNTHETIC prospects come back). Never upload a client
document there. Its 512 MB memory is too small for the better scan reader (RapidOCR needs about 420 MB more
than Tesseract per page, measured 2026-12-12, SC-5.26), so the demo reads scans and photos with Tesseract
and finds clearly fewer figures on them. Any machine or plan with at least 1 GB (Render Standard has 2 GB)
uses RapidOCR automatically; `python -m pce.extraction.toolchain` prints the reader in use.
Search by meaning in "Ask the documents" needs 2 GB (SC-21.4); below that it searches by words only.

## B. Supervised pilot with real documents (Ale + Safe Capital)

Each line is a decision or a signature. Engineering status in brackets.

| # | Step | Who | Why it blocks |
|---|---|---|---|
| B1 | Choose where the pilot runs: a Safe Capital machine (Docker, encrypted disk) or a Swiss VM, with at least 1 GB memory for the container (2 GB recommended) | Ale + Massimo | The install kit is ready for the local machine (SC-11.6, needs one walkthrough there); below 1 GB scans fall back to Tesseract |
| B2 | Have a Swiss lawyer check the privacy pack; name the DPIA owner and sign the DPIA and the processing agreement | Ale + Safe Capital | FADP art. 9 and 22; full drafts in the project document "FeeLens privacy pack" |
| B3 | Agree the prospect consent text | Safe Capital compliance | No upload without written consent (pilot protocol, READINESS §4) |
| B4 | Set the retention period (`PCE_RETENTION_DAYS`) | Safe Capital | 90 days is a placeholder; the deletion job uses it |
| B5 | Name the analysts and the senior reviewer; each sets up an authenticator app | Massimo | Sign-in with MFA is required on the pilot (`PCE_REQUIRE_MFA=1`) |
| B6 | Agree the pilot acceptance thresholds (READINESS §4.5) | Ale + Massimo | Decides when the analyst check can be lighter |
| B7 | Keep public ISIN lookups on (FIRDS/OpenFIGI, ISIN only) or switch them off | Ale + Safe Capital | Only outbound call by default; sends ISINs, never amounts or names (`PCE_PUBLIC_ISIN_LOOKUP`) |
| B8 | Confirm the FINMA licence wording before any client-facing claim | Ale | Manual register search still open |
| B9 | Keep the review setting on "strict" and four eyes on (the pilot kit starts that way) | Senior at Safe Capital | About half of the statement figures accepted automatically are not fees |

Not pilot blockers: PostgreSQL and several servers (SC-11.2), Microsoft 365 sign-in.

## C. What "usable" means on day one

FeeLens assists; the analyst signs. On new public documents the app finds 89.4% of fees. On client statements
about half of the accepted figures are fees and fewer than half of the holdings are found, some of them wrong,
so a person checks every figure and the list of holdings (READINESS sections 3 and 5). The pilot is the first real measure on Swiss and Italian
client statements.
