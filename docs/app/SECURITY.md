# FeeLens security (hosted demo)

Scope: the single-container deployment (`Dockerfile`, `render.yaml`) and local development. Story SC-9.4.
Privacy policy for client content is ADR 0004 and `.claude/rules/privacy.md`; this page covers access and
the web surface. Engineering notes, not a certification.

## Accounts and sign-in

| Setting | Meaning |
|---|---|
| `PCE_ADMIN_USERNAME` | Admin username (case-insensitive). Holds every role, tenant `PCE_ADMIN_TENANT` (default `demo-firm`). |
| `PCE_ADMIN_PASSWORD` | Admin password, 12+ characters. Hashed with scrypt in memory at start, never stored or logged. |
| `PCE_ADMIN_PASSWORD_HASH` | Alternative to the plain password: output of `cd backend && uv run python -m pce.auth hash`. Wins if both are set. |
| `PCE_SECRET_KEY` | 32+ random characters. Signs session cookies and CSRF tokens. Must stay the same across restarts. |
| `PCE_COOKIE_SECURE` | `1` (default): `__Host-` cookie, `Secure`, HSTS. `0` only for plain-HTTP local development and tests. |

- Two kinds of account (SC-11.12):
  - **Break-glass admin** from the environment. Holds every role, never stored in the database, so a lost
    or reset database never locks the firm out. Its password is changed in the environment only.
  - **Named people** in the `user_account` table, added by an admin on **Team & access** (`/admin`). They get
    a one-time password, shown once, and must choose their own (12+ characters) before anything else works.
    On the Render free plan the disk is ephemeral: named people vanish on restart (pilot: persistent disk).
- No admin configured and no named people means nobody can sign in (fail closed).
- Sessions are server-side (`auth_session`). The cookie is HMAC-SHA256-signed and carries the session id,
  username, 12 h expiry and a fingerprint of the password hash. `HttpOnly`, `SameSite=Strict`, `Path=/`.
  A session ends on sign-out (also for a copied cookie), after `PCE_IDLE_TIMEOUT_MIN` (30) minutes without
  activity, when an admin signs the person out everywhere, changes their roles or deactivates them, and when
  the password changes. Rotating `PCE_SECRET_KEY` still signs everyone out.
- Tenant and user come from the session only. `X-Role` picks the role a request acts in, among the roles
  the account holds; a role the account lacks returns 403. `X-Tenant-Id` and `X-User` are ignored.

### Roles and permissions (`pce/permissions.py`)

| Permission | analyst | senior | relationship_manager | viewer | admin |
|---|---|---|---|---|---|
| Read prospects, documents, costs, CRM (`data.read`) | ✓ | ✓ | ✓ | ✓ | |
| Change anything (`data.write`) | ✓ | ✓ | ✓ | | |
| Internal economics (`internal.read`) | | ✓ | ✓ | | |
| Approve a client report or send it back (`report.approve`) | | ✓ | | | |
| People and sessions (`users.manage`) | | | | | ✓ |
| Firm activity log (`audit.read`) | | ✓ | | ✓ | ✓ |
| Erase a cost review or one document (`data.erase`) | | ✓ | | | |
| Export a client's data (`data.export`) | | ✓ | | | |
| Open every client while access is limited (`clients.all`) | | ✓ | | ✓ | |
| Assign people to a client (`clients.assign`) | | ✓ | | | |
| Read firm settings (`settings.read`) | ✓ | ✓ | ✓ | ✓ | ✓ |
| Change firm settings, read the server status (`settings.edit`) | | ✓ | | | ✓ |

`/api/auth/me` sends the table for the roles a person holds, and the interface hides what the current role may
not do (`can()` in `frontend/src/lib/api.ts`). That is convenience, not protection: the server decides.

The middleware checks this table on every `/api/*` request (path and method decide the permission), on top
of the route checks. Admin alone sees no client data (least privilege). Four-eyes: the person who uploaded
a document or corrected a value of a review cannot approve it. Four-eyes is a firm setting on the Settings
page (SC-11.17), with the review policy and the amount above which a person must confirm a figure; every
change is in the activity log. `PCE_FOUR_EYES=0` only changes the default for a firm that never saved
settings (one-person demo); `PCE_REVIEW_POLICY` does the same for the review policy: the pilot kit starts on
`strict`.

### Assigned clients only (`pce/access.py`, SC-11.42)

Off by default: everyone in the firm opens every client. With the setting "Assigned clients only", analysts and
relationship managers open only the clients they are assigned to. Any other client answers 404 on every route:
list, firm figures, score, documents, report, questions. In the CRM they also keep the records they own.
A senior assigns people on the client's Documents page; whoever starts a cost review is assigned to it. Clients
with nobody assigned are marked in the senior's list. Changes are in the activity log. A test walks every client
route, so a new route that forgets the check fails.

### Score review (`pce/score_review.py`, SC-8.58)

