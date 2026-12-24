"""Readable document names: who the document is about and what it is, never the uploaded file name (SC-8.39).

Parts only: the frontend joins and translates them ("Bank Alpha: Price schedule"). Derived on every read and
never stored, so a corrected document type renames the document.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from .analysis import inst_key

PRODUCT_DOCS = {"kid", "termsheet"}


def _who(doc: Mapping, isin: str | None, products: Mapping[str, str]) -> str | None:
    institution = (doc.get("profile") or {}).get("institution")
    # "Bank Alpha SA, Lugano (Switzerland)" -> "Bank Alpha": the seat adds length, not identity
    bank = inst_key(institution.split(",")[0]) if institution else None
    if doc["doc_type"] in PRODUCT_DOCS:
        return products.get(isin or "") or isin or bank
    return bank


def name_parts(docs: Sequence[Mapping], facts: Sequence[Mapping]) -> dict[int, dict]:
    """``{document id: {who, type, date, n}}`` for one cost review.

    docs: {id, doc_type, profile}; facts: {document_id, kind, isin, label}. ``n`` counts documents that would
    otherwise read the same (1 for the first), in upload order.
    """
    products = {f["isin"]: f["label"] for f in facts if f["kind"] == "position" and f["isin"] and f["label"]}
    isins: dict[int, str] = {}
    for f in facts:
        if f["isin"]:
            isins.setdefault(f["document_id"], f["isin"])
    seen: dict[tuple, int] = {}
    out: dict[int, dict] = {}
    for d in sorted(docs, key=lambda d: d["id"]):
        profile = d.get("profile") or {}
        who = _who(d, isins.get(d["id"]), products)
        kind = "manual" if profile.get("manual") else d["doc_type"]  # typed by a person: there is no file
        key = (who, kind)
        seen[key] = seen.get(key, 0) + 1
        out[d["id"]] = {
            "who": who,
            "type": kind,
            "date": profile.get("period_end") or profile.get("as_of"),
            "n": seen[key],
        }
    return out
