"""Possible further costs: confident fee amounts the general finder saw that no parser counted (SC-7.30).

The finder's ``fee_mention`` facts never enter a verified total until a person accepts them. A firm that
wants an automatic answer can show the confident ones beside the total as an estimated range, the same
way the hidden-cost range is shown: labelled, with its sources, and never added to the total.
"""

from __future__ import annotations

from decimal import Decimal

from .analysis import inst_key
from .extraction.verify import TOTAL_WORDS
from .extraction.vocab import load_taxonomy

# Only fees a client is billed every year: one-off, per-trade and fund-internal amounts on a statement
# do not scale to an annual figure, and credits would lower the cost.
ANNUAL_BILLED = frozenset(
    r["fee_code"]
    for r in load_taxonomy("fee_taxonomy")
    if r["economic_incidence"] == "billed" and r["recurrence"] == "recurring"
)
# Documents the client receives from the bank, where a printed amount is a charge on this client.
CLIENT_DOCS = frozenset({"cost_report", "cash_statement", "portfolio_statement"})
MIN_CONFIDENCE = 0.9
# An all-in fee replaces these layers: a separate custody amount next to it is not an extra cost.
WRAPPED = frozenset(r["fee_code"] for r in load_taxonomy("fee_taxonomy") if r["layer"] in ("L1", "L2"))


def candidate_range(
    mentions: list[dict], documents: dict[int, dict], counted: set[tuple[str, str]], base_ccy: str
) -> dict | None:
    """Low/high annual range of confident, uncounted billed fees; ``None`` when there are none.

    ``mentions`` are fee_mention facts (fact_out shape), ``documents`` maps id to {doc_type, institution},
    ``counted`` holds (institution, fee_code) of fees already in the total. Low takes the largest amount
    per fee (a summary line repeats the detail), high adds the distinct amounts (one line per quarter).
    """
    groups: dict[tuple[str, str], dict[Decimal, dict]] = {}
    for m in mentions:
        doc = documents.get(m["document_id"]) or {}
        inst = inst_key(doc.get("institution"))
        code = m.get("fee_code")
        extra = m.get("extra") or {}
        ev = m.get("evidence") or {}
        if (
            m["field"] != "amount"
            or m["status"] != "extracted"  # accepted mentions are counted already
            or code not in ANNUAL_BILLED
            or doc.get("doc_type") not in CLIENT_DOCS
            or m.get("currency") != base_ccy
            or m.get("value") is None
            or extra.get("fee_context") != "label"
            or extra.get("separator_ambiguous")
            or (ev.get("confidence") or 0) < MIN_CONFIDENCE
            or TOTAL_WORDS.search((m.get("label") or "").split("›")[-1])
            or (inst, code) in counted
            or (code in WRAPPED and (inst, "ALL_IN_FEE") in counted)
        ):
            continue
        value = Decimal(m["value"])
        if value > 0:
            groups.setdefault((inst, code), {}).setdefault(value, m)
    if not groups:
        return None
    items = [
        {"institution": inst, "fee_code": code, "amount": str(v), "fact_id": m["id"], "label": m["label"]}
        for (inst, code), by_value in sorted(groups.items())
        for v, m in sorted(by_value.items())
    ]
    return {
        "low": str(sum((max(g) for g in groups.values()), Decimal(0))),
        "high": str(sum((sum(g, Decimal(0)) for g in groups.values()), Decimal(0))),
        "currency": base_ccy,
        "items": items,
    }
