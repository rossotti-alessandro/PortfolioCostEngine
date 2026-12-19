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

A failed check also sends an alert. Point an outside uptime monitor at it every 5 minutes, for example
Uptime Kuma on another machine in the office, or a hosted monitor such as Healthchecks.io or UptimeRobot when
the server has a public name. `GET /api/health` stays the cheap liveness check used by Render and Docker.
