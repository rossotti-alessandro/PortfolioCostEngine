"""Which steps a document gets: the app's read always, a second model only on hard documents (SC-21.3).

Roles (ADR 0006): the reader is the app's own extraction, the checker its rules (``extraction.verify``), the
reviewer a second, independent model that must agree with each value or send it to a person. The reviewer
costs minutes per page on a CPU and turns figures into review work, so it is spent where the app's own read
says it is weak. The signals are fixed before measuring (model factory §5.10) and each is named, so an analyst
sees why a document was escalated. Routing is a pure function of the read: no model call, no network.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..extraction.layout import PageInfo
from ..extraction.models import Fact

FEE_KINDS = {"fee_observed", "fee_rule", "product_cost", "cash_debit", "fee_mention"}
MIN_OCR_CONFIDENCE = 0.85  # mean over OCR lines; below it the reader itself doubts what it saw
MAX_DOUBT_SHARE = 0.25  # share of fee values the checker already sends to a person
MIN_FACTS_FOR_SHARE = 4  # a share of 1 in 2 says little
# Document types the app reads worst, where a reviewer finds the most (MODEL_FACTORY.md §5.8, §5.10): ex-post
# cost reports (wide multi-column tables; most wrong values the app accepts are here) and price lists.
REVIEWED_TYPES = {"cost_report", "tariff"}

REASONS = {
    "scanned": "pages read by OCR",
    "low_ocr_confidence": "the OCR reader was unsure of its text",
    "many_doubts": "many values already need a person",
    "nothing_read": "no fee value was read",
    "unknown_type": "the document type was not recognised",
    "weak_type": "a document type the app reads less well (cost report, price list)",
}


@dataclass
class Route:
    level: str  # "easy" | "hard"
    reasons: list[str] = field(default_factory=list)  # codes from REASONS
    reader: str = "app"
    checker: str = "rules"
    reviewer: str | None = None  # a providers spec or factory model source; None = the app's read stands

    @property
    def explanation(self) -> str:
        return "; ".join(REASONS[r] for r in self.reasons) or "clean digital read"


def signals(pages: list[PageInfo], facts: list[Fact], doc_type: str | None = None) -> list[str]:
    lines = [ln for pg in pages for ln in pg.lines]
    ocr = [ln for ln in lines if ln.engine != "pdfplumber-text"]
    fees = [f for f in facts if f.kind in FEE_KINDS and f.value is not None]
    doubts = [f for f in fees if f.review is not None and f.review.status != "accepted"]
    out = []
    if ocr or any(not pg.lines for pg in pages):
        out.append("scanned")
    if ocr and sum(ln.confidence for ln in ocr) / len(ocr) < MIN_OCR_CONFIDENCE:
        out.append("low_ocr_confidence")
    if len(fees) >= MIN_FACTS_FOR_SHARE and len(doubts) / len(fees) >= MAX_DOUBT_SHARE:
        out.append("many_doubts")
    if not fees:
        out.append("nothing_read")
    if doc_type == "unknown":
        out.append("unknown_type")
    if doc_type in REVIEWED_TYPES:
        out.append("weak_type")
    return out


def route(
    pages: list[PageInfo], facts: list[Fact], doc_type: str | None = None, reviewer: str | None = None
) -> Route:
    """Hard when any signal fires; then ``reviewer`` (if one is configured) reviews the app's values."""
    why = signals(pages, facts, doc_type)
    return Route("hard" if why else "easy", why, reviewer=reviewer if why else None)
