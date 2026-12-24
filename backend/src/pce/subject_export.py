"""Everything the firm holds on one client, as a ZIP, to answer an access request (SC-11.25).

GDPR art. 15 and 20 and Swiss FADP art. 25 and 28 give a person a copy of their data. The ZIP holds:

- ``documents/``: the original files, unchanged;
- ``client-data.json``: contact, documents, every value read with its source, the cost result;
- ``check-before-sending.json``: what people wrote (notes, calls, reasons for a correction). It can name third
  parties or hold the firm's own view, so a person decides what of it is handed over.

Never inside: internal economics (margin, servicing cost), the names of staff, another client's data.
Engineering support for a request, not legal advice.
"""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .crm.models import Activity, Contact, StageEvent
from .db import Document, FactRow, Prospect, Review, now

CONTACT = (
    "name", "kind", "email", "phone", "domicile", "source", "estimated_aum", "currency", "current_banks",
    "stage", "created_at", "updated_at",
)  # fmt: skip
FACT = (
    "kind", "field", "label", "value_extracted", "value_current", "currency", "isin", "fee_code", "status",
)  # fmt: skip
RESULT = ("headline_aum", "current", "holdings", "requests")


def _pick(row: Any, names: tuple[str, ...]) -> dict:
    return {n: getattr(row, n) for n in names}


def build(db: Session, p: Prospect, result: dict) -> tuple[bytes, int]:
    """The ZIP and how many original files it holds. ``result`` is the analysis without internal economics."""
    mine = (Document.prospect_id == p.id, Document.tenant_id == p.tenant_id)
    docs = db.scalars(select(Document).where(*mine).order_by(Document.id)).all()
    facts = db.scalars(select(FactRow).join(Document).where(*mine).order_by(FactRow.id)).all()
    reviews = db.scalars(select(Review).where(Review.fact_id.in_([f.id for f in facts]))).all()
    contacts = db.scalars(
        select(Contact).where(Contact.prospect_id == p.id, Contact.tenant_id == p.tenant_id)
    ).all()
    ids = [k.id for k in contacts]
    calls = db.scalars(select(Activity).where(Activity.contact_id.in_(ids))).all()
    stages = db.scalars(select(StageEvent).where(StageEvent.contact_id.in_(ids))).all()
    files = {d.id: f"documents/{d.id}-{d.filename}" for d in docs if d.storage_path}
    data = {
        "created_at": now(),
        "client": _pick(p, ("code", "label", "domicile", "base_ccy", "synthetic", "created_at")),
        "contacts": [_pick(k, CONTACT) for k in contacts],
        "stages": [_pick(s, ("from_stage", "to_stage", "at")) for s in stages],
        "documents": [
            {
                **_pick(d, ("filename", "sha256", "size", "uploaded_at")),
                "type": d.doc_type_override or d.doc_type,
                "file": files.get(d.id),
                "values": [
                    {
                        **_pick(f, FACT),
                        "page": (f.evidence or {}).get("page"),
                        "text": (f.evidence or {}).get("snippet"),
                    }
                    for f in facts
                    if f.document_id == d.id
                ],
            }
            for d in docs
        ],
        "cost_result": {k: result[k] for k in RESULT if k in result},
    }
    written = {
        "contact_notes": [
            _pick(k, ("notes", "next_action", "next_action_due", "lost_reason")) for k in contacts
        ],
        "activities": [_pick(a, ("kind", "summary", "at")) for a in calls],
        "stage_notes": [_pick(s, ("note", "at")) for s in stages if s.note],
        "report_note": result["report"]["note"],
        "value_checks": [
            _pick(r, ("action", "old_value", "new_value", "reason", "at")) for r in reviews if r.reason
        ],
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, body in (("client-data.json", data), ("check-before-sending.json", written)):
            z.writestr(name, json.dumps(body, ensure_ascii=False, indent=2, default=str))
        for d in docs:
            if d.id in files:
                z.write(Path(d.storage_path), files[d.id])
    return out.getvalue(), len(files)
