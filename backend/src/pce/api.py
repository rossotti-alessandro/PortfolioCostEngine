"""FastAPI application. Local-first: outbound calls go only through ``pce.egress`` (allowlist).

Every /api route needs a signed-in session (pce.security). Tenant and user come from the
account, never from the client; X-Role only picks among the roles the account holds (the demo
role switch). Every query is filtered by tenant. See docs/app/SECURITY.md.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import time
import zipfile
from collections import Counter
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import (
    __version__,
    access,
    alerts,
    antivirus,
    book_of_record,
    doc_requests,
    erasure,
    firm_stats,
    jobs,
    monitor,
    permissions,
    report_options,
    scan_upload,
    score_review,
    security,
    settings,
    subject_export,
    summary_cache,
    system_status,
)
from .admin import router as admin_router
from .ai import providers
from .analysis import BASE_CCY, analyse, awaits_person, lacks_currency, listed_assets
from .audit import log as log_event
from .audit import router as audit_router
from .audit import viewed
from .candidates import candidate_range
from .check_plan import check_plan
from .crm.router import router as crm_router
from .db import (
    AuditEvent,
    Document,
    FactRow,
    ProposalVersion,
    Prospect,
    RequestState,
    Review,
    TableLayout,
    UploadJob,
    data_dir,
    make_session_factory,
    now,
)
from .demo import spec
from .doc_names import name_parts
from .extraction import columns, documents, expert
from .extraction.layout import PageInfo, read_pdf
from .extraction.models import (
    DOC_TYPE_LABELS,
    READS,
    DocType,
    DocumentProfile,
    Evidence,
    ExtractionResult,
    Fact,
)
from .extraction.models import Review as FactReview
from .extraction.vocab import FEE_LABEL_NAMES, load_taxonomy
from .finance import fx, implicit
from .finance.money import D
from .instruments import registry
from .pipeline_view import document_pipeline
from .retrieval import answer as qa
from .retrieval import hybrid
from .retrieval import index as qa_index
from .review_points import review_points
from .scorecard import scorecard

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_XLSX_UNCOMPRESSED = 100 * 1024 * 1024
MAX_FILES_PER_UPLOAD = 20
ALLOWED = {
    ".pdf": "application/pdf",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

app = FastAPI(title="PortfolioCostEngine API", version=__version__)
app.add_middleware(security.SecurityMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(security.router)
app.include_router(crm_router)
app.include_router(admin_router)
app.include_router(audit_router)
SessionFactory = make_session_factory()


def get_db():
    s = SessionFactory()
    try:
        yield s
    finally:
        s.close()


class Ctx(BaseModel):
    tenant: str
    user: str
    role: str


def ctx(request: Request, x_role: Annotated[str | None, Header()] = None) -> Ctx:
    acc = getattr(request.state, "account", None)
    if acc is None:  # the middleware sets it on every gated route; refuse if a route slipped past
        raise HTTPException(401, "sign in required")
    role = permissions.active_role(acc.roles, x_role)
    if role is None:
        raise HTTPException(403, "role not allowed for this account")
    return Ctx(tenant=acc.tenant, user=acc.username, role=role)


DB = Annotated[Session, Depends(get_db)]
C = Annotated[Ctx, Depends(ctx)]


def audit(db: Session, c: Ctx, prospect_id: int | None, action: str, **detail: Any) -> None:
    db.add(AuditEvent(tenant_id=c.tenant, prospect_id=prospect_id, user=c.user, action=action, detail=detail))


def get_prospect(db: Session, c: Ctx, pid: int) -> Prospect:
    return access.find(db, c, pid)  # this firm's client, and one this person may open


def fact_out(f: FactRow) -> dict:
    return {
        "id": f.id,
        "document_id": f.document_id,
        "key": f.key,
        "kind": f.kind,
        "field": f.field,
        "label": f.label,
        "value": f.value_current,
        "value_extracted": f.value_extracted,
        "currency": f.currency,
        "isin": f.isin,
        "fee_code": f.fee_code,
        "fee_label": FEE_LABEL_NAMES.get(f.fee_code or "", None),
        "measurement": f.measurement,
        "extra": f.extra,
        "evidence": f.evidence,
        "status": f.status,
    }


def doc_out(d: Document, n_facts: int = 0) -> dict:
    dt = d.doc_type_override or d.doc_type
    return {
        "id": d.id,
        "filename": d.filename,
        "sha256": d.sha256,
        "size": d.size,
        "media_type": d.media_type,
        "doc_type": dt,
        "doc_type_label": DOC_TYPE_LABELS.get(DocType(dt), dt),
        "detected_type": d.doc_type,
        "profile": d.profile,
        "pages": d.pages,
        "status": d.status,
        "uploaded_at": d.uploaded_at,
        "uploaded_by": d.uploaded_by,
        "extractor_version": d.extractor_version,
        "fact_count": n_facts,
    }


def doc_names(docs: Sequence[Document], facts: Sequence[FactRow]) -> dict[int, dict]:
    return name_parts(
        [{"id": d.id, "doc_type": d.doc_type_override or d.doc_type, "profile": d.profile} for d in docs],
        [{"document_id": f.document_id, "kind": f.kind, "isin": f.isin, "label": f.label} for f in facts],
    )


def refresh_book(db: Session, c: Ctx, p: Prospect) -> None:
    """Rebuild the prospect's accounts and positions after its documents or facts change (SC-7.12)."""
    book_of_record.sync(db, c.tenant, p.id, compute(db, c, p))


def _reference_fx(docs: Sequence[Document], facts: Sequence[FactRow]) -> dict[str, dict[str, dict]]:
    """ECB reference rates for every foreign currency on every statement (SC-7.11) and trade (SC-7.23) date.

    Only currency codes and dates are sent (ADR 0004). Rates are cached on disk, so a read asks nothing new.
    """
    dates = {
        (d.profile or {}).get("as_of")
        for d in docs
        if (d.doc_type_override or d.doc_type) == "portfolio_statement"
    }
    ccys = {f.currency for f in facts if f.currency and f.currency != BASE_CCY}
    needs: dict[str, set[str]] = {day: set(ccys) for day in dates if day and ccys}
    for f in facts:  # SC-7.23: each trade's currencies on its booking date, for FX margin and stamp duty
        x = f.extra or {}
        if f.kind == "transaction" and x.get("booking_date"):
            needs.setdefault(x["booking_date"], set()).update(
                {f.currency or BASE_CCY, *(x.get("pair") or [])}
            )
    needs = {day: c - {BASE_CCY} for day, c in needs.items() if c - {BASE_CCY}}
    return fx.reference_rates(needs, BASE_CCY) if needs else {}


def _cash_rates(docs: Sequence[Document]) -> dict[str, dict]:
    """12-month overnight benchmark averages for the cash drag range (SC-7.14); one cached request."""
    dates = [
        (d.profile or {}).get("as_of")
        for d in docs
        if (d.doc_type_override or d.doc_type) == "portfolio_statement"
    ]
    latest = max((x for x in dates if x), default=None)
    return implicit.benchmark_rates(latest) if latest else {}


