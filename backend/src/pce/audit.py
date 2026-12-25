"""Tamper-evident audit trail (SC-11.8).

Every ``audit_event`` row, whoever writes it (API, CRM, admin, sign-in), gets an HMAC seal in
``audit_seal`` in the same transaction (a mapper hook, so no writer can forget it). The check recomputes
each seal: an edited row, a deleted row (a gap in the ids) or a row inserted by hand (no seal) is reported.

The key is ``PCE_AUDIT_KEY``, else ``PCE_SECRET_KEY``. Without a stable key the seals of an earlier run cannot
be checked; the check says so instead of crying tampering. Rows written before sealing started are counted
as unsealed history, not as tampering. Rows carry ids, actions and counts, never document text.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from collections.abc import Sequence
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import Row, event, select, text
from sqlalchemy.orm import Session

from . import permissions
from .db import AuditEvent, AuditSeal, Document, Prospect

_KEY = (os.environ.get("PCE_AUDIT_KEY") or os.environ.get("PCE_SECRET_KEY") or "").encode()
STABLE_KEY = bool(_KEY)
if not _KEY:
    _KEY = secrets.token_bytes(32)
VIEW_EVERY_S = 3600
_SEALED = ("id", "tenant_id", "prospect_id", "at", "user", "action", "detail")  # what a seal covers
# all an administrator reads in full: the rest can name a client or a file
_ABOUT_PEOPLE = ("user.", "auth.", "settings.", "audit.", "client.assigned")
KEY_ID = hmac.new(_KEY, b"audit-key-id", hashlib.sha256).hexdigest()[:16]


def _mac(ev: AuditEvent | Row) -> str:
    body = json.dumps(
        [ev.id, ev.tenant_id, ev.prospect_id, ev.at, ev.user, ev.action, ev.detail or {}],
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode()
    return hmac.digest(_KEY, body, "sha256").hex()


@event.listens_for(AuditEvent, "before_insert")
def _number(_mapper, connection, _target: AuditEvent) -> None:
    """No gaps in the ids on PostgreSQL either: there a rolled-back change uses up a number, and the check
    would report a deleted entry. Writers queue until commit, as they do in SQLite."""
    if connection.dialect.name == "postgresql":
        connection.execute(text("SELECT pg_advisory_xact_lock(711)"))
        connection.execute(  # a separate statement: it must see what the previous writer committed
            text(
                "SELECT setval(pg_get_serial_sequence('audit_event', 'id'), coalesce(max(id), 0) + 1, false)"
                " FROM audit_event"
            )
        )


@event.listens_for(AuditEvent, "after_insert")
def _seal(_mapper, connection, target: AuditEvent) -> None:
    seal = AuditSeal.__table__.insert().values(event_id=target.id, key_id=KEY_ID, mac=_mac(target))
    connection.execute(seal)


def record(
    db: Session, tenant: str, user: str, action: str, prospect_id: int | None = None, **detail: Any
) -> None:
    """Add one event to the caller's transaction (sealed when it is flushed)."""
    db.add(AuditEvent(tenant_id=tenant, prospect_id=prospect_id, user=user, action=action, detail=detail))


def log(tenant: str, user: str, action: str, **detail: Any) -> None:
    """Record an event in its own transaction (sign-in events happen outside any request session)."""
    from .auth import db

    with db()() as s:
        record(s, tenant, user, action, **detail)
        s.commit()


# Reading leaves a trace but changes nothing: the kept client list (pce.summary_cache) skips these.
VIEWS = (
    "client.viewed",
    "crm.contact.viewed",
    "document.viewed",
    "internal.viewed",
    "report.previewed",
    "report.downloaded",
)
_seen: dict[tuple, float] = {}


def viewed(db: Session, tenant: str, user: str, action: str, prospect_id: int | None, **detail: Any) -> None:
    """One entry per person, item and hour: a page asks for its data many times. Commits. Kept in memory, so
    after a restart the next visit is written again."""
    key = (tenant, user, action, prospect_id, *detail.values())
    at = time.monotonic()
    if at - _seen.get(key, -VIEW_EVERY_S) < VIEW_EVERY_S:
        return
    for old in [k for k, t in _seen.items() if at - t >= VIEW_EVERY_S]:
        _seen.pop(old, None)
    record(db, tenant, user, action, prospect_id, **detail)
    db.commit()
    _seen[key] = at


