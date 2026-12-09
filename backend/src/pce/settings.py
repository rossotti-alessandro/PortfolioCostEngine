"""Firm settings: how strict the automatic result is (SC-11.17).

One row per firm. A firm that never saved settings gets the defaults; no default ever changes a verified
total. Every change is in the activity log with
before and after. The environment keeps the server-wide default for four-eyes (``PCE_FOUR_EYES``).
"""

from __future__ import annotations

import os
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from . import audit
from .db import FirmSettings, now

Policy = Literal["strict", "balanced", "light"]


class Settings(BaseModel):
    """``review_policy``: which open points keep an analysis from "ready" (see ``scorecard.verdict``).
    ``review_above_chf``: a counted figure at or above this amount must be checked by a person.
    ``possible_costs``: show confident uncounted fee amounts as a range beside the total (SC-7.30)."""

    model_config = ConfigDict(extra="forbid")

    review_policy: Policy = "balanced"
    review_above_chf: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    possible_costs: bool = True
    four_eyes: bool = Field(default_factory=lambda: os.environ.get("PCE_FOUR_EYES", "1") != "0")


def load(db: Session, tenant: str) -> Settings:
    row = db.get(FirmSettings, tenant)
    return Settings.model_validate(row.values) if row else Settings()


def save(db: Session, tenant: str, user: str, new: Settings) -> Settings:
    """Store the firm's settings and log the change; the caller commits."""
    before = load(db, tenant)
    row = db.get(FirmSettings, tenant) or FirmSettings(tenant_id=tenant)
    row.values, row.updated_by, row.updated_at = new.model_dump(mode="json"), user, now()
    db.add(row)
    audit.record(
        db,
        tenant,
        user,
        "settings.changed",
        before=before.model_dump(mode="json"),
        after=new.model_dump(mode="json"),
    )
    return new