def compute(db: Session, c: Ctx, p: Prospect) -> dict:
    docs = db.scalars(
        select(Document).where(Document.prospect_id == p.id, Document.tenant_id == c.tenant)
    ).all()
    facts = (
        db.scalars(
            select(FactRow).where(
                FactRow.tenant_id == c.tenant, FactRow.document_id.in_([d.id for d in docs])
            )
        ).all()
        if docs
        else []
    )
    result = analyse(
        {
            "domicile": p.domicile,
            "base_ccy": p.base_ccy,
            "reference_fx": _reference_fx(docs, facts),
            "cash_rates": _cash_rates(docs),
        },
        [
            {
                "id": d.id,
                "filename": d.filename,
                "doc_type": d.doc_type_override or d.doc_type,
                "profile": d.profile,
            }
            for d in docs
        ],
        [{**fact_out(f), "value": f.value_current} for f in facts],
        p.proposal or spec.PROPOSAL_DEFAULTS,
    )
    fmap = {f.id: f for f in facts}
    dmap = {d.id: d for d in docs}
    names = doc_names(docs, facts)

    def where(f: FactRow) -> str:
        ev = f.evidence or {}
        loc = f"p.{ev['page']}" if ev.get("page") else f"{ev.get('sheet')}!{ev.get('cell')}"
        return f"{dmap[f.document_id].filename} {loc}"

    def sources(ids: list[int]) -> list[str]:
        return [where(fmap[i]) for i in ids if i in fmap]

    def provenance(fid: int, role: str) -> dict:
        """Everything the trace view needs to show one input without another request."""
        f = fmap[fid]
        ev = f.evidence or {}
        return {
            "fact_id": f.id,
            "role": "fx_rate" if f.field == "fx_rate" else role,
            "document_id": f.document_id,
            "filename": dmap[f.document_id].filename,
            "document_name": names[f.document_id],
            "where": where(f),
            "field": f.field,
            "label": f.label,
            "value": f.value_current,
            "value_extracted": f.value_extracted,
            "currency": f.currency,
            "status": f.status,
            "review": (f.extra or {}).get("review"),
            **{
                k: ev.get(k)
                for k in (
                    "page",
                    "bbox",
                    "page_width",
                    "page_height",
                    "sheet",
                    "cell",
                    "snippet",
                    "engine",
                    "confidence",
                    "row_bbox",
                    "label_bbox",
                    "region",
                )
            },
        }

    # a product cost is rate x holding value: the holding line is the basis input
    holding_fact = {(h["institution"], h["isin"]): h["fact_id"] for h in result["holdings"] if h["isin"]}

    def enrich(ledger: dict) -> None:
        for a in ledger["atoms"]:
            a["evidence_sources"] = sources(a["evidence_fact_ids"])
            ev = [provenance(i, "value") for i in a["evidence_fact_ids"] if i in fmap]
            basis = holding_fact.get((a["institution"], a["instrument_id"]))
            if a["basis_amount"] is not None and basis in fmap:
                ev.append(provenance(basis, "basis"))
            a["evidence"] = ev

    enrich(result["current"])
    enrich(result["scenarios"]["current_comparable"])
    enrich(result["scenarios"]["same_holdings"]["ledger"])
    enrich(result["scenarios"]["optimized"]["ledger"])
    for chk in result["checks"]:
        chk["sources"] = sources(chk["fact_ids"])
        chk["evidence"] = [provenance(i, "value") for i in chk["fact_ids"] if i in fmap]
    result["unused_mentions"] = [
        provenance(f.id, "value") for f in facts if f.kind == "fee_mention" and f.status != "rejected"
    ]
    result["review_points"] = review_points(result)
    result["documents"] = [
        {
            "id": d.id,
            "filename": d.filename,
            "doc_type": d.doc_type_override or d.doc_type,
            "name": names[d.id],
            # pages that print rates but gave no figure (SC-17.24): a person reads them by eye
            "unread_pages": (d.profile or {}).get("unread_pages") or [],
        }
        for d in docs
    ]
    states = {
        r.key: r
        for r in db.scalars(
            select(RequestState).where(RequestState.prospect_id == p.id, RequestState.tenant_id == c.tenant)
        )
    }
    answer_docs = [
        {
            "id": d.id,
            "filename": d.filename,
            "doc_type": d.doc_type_override or d.doc_type,
            "institution": (d.profile or {}).get("institution"),
        }
        for d in docs
    ]
    isins_by_doc: dict[int, set[str]] = {}
    for f in facts:
        if f.isin and f.status != "rejected":
            isins_by_doc.setdefault(f.document_id, set()).add(f.isin)
    for r in result["requests"]:
        st = states.get(r["key"])
        r["status"] = st.status if st else "open"
        r["sent_at"] = st.updated_at if st and st.status == "sent" else None
        r["received"] = doc_requests.received(
            r, answer_docs, isins_by_doc
        )  # arrived, gap still open (SC-8.33)
    reviewed = sum(1 for f in facts if f.status in ("accepted", "corrected", "manual"))
    result["review"] = {
        "facts": len(facts),
        "reviewed": reviewed,
        "rejected": sum(1 for f in facts if f.status == "rejected"),
    }
    cfg = settings.load(db, c.tenant)
    result["possible_costs"] = (
        candidate_range(
            [fact_out(f) for f in facts if f.kind == "fee_mention"],
            {d["id"]: d for d in answer_docs},
            {
                (a["institution"], a["fee_code"])
                for a in result["current"]["atoms"]
                if a["measurement"] != "unknown"
            },
            p.base_ccy,
        )
        if cfg.possible_costs
        else None
    )
    # after review and requests: it counts both; the verdict follows the firm's review policy (SC-11.17)
    result["scorecard"] = scorecard(result, cfg.review_policy, cfg.review_above_chf)
    held = {
        h["fact_id"]: provenance(h["fact_id"], "value") for h in result["holdings"] if h["fact_id"] in fmap
    }
    result["check_plan"] = check_plan(result, held, cfg.review_policy, cfg.review_above_chf)
    result["report"] = report_options.effective(report_options.load(db, c.tenant, p.id), cfg.report)
    signed = {k: result[k] for k in ("current", "scenarios")}
    if chosen := report_options.approved_part(result["report"]):
        signed["report"] = chosen  # an approval covers the note and the sections too (SC-8.45)
    snapshot = json.dumps(signed, sort_keys=True)
    result["snapshot_hash"] = hashlib.sha256(snapshot.encode()).hexdigest()
    result["approval"] = score_review.latest(db, c.tenant, p.id, result["snapshot_hash"])
    result["prospect"] = {
        "id": p.id,
        "code": p.code,
        "label": p.label,
        "domicile": p.domicile,
        "synthetic": p.synthetic,
    }
    return result


def safe_filename(name: str) -> str:
    """Keep the base name only, drop control and path characters, cap the length."""
    base = Path(name.replace("\\", "/")).name
    clean = "".join(ch for ch in base if ch.isprintable() and ch not in '<>:"/\\|?*').strip(" .")
    return (clean or "upload")[-150:]


def sniffed_type(data: bytes) -> str:
    import magic  # libmagic: the bytes decide, not the extension

    return magic.from_buffer(data[:8192], mime=True)


def _register_types(facts: list) -> None:
    """Holdings get their type from a public register (ISIN only, SC-6.3); the name rule stays fallback."""
    held = [f for f in facts if f.kind == "position" and f.isin and not (f.extra or {}).get("asset_class")]
    types = registry.resolve([f.isin for f in held])
    for f in held:
        if hit := types.get(f.isin):
            extra = {"asset_class": hit["asset_class"], "asset_class_source": hit["source"]}
            f.extra = {**(f.extra or {}), **extra}


def fact_row(c: Ctx, document_id: int, f: Fact) -> FactRow:
    """A freshly read value as stored: current value equals the value read until a person changes it."""
    return FactRow(
        tenant_id=c.tenant,
        document_id=document_id,
        key=f.key,
        kind=f.kind,
        field=f.field,
        label=f.label.replace("\x00", ""),  # PostgreSQL text refuses it
        value_extracted=f.value,
        value_current=f.value,
        currency=f.currency,
        isin=f.isin,
        fee_code=f.fee_code,
        measurement=f.measurement,
        extra=f.extra,
        evidence=f.evidence.model_dump(),
    )


def ingest(db: Session, c: Ctx, p: Prospect, filename: str, data: bytes) -> tuple[Document, bool]:
    filename = safe_filename(filename)
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(415, f"{filename}: only PDF, XLSX, JPEG or PNG are accepted")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"{filename}: larger than {MAX_UPLOAD_BYTES // 1024 // 1024} MB")
    if suffix == ".pdf" and (not data.startswith(b"%PDF") or sniffed_type(data) != "application/pdf"):
        raise HTTPException(415, f"{filename}: not a PDF file")
    if suffix == ".xlsx" and sniffed_type(data) not in (ALLOWED[".xlsx"], "application/zip"):
        raise HTTPException(415, f"{filename}: not an XLSX file")
    if suffix == ".xlsx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if sum(i.file_size for i in z.infolist()) > MAX_XLSX_UNCOMPRESSED:
                    raise HTTPException(413, f"{filename}: spreadsheet expands too much (possible zip bomb)")
                if any(n.endswith(".bin") and "vbaProject" in n for n in z.namelist()):
                    raise HTTPException(415, f"{filename}: macro-enabled content is not accepted")
        except zipfile.BadZipFile as exc:
            raise HTTPException(415, f"{filename}: not a valid XLSX file") from exc
    try:  # SC-11.23: before anything is stored or read
        found = antivirus.scan(data)
    except antivirus.ScannerUnavailable as exc:
        raise HTTPException(503, f"{filename}: not stored, {exc}; try again shortly") from exc
    if found:
        log_event(c.tenant, c.user, "upload.virus_found", prospect_id=p.id, signature=found)
        raise HTTPException(422, f"{filename}: refused, the virus scanner found {found}")
    sha = hashlib.sha256(data).hexdigest()
    existing = db.scalar(
        select(Document).where(
            Document.tenant_id == c.tenant, Document.prospect_id == p.id, Document.sha256 == sha
        )
    )
    if existing:
        return existing, False
    try:
        # several uploads read at once (SC-5.20)
        res, pages = documents.extract(filename, data, None, _layouts(db, c))
    except ValueError as exc:
        raise HTTPException(422, f"{filename}: {exc}") from exc
    # Stored only once read: a file without a document row would never be found by erasure or retention.
    t0 = time.perf_counter()
    store = data_dir() / "storage" / c.tenant
    store.mkdir(parents=True, exist_ok=True)
    path = store / f"{sha}{suffix}"
    if not path.exists():
        part = path.with_name(f"{path.name}.{time.time_ns()}.part")
        part.write_bytes(data)
        os.replace(part, path)  # a power cut never leaves half a document under its final name
    stored_ms = round((time.perf_counter() - t0) * 1000)
    res.profile.timings_ms = {"upload": stored_ms, **res.profile.timings_ms}
    doc = Document(
        tenant_id=c.tenant,
        prospect_id=p.id,
        filename=filename,
        sha256=sha,
        size=len(data),
        media_type=ALLOWED[suffix],
        storage_path=str(path),
        doc_type=res.profile.doc_type.value,
        profile=res.profile.model_dump(),
        extractor_version=res.extractor_version,
        pages=[
            {"number": pg.number, "width": pg.width, "height": pg.height, "engine": pg.engine} for pg in pages
        ],
        status="needs_review"
        if res.profile.doc_type == DocType.UNKNOWN or res.profile.warnings
        else "extracted",
        uploaded_by=c.user,
    )
    db.add(doc)
    db.flush()
    if suffix == ".pdf":
        qa_index.remember(doc.id, filename, sha, pages)
    _register_types(res.facts)
    db.add_all(fact_row(c, doc.id, f) for f in res.facts)
    audit(
        db,
        c,
        p.id,
        "document.uploaded",
        filename=filename,
        sha256=sha,
        doc_type=doc.doc_type,
        facts=len(res.facts),
    )
    return doc, True