def verify(db: Session, tenant: str) -> dict:
    """Recompute every seal. Ids are global, so a deleted row shows as a gap whichever firm it belonged to;
    only the count of gaps is shown, never another firm's rows. Reads plain columns: with 200,000 entries
    full objects took over 6 s."""
    ev, seal = AuditEvent.__table__, AuditSeal.__table__
    both = seal.join(ev, ev.c.id == seal.c.event_id, full=True)  # one statement, so one moment in time:
    # with two, an entry written in between looked like one added by hand
    problems: list[dict] = []
    ids: set[int] = set()
    sealed: set[int] = set()
    unsealed: list[int] = []
    erased: set[int] = set()  # gaps the application made itself, listed in its own sealed entry
    checked = other_key = 0
    for row in db.execute(select(seal, *(ev.c[name] for name in _SEALED)).select_from(both)):
        i = row.id
        if row.event_id is not None:
            sealed.add(row.event_id)
        if i is None:
            continue
        ids.add(i)
        if row.mac and row.action in ("prospect.erased", "document.erased"):
            erased.update((row.detail or {}).get("log_entries", []))
        if row.tenant_id != tenant:
            continue
        if row.mac is None:
            unsealed.append(i)
        elif row.key_id != KEY_ID:
            other_key += 1
        elif not hmac.compare_digest(row.mac, _mac(row)):
            problems.append({"event_id": i, "problem": "changed after it was written"})
        else:
            checked += 1
    first = min(sealed, default=None)
    history = [i for i in unsealed if first is None or i < first]  # from before sealing started
    by_hand = [i for i in unsealed if first is not None and i > first]
    problems += [{"event_id": i, "problem": "not written by the application"} for i in by_hand]
    # a seal with no row, or an id never sealed: both mean a missing row
    deleted = len(set(range(first, max(ids | sealed) + 1)) - ids - erased) if first is not None else 0
    return {
        "ok": not problems and not deleted,
        "stable_key": STABLE_KEY,
        "checked": checked,
        "unsealed_history": len(history),
        "other_key": other_key,
        "deleted": deleted,
        "problems": sorted(problems, key=lambda p: p["event_id"])[:50],
    }


# ------------------------------------------------------------------ API
router = APIRouter(prefix="/api/audit", tags=["audit"])


def _reader(request: Request) -> tuple[str, str, str]:
    acc = getattr(request.state, "account", None)
    role = permissions.active_role(acc.roles, request.headers.get("x-role")) if acc else None
    if acc is None or role is None or not permissions.can(role, "audit.read"):
        raise HTTPException(403, "only an admin, a viewer or a senior can read the activity log")
    return acc.tenant, acc.username, role


def _names(s: Session, tenant: str, rows: Sequence[AuditEvent], role: str) -> tuple[dict, dict]:
    """Review codes and file names behind the ids, for readers of client data. The log keeps ids only."""
    if not permissions.can(role, "data.read"):
        return {}, {}
    reviews = {e.prospect_id for e in rows if e.prospect_id}
    files = {i for e in rows if isinstance(i := (e.detail or {}).get("document_id"), int)}
    codes = s.execute(
        select(Prospect.id, Prospect.code).where(Prospect.tenant_id == tenant, Prospect.id.in_(reviews))
    )
    names = s.execute(
        select(Document.id, Document.filename).where(Document.tenant_id == tenant, Document.id.in_(files))
    )
    return {i: code for i, code in codes}, {i: name for i, name in names}


@router.get("")
def activity(
    request: Request,
    user: str | None = None,
    action: str | None = Query(None, max_length=60),
    before: int | None = None,
    limit: int = Query(100, ge=1, le=500),
    export: bool = False,
) -> dict:
    """The firm's activity log, newest first. Every read is itself logged."""
    from .auth import db

    tenant, me, role = _reader(request)
    with db()() as s:
        q = select(AuditEvent).where(AuditEvent.tenant_id == tenant)
        if user:
            q = q.where(AuditEvent.user == user)
        if action:
            q = q.where(AuditEvent.action.startswith(action, autoescape=True))
        if before:
            q = q.where(AuditEvent.id < before)
        rows = s.scalars(q.order_by(AuditEvent.id.desc()).limit(limit)).all()
        codes, files = _names(s, tenant, rows, role)
        full = permissions.can(role, "data.read")
        out = {
            "events": [
                {
                    "id": e.id,
                    "at": e.at,
                    "user": e.user,
                    "action": e.action,
                    "prospect_id": e.prospect_id,
                    "review": codes.get(e.prospect_id),
                    "file": files.get((e.detail or {}).get("document_id")),
                    "detail": e.detail if full or e.action.startswith(_ABOUT_PEOPLE) else {},
                }
                for e in rows
            ],
            "people": []
            if before  # the first page brings the names for the filter
            else sorted(s.scalars(select(AuditEvent.user).where(AuditEvent.tenant_id == tenant).distinct())),
        }
        done = "audit.exported" if export else "audit.viewed"
        record(s, tenant, me, done, filter_user=user, filter_action=action)
        s.commit()
    return out


@router.get("/check")
def tamper_check(request: Request) -> dict:
    """Apart from the list: it reads the whole log, so the page shows the entries first."""
    from .auth import db

    tenant, _, _ = _reader(request)
    with db()() as s:
        return verify(s, tenant)
