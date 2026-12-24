"""What the client report prints and how it is branded (SC-8.45).

The firm's defaults live in the firm settings (``Settings.report``). A cost review can keep its own sections
and a note to the client. Unknown costs, the draft state, the SYNTHETIC mark and what the figures rest on
are not options: they are always printed. No option changes a figure.
"""

from __future__ import annotations

import base64
import io
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import ReportConfig, now
from .finance.money import bps_of

LOGO_MAX_BYTES = 200_000
LOGO_MAX_SIDE = 2000
LOGO_TYPES = {"data:image/png;base64": "PNG", "data:image/jpeg;base64": "JPEG"}


def _printable(v: str) -> str:
    """The PDF uses the built-in Helvetica: a letter outside cp1252 would print as a black box."""
    try:
        v.encode("cp1252")
    except UnicodeEncodeError as exc:
        raise ValueError(f"the PDF cannot print {v[exc.start]!r}") from exc
    return v.strip()


def logo_bytes(uri: str) -> bytes:
    return base64.b64decode(uri.partition(",")[2], validate=True)


def _logo(v: str | None) -> str | None:
    from PIL import Image

    if v is None:
        return None
    kind = LOGO_TYPES.get(v.partition(",")[0])
    if not kind or len(v) > LOGO_MAX_BYTES * 4 // 3 + 40:
        raise ValueError("the logo must be a PNG or JPEG file up to 200 KB")
    try:
        with Image.open(io.BytesIO(logo_bytes(v)), formats=[kind]) as im:
            if max(im.size) > LOGO_MAX_SIDE:
                raise ValueError(f"the logo must be at most {LOGO_MAX_SIDE} pixels wide and high")
            im.load()
    except (OSError, SyntaxError) as exc:
        raise ValueError("the logo file cannot be read") from exc
    return v


def _readable_on_white(v: str) -> str:
    """WCAG contrast of at least 4.5 to 1 on white: headings are printed in this colour."""
    lin = [
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        for c in (int(v[i : i + 2], 16) / 255 for i in (1, 3, 5))
    ]
    if 1.05 / (0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2] + 0.05) < 4.5:
        raise ValueError("the colour is too light to read on white paper")
    return v


Text = Annotated[str, AfterValidator(_printable)]


class Sections(BaseModel):
    """Optional parts of the report."""

    model_config = ConfigDict(extra="forbid")

    comparison: bool = True  # the firm's proposal beside today's costs
    chart: bool = True
    banks: bool = True
    products: bool = True
    hidden_costs: bool = True  # item by item; the one-line range is always printed
    other_funds: bool = False  # the proposal with different funds: not a like-for-like saving
    documents_needed: bool = True
    glossary: bool = True
    sources: bool = True


class ReportOptions(BaseModel):
    """The firm's report: branding, wording and the sections a new review starts with."""

    model_config = ConfigDict(extra="forbid")

    firm_name: Text = Field(default="", max_length=80)  # empty: the name in the proposal
    contact: Text = Field(default="", max_length=300)
    legal_note: Text = Field(default="", max_length=1500)  # added to the standard notice, never instead of it
    color: Annotated[str, AfterValidator(_readable_on_white)] = Field(
        default="#0F2A4A", pattern=r"^#[0-9A-Fa-f]{6}$"
    )
    logo: Annotated[str | None, AfterValidator(_logo)] = None
    sections: Sections = Field(default_factory=Sections)


class ReviewReport(BaseModel):
    """One review's own choice. ``sections`` None follows the firm."""

    model_config = ConfigDict(extra="forbid")

    sections: Sections | None = None
    note: Text = Field(default="", max_length=1500)


def _row(db: Session, tenant: str, pid: int) -> ReportConfig | None:
    return db.scalar(
        select(ReportConfig).where(ReportConfig.prospect_id == pid, ReportConfig.tenant_id == tenant)
    )


def load(db: Session, tenant: str, pid: int) -> ReviewReport:
    row = _row(db, tenant, pid)
    return ReviewReport.model_validate(row.values) if row else ReviewReport()


def save(db: Session, tenant: str, pid: int, user: str, new: ReviewReport) -> None:
    """The caller commits."""
    row = _row(db, tenant, pid) or ReportConfig(tenant_id=tenant, prospect_id=pid)
    row.values, row.updated_by, row.updated_at = new.model_dump(mode="json"), user, now()
    db.add(row)


def effective(own: ReviewReport, firm: ReportOptions) -> dict:
    """What this review prints: ``own_sections`` says whether it left the firm's choice."""
    return {
        "sections": (own.sections or firm.sections).model_dump(),
        "note": own.note,
        "firm_name": firm.firm_name,
        "own_sections": own.sections is not None,
    }


def approved_part(report: dict) -> dict:
    """What an approval covers besides the figures. Empty for the defaults, so a new default option
    does not cancel approvals already given."""
    sections = Sections.model_validate(report["sections"]).model_dump(exclude_defaults=True)
    return {k: v for k, v in (("sections", sections), ("note", report["note"])) if v}


Certainty = Literal["known", "at_least", "unknown"]


def _certainty(amount: str | None, unknown: bool) -> Certainty:
    if amount is None or (unknown and not Decimal(amount)):
        return "unknown"
    return "at_least" if unknown else "known"


def bank_rows(r: dict) -> list[dict]:
    """Known cost a year at each bank, from the engine's own per-bank totals."""
    cur = r["current"]
    missing = {a["institution"] for a in cur["atoms"] if a["role"] == "unknown"}
    rows = []
    for b in r["institutions"]:
        cost = cur["by_institution"].get(b["name"])
        assets = b["assets"] if b.get("valued", True) else None
        rows.append(
            {
                "name": b["name"],
                "assets": assets,
                "cost": cost,
                "bps": bps_of(cost, assets) if cost is not None and assets else None,
                "certainty": _certainty(cost, b["name"] in missing),
            }
        )
    return rows


def product_rows(r: dict) -> list[dict]:
    """Yearly cost inside each fund or structured product, dearest first, undetermined last."""
    embedded = [
        a
        for a in r["current"]["atoms"]
        if a["instrument_id"] and a["incidence"] == "embedded" and a["role"] in ("counted", "unknown")
    ]
    missing = {a["instrument_id"] for a in embedded if a["role"] == "unknown"}
    rows = []
    for isin in dict.fromkeys(a["instrument_id"] for a in embedded):
        held = [h for h in r["holdings"] if h["isin"] == isin]
        values = [h["value"] for h in held]
        value = sum(map(Decimal, values), Decimal(0)) if values and None not in values else None
        yearly = [a["amount"] for a in embedded if a["instrument_id"] == isin and a["recurring"]]
        known = [Decimal(x) for x in yearly if x is not None]
        cost = str(sum(known, Decimal(0))) if known else None
        if cost is None and isin not in missing:
            continue  # only a one-off cost, printed on its own line
        rows.append(
            {
                "name": held[0]["name"] if held else isin,
                "isin": isin,
                "value": value,
                "cost": cost,
                "bps": bps_of(cost, value) if cost is not None and value else None,
                "certainty": _certainty(cost, isin in missing),
            }
        )
    return sorted(rows, key=lambda x: (x["certainty"] == "unknown", -Decimal(x["cost"] or 0)))