# ------------------------------------------------------------------ routes
@app.get("/api/health")
def health() -> dict:
    import shutil

    return {
        "status": "ok",
        "version": __version__,
        "ocr": bool(shutil.which("tesseract")),
        "external_ai": system_status.external_ai(),  # the sidebar says "Local only" when false
        "expert": bool(os.environ.get("PCE_EXPERT_URL")),  # SC-5.24: the review shows "Ask the expert"
    }


READY_MIN_FREE_BYTES = 1024**3
STUCK_AFTER_S = 30 * 60


def readiness() -> dict[str, bool]:
    """The checks behind ``/api/health/ready`` and the server status page."""
    import shutil
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import text

    checks: dict[str, bool] = {}
    try:
        with SessionFactory() as db:
            db.execute(text("SELECT 1"))
            cutoff = (datetime.now(UTC) - timedelta(seconds=STUCK_AFTER_S)).isoformat(timespec="seconds")
            stuck = db.scalar(
                select(UploadJob.id)
                .where(UploadJob.status.in_(jobs.ACTIVE), UploadJob.created_at < cutoff)
                .limit(1)
            )
        checks["database"] = True
        checks["reading_queue"] = stuck is None
    except Exception:  # any database failure is "not ready"
        checks["database"] = checks["reading_queue"] = False
    checks["disk"] = shutil.disk_usage(data_dir()).free >= READY_MIN_FREE_BYTES
    checks["ocr"] = bool(shutil.which("tesseract"))
    return checks


@app.get("/api/health/ready")
def ready(response: Response) -> dict:
    """For an outside uptime check (SC-11.20): ok/fail flags only, 503 and an alert when one fails."""
    checks = readiness()
    failed = [k for k, ok in checks.items() if not ok]
    for k in failed:
        alerts.record("readiness check failed", k)
    if failed:
        response.status_code = 503
    return {"ready": not failed, "checks": checks}


@app.exception_handler(Exception)
async def server_error(request: Request, exc: Exception) -> Response:
    route = request.scope.get("route")
    alerts.record("server error", getattr(route, "path", "unmatched route"), type(exc).__name__)
    return Response('{"detail":"internal error, the team has been told"}', 500, media_type="application/json")


alerts.install()


@app.get("/api/taxonomy")
def taxonomy() -> dict:
    """Data catalogue: every document type and fee code we know, and which ones have their own reader."""
    parsed = {code for codes in READS.values() for code in codes}
    return {
        "fee_labels": FEE_LABEL_NAMES,
        "doc_types": {k.value: v for k, v in DOC_TYPE_LABELS.items()},
        "document_types": [
            {**r, "parser": r["document_type"] in parsed} for r in load_taxonomy("document_types")
        ],
        "fees": load_taxonomy("fee_taxonomy"),
        "public_sources": load_taxonomy("public_sources", "reference"),
    }


class ProspectIn(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=200)
    domicile: str = Field(default="CH", min_length=2, max_length=2)


def _summary(db: Session, c: Ctx, p: Prospect) -> dict:
    n_docs = db.scalar(
        select(func.count()).where(Document.prospect_id == p.id, Document.tenant_id == c.tenant)
    )
    if not n_docs:
        return {"documents": 0, "summary": None}
    r = compute(db, c, p)
    cmp = r["scenarios"]["same_holdings"]["comparison"]
    return {
        "documents": n_docs,
        "summary": {
            "aum": listed_assets(r["holdings"], r["aum"]["total"]),
            "current_known": r["current"]["total_known"],
            "current_bps": r["current"]["total_bps"],
            "complete": r["current"]["is_complete"],
            "open_requests": sum(1 for q in r["requests"] if q["status"] == "open"),
            "saving": (cmp["annual_saving"] if cmp.get("saving_claimed", True) else None),
            "bound": cmp["bound"],
            "approved": bool(r["approval"] and r["approval"]["valid"]),
            "returned": bool(r["approval"] and r["approval"]["open"]),
            "confidence": r["scorecard"]["confidence"]["score"],
            "confidence_band": r["scorecard"]["confidence"]["band"],
            "verdict": r["scorecard"]["verdict"]["status"],
        },
    }


@app.get("/api/prospects")
def list_prospects(db: DB, c: C) -> list[dict]:
    rows = db.scalars(
        select(Prospect)
        .where(Prospect.tenant_id == c.tenant, access.visible(db, c))
        .order_by(Prospect.id.desc())
    ).all()
    unassigned = access.unassigned(db, c)
    kept = summary_cache.summaries(db, c.tenant, rows, lambda p: _summary(db, c, p))
    return [
        {
            "id": p.id,
            "code": p.code,
            "label": p.label,
            "domicile": p.domicile,
            "synthetic": p.synthetic,
            "created_at": p.created_at,
            "unassigned": p.id in unassigned,
            **kept[p.id],
        }
        for p in rows
    ]


@app.get("/api/firm/stats")
def get_firm_stats(db: DB, c: C) -> dict:
    """Cost, confidence and saving across this firm's reviews only (the list is tenant-scoped)."""
    return firm_stats.firm_stats(list_prospects(db, c))


@app.post("/api/prospects", status_code=201)
def create_prospect(body: ProspectIn, db: DB, c: C) -> dict:
    if db.scalar(select(Prospect).where(Prospect.tenant_id == c.tenant, Prospect.code == body.code)):
        raise HTTPException(409, "a prospect with this code already exists")
    p = Prospect(
        tenant_id=c.tenant,
        code=body.code,
        label=body.label,
        domicile=body.domicile.upper(),
        proposal=settings.starting_proposal(db, c.tenant),
    )
    db.add(p)
    db.flush()
    access.assign(db, c.tenant, p.id, c.user)
    audit(db, c, p.id, "prospect.created", code=p.code)
    db.commit()
    return {"id": p.id}


class ProspectPatch(BaseModel):
    label: str | None = None
    domicile: str | None = Field(default=None, min_length=2, max_length=2)


@app.patch("/api/prospects/{pid}")
def patch_prospect(pid: int, body: ProspectPatch, db: DB, c: C) -> dict:
    p = get_prospect(db, c, pid)
    before = {"label": p.label, "domicile": p.domicile}
    if body.label:
        p.label = body.label
    if body.domicile:
        p.domicile = body.domicile.upper()
    audit(db, c, p.id, "prospect.updated", before=before, after={"label": p.label, "domicile": p.domicile})
    db.commit()
    return {"ok": True}


@app.post("/api/demo/seed")
def seed_demo(db: DB, c: C) -> dict:
    """Create the SYNTHETIC demo prospects from data/synthetic (regenerated if missing).

    P-1042: two Swiss/EU banks. P-2077: an Italian bank (EUR) and a US-style broker (USD), plus the real
    public iShares KID when it has been fetched (python -m pce.demo.public_corpus): public, not client data.
    """
    from .demo import archetypes, public_corpus
    from .demo.generate import generate

    root = Path(__file__).resolve().parents[3] / "data" / "synthetic"
    plans = [
        (
            spec.PROSPECT_CODE,
            spec.PROSPECT_LABEL,
            spec.CLIENT_DOMICILE,
            root / "prospect_p1042",
            generate,
            [],
        ),
        (
            archetypes.PROSPECT_CODE,
            archetypes.PROSPECT_LABEL,
            archetypes.CLIENT_DOMICILE,
            root / "prospect_p2077",
            archetypes.generate,
            [public_corpus.TARGET / "kid_IE00B4L5Y983.pdf"],
        ),
    ]
    ids, added = [], 0
    for code, label, domicile, folder, gen, extras in plans:
        if not folder.exists() or not any(folder.iterdir()):
            gen(folder)
        p = db.scalar(select(Prospect).where(Prospect.tenant_id == c.tenant, Prospect.code == code))
        if not p:
            p = Prospect(
                tenant_id=c.tenant,
                code=code,
                label=label,
                domicile=domicile,
                synthetic=True,
                proposal=json.loads(json.dumps(spec.PROPOSAL_DEFAULTS)),
            )
            db.add(p)
            db.flush()
            access.assign(db, c.tenant, p.id, c.user)
            audit(db, c, p.id, "prospect.created", code=p.code, synthetic=True)
            db.commit()
        files = [f for f in sorted(folder.iterdir()) if f.is_file()] + [f for f in extras if f.exists()]
        for f in files:
            if f.suffix in ALLOWED:
                _d, new = ingest(db, c, p, f.name, f.read_bytes())
                added += int(new)
                # One commit per document: SQLite has one writer, and holding it for the whole seed
                # (minutes of OCR on the demo host) made every sign-in fail with "database is locked".
                db.commit()
        refresh_book(db, c, p)
        ids.append(p.id)
    db.commit()
    return {"id": ids[0], "ids": ids, "documents_added": added}


@app.get("/api/prospects/{pid}")
def get_one(pid: int, db: DB, c: C) -> dict:
    p = get_prospect(db, c, pid)
    return {"id": p.id, "code": p.code, "label": p.label, "domicile": p.domicile, "synthetic": p.synthetic}


