"""Client-list summaries kept in memory until something about the client changes (SC-11.32).

The list and the firm overview need one full cost calculation per client. Every change to a client writes an
activity-log entry in the same transaction, so the client's newest entry, the firm's settings and the
downloaded reference files (exchange rates, cash rates, instrument types) say whether a summary still holds.
Nothing is written to disk; a restart starts empty.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import audit, settings
from .db import AuditEvent, Prospect, data_dir

_KEPT: dict[str, dict[int, tuple[tuple, dict]]] = {}  # firm -> client id -> (state, summary)
_LOCK = threading.Lock()  # the list and the overview load together: the second waits, then reads


def _shared_state(db: Session, tenant: str) -> tuple:
    files = sorted((f.name, f.stat().st_mtime_ns) for f in data_dir().glob("*.json"))
    return (settings.load(db, tenant).model_dump_json(), *files)


def summaries(
    db: Session, tenant: str, prospects: Sequence[Prospect], build: Callable[[Prospect], dict]
) -> dict[int, dict]:
    """One summary per client, calling ``build`` only for those that changed since the last call."""
    with _LOCK:
        shared = _shared_state(db, tenant)
        changes = (AuditEvent.tenant_id == tenant, AuditEvent.action.not_in(audit.VIEWS))
        newest = select(func.max(AuditEvent.id)).where(*changes)
        # the id alone is not enough: SQLite may give a deleted last entry's id to the next one (erasure)
        counts = dict(  # PostgreSQL can commit an older id after a newer one: the number of entries tells
            db.execute(
                select(AuditEvent.prospect_id, func.count()).where(*changes).group_by(AuditEvent.prospect_id)
            ).all()
        )
        last = {
            pid: (eid, at, action, counts.get(pid))
            for pid, eid, at, action in db.execute(
                select(AuditEvent.prospect_id, AuditEvent.id, AuditEvent.at, AuditEvent.action).where(
                    AuditEvent.id.in_(newest.group_by(AuditEvent.prospect_id))
                )
            )
        }
        before, kept = _KEPT.get(tenant, {}), {}
        for p in prospects:
            state = (*shared, last.get(p.id))
            old = before.get(p.id)
            kept[p.id] = old if old and old[0] == state else (state, build(p))
        # A person may see only some clients: keep the others' summaries, but none of an erased client.
        alive = set(db.scalars(select(Prospect.id).where(Prospect.tenant_id == tenant)))
        _KEPT[tenant] = {pid: s for pid, s in (before | kept).items() if pid in alive}
        return {pid: s for pid, (_, s) in kept.items()}
