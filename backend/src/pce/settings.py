"""Firm settings: how strict the automatic result is (SC-11.17) and the firm's own prices (SC-11.28).

One row per firm. A firm that never saved settings gets the defaults; no default ever changes a verified
total. Every change is in the activity log with before and after. The environment keeps the server-wide
defaults: ``PCE_FOUR_EYES``, ``PCE_REVIEW_POLICY``.
"""

from __future__ import annotations

import copy
import os
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from . import audit
from .db import FirmSettings, now
from .demo.spec import PROPOSAL_DEFAULTS
from .report_options import ReportOptions

Policy = Literal["strict", "balanced", "light"]

Bps = Annotated[Decimal, Field(ge=0, le=1000, decimal_places=4)]
Chf = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]


class Tariff(BaseModel):
    """What the firm and its partner custodian charge: the starting point of every new proposal. The keys are
    the ones of a proposal. The internal margin is not here, because every role reads the settings."""

    model_config = ConfigDict(extra="forbid")

    custodian: str = Field(min_length=1, max_length=200)
    eam_tiers: list[tuple[Chf | None, Bps]] = Field(min_length=1, max_length=12)
    eam_tier_method: Literal["marginal", "whole_base"] = "marginal"
    vat_pct: Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)]
    custody_bps: Bps
    custody_min: Chf
    brokerage_bps: Bps
    fx_bps: Bps

    @field_validator("eam_tiers")
    @classmethod
    def _bands_rise_to_no_limit(cls, tiers: list) -> list:
        limits = [up for up, _ in tiers]
        if limits[-1] is not None or None in limits[:-1]:
            raise ValueError("only the last fee band has no upper limit")
        if any(b <= a for a, b in zip([Decimal(0), *limits[:-2]], limits[:-1], strict=True)):
            raise ValueError("each fee band must end above the one before it")
        return tiers


class Settings(BaseModel):
    """``review_policy``: which open points keep an analysis from "ready" (see ``scorecard.verdict``).
    ``review_above_chf``: a counted figure at or above this amount must be checked by a person.
    ``possible_costs``: show confident uncounted fee amounts as a range beside the total (SC-7.30).
    ``client_access``: "assigned" limits analysts and relationship managers to their clients (``pce.access``).
    ``tariff``: the firm's own prices; ``None`` until someone enters them."""

    model_config = ConfigDict(extra="forbid")

    review_policy: Policy = Field(
        default_factory=lambda: os.environ.get("PCE_REVIEW_POLICY", "balanced"), validate_default=True
    )
    review_above_chf: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    possible_costs: bool = True
    client_access: Literal["firm", "assigned"] = "firm"
    four_eyes: bool = Field(default_factory=lambda: os.environ.get("PCE_FOUR_EYES", "1") != "0")
    tariff: Tariff | None = None
    report: ReportOptions = Field(default_factory=ReportOptions)  # the client report (SC-8.45)


def load(db: Session, tenant: str) -> Settings:
    row = db.get(FirmSettings, tenant)
    return Settings.model_validate(row.values) if row else Settings()


def _logged(s: Settings) -> dict:
    """Without the logo: an image would swell every entry. ``logo_changed`` says when it was replaced."""
    return s.model_dump(mode="json", exclude={"report": {"logo"}})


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
        before=_logged(before),
        after=_logged(new),
        logo_changed=before.report.logo != new.report.logo,
    )
    return new


def starting_proposal(db: Session, tenant: str) -> dict:
    """The proposal a new review starts from: the firm's prices over the example inputs."""
    tariff = load(db, tenant).tariff
    return copy.deepcopy(PROPOSAL_DEFAULTS) | (tariff.model_dump(mode="json") if tariff else {})


def example_inputs(proposal: dict) -> list[str]:
    """Which parts of a proposal are still the demo's example figures: ``prices``, ``turnover``,
    ``fx_volume``. A real client's comparison must not rest on them unnoticed."""

    def example(*keys: str) -> bool:
        return all(proposal.get(k) == PROPOSAL_DEFAULTS[k] for k in keys)

    parts = {
        "prices": ("eam_tiers", "custody_bps", "custody_min", "brokerage_bps", "fx_bps"),
        "turnover": ("annual_turnover_chf",),
        "fx_volume": ("fx_notional_chf",),
    }
    return [name for name, keys in parts.items() if example(*keys)]