def photos_as_pdfs(
    files: list[tuple[str, bytes]], combine: bool, scan_name: str | None, cleaned: bool = False
) -> tuple[list[tuple[str, bytes]], list[dict]]:
    """Turn JPEG/PNG photos into PDFs (SC-8.28): one PDF per photo, or one for all when ``combine``.

    Returns the files to ingest (PDFs and the untouched non-photos) and the refusals.
    """
    keep: list[tuple[str, bytes]] = []
    photos: list[tuple[str, bytes]] = []
    refused: list[dict] = []
    for name, data in files:
        if Path(safe_filename(name)).suffix.lower() not in scan_upload.IMAGE_SUFFIXES:
            keep.append((name, data))
        elif len(data) > MAX_UPLOAD_BYTES or sniffed_type(data) not in scan_upload.IMAGE_TYPES:
            refused.append(
                {"filename": name, "status": "rejected", "error": f"{name}: not a JPEG or PNG photo"}
            )
        else:
            photos.append((name, data))
    groups = [photos] if combine and photos else [[ph] for ph in photos]
    for group in groups:
        stem = Path(safe_filename(group[0][0])).stem
        if combine and scan_name and scan_name.strip():
            stem = re.sub(r"(?i)\.pdf$", "", safe_filename(scan_name))
        name = f"{stem}.pdf"
        try:
            keep.append((name, scan_upload.photos_to_pdf([d for _, d in group], cleaned)))
        except scan_upload.PhotoError as exc:
            refused.extend({"filename": n, "status": "rejected", "error": f"{n}: {exc}"} for n, _ in group)
    return keep, refused


