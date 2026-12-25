# Operations: errors, alerts and the readiness check

How the person running FeeLens learns that something broke (SC-11.20). Security and sign-in:
[SECURITY.md](SECURITY.md). Install, backups and retention: [PILOT_INSTALL.md](PILOT_INSTALL.md).

## Error log

Every server error (an unhandled exception in a route, or an `ERROR` record from any `pce` module, such as a
document that failed to read) adds one line to `var/errors.jsonl`:

```json
{"at": "2026-12-17T15:30:02+00:00", "kind": "server error", "where": "/api/prospects/{pid}/costs", "error": "KeyError"}
```

Only the kind, the route template (or module name) and the exception type are kept. Request bodies, document
text, file names and exception messages are never written, because they can quote client data. The analyst
sees "internal error, the team has been told" and the HTTP status 500.

## Chat alerts

Set `PCE_ALERT_WEBHOOK` in `.env` to an incoming-webhook URL (`https://` only). Any service that accepts
`{"text": "..."}` works: Microsoft Teams (Workflows "post to a channel when a webhook request is received"),
Slack, Google Chat, or a private ntfy topic. Restart the app after changing it.

- One message per error kind and place per 15 minutes; repeats are counted in the next message.
- The message goes through the egress guard (`pce/egress.py`): the webhook host is the only extra
  destination, and a message holding an IBAN, account number or other identifier is refused.
- No webhook set: errors still go to `var/errors.jsonl`.

## Readiness check

`GET /api/health/ready` (no sign-in, no data in the answer) returns 200 when all of these hold, else 503:

| Check | Fails when |
|---|---|
| `database` | the database does not answer |
| `reading_queue` | an upload has been queued or reading for more than 30 minutes |
| `disk` | less than 1 GB free where documents are stored |
| `ocr` | Tesseract is not installed |

FeeLens also checks itself every 15 minutes, late backups included (none for 36 hours), and sends one alert when
something starts to fail, then one a day until it works again (`pce/monitor.py`). Settings > Server status shows
the same checks with the response time (a request over 3 s is named by its route in the server log), the errors of the last 24 hours, the reading time per document and the last
backup. A server that is switched off cannot report itself, so an outside monitor is still needed.

A failed check also sends an alert. Point an outside uptime monitor at it every 5 minutes, for example
Uptime Kuma on another machine in the office, or a hosted monitor such as Healthchecks.io or UptimeRobot when
the server has a public name. `GET /api/health` stays the cheap liveness check used by Render and Docker.

## Database: SQLite or PostgreSQL (SC-11.41)

SQLite is the default and enough for one firm on one server. Choose PostgreSQL when a firm's IT requires it, or
when many people work at once. Tested on PostgreSQL 16; the same tests run on both in CI. The driver is pg8000
(BSD-3-Clause; psycopg is LGPL). Uploaded documents stay files in the data folder with either database.

Set `PCE_DATABASE_URL=postgresql://user:password@host/feelens`. On another machine add `?sslmode=verify-full`: any
value but `disable` means TLS with a checked certificate. A firm with its own certificate authority adds
`&sslrootcert=/path/ca.crt`. Without `sslmode` the certificate is not checked: same machine only. Tables are created and updated at start.

Move from SQLite to PostgreSQL:

1. Make a backup and create an empty UTF-8 database, owned by its own user.
2. Stop FeeLens. In `backend/`: `uv run python -m pce.copy_database --to postgresql://...` (or set `PCE_COPY_TO`,
   which keeps the password out of the process list). It compares every row, and copies nothing if one differs.
3. Set `PCE_DATABASE_URL`, start, open Activity: the log check must be green. Then remove the old SQLite file.

Backup: `backup.sh` writes the PostgreSQL data as a SQLite file, so `verify-backup.sh` checks it the same way.
To restore: create an empty database, point `PCE_DATABASE_URL` in `.env` at it, run `restore.sh`. It refuses a
database that holds data, compares every row and erases again every client erased since the backup.
`update.sh` refuses to run on PostgreSQL: backup first; a failed update is undone by that restore.

Drilled on 25 Dec 2026 with the kit's own scripts, a PostgreSQL 16 container that accepts TLS only, and SYNTHETIC
data: backup, check, restore, repeated erasure, log check green, TLS 1.3. A certificate from another authority
or for another name is refused. Not tested: a server on a real network, PostgreSQL's own backup tools.
