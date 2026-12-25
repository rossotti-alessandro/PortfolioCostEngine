"""Erase a prospect and everything derived from it (SC-11.11), on request or when retention ends, or one
document uploaded by mistake (SC-11.25).

Removes the prospect, its documents and stored files, extracted facts, reviews, proposals, approvals,
document requests and its activity-log entries (they can name files and values), and unlinks or deletes the
CRM contact with its notes and stage history. What stays is one ``prospect.erased`` or
``document.erased`` entry with a fixed reason, counts and the ids of the removed log entries, so the firm
can prove it erased the data without keeping any of it, and the tamper check (``pce.audit``) knows those
gaps were made by the application.

Backups still hold the data until they expire. ``erased.jsonl`` next to the database lists what was erased
(firm, row id, creation time: no name, code or reason), so a restored backup is cleaned again before anyone
uses it (SC-11.33, called by ``deployment/local/restore.sh``):

    python -m pce.erasure --replay /path/to/erased.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Literal

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from . import audit
from .crm.models import Activity, Contact, StageEvent
from .db import (
    Account,
    Approval,
    AuditEvent,
    AuditSeal,
    ClientAccess,
    Document,
    FactRow,
    Position,
    ProposalVersion,
    Prospect,
    ReportConfig,
    RequestState,
    Review,
    TableLayout,
    Transaction,
    UploadJob,
    data_dir,
    make_session_factory,
)

# A fixed list, not free text: the reason is kept after the deletion and must not carry personal data.
Reason = Literal["prospect_request", "no_mandate", "retention_expired", "uploaded_by_mistake"]


def ledger_path() -> Path:
    return data_dir() / "erased.jsonl"


def _remember(kind: str, tenant: str, row_id: int, created: str, **more: bool) -> None:
    """After the commit: an entry for something not erased would delete live data at the next restore."""
    with ledger_path().open("a", encoding="utf-8") as f:
        entry = {"kind": kind, "tenant": tenant, "id": row_id, "created": created, **more}
        f.write(json.dumps(entry) + "\n")
        f.flush()
        os.fsync(f.fileno())


def replay(db: Session, ledger: Path) -> int:
    """Erase again what ``ledger`` lists and this (restored) database still holds. Returns how many."""
    done = 0
    for line in ledger.read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        if e["kind"] == "prospect":
            p = db.get(Prospect, e["id"])
            # an id can be given out again, the creation time says it is the same client
            if p and (p.tenant_id, p.created_at) == (e["tenant"], e["created"]):
                erase_prospect(db, p.tenant_id, p.id, "system.restore", "prospect_request", e["contact"])
                done += 1
        else:
            d = db.get(Document, e["id"])
            if d and (d.tenant_id, d.uploaded_at) == (e["tenant"], e["created"]):
                erase_document(db, d.tenant_id, d.id, "system.restore", "uploaded_by_mistake")
                done += 1
    return done


def _drop_log_entries(db: Session, ids: list[int]) -> None:
    db.execute(delete(AuditSeal).where(AuditSeal.event_id.in_(ids)))
    db.execute(delete(AuditEvent).where(AuditEvent.id.in_(ids)))


def _remove_files(db: Session, paths: set[str]) -> int:
    """A file is stored once per tenant by content hash: keep it while another review still uses it."""
    unused = paths - set(db.scalars(select(Document.storage_path).where(Document.storage_path.in_(paths))))
    for path in unused:
        Path(path).unlink(missing_ok=True)
    return len(unused)


def erase_document(db: Session, tenant: str, did: int, user: str, reason: Reason) -> dict:
    """Delete one document of ``tenant`` with its values, checks and log entries. Commits. The caller
    rebuilds the book of record from what is left."""
    d = db.scalar(select(Document).where(Document.id == did, Document.tenant_id == tenant))
    if d is None:
        raise LookupError("document not found")
    pid, uploaded = d.prospect_id, d.uploaded_at
    fact_ids = set(db.scalars(select(FactRow.id).where(FactRow.document_id == did)))
    counts: dict[str, int] = {"facts": len(fact_ids)}
    for model in (Transaction, Position):
        db.execute(delete(model).where(model.fact_id.in_(fact_ids), model.tenant_id == tenant))
    counts["reviews"] = db.execute(delete(Review).where(Review.fact_id.in_(fact_ids))).rowcount or 0
    db.execute(delete(FactRow).where(FactRow.document_id == did))
    for model in (UploadJob, TableLayout):
        db.execute(delete(model).where(model.document_id == did, model.tenant_id == tenant))
    # entries about this document or its values carry its file name, labels and amounts
    events = db.scalars(
        select(AuditEvent).where(AuditEvent.prospect_id == pid, AuditEvent.tenant_id == tenant)
    )
    log_ids = [
        e.id
        for e in events
        if (x := e.detail or {}).get("document_id") == did
        or x.get("fact_id") in fact_ids
        or x.get("sha256") == d.sha256
    ]
    _drop_log_entries(db, log_ids)
    paths = {d.storage_path} if d.storage_path else set()  # a hand entry has no file (SC-8.34)
    db.delete(d)
    db.flush()
    counts["files_removed"] = _remove_files(db, paths)
    audit.record(db, tenant, user, "document.erased", pid, reason=reason, log_entries=log_ids, **counts)
    db.commit()
    _remember("document", tenant, did, uploaded)
    return counts


def erase_prospect(
    db: Session, tenant: str, pid: int, user: str, reason: Reason, erase_contact: bool
) -> dict:
    """Delete one prospect of ``tenant``. Commits. Returns counts for the log entry and the caller."""
    p = db.scalar(select(Prospect).where(Prospect.id == pid, Prospect.tenant_id == tenant))
    if p is None:
        raise LookupError("prospect not found")
    created = p.created_at
    docs = db.scalars(select(Document).where(Document.prospect_id == pid, Document.tenant_id == tenant)).all()
    doc_ids = [d.id for d in docs]
    fact_ids = list(db.scalars(select(FactRow.id).where(FactRow.document_id.in_(doc_ids)))) if doc_ids else []
    counts: dict[str, int] = {"documents": len(doc_ids), "facts": len(fact_ids)}
    # derived book of record first: its rows point at facts and the prospect
    for model in (Transaction, Position, Account):
        db.execute(delete(model).where(model.prospect_id == pid, model.tenant_id == tenant))
    if fact_ids:
        counts["reviews"] = db.execute(delete(Review).where(Review.fact_id.in_(fact_ids))).rowcount or 0
        db.execute(delete(FactRow).where(FactRow.id.in_(fact_ids)))
    for model in (RequestState, ProposalVersion, Approval, ReportConfig, ClientAccess, TableLayout):
        db.execute(delete(model).where(model.prospect_id == pid, model.tenant_id == tenant))
    # files still waiting to be read (SC-5.15): the row names the file, the bytes are client data
    waiting = db.scalars(
        select(UploadJob).where(UploadJob.prospect_id == pid, UploadJob.tenant_id == tenant)
    ).all()
    for job in waiting:
        Path(job.path).unlink(missing_ok=True)
        db.delete(job)
    counts["upload_jobs"] = len(waiting)
    events = db.scalars(
        select(AuditEvent).where(AuditEvent.prospect_id == pid, AuditEvent.tenant_id == tenant)
    ).all()
    # a removed document.erased entry hands over its own gaps, or the tamper check would report them
    log_ids = [i for e in events for i in (e.id, *(e.detail or {}).get("log_entries", []))]
    _drop_log_entries(db, log_ids)
    contacts = list(
        db.scalars(select(Contact.id).where(Contact.prospect_id == pid, Contact.tenant_id == tenant))
    )
    if erase_contact and contacts:
        db.execute(delete(StageEvent).where(StageEvent.contact_id.in_(contacts)))
        db.execute(delete(Activity).where(Activity.contact_id.in_(contacts)))
        db.execute(delete(Contact).where(Contact.id.in_(contacts)))
    elif contacts:
        db.execute(update(Contact).where(Contact.id.in_(contacts)).values(prospect_id=None))
    counts["contacts_deleted" if erase_contact else "contacts_unlinked"] = len(contacts)
    paths = {d.storage_path for d in docs if d.storage_path}  # hand entries have no file (SC-8.34)
    for d in docs:
        db.delete(d)
    db.delete(p)
    db.flush()
    counts["files_removed"] = _remove_files(db, paths)
    # prospect_id None: the prospect is gone; the entry must not point to or name it.
    audit.record(db, tenant, user, "prospect.erased", reason=reason, log_entries=log_ids, **counts)
    db.commit()
    _remember("prospect", tenant, pid, created, contact=erase_contact)
    return counts


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m pce.erasure")
    ap.add_argument("--replay", type=Path, required=True, metavar="LEDGER")
    ledger = ap.parse_args(argv).replay
    with make_session_factory()() as db:
        done = replay(db, ledger)
    print(f"erasure: {done} earlier deletion(s) applied again")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