class PageEdges(BaseModel):
    """The edges a person set: none for the whole photo, or four corners as fractions of the photo."""

    corners: list[tuple[Annotated[float, Field(ge=0, le=1)], Annotated[float, Field(ge=0, le=1)]]]

    @field_validator("corners")
    @classmethod
    def _a_page(cls, v: list[tuple[float, float]]) -> list[tuple[float, float]]:
        # clockwise and convex, or the page would fold over itself
        turns = [
            (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
            for a, b, c in zip(v, v[1:] + v[:1], v[2:] + v[:2], strict=True)
        ]
        if v and (len(v) != 4 or min(turns) <= 0.001):
            raise ValueError("edges must be four corners, clockwise from the top left")
        return v


@app.post("/api/scan/page")
def scan_page(
    c: C,
    file: Annotated[UploadFile, File()],
    edges: Annotated[str | None, Form(max_length=500)] = None,
    turn: Annotated[Literal["0", "90", "180", "270"], Form()] = "0",
) -> dict:
    """One photographed page, cleaned, with its edges and what is wrong with it (SC-8.59). Stores nothing."""
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES or sniffed_type(data) not in scan_upload.IMAGE_TYPES:
        raise HTTPException(422, "not a JPEG or PNG photo")
    try:
        corners = PageEdges.model_validate_json(edges).corners if edges else None
        r = scan_upload.check(data, corners, int(turn))
    except ValidationError as exc:
        raise HTTPException(422, "the page edges are not valid") from exc
    except scan_upload.PhotoError as exc:
        raise HTTPException(422, str(exc)) from exc
    buf = io.BytesIO()
    r.page.save(buf, "JPEG", quality=90)
    return {
        "image": base64.b64encode(buf.getvalue()).decode(),
        "corners": r.corners,
        "problems": r.problems,
    }


@app.post("/api/prospects/{pid}/documents")
def upload(
    pid: int,
    db: DB,
    c: C,
    files: Annotated[list[UploadFile], File()],
    combine: Annotated[bool, Form()] = False,
    scan_name: Annotated[str | None, Form(max_length=120)] = None,
    background: Annotated[bool, Form()] = False,
    cleaned: Annotated[bool, Form()] = False,
) -> dict:
    """PDF, XLSX, or JPEG/PNG photos. ``combine`` stores all photos of the request as one PDF (phone scan);
    ``cleaned`` keeps them as they are, because the person already saw them cleaned (``/api/scan/page``).
    ``background`` queues each file and returns at once; ``GET .../jobs`` reports progress (SC-5.15)."""
    # plain def: FastAPI runs it in its thread pool, so a long OCR does not block other requests (SC-5.11)
    p = get_prospect(db, c, pid)
    limit = scan_upload.MAX_PAGES if combine else MAX_FILES_PER_UPLOAD
    if len(files) > limit:
        raise HTTPException(413, f"at most {limit} files per upload")
    raw = [(uf.filename or "upload", uf.file.read(MAX_UPLOAD_BYTES + 1)) for uf in files]
    todo, out = photos_as_pdfs(raw, combine, scan_name, cleaned)
    if background:
        return {"results": out + [enqueue(db, c, p, filename, data) for filename, data in todo]}
    for filename, data in todo:
        try:
            try:
                d, new = ingest(db, c, p, filename, data)
                db.commit()  # per file: a lost race below rolls back this file only
            except IntegrityError:  # the same file uploaded twice at once (SC-5.20): the other copy won
                db.rollback()
                d, new = ingest(db, c, p, filename, data)
            out.append(
                {
                    "filename": filename,
                    "status": "duplicate" if not new else d.status,
                    "document_id": d.id,
                    "doc_type": d.doc_type,
                }
            )
        except HTTPException as exc:
            out.append({"filename": filename, "status": "rejected", "error": exc.detail})
    refresh_book(db, c, p)
    db.commit()
    return {"results": out}


def enqueue(db: Session, c: Ctx, p: Prospect, filename: str, data: bytes) -> dict:
    """Park the bytes and a job row, then hand the job to a reader thread. Checks happen when it is read."""
    incoming = data_dir() / "storage" / c.tenant / "incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    path = incoming / f"{hashlib.sha256(data).hexdigest()}-{time.time_ns()}"
    path.write_bytes(data)
    job = UploadJob(
        tenant_id=c.tenant,
        prospect_id=p.id,
        filename=safe_filename(filename),
        path=str(path),
        created_by=c.user,
        role=c.role,
    )
    db.add(job)
    db.commit()
    jobs.submit(job.id, run_job)
    return {"filename": job.filename, "status": "queued", "job_id": job.id}


def run_job(job_id: int) -> None:
    """Read one queued file exactly as a direct upload would, in its own session."""
    with SessionFactory() as db:
        job = db.get(UploadJob, job_id)
        if job is None or job.status not in jobs.ACTIVE:
            return
        job.status, job.updated_at = "running", now()
        db.commit()
        c = Ctx(tenant=job.tenant_id, user=job.created_by, role=job.role)
        p = db.scalar(select(Prospect).where(Prospect.id == job.prospect_id, Prospect.tenant_id == c.tenant))
        path = Path(job.path)
        try:
            if p is None or not path.exists():  # erased while it waited
                raise HTTPException(410, f"{job.filename}: no longer available")
            data = path.read_bytes()
            try:
                d, new = ingest(db, c, p, job.filename, data)
                db.commit()
            except IntegrityError:  # the same file read by two jobs at once: the other copy won
                db.rollback()
                d, new = ingest(db, c, p, job.filename, data)
            job.status, job.document_id = ("done" if new else "duplicate"), d.id
            refresh_book(db, c, p)
        except HTTPException as exc:
            db.rollback()
            job.status, job.error = "rejected", str(exc.detail)
        except Exception:  # never leave a job running forever; the text stays out of the log (privacy)
            db.rollback()
            job.status, job.error = "rejected", f"{job.filename}: could not be read"
        job.updated_at = now()
        db.commit()
        path.unlink(missing_ok=True)
        if job.status == "done":
            hybrid.warm(d.id, d.filename, d.sha256, d.storage_path)


@app.get("/api/prospects/{pid}/jobs")
def list_jobs(pid: int, db: DB, c: C) -> list[dict]:
    """Recent background reads of this prospect, newest first."""
    p = get_prospect(db, c, pid)
    rows = db.scalars(
        select(UploadJob)
        .where(UploadJob.prospect_id == p.id, UploadJob.tenant_id == c.tenant)
        .order_by(UploadJob.id.desc())
        .limit(200)
    )
    return [
        {
            "job_id": j.id,
            "filename": j.filename,
            "status": j.status,
            "document_id": j.document_id,
            "error": j.error,
            "created_at": j.created_at,
            "updated_at": j.updated_at,
        }
        for j in rows
    ]


@app.on_event("startup")
def resume_jobs() -> None:
    with SessionFactory() as db:
        jobs.resume(db, run_job)
        for d in db.scalars(
            select(Document)
        ):  # an expert run does not survive a restart: it can be asked again
            if (d.profile or {}).get("expert", {}).get("status") in jobs.ACTIVE:
                _set_expert_status(db, d, status="failed", error="restart")


@app.get("/api/prospects/{pid}/documents")
def list_documents(pid: int, db: DB, c: C) -> list[dict]:
    p = get_prospect(db, c, pid)
    docs = db.scalars(
        select(Document).where(Document.prospect_id == p.id, Document.tenant_id == c.tenant)
    ).all()
    facts = db.scalars(select(FactRow).where(FactRow.document_id.in_([d.id for d in docs]))).all()
    counts = Counter(f.document_id for f in facts)
    names = doc_names(docs, facts)
    bare = Counter(f.document_id for f in facts if lacks_currency(f.kind, f.value_current, f.currency))
    return [{**doc_out(d, counts[d.id]), "name": names[d.id], "without_currency": bare[d.id]} for d in docs]


def get_doc(db: Session, c: Ctx, did: int) -> Document:
    d = db.scalar(select(Document).where(Document.id == did, Document.tenant_id == c.tenant))
    if not d:
        raise HTTPException(404, "document not found")
    get_prospect(db, c, d.prospect_id)
    return d


@app.get("/api/documents/{did}/file")
def document_file(did: int, db: DB, c: C):
    d = get_doc(db, c, did)
    if not d.storage_path:
        raise HTTPException(404, "entered by hand: there is no file")
    audit(db, c, d.prospect_id, "document.viewed", document_id=d.id)
    db.commit()
    return FileResponse(
        d.storage_path,
        media_type=d.media_type,
        filename=d.filename,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@app.get("/api/documents/{did}/sheet")
def document_sheet(did: int, db: DB, c: C) -> dict:
    """Spreadsheet preview as a cell grid (values as text) so the UI can highlight a cell."""
    from openpyxl import load_workbook

    d = get_doc(db, c, did)
    if not d.filename.lower().endswith(".xlsx"):
        raise HTTPException(400, "not a spreadsheet")
    audit(db, c, d.prospect_id, "document.viewed", document_id=d.id)
    db.commit()
    wb = load_workbook(d.storage_path, data_only=True, read_only=True)
    sheets = []
    for ws in wb.worksheets:
        rows = []
        for r in ws.iter_rows(max_row=200, max_col=26):
            rows.append([None if c_.value is None else str(c_.value) for c_ in r])
        sheets.append({"name": ws.title, "rows": rows})
    return {"sheets": sheets}


@app.get("/api/documents/{did}/facts")
def document_facts(did: int, db: DB, c: C) -> list[dict]:
    d = get_doc(db, c, did)
    return [
        fact_out(f)
        for f in db.scalars(select(FactRow).where(FactRow.document_id == d.id).order_by(FactRow.id))
    ]


class DocPatch(BaseModel):
    doc_type: DocType


@app.get("/api/documents/{did}/pipeline")
def document_pipeline_view(did: int, db: DB, c: C) -> dict:
    """Every processing stage for one document: status, timing, warnings and what it produced."""
    d = get_doc(db, c, did)
    p = get_prospect(db, c, d.prospect_id)
    facts = db.scalars(
        select(FactRow).where(FactRow.document_id == d.id, FactRow.tenant_id == c.tenant)
    ).all()
    return document_pipeline(d, list(facts), client_safe(compute(db, c, p)), p.base_ccy)


MAX_LAYOUTS = 200  # the newest of a firm; one per bank and kind of statement is enough


def _layouts(db: Session, c: Ctx, did: int | None = None) -> list[columns.Layout]:
    """The holdings columns people of this firm confirmed, newest first; those of document ``did`` first and
    with their page."""
    rows = db.scalars(
        select(TableLayout)
        .where(TableLayout.tenant_id == c.tenant)
        .order_by((TableLayout.document_id == (did or 0)).desc(), TableLayout.id.desc())
        .limit(MAX_LAYOUTS)
    )
    return [
        columns.Layout(id=r.id, columns=r.columns, page=r.page if r.document_id == did else None)
        for r in rows
    ]


def _read_again(db: Session, c: Ctx, d: Document) -> tuple[int, int, int]:
    """Read the stored file with the current reader, as the type a person chose if any (SC-8.34).

    Values nobody reviewed are replaced; values a person accepted, corrected or added stay, and a new reading
    at the same key as a kept value is dropped so nothing is counted twice.
    Returns the (replaced, kept, read) counts."""
    chosen = DocType(d.doc_type_override) if d.doc_type_override else None
    try:
        res, pages = documents.extract(
            d.filename, Path(d.storage_path).read_bytes(), chosen, _layouts(db, c, d.id)
        )
    except ValueError as exc:
        raise HTTPException(422, f"{d.filename}: {exc}") from exc
    old = db.scalars(select(FactRow).where(FactRow.document_id == d.id, FactRow.tenant_id == c.tenant)).all()
    kept = {f.key for f in old if f.status != "extracted"}
    for f in old:
        if f.status == "extracted":
            db.delete(f)
    fresh = [f for f in res.facts if f.key not in kept]
    _register_types(fresh)
    rows = [fact_row(c, d.id, f) for f in fresh]
    db.add_all(rows)
    if not chosen:
        d.doc_type = res.profile.doc_type.value
    res.profile.currency_chosen = (d.profile or {}).get("currency_chosen")
    d.profile, d.extractor_version = res.profile.model_dump(), res.extractor_version
    _give_currency(d, rows)
    d.pages = [
        {"number": pg.number, "width": pg.width, "height": pg.height, "engine": pg.engine} for pg in pages
    ]
    return len(old) - len(kept), len(kept), len(fresh)


UNCLEAR_CURRENCY = "currency_unclear"  # the row prints another currency than its document


def _give_currency(d: Document, facts: Sequence[FactRow]) -> int:
    """Give the amounts without a currency the one a person chose for the document. A row that prints another
    currency keeps none: it is corrected by itself. Returns how many amounts got it."""
    chosen = (d.profile or {}).get("currency_chosen")
    given = 0
    for f in facts if chosen else []:
        extra = dict(f.extra or {})
        review = dict(extra.get("review") or {})
        reasons = review.get("reasons") or []
        if UNCLEAR_CURRENCY in reasons or not lacks_currency(f.kind, f.value_current, f.currency):
            continue
        f.currency, given = chosen, given + 1
        if "dollar_unclear" in reasons:
            left = [r for r in reasons if r != "dollar_unclear"]
            extra["review"] = {**review, "reasons": left, **({} if left else {"status": "accepted"})}
            f.extra = extra
    return given


class CurrencyIn(BaseModel):
    currency: str = Field(pattern="^[A-Z]{3}$")


@app.put("/api/documents/{did}/currency")
def set_currency(did: int, body: CurrencyIn, db: DB, c: C) -> dict:
    """A person says which currency a document is in, for its amounts that print none (SC-5.82). It stays
    when the document is read again; a currency that was read is never changed."""
    d = get_doc(db, c, did)
    d.profile = {**(d.profile or {}), "currency_chosen": body.currency}
    facts = db.scalars(select(FactRow).where(FactRow.document_id == did, FactRow.tenant_id == c.tenant)).all()
    given = _give_currency(d, facts)
    detail = {"document_id": did, "currency": body.currency, "amounts": given}
    audit(db, c, d.prospect_id, "document.currency_set", **detail)
    refresh_book(db, c, get_prospect(db, c, d.prospect_id))
    db.commit()
    return {"amounts": given}


@app.patch("/api/documents/{did}")
def set_doc_type(did: int, body: DocPatch, db: DB, c: C) -> dict:
    """Manual reclassification: the stored file is read again as the chosen type."""
    d = get_doc(db, c, did)
    before = d.doc_type_override or d.doc_type
    d.doc_type_override = body.doc_type.value
    if d.storage_path and d.filename.lower().endswith(".pdf"):
        _read_again(db, c, d)
    d.status = "extracted"
    audit(
        db,
        c,
        d.prospect_id,
        "document.reclassified",
        document_id=d.id,
        before=before,
        after=body.doc_type.value,
    )
    refresh_book(db, c, get_prospect(db, c, d.prospect_id))
    db.commit()
    return {"ok": True}


@app.post("/api/documents/{did}/reread")
def reread_document(did: int, db: DB, c: C) -> dict:
    """Read a stored document again with the current reader (SC-8.34). A manual document type stays."""
    d = get_doc(db, c, did)
    if not d.storage_path:
        raise HTTPException(400, "entered by hand: there is no file to read again")
    before = d.extractor_version
    replaced, kept, read = _read_again(db, c, d)
    audit(
        db,
        c,
        d.prospect_id,
        "document.reread",
        document_id=d.id,
        reader_before=before,
        reader_after=d.extractor_version,
        replaced=replaced,
        read=read,
        kept=kept,
    )
    refresh_book(db, c, get_prospect(db, c, d.prospect_id))
    db.commit()
    return {"read": read, "kept": kept, "extractor_version": d.extractor_version}


def _one_page(d: Document, number: int) -> PageInfo:
    if not d.storage_path or not d.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "only a stored PDF has pages to read")
    page = next(iter(read_pdf(Path(d.storage_path).read_bytes(), only=number)), None)
    if page is None:
        raise HTTPException(404, "page not found")
    return page


class PageColumn(BaseModel):
    """A column of a table on a page. ``left`` and ``right`` are parts of the page width, 0 to 1."""

    left: float = Field(ge=0, le=1)
    right: float = Field(ge=0, le=1)
    title: str = Field(default="", max_length=80)
    role: columns.Role = "ignore"
    samples: list[str] = []


# What a table needs before it can be read: the values, and names or codes.
NEEDED_COLUMNS = (("value",), ("name", "code"))


@app.get("/api/documents/{did}/pages/{number}/columns")
def table_columns(did: int, number: int, db: DB, c: C) -> dict:
    """The columns of the table on a page, for a person to say what each one holds: place, title, samples and
    the role the app would give it. Empty when the page prints no table. ``layout``: the confirmed columns
    that already apply to this page, who named them and when."""
    d = get_doc(db, c, did)
    page = _one_page(d, number)
    box = columns.table_box(page)
    if split := columns.side_by_side(page):  # two equal tables beside each other: the left one is named
        page = split[0]
    known = columns.confirmed(page, _layouts(db, c, d.id))
    row = db.get(TableLayout, known.id) if known else None
    found = columns.guess_columns(page)
    if known and known.page == number:  # stored without samples
        samples = {(x.x0, x.x1): x.samples for x in found}
        found = [x.model_copy(update={"samples": samples.get((x.x0, x.x1), [])}) for x in known.columns]
    elif known:
        found = known.columns
    return {
        "page": number,
        "top": round(box[0] / page.height, 4) if box else None,
        "bottom": round(box[1] / page.height, 4) if box else None,
        "columns": [
            PageColumn(
                left=min(max(x.x0 / page.width, 0), 1),
                right=min(max(x.x1 / page.width, 0), 1),
                title=x.title,
                role=x.role,
                samples=x.samples,
            ).model_dump()
            for x in found
        ],
        "needed": NEEDED_COLUMNS,
        "layout": {"id": row.id, "by": row.created_by, "at": row.created_at, "here": known.page == number}
        if known and row
        else None,
    }


class ColumnsIn(BaseModel):
    """What a person says each column of a holdings table holds (SC-5.80)."""

    columns: list[PageColumn] = Field(min_length=2, max_length=40)

    @field_validator("columns")
    @classmethod
    def _readable(cls, given: list[PageColumn]) -> list[PageColumn]:
        roles = [x.role for x in given if x.role != "ignore"]
        if len(roles) != len(set(roles)):
            raise ValueError("each meaning can be given to one column only")
        if not all(set(one_of) & set(roles) for one_of in NEEDED_COLUMNS):
            raise ValueError("mark the column of the values and the one of the names or codes")
        return sorted(given, key=lambda x: x.left)


def _positions_of(db: Session, c: Ctx, d: Document) -> list[FactRow]:
    return list(
        db.scalars(
            select(FactRow).where(
                FactRow.document_id == d.id, FactRow.tenant_id == c.tenant, FactRow.kind == "position"
            )
        )
    )


def _counted(positions: Sequence[FactRow]) -> int:
    """How many are in the client's totals: one the app only thinks likely is not (SC-5.98)."""
    return sum(not awaits_person({"extra": f.extra, "status": f.status}) for f in positions)


@app.put("/api/documents/{did}/pages/{number}/columns")
def confirm_columns(did: int, number: int, body: ColumnsIn, db: DB, c: C) -> dict:
    """Read the document again with the columns a person named, and use them on this firm's later documents
    with the same titles. A row its own figures do not prove goes to review. Returns how many positions
    of the document count before and after, and how many wait for a person."""
    d = get_doc(db, c, did)
    page = _one_page(d, number)
    row = db.scalar(
        select(TableLayout).where(
            TableLayout.tenant_id == c.tenant, TableLayout.document_id == d.id, TableLayout.page == number
        )
    ) or TableLayout(tenant_id=c.tenant, prospect_id=d.prospect_id, document_id=d.id, page=number)
    # places and titles only: the samples are the client's figures
    row.columns = [
        columns.Column(
            x0=round(x.left * page.width, 1), x1=round(x.right * page.width, 1), title=x.title, role=x.role
        ).model_dump(exclude={"samples"})
        for x in body.columns
    ]
    row.created_by, row.created_at = c.user, now()
    db.add(row)
    db.flush()
    before = _counted(_positions_of(db, c, d))
    _read_again(db, c, d)
    db.flush()
    after = _positions_of(db, c, d)
    counts = {
        "before": before,
        "after": _counted(after),
        "to_review": sum((f.extra or {}).get("review", {}).get("status") == "needs_review" for f in after),
    }
    roles = [x.role for x in body.columns if x.role != "ignore"]
    detail = {"document_id": d.id, "layout_id": row.id, "page": number, "roles": roles, **counts}
    audit(db, c, d.prospect_id, "document.columns_confirmed", **detail)
    refresh_book(db, c, get_prospect(db, c, d.prospect_id))
    db.commit()
    return {**counts, "layout_id": row.id}


@app.delete("/api/table-layouts/{lid}")
def forget_columns(lid: int, db: DB, c: C) -> dict:
    """Forget columns that were named wrongly, so no later statement is read with them. Documents already
    read stay as they are until they are read again."""
    row = db.scalar(select(TableLayout).where(TableLayout.id == lid, TableLayout.tenant_id == c.tenant))
    if row is None:
        raise HTTPException(404, "layout not found")
    detail = {"document_id": row.document_id, "layout_id": lid, "page": row.page, "named_by": row.created_by}
    audit(db, c, row.prospect_id, "document.columns_forgotten", **detail)
    db.delete(row)
    db.commit()
    return {"ok": True}


class ManualIn(BaseModel):
    """A figure typed by a person (SC-8.34): a position or an annual cost of one type, with its source."""

    kind: Literal["position", "fee"]
    institution: str = Field(min_length=1, max_length=120)
    label: str = Field(min_length=1, max_length=200)
    amount: Decimal = Field(gt=0, max_digits=16, decimal_places=2)
    currency: str = Field(default="CHF", pattern="^[A-Z]{3}$")
    isin: str | None = Field(default=None, pattern="^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
    fee_code: str | None = None
    source: str = Field(min_length=3, max_length=500)


MANUAL_DOC = {"position": ("portfolio_statement", "positions"), "fee": ("cost_report", "costs")}


@app.post("/api/prospects/{pid}/manual", status_code=201)
def add_manual(pid: int, body: ManualIn, db: DB, c: C) -> dict:
    """One hand document per bank and kind holds the typed figures; it has no file. The person who types a
    figure is recorded as its reviewer, so four-eyes treats them as a preparer."""
    p = get_prospect(db, c, pid)
    if body.kind == "fee" and body.fee_code not in FEE_LABEL_NAMES:
        raise HTTPException(422, "choose a cost type from the list")
    doc_type, part = MANUAL_DOC[body.kind]
    institution = body.institution.strip()
    sha = hashlib.sha256(f"manual:{body.kind}:{institution.casefold()}".encode()).hexdigest()
    d = db.scalar(
        select(Document).where(
            Document.tenant_id == c.tenant, Document.prospect_id == p.id, Document.sha256 == sha
        )
    )
    if d is None:
        profile = DocumentProfile(
            doc_type=DocType(doc_type),
            type_score=1.0,
            institution=institution,
            as_of=now()[:10] if body.kind == "position" else None,
            currency=body.currency,
        ).model_dump() | {"manual": True}
        d = Document(
            tenant_id=c.tenant,
            prospect_id=p.id,
            filename=f"Entered by hand · {institution} · {part}",
            sha256=sha,
            size=0,
            media_type="text/plain",
            storage_path="",
            doc_type=doc_type,
            profile=profile,
            extractor_version="manual",
            uploaded_by=c.user,
        )
        db.add(d)
        db.flush()
    amount = str(body.amount)
    f = FactRow(
        tenant_id=c.tenant,
        document_id=d.id,
        key=f"manual:{time.time_ns()}",
        kind="position" if body.kind == "position" else "fee_observed",
        field="market_value" if body.kind == "position" else "annual_amount",
        label=body.label.strip(),
        value_extracted=amount,  # "as typed": undo returns here
        value_current=amount,
        currency=body.currency,
        isin=body.isin if body.kind == "position" else None,
        fee_code=body.fee_code if body.kind == "fee" else None,
        measurement=None if body.kind == "position" else "estimated",
        extra={"manual": {"by": c.user, "source": body.source.strip(), "at": now()}},
        evidence={"snippet": body.source.strip(), "engine": "", "confidence": 1.0},
        status="manual",
    )
    db.add(f)
    db.flush()
    db.add(
        Review(
            tenant_id=c.tenant, fact_id=f.id, user=c.user, action="add", new_value=amount, reason=body.source
        )
    )
    audit(db, c, p.id, "fact.added_by_hand", fact_id=f.id, kind=body.kind, institution=institution)
    refresh_book(db, c, p)
    db.commit()
    return {"fact_id": f.id, "document_id": d.id}


class ReviewIn(BaseModel):
    action: str = Field(pattern="^(accept|correct|reject|reset)$")
    value: str | None = None
    currency: str | None = Field(default=None, pattern="^[A-Z]{3}$")  # with "correct", when it was read wrong
    reason: str = ""


@app.post("/api/facts/{fid}/review")
def review_fact(fid: int, body: ReviewIn, db: DB, c: C) -> dict:
    f = db.scalar(select(FactRow).where(FactRow.id == fid, FactRow.tenant_id == c.tenant))
    if not f:
        raise HTTPException(404, "fact not found")
    pid = get_doc(db, c, f.document_id).prospect_id
    old = f.value_current
    if body.action == "correct":
        if body.value is None:
            raise HTTPException(422, "a corrected value is required")
        try:
            D(body.value.replace("'", ""))
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, "value must be a number like 1234.50") from exc
        if not body.reason.strip():
            raise HTTPException(422, "a reason is required for a correction")
        f.value_current = str(D(body.value.replace("'", "")))
        if body.currency and body.currency != f.currency:
            f.extra = {"currency_read": f.currency, **(f.extra or {})}  # the first one read, for "undo"
            f.currency = body.currency
        f.status = "corrected"
    elif body.action == "accept":
        f.status = "accepted"
    elif body.action == "reject":
        if not body.reason.strip():
            raise HTTPException(422, "a reason is required to reject a value")
        f.status = "rejected"
    else:  # undo: back to the value as read, or as typed for a hand entry (SC-8.34)
        f.status = "manual" if (f.extra or {}).get("manual") else "extracted"
        f.value_current = f.value_extracted
        if "currency_read" in (f.extra or {}):
            f.currency = f.extra["currency_read"]
            f.extra = {k: v for k, v in f.extra.items() if k != "currency_read"}
    db.add(
        Review(
            tenant_id=c.tenant,
            fact_id=f.id,
            action=body.action,
            old_value=old,
            new_value=f.value_current,
            reason=body.reason,
            user=c.user,
        )
    )
    audit(
        db,
        c,
        pid,
        f"fact.{body.action}",
        fact_id=f.id,
        document_id=f.document_id,
    )  # ids only: the value, its label and the reason are in the review row, which erasure deletes
    refresh_book(db, c, get_prospect(db, c, pid))
    db.commit()
    return fact_out(f)


def _set_expert_status(db: Session, d: Document, **status: Any) -> None:
    d.profile = {**(d.profile or {}), "expert": {**(d.profile or {}).get("expert", {}), **status}}
    db.commit()


def _expert_job(tenant: str, user: str, did: int, chat: expert.Chat, model: str) -> None:
    """Ask the expert about one document's open doubts and possible misses (SC-5.24), in the background.
    Proposals are written next to the facts as they come; no value, status or total is changed."""
    with SessionFactory() as db:
        d = db.scalar(select(Document).where(Document.id == did, Document.tenant_id == tenant))
        if d is None:
            return
        rows = db.scalars(
            select(FactRow).where(FactRow.document_id == did, FactRow.tenant_id == tenant)
        ).all()
        open_rows = {r.key: r for r in rows if r.status == "extracted"}
        facts = [
            Fact(key=r.key, kind=r.kind, field=r.field, label=r.label, value=r.value_current,
                 fee_code=r.fee_code, isin=r.isin, evidence=Evidence(**r.evidence),
                 review=FactReview(**r.extra["review"]) if (r.extra or {}).get("review") else None)
            for r in open_rows.values()
        ]  # fmt: skip
        result = ExtractionResult(
            profile=DocumentProfile.model_validate(d.profile),
            facts=facts,
            extractor_version=d.extractor_version,
        )
        # asked before: a doubt that already has a proposal, a miss that already became a candidate
        asked = {r.key for r in rows if r.key.startswith("expert:") or "expert" in (r.extra or {})}
        items = [
            i for i in expert.escalate(result) if i.fact_key not in asked and f"expert:{i.id}" not in asked
        ]
        _set_expert_status(db, d, status="running", done=0, total=len(items), model=model, error=None)
        try:
            data = Path(d.storage_path).read_bytes()
            pages = {p.number: p for p in read_pdf(data)}
            reread = expert.pixel_reader(data)
            counts: dict[str, int] = {}
            for n, item in enumerate(items, start=1):
                page = pages.get(item.page)
                if page is None or not page.lines:
                    continue
                prop = expert.ask(item, page, chat, model, reread)
                counts[prop.action] = counts.get(prop.action, 0) + 1
                if item.fact_key in open_rows:
                    r = open_rows[item.fact_key]
                    r.extra = {**(r.extra or {}), "expert": prop.model_dump()}
                elif prop.action == "new":  # a candidate fee, never in a total (fee_mention)
                    db.add(
                        FactRow(
                            tenant_id=tenant, document_id=did, key=f"expert:{item.id}", kind="fee_mention",
                            field="rate_pct" if prop.unit == "%" else "amount", label=item.label[:200],
                            value_extracted=prop.value, value_current=prop.value, currency=prop.currency,
                            fee_code=item.fee_code,
                            extra={"expert": prop.model_dump(),
                                   "review": {"status": "needs_review", "reasons": ["expert_proposal"]}},
                            evidence={"page": prop.page, "bbox": prop.bbox, "snippet": prop.quote,
                                      "engine": f"expert:{model}", "confidence": 0.5},
                        )
                    )  # fmt: skip
                _set_expert_status(db, d, done=n)
            _set_expert_status(db, d, status="done")
            detail = {"document_id": did, "model": model, "items": len(items), **counts}
            db.add(
                AuditEvent(
                    tenant_id=tenant,
                    prospect_id=d.prospect_id,
                    user=user,
                    action="document.expert",
                    detail=detail,
                )
            )
            db.commit()
        except Exception as exc:  # never leave it "running": that would refuse every later request
            db.rollback()
            _set_expert_status(db, d, status="failed", error=exc.__class__.__name__)


@app.post("/api/documents/{did}/expert", status_code=202)
def ask_expert(did: int, db: DB, c: C, tasks: BackgroundTasks) -> dict:
    """Escalate this document's doubtful values and possible misses to the expert agent (SC-5.24).
    Local model by default; a hosted one only with PCE_ALLOW_EXTERNAL_AI=true and name masking."""
    d = get_doc(db, c, did)
    if not d.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "the expert reads PDF pages only")
    if (d.profile or {}).get("expert", {}).get("status") in jobs.ACTIVE:
        raise HTTPException(409, "the expert is already working on this document")
    try:
        chat, model = expert.client()
    except expert.ExpertRefused as exc:
        raise HTTPException(409, str(exc)) from exc
    _set_expert_status(db, d, status="queued", done=0, total=0, model=model, error=None)
    audit(db, c, d.prospect_id, "document.expert_requested", document_id=d.id)
    db.commit()
    tasks.add_task(_expert_job, c.tenant, c.user, d.id, chat, model)
    return {"status": "queued", "model": model}