A senior approves a client's score and figures or sends them back with a reason, on the Report page. Approving a
score that is not "ready" also needs a reason. Each decision keeps the score, verdict and known cost it was taken
on. A client sent back shows the reason on all its pages and "Sent back" in the list until someone works on it.
The reason is in the decision row, which erasure deletes; the log holds the score and verdict only.

### On Render

`render.yaml` declares `PCE_ADMIN_USERNAME=ale` and generated `PCE_SECRET_KEY` / `PCE_ADMIN_PASSWORD`,
but generation only happens for Blueprint-synced services. `feelens-demo` was created through the API, so
set the two secrets by hand: Render dashboard → `feelens-demo` → Environment → add `PCE_SECRET_KEY`
(32+ random characters) and `PCE_ADMIN_PASSWORD` (12+ characters), save, redeploy. Change the password the
same way. Never paste it in chat, git, issues or screenshots.

## Request pipeline (`pce/security.py`)

1. Body larger than `PCE_MAX_REQUEST_MB` (100) → 413 before parsing.
2. `/api/*`, `/docs`, `/openapi.json`: writes from a foreign `Origin`/`Referer` → 403.
3. Everything except `/api/health` and `/api/auth/*` needs a valid session → 401.
4. Writes (POST, PUT, PATCH, DELETE) need `X-CSRF-Token` matching the session → 403. The token comes from
   `/api/auth/login` or `/api/auth/me` and is held in page memory only.
