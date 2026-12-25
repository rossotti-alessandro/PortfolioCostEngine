"""Which clients a person may open inside their own firm (SC-11.42).

With the firm setting ``client_access = "assigned"``, a role without ``clients.all`` (analyst, relationship
manager) sees only the clients it is assigned to: list, costs, score, documents, report and CRM record. For
any other client the answer is 404, the same as for another firm's. Whoever starts a cost review is assigned
to it, also while the setting is "firm" (everyone sees every client), so switching over locks nobody out of
their own work. ``clients.assign`` (senior) changes the list; every change is in the activity log.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, delete, or_, select, true
from sqlalchemy.orm import Session

from . import audit, permissions, settings
from .crm.models import Contact
from .db import ClientAccess, Prospect, UserAccount


def limited(db: Session, tenant: str) -> bool:
    return settings.load(db, tenant).client_access == "assigned"


def visible(db: Session, c: Any) -> ColumnElement[bool]:
    """Condition on ``Prospect`` for the person and role of a request; the caller filters by tenant."""
    if permissions.can(c.role, "clients.all") or not limited(db, c.tenant):
        return true()
    return Prospect.id.in_(select(ClientAccess.prospect_id).where(ClientAccess.username == c.user))


def visible_contacts(db: Session, c: Any) -> ColumnElement[bool]:
    """The same for CRM records: the person's own, and those of clients they are assigned to."""
    seen = visible(db, c)
    if seen is true():
        return seen
    return or_(Contact.owner == c.user, Contact.prospect_id.in_(select(Prospect.id).where(seen)))


def find(db: Session, c: Any, pid: int) -> Prospect:
    p = db.scalar(select(Prospect).where(Prospect.id == pid, Prospect.tenant_id == c.tenant, visible(db, c)))
    if not p:
        raise HTTPException(404, "prospect not found")  # same answer for other tenants: no existence leak
    return p


def assign(db: Session, tenant: str, pid: int, username: str) -> None:
    db.add(ClientAccess(tenant_id=tenant, prospect_id=pid, username=username))


def unassigned(db: Session, c: Any) -> set[int]:
    """Clients nobody can work on, for the person who can change that; empty while access is not limited."""
    if not permissions.can(c.role, "clients.assign") or not limited(db, c.tenant):
        return set()
    taken = select(ClientAccess.prospect_id)
    return set(
        db.scalars(select(Prospect.id).where(Prospect.tenant_id == c.tenant, Prospect.id.not_in(taken)))
    )


class Team(BaseModel):
    usernames: list[str] = Field(max_length=200)


def team(db: Session, tenant: str, pid: int) -> dict:
    """People whose role needs an assignment, and who has one. Seniors and viewers see every client anyway."""
    assigned = set(db.scalars(select(ClientAccess.username).where(ClientAccess.prospect_id == pid)))
    people = {
        u.username: u.display_name
        for u in db.scalars(select(UserAccount).where(UserAccount.tenant_id == tenant, UserAccount.active))
        if not any(permissions.can(r, "clients.all") for r in u.roles)
        and any(permissions.can(r, "data.read") for r in u.roles)
    }
    return {
        "limited": limited(db, tenant),
        "people": [
            {"username": u, "name": people.get(u, ""), "assigned": u in assigned}
            for u in sorted({*people, *assigned})
        ],
    }


def set_team(db: Session, c: Any, pid: int, usernames: list[str]) -> dict:
    """Replace the list; the caller commits."""
    before = team(db, c.tenant, pid)
    known = {p["username"] for p in before["people"]}
    wanted = set(usernames)
    if unknown := wanted - known:
        raise HTTPException(422, f"not a person who can be assigned: {', '.join(sorted(unknown))}")
    had = {p["username"] for p in before["people"] if p["assigned"]}
    db.execute(delete(ClientAccess).where(ClientAccess.prospect_id == pid))
    for u in sorted(wanted):
        assign(db, c.tenant, pid, u)
    added, removed = sorted(wanted - had), sorted(had - wanted)
    if added or removed:
        audit.record(db, c.tenant, c.user, "client.assigned", pid, added=added, removed=removed)
    db.flush()
    return team(db, c.tenant, pid)