class AskIn(BaseModel):
    question: str
    document_ids: list[int] | None = None  # None: every PDF of the cost review


@app.post("/api/prospects/{pid}/ask")
def ask_documents(pid: int, body: AskIn, db: DB, c: C) -> dict:
    """Answer a question from this cost review's own documents, citing page and box, or say they do not
    answer it (SC-16.5). Search is local; a writing model is optional and local unless policy allows."""
    p = get_prospect(db, c, pid)
    q = select(Document).where(Document.tenant_id == c.tenant, Document.prospect_id == p.id)
    if body.document_ids is not None:
        q = q.where(Document.id.in_(body.document_ids))
    docs = list(db.scalars(q.order_by(Document.id)))
    readable = [d for d in docs if d.storage_path and d.storage_path.lower().endswith(".pdf")]
    try:
        items = [
            x
            for d in readable
            for x in qa_index.document_passages(d.id, d.filename, d.sha256, d.storage_path)
        ]
        res = qa.ask(body.question, items, qa.writer())
    except qa.BadQuestion as exc:
        raise HTTPException(422, str(exc)) from exc
    except providers.ProviderRefused as exc:
        raise HTTPException(409, str(exc)) from exc
    # the question can name people: the log keeps its length and the outcome, never its text
    audit(
        db,
        c,
        p.id,
        "documents.asked",
        question_chars=len(body.question),
        status=res.status,
        citations=len(res.citations),
        model=res.model,
    )
    db.commit()
    skipped = [d.filename for d in docs if d not in readable]
    return {**res.model_dump(), "searched": len(readable), "not_searchable": skipped}