5. Every response: CSP (`script-src 'self'`, `frame-ancestors 'none'`, `object-src 'none'`), HSTS,
   `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, COOP/CORP same-origin,
   `Permissions-Policy`; `/api/*` also `Cache-Control: no-store`.

Login throttling: 5 failures per client address per 15 minutes, 20 per username (backstop when an attacker
rotates addresses), then 429 with `Retry-After`. Unknown usernames take the same time as wrong passwords.
Counters are in memory and reset on restart.

Request budgets (SC-11.19, `security.RATE_LIMITS`), then 429 with `Retry-After`:

| Budget | Counted per | Limit |
|---|---|---|
| every `/api/` request, signed in or not | client address | 600 per minute |
| every request | signed-in person | 300 per minute |
| writes (POST, PUT, PATCH, DELETE) | person | 60 per minute |
| uploads and re-reads (each starts OCR) | person | 60 per hour |
| report and letter PDFs | person | 30 per 10 minutes |
| expert passes (each runs a language model) | person | 20 per hour |

`PCE_RATE_LIMIT_SCALE` multiplies all budgets (the browser tests use 10; `0` turns them off, for load tests
only). Counters live in the one API process: a restart resets them, and a second API process (SC-11.2) needs a
shared store.

## Outbound calls (`pce/egress.py`, SC-11.5)

Every call out of the app goes through `egress.client()`: only the public registers and reference rates
(ESMA FIRDS, OpenFIGI, ECB, SNB) and the expert model's own host are reachable, and a request whose URL or
body holds an IBAN, AHV, card, account number, e-mail or phone is refused before it is sent. A refusal
reads like being offline to the caller, so the figure stays unknown. A test fails if any module outside
`egress.py` (and the build-time demo corpus fetch) constructs its own HTTP client.

## Uploads

PDF, XLSX and JPEG/PNG photos (a phone scan becomes one PDF, SC-8.28; photos are not kept); at most 20 files and 25 MB each per request. The extension, the leading bytes and
libmagic must agree. XLSX: uncompressed size cap (zip bombs) and no macros. File names are reduced to a
clean base name. Stored by SHA-256, served back with `nosniff` and `no-store`. Client documents never
leave the server (ADR 0004).

## Virus scan (`pce/antivirus.py`, SC-11.23)

With `PCE_CLAMD=host:port`, every upload (PDF, XLSX, and photos after they become a PDF) goes to a ClamAV
daemon on the same machine with clamd's INSTREAM command, after the type checks and before anything is
stored or read. A finding answers 422 "refused, the virus scanner found <signature>" and logs
`upload.virus_found` with the signature name; a configured but silent scanner answers 503 and nothing is
stored. Unset: no scan. The pilot kit runs ClamAV as the optional `antivirus` compose profile
(`clamav/clamav`, GPL-2.0, separate container, about 1.5 GB RAM).

## Dependency audit (2026-12-24, SC-11.34)

`.github/workflows/deps-audit.yml` checks both lock files every Monday and on every PR that changes them
(`pip-audit`, `pnpm audit`, development tools included). Clean today, with two accepted findings:

- Pillow CVE-2026-137940: only ImageMath division, never called here. No fixed version yet.
- Transformers CVE-2026-145808: only its `serve` command, never run here. The fix brings a major version of
  huggingface-hub into the reading stack, so it waits for the next reading benchmark.

Not checked: torch and torchvision, whose CPU builds are not on PyPI.

### Erasure and retention (`pce/erasure.py`, `pce/retention.py`, SC-11.11)

A senior (`data.erase`) erases a cost review from the Cost reviews list: fixed reason, the review's code
typed to confirm. It deletes the prospect, its documents and stored files (a file shared with another
review of the firm stays), facts, reviews, proposals, approvals, document requests and the review's
activity-log entries; the linked CRM contact is deleted with its notes and stages, or only unlinked. One
`prospect.erased` entry stays, with the reason, counts and the ids of the removed log entries, so the
tamper check counts those gaps as made by the application. `python -m pce.retention --days 90 [--dry-run]`
erases reviews with no activity for that long, except those whose contact reached "won". Backups keep the
data until they expire.

### One document, and a client's own data (SC-11.25)

A senior deletes one document from its details on the Documents page: the file (kept while another review of
the firm uses it), its values, checks, positions, upload job and the log entries that name it. The analysis is
recalculated, so an earlier approval no longer counts. One `document.erased` entry stays with the ids of the
removed entries; erasing the whole review later carries those ids over, so the tamper check stays clean.

"Export client data" (senior, `pce/subject_export.py`) returns a ZIP for an access or portability request
(GDPR art. 15 and 20, Swiss FADP art. 25 and 28): original files, `client-data.json`, and
`check-before-sending.json` with what staff wrote, which a person reviews before anything is handed over.
Never inside: internal economics, staff names, other clients. The export is logged as `client.exported`.
Bank documents can name third parties (a spouse, a joint holder): check the files too. The activity log and
the names of recipients are not in the ZIP.

### Two-step sign-in (TOTP, SC-11.7)

A named person turns it on from the account menu ("Turn on two-step sign-in"): the server proposes a key
(bound to the person by an HMAC proof), and stores it in `user_mfa` only after a valid code. From then on
sign-in needs password and code (RFC 6238, SHA-1, 30 s, one step of clock drift, each code accepted once).
A missing or wrong code counts as a failed sign-in for the throttle, so "code required" does not confirm a
password for free. `PCE_REQUIRE_MFA=1` (pilot and production) keeps an account without a key on the setup
page. The env admin's key is `PCE_ADMIN_TOTP_SECRET` (`python -c "import pce.auth as a;
print(a.new_totp_secret())"`). An admin's password reset also removes the person's key (lost phone).
Turning it on ends the person's other sessions. Logged: `auth.mfa_enabled`, `auth.mfa_failed`.

Recovery codes (SC-11.24): turning the authenticator on shows ten single-use codes once (50 random bits
each, `xxxxx-xxxxx`), to print or store away from the phone. Only keyed hashes are stored
(`user_mfa_recovery`, HMAC with the server key, migration 0003). At sign-in a code longer than six
characters is tried as a recovery code: it works once, a wrong one counts as a failed sign-in, and each use
is logged as `auth.mfa_recovery_used` with the number of codes left. "New recovery codes" in the account
menu needs a current authenticator code (a stolen session alone cannot mint codes) and replaces the old ones
(`auth.mfa_recovery_codes_renewed`). An admin reset of the authenticator deletes them. The env admin keeps its
key in the environment and has no recovery codes.

### Activity log (`pce/audit.py`, SC-11.8)

Every `audit_event` row gets an HMAC seal in `audit_seal`, written by a mapper hook in the same
transaction, so no writer can skip it. Logged: sign-in, failed sign-in (known usernames only), sign-out,
password change, opening a client, a contact (once an hour per person), a document or a spreadsheet,
downloading a client report, approvals, value checks, admin actions, CRM changes, and reading the log itself.
A test fails when a route that changes data writes no entry. Rows hold ids and actions, never document text;
old and new values of a contact stay with the contact (`crm_activity`, kind `change`) and are erased with it.
An administrator gets the action, not its details. `GET /api/audit` (page "Activity log") returns the firm's
events, `GET /api/audit/check` the tamper check: an edited row,
a row inserted by hand (no seal) or a deleted row (a gap in the ids) is reported. Key: `PCE_AUDIT_KEY`,
else `PCE_SECRET_KEY`; without a stable key, seals written before a restart are counted as "other key",
not as tampering. Rows written before sealing began are "unsealed history". Limits: someone with write
access to the database and the key can forge seals; deleting the newest rows together with their seals leaves no gap. A copy to
write-once storage (backups) closes both.

## Known limits

- No single sign-on (Microsoft 365) yet: accounts are local, with optional or required TOTP.
- No QR code on the setup page: on a phone the "add FeeLens to the app" link opens the authenticator; on a
  computer the key is typed in.
- `--forwarded-allow-ips '*'` trusts `X-Forwarded-For`; a client can spoof its address to dodge the
  per-client limit, which is why the per-username limit and the per-person request budget exist. Behind
  Caddy (pilot kit) the address is the one Caddy saw, so spoofing needs direct access to port 8000.
