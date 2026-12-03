"""Swiss e-tax statement (eCH-0196): the XML a bank attaches to its tax statement PDF (SC-7.28).

The standard (eCH-0196 v2.2, SOURCE_REGISTER SRC-ECH-0196) puts the whole statement in an XML that is
printed as PDF417 barcodes and, as the standard recommends, attached to the PDF as an embedded file. Only
the attached XML is read here; barcode-only statements need a barcode reader (follow-up).

Withholding tax, per security payment with a foreign tax credit:
- ``lumpSumTaxCreditAmount``: foreign tax withheld, in CHF = part reclaimable abroad + part creditable in
  Switzerland (``nonRecoverableTaxAmount``, claimed with form DA-1). The part reclaimable abroad is lost
  unless someone files the foreign refund claim.
- Expense type 17 "Abgezogene Quellensteuer": tax neither creditable nor reclaimable, lost for sure.
- Swiss withholding tax (``withHoldingTaxClaim``) comes back through the tax return: not a cost, not read.

Only the institution, the period, ISINs and amounts are read: never the client's name, number or TIN.
"""

from __future__ import annotations

import io
import logging
from decimal import Decimal, InvalidOperation
from xml.etree.ElementTree import Element

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import ParseError, fromstring
from pypdf import PdfReader

from ..finance.isin import is_valid_isin
from .models import DocType, DocumentProfile, Evidence, ExtractionResult, Fact

log = logging.getLogger(__name__)

NS = "http://www.ech.ch/xmlns/eCH-0196/2"
SHEET = "eCH-0196 XML"
LOST_EXPENSE_TYPE = "17"  # Abgezogene Quellensteuer: neither creditable nor reclaimable
MAX_XML_BYTES = 20 * 1024 * 1024


def _tag(el: Element) -> str:
    return el.tag.rsplit("}", 1)[-1]


def _dec(v: str | None) -> Decimal | None:
    try:
        return Decimal(v) if v not in (None, "") else None
    except InvalidOperation:
        return None


def embedded_xml(data: bytes) -> bytes | None:
    """The eCH-0196 XML attached to the PDF, or None (no attachment, unreadable PDF, other XML)."""
    try:
        attachments = PdfReader(io.BytesIO(data)).attachments
    except Exception as exc:  # a broken PDF is the normal reader's problem, not ours
        log.info("tax statement: attachments unreadable (%s)", type(exc).__name__)
        return None
    for name, blobs in attachments.items():
        if not name.lower().endswith(".xml"):
            continue
        for blob in blobs:
            if len(blob) <= MAX_XML_BYTES and NS.encode() in blob[:4096]:
                return blob
    return None


def _ev(cell: str, snippet: str) -> Evidence:
    return Evidence(sheet=SHEET, cell=cell, snippet=snippet, engine="ech0196")


def parse(xml: bytes) -> ExtractionResult | None:
    """Facts from an eCH-0196 XML; None if it is not one or cannot be parsed safely."""
    try:
        root = fromstring(xml, forbid_dtd=True)
    except (ParseError, DefusedXmlException, ValueError) as exc:
        log.warning("tax statement: XML rejected (%s)", type(exc).__name__)
        return None
    if _tag(root) != "taxStatement" or not root.tag.startswith("{" + NS):
        return None
    inst = root.find(f"{{{NS}}}institution")
    prof = DocumentProfile(
        doc_type=DocType.TAX_STATEMENT,
        type_score=1.0,
        institution=inst.get("name") if inst is not None else None,
        jurisdiction=root.get("country") or "CH",
        as_of=root.get("periodTo"),
        period_start=root.get("periodFrom"),
        period_end=root.get("periodTo"),
        currency="CHF",
        engines=["ech0196"],
    )
    facts: list[Fact] = []
    for i, sec in enumerate(root.iter(f"{{{NS}}}security"), 1):
        isin = sec.get("isin") if is_valid_isin(sec.get("isin") or "") else None
        for j, pay in enumerate(sec.findall(f"{{{NS}}}payment"), 1):
            credit = _dec(pay.get("lumpSumTaxCreditAmount"))
            if credit is None:
                continue
            kept = _dec(pay.get("nonRecoverableTaxAmount")) or Decimal(0)
            cell = f"security[{i}]/payment[{j}]"
            facts.append(
                Fact(
                    key=f"tax:abroad:{i}:{j}",
                    kind="tax",
                    field="wht_reclaimable_abroad",
                    label=f"Foreign withholding tax reclaimable abroad, {sec.get('securityName') or isin}",
                    value=str(max(credit - kept, Decimal(0))),
                    currency="CHF",
                    isin=isin,
                    fee_code="WHT_UNRECLAIMED",
                    measurement="observed",
                    extra={
                        "payment_date": pay.get("paymentDate"),
                        "country": sec.get("country"),
                        "credit_pct": pay.get("lumpSumTaxCreditPercent"),
                        "creditable_ch_pct": pay.get("nonRecoverableTaxPercent"),
                    },
                    evidence=_ev(cell, f"lumpSumTaxCreditAmount={credit} nonRecoverableTaxAmount={kept}"),
                )
            )
    for k, exp in enumerate(root.iter(f"{{{NS}}}expense"), 1):
        amount = _dec(exp.get("expenses"))
        if exp.get("expenseType") != LOST_EXPENSE_TYPE or amount is None:
            continue
        facts.append(
            Fact(
                key=f"tax:lost:{k}",
                kind="tax",
                field="wht_lost",
                label=exp.get("name") or "Foreign withholding tax not creditable or reclaimable",
                value=str(amount),
                currency="CHF",
                fee_code="WHT_UNRECLAIMED",
                measurement="observed",
                evidence=_ev(f"expense[{k}]", f"expenseType=17 expenses={amount}"),
            )
        )
    return ExtractionResult(profile=prof, facts=facts, extractor_version="ech0196-1")