@app.get("/api/facts/{fid}/history")
def fact_history(fid: int, db: DB, c: C) -> list[dict]:
    f = db.scalar(select(FactRow).where(FactRow.id == fid, FactRow.tenant_id == c.tenant))
    if not f:
        raise HTTPException(404, "fact not found")
    get_doc(db, c, f.document_id)
    rows = db.scalars(
        select(Review).where(Review.fact_id == fid, Review.tenant_id == c.tenant).order_by(Review.id)
    )
    return [
        {
            "action": r.action,
            "old": r.old_value,
            "new": r.new_value,
            "reason": r.reason,
            "user": r.user,
            "at": r.at,
        }
        for r in rows
    ]


@app.get("/api/prospects/{pid}/analysis")
def analysis(pid: int, db: DB, c: C) -> dict:
    p = get_prospect(db, c, pid)
    viewed(db, c.tenant, c.user, "client.viewed", p.id)
    return client_safe(compute(db, c, p))  # internal economics only via /internal with an authorised role


def _sees_internal(role: str) -> bool:
    """Firm servicing cost, onboarding cost and minimum margin."""
    return permissions.can(role, "internal.read")


def client_safe(r: dict) -> dict:
    """Drop internal economics: the computed margin and the firm's cost and minimum-margin inputs."""
    r.pop("internal", None)
    if "proposal_inputs" in r:  # copy: the inputs may be shared with the stored proposal
        r["proposal_inputs"] = {k: v for k, v in r["proposal_inputs"].items() if k != "internal"}
    return r


@app.get("/api/prospects/{pid}/internal")
def internal(pid: int, db: DB, c: C) -> dict:
    if not _sees_internal(c.role):
        raise HTTPException(403, "internal economics are restricted to senior and relationship-manager roles")
    p = get_prospect(db, c, pid)
    r = compute(db, c, p)
    audit(db, c, p.id, "internal.viewed")
    db.commit()
    return {
        "internal": r["internal"],
        "same_holdings": r["scenarios"]["same_holdings"]["comparison"],
        "current_complete": r["current"]["is_complete"],
        "requests": r["requests"],
        "proposal_inputs": r["proposal_inputs"],
        "synthetic": r["synthetic"],
    }


@app.get("/api/prospects/{pid}/proposal")
def get_proposal(pid: int, db: DB, c: C) -> dict:
    p = get_prospect(db, c, pid)
    versions = db.scalars(
        select(ProposalVersion)
        .where(ProposalVersion.prospect_id == p.id, ProposalVersion.tenant_id == c.tenant)
        .order_by(ProposalVersion.id.desc())
    )
    cfg = p.proposal or spec.PROPOSAL_DEFAULTS
    if not _sees_internal(c.role):
        cfg = {k: v for k, v in cfg.items() if k != "internal"}
    return {
        "config": cfg,
        "example_inputs": [] if p.synthetic else settings.example_inputs(cfg),
        "history": [
            {"version": v.version, "user": v.user, "at": v.at, "summary": v.summary} for v in versions
        ],
    }


@app.put("/api/prospects/{pid}/proposal")
def put_proposal(pid: int, body: dict, db: DB, c: C) -> dict:
    p = get_prospect(db, c, pid)
    stored = p.proposal or spec.PROPOSAL_DEFAULTS
    # The compare screen saves the whole config. An analyst's copy must not change firm inputs;
    # dropping the key keeps the stored block instead of answering 403 and blocking the save.
    updates = body if _sees_internal(c.role) else {k: v for k, v in body.items() if k != "internal"}
    cfg = {**stored, **updates}
    try:  # validate by running the calculation before saving
        for u, r in cfg["eam_tiers"]:
            D(r)
            if u not in (None, ""):
                D(u)
        for k in (
            "custody_bps",
            "custody_min",
            "brokerage_bps",
            "fx_bps",
            "annual_turnover_chf",
            "fx_notional_chf",
            "vat_pct",
        ):
            if D(cfg[k]) < 0:
                raise ValueError(k)
        for k in ("servicing_cost", "onboarding_cost", "min_margin_pct"):
            D(cfg["internal"][k])
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(422, f"invalid proposal input: {exc}") from exc
    p.proposal = cfg
    db.flush()
    r = compute(db, c, p)
    n = len(db.scalars(select(ProposalVersion.id).where(ProposalVersion.prospect_id == p.id)).all()) + 1
    same = r["scenarios"]["same_holdings"]["comparison"]
    db.add(
        ProposalVersion(
            tenant_id=c.tenant,
            prospect_id=p.id,
            version=n,
            config=cfg,
            user=c.user,
            summary={
                "proposal_known": same["proposal_known"],
                "annual_saving": same["annual_saving"],
                "bound": same["bound"],
            },
        )
    )
    audit(db, c, p.id, "proposal.saved", version=n)
    db.commit()
    return {"version": n}


