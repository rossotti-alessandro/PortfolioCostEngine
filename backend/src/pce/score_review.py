"""The senior's decision on a client's score and figures: approve, or send back with a reason (SC-8.58).

Each decision keeps the score, the verdict and the known cost it was taken on. A decision that needs words has
them: sending back always, approving only when the score is not "ready". An approval counts while the figures
are the approved ones; a client sent back leaves the state "returned" as soon as someone works on it.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import audit
from .db import Approval, AuditEvent

Decision = Literal["approved", "returned"]
WORK = ("fact.%", "document.uploaded", "document.re%", "document.erased", "proposal.%", "request.%")


class DecisionIn(BaseModel):
    decision: Decision = "approved"
    note: str = Field(default="", max_length=1000)


def _worked_on_since_returned(db: Session, tenant: str, pid: int) -> bool:
    mine = (AuditEvent.tenant_id == tenant, AuditEvent.prospect_id == pid)
    sent_back = select(func.max(AuditEvent.id)).where(*mine, AuditEvent.action == "report.returned")
    later = select(AuditEvent.id).where(
        *mine,
        AuditEvent.id > sent_back.scalar_subquery(),
        or_(AuditEvent.action == "report.options", *(AuditEvent.action.like(a) for a in WORK)),
    )
    return db.scalars(later.limit(1)).first() is not None


def latest(db: Session, tenant: str, pid: int, snapshot_hash: str) -> dict | None:
    """The newest decision; ``valid``: an approval of exactly these figures; ``open``: sent back, not yet
    worked on."""
    d = db.scalars(
        select(Approval)
        .where(Approval.prospect_id == pid, Approval.tenant_id == tenant)
        .order_by(Approval.id.desc())
    ).first()
    if d is None:
        return None
    returned = d.decision == "returned"
    return {
        "decision": d.decision,
        "user": d.user,
        "role": d.role,
        "at": d.at,
        "note": d.note,
        "score": d.score,
        "band": d.band,
        "verdict": d.verdict,
        "cost_known": d.cost_known,
        "valid": not returned and d.snapshot_hash == snapshot_hash,
        "open": returned and not _worked_on_since_returned(db, tenant, pid),
    }


def decide(db: Session, c: Any, pid: int, analysis: dict, body: DecisionIn) -> None:
    """Record a decision on ``analysis`` (the current one); the caller checks who may decide and commits."""
    card = analysis["scorecard"]
    verdict = card["verdict"]["status"]
    note = body.note.strip()
    cost = analysis["current"]["total_known"]
    if verdict == "incomplete" and Decimal(cost) == 0:
        cost = None  # missing is not zero
    if not note and body.decision == "returned":
        raise HTTPException(422, "say what has to change before this client can be approved")
    if not note and verdict != "ready":
        raise HTTPException(422, "this score still has open points: say why you approve it anyway")
    row = Approval(
        tenant_id=c.tenant,
        prospect_id=pid,
        user=c.user,
        role=c.role,
        snapshot_hash=analysis["snapshot_hash"],
        note=note,
        decision=body.decision,
        score=card["confidence"]["score"],
        band=card["confidence"]["band"],
        verdict=verdict,
        cost_known=cost,
    )
    db.add(row)
    # the words stay in the decision row, which erasure deletes; the log keeps facts only
    detail = {"snapshot": row.snapshot_hash[:12], "score": row.score, "verdict": verdict}
    audit.record(db, c.tenant, c.user, f"report.{body.decision}", pid, **detail)