class RequestPatch(BaseModel):
    status: str = Field(pattern="^(open|sent|waived)$")


@app.patch("/api/prospects/{pid}/requests/{key:path}")
def patch_request(pid: int, key: str, body: RequestPatch, db: DB, c: C) -> dict:
    p = get_prospect(db, c, pid)
    row = db.scalar(
        select(RequestState).where(
            RequestState.prospect_id == p.id, RequestState.tenant_id == c.tenant, RequestState.key == key
        )
    )
    if row:
        row.status, row.updated_at = body.status, now()  # "sent on" reads this date (SC-8.33)
    else:
        db.add(RequestState(tenant_id=c.tenant, prospect_id=p.id, key=key, status=body.status))
    audit(db, c, p.id, "request.status", key=key, status=body.status)
    db.commit()
    return {"ok": True}


class LetterRequest(BaseModel):
    institution: str = Field(min_length=1, max_length=200)
    lang: Literal["en", "it"] = "en"
    keys: list[str] = Field(min_length=1, max_length=30)
    # The request texts as the analyst sees them (translated by the UI): the letter prints them as given.
    items: list[str] = Field(min_length=1, max_length=30)


@app.post("/api/prospects/{pid}/requests/letter.pdf")
def request_letter(pid: int, body: LetterRequest, db: DB, c: C) -> Response:
    """One bank's request letter. Downloading it marks that bank's listed requests as sent today."""
    p = get_prospect(db, c, pid)
    if any(len(i) > 600 for i in body.items):
        raise HTTPException(422, "a request item is longer than 600 characters")
    pdf = doc_requests.letter_pdf(body.institution, p.label, body.items, body.lang)
    for key in body.keys:
        row = db.scalar(
            select(RequestState).where(
                RequestState.prospect_id == p.id, RequestState.tenant_id == c.tenant, RequestState.key == key
            )
        )
        if row is None:
            db.add(RequestState(tenant_id=c.tenant, prospect_id=p.id, key=key, status="sent"))
        elif row.status == "open":
            row.status, row.updated_at = "sent", now()
    audit(db, c, p.id, "request.letter", institution=body.institution, items=len(body.items), lang=body.lang)
    db.commit()
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="request-letter.pdf"'},
    )


def preparers(db: Session, c: Ctx, p: Prospect) -> set[str]:
    """People who uploaded a document or reviewed a value of this prospect."""
    up = db.scalars(
        select(Document.uploaded_by).where(Document.prospect_id == p.id, Document.tenant_id == c.tenant)
    ).all()
    rev = db.scalars(
        select(Review.user)
        .join(FactRow, FactRow.id == Review.fact_id)
        .join(Document, Document.id == FactRow.document_id)
        .where(Document.prospect_id == p.id, Review.tenant_id == c.tenant)
    ).all()
    return {u for u in (*up, *rev) if u}


@app.post("/api/prospects/{pid}/approve")
def approve(pid: int, body: score_review.DecisionIn, db: DB, c: C) -> dict:
    """Approve the score and figures for client use, or send them back with a reason (SC-8.58)."""
    if not permissions.can(c.role, "report.approve"):
        raise HTTPException(403, "only a senior reviewer can approve a client report")
    p = get_prospect(db, c, pid)
    # Four-eyes: whoever prepared a review does not approve it. A firm setting (SC-11.17); PCE_FOUR_EYES=0
    # only changes the default, for a one-person demo.
    approving = body.decision == "approved"
    if approving and settings.load(db, c.tenant).four_eyes and c.user in preparers(db, c, p):
        raise HTTPException(
            403, "a second person must approve: you uploaded documents or corrected values in this review"
        )
    r = compute(db, c, p)
    score_review.decide(db, c, p.id, r, body)
    if approving:
        # What was approved stays: a later change of the firm's default sections does not reach this review.
        own = report_options.ReviewReport(sections=r["report"]["sections"], note=r["report"]["note"])
        report_options.save(db, c.tenant, p.id, c.user, own)
    db.commit()
    return {"ok": True}


@app.get("/api/settings")
def get_settings(db: DB, c: C) -> settings.Settings:
    return settings.load(db, c.tenant)


@app.get("/api/settings/status")
def get_system_status(db: DB) -> system_status.Status:
    """How this server is set up. Senior or admin only (permission ``settings.edit``, in the middleware)."""
    return system_status.report(readiness(), monitor.numbers(db))


@app.put("/api/settings")
def put_settings(body: settings.Settings, db: DB, c: C) -> settings.Settings:
    """Senior or admin only (permission ``settings.edit``, enforced by the middleware)."""
    out = settings.save(db, c.tenant, c.user, body)
    db.commit()
    return out


@app.delete("/api/prospects/{pid}")
def erase_prospect(
    pid: int,
    db: DB,
    c: C,
    confirm: str,
    reason: erasure.Reason,
    erase_contact: bool = False,
) -> dict:
    """Erase a prospect and everything derived from it (SC-11.11). ``confirm`` must repeat its code."""
    if not permissions.can(c.role, "data.erase"):
        raise HTTPException(403, "only a senior reviewer can erase a cost review")
    p = get_prospect(db, c, pid)
    if confirm != p.code:
        raise HTTPException(400, "type the cost review's code to confirm")
    for did in db.scalars(select(Document.id).where(Document.prospect_id == p.id)):
        hybrid.forget(did)  # no searchable copy of an erased document stays in memory
    return erasure.erase_prospect(db, c.tenant, p.id, c.user, reason, erase_contact)


@app.delete("/api/documents/{did}")
def erase_document(did: int, db: DB, c: C, reason: erasure.Reason) -> dict:
    """Erase one document with its file, values and log entries (SC-11.25). Seniors, by the middleware."""
    d = get_doc(db, c, did)
    p = get_prospect(db, c, d.prospect_id)
    hybrid.forget(did)
    counts = erasure.erase_document(db, c.tenant, did, c.user, reason)
    refresh_book(db, c, p)
    db.commit()
    return counts


@app.get("/api/prospects/{pid}/team")
def get_team(pid: int, db: DB, c: C) -> dict:
    return access.team(db, c.tenant, get_prospect(db, c, pid).id)


@app.put("/api/prospects/{pid}/team")
def put_team(pid: int, body: access.Team, db: DB, c: C) -> dict:
    """Who may open this client (SC-11.42). Seniors, by the middleware."""
    out = access.set_team(db, c, get_prospect(db, c, pid).id, body.usernames)
    db.commit()
    return out


@app.get("/api/prospects/{pid}/export")
def export_client(pid: int, db: DB, c: C) -> Response:
    """Everything the firm holds on this client, as one ZIP (SC-11.25). Seniors, by the middleware."""
    p = get_prospect(db, c, pid)
    r = client_safe(compute(db, c, p))
    data, files = subject_export.build(db, p, r)
    audit(db, c, p.id, "client.exported", files=files)
    db.commit()
    safe_code = re.sub(r"[^A-Za-z0-9_-]", "", p.code)
    return Response(
        data,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="client-data-{safe_code}.zip"',
            "Cache-Control": "private, no-store",
        },
    )


@app.get("/api/prospects/{pid}/audit")
def audit_log(pid: int, db: DB, c: C) -> list[dict]:
    p = get_prospect(db, c, pid)
    rows = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.prospect_id == p.id, AuditEvent.tenant_id == c.tenant)
        .order_by(AuditEvent.id.desc())
        .limit(300)
    )
    return [{"at": a.at, "user": a.user, "action": a.action, "detail": a.detail} for a in rows]


@app.put("/api/prospects/{pid}/report-options")
def put_report_options(pid: int, body: report_options.ReviewReport, db: DB, c: C) -> dict:
    """This review's own sections and note. ``sections`` null goes back to the firm's choice (SC-8.45)."""
    p = get_prospect(db, c, pid)
    report_options.save(db, c.tenant, p.id, c.user, body)
    audit(db, c, p.id, "report.options", sections=body.sections and body.sections.model_dump())
    db.commit()
    return report_options.effective(body, settings.load(db, c.tenant).report)


@app.get("/api/prospects/{pid}/report.pdf")
def report_pdf(pid: int, db: DB, c: C, lang: Literal["en", "it"] = "en", preview: bool = False) -> Response:
    from .report import render_client_report

    p = get_prospect(db, c, pid)
    r = client_safe(
        compute(db, c, p)
    )  # defence in depth: the client report never receives internal economics
    pdf = render_client_report(r, lang, settings.load(db, c.tenant).report)
    safe_code = re.sub(r"[^A-Za-z0-9_-]", "", p.code)  # the code is user input; keep the header clean
    audit(
        db,
        c,
        p.id,
        "report.previewed" if preview else "report.downloaded",
        snapshot=r["snapshot_hash"][:12],
        approved=bool(r["approval"] and r["approval"]["valid"]),
    )
    db.commit()
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="cost-review-{safe_code}-{lang}.pdf"'},
    )
