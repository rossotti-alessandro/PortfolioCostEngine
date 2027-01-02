"""Missing-document requests after they are asked for: what has arrived, and one letter per bank.

Requests are recomputed from the evidence on every analysis, so a document that fills the gap already
removes its request. This module covers what recomputing cannot show: a matching document arrived but the
gap is still open (wrong share class, unreadable page), and the letter the client sends to each bank.
"""

from __future__ import annotations

import io
from datetime import UTC, date, datetime
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

from .analysis import inst_key

# Request document type -> uploaded document types that can answer it.
ANSWERS = {
    "annual_cost_report": {"cost_report", "cash_statement"},
    "custody_tariff": {"tariff"},
    "portfolio_statement": {"portfolio_statement"},
    "kid_priips": {"kid"},
    "sp_termsheet": {"termsheet", "kid"},
}
# These name one product: matched by the ISIN in the request key, never by bank.
BY_ISIN = {"kid_priips", "sp_termsheet"}


def received(request: dict, documents: list[dict], isins_by_doc: dict[int, set[str]]) -> list[dict]:
    """Documents of an answering type for the same bank (or the same ISIN) as the request.

    documents: {id, filename, doc_type, institution}. A request still listed with a received document means
    the document did not fill the gap: the analyst should open it.
    """
    types = ANSWERS.get(request["document_type"], set())
    if request["document_type"] in BY_ISIN:
        isin = request["key"].split(":", 1)[1]
        hit = [d for d in documents if d["doc_type"] in types and isin in isins_by_doc.get(d["id"], set())]
    else:
        bank = inst_key(request.get("institution"))
        hit = [d for d in documents if d["doc_type"] in types and inst_key(d.get("institution")) == bank]
    return [{"document_id": d["id"], "filename": d["filename"]} for d in hit]


TEXT = {
    "en": {
        "subject": "Request for documents: {label}",
        "opening": "Dear Sir or Madam,",
        "body": "As the account holder, I ask you to send me the following documents for my account "
        "no.\u00a0______________________:",
        "close": "Thank you for sending them to me, or to the adviser I have authorised, within 30 days.",
        "regards": "Kind regards,",
        "sign": "Signature: ______________________________",
    },
    "it": {
        "subject": "Richiesta di documenti: {label}",
        "opening": "Gentili Signore e Signori,",
        "body": "in qualità di titolare del conto, vi chiedo di inviarmi i seguenti documenti "
        "relativi al conto n.\u00a0______________________:",
        "close": "Vi prego di inviarli a me, o al consulente da me autorizzato, entro 30 giorni. "
        "Vi ringrazio.",
        "regards": "Cordiali saluti,",
        "sign": "Firma: ______________________________",
    },
}


def letter_pdf(bank: str, label: str, items: list[str], lang: str = "en", today: date | None = None) -> bytes:
    """One A4 request letter from the account holder to one bank. Items arrive as the analyst sees them."""
    tx = TEXT[lang]
    base = ParagraphStyle("b", fontName="Helvetica", fontSize=10.5, leading=15)
    bold = ParagraphStyle("h", parent=base, fontName="Helvetica-Bold")

    def p(text: str, style: ParagraphStyle = base) -> Paragraph:
        return Paragraph(escape(text), style)

    story = [
        p(f"{today or datetime.now(UTC).date():%d.%m.%Y}"),
        Spacer(1, 18),
        p(bank, bold),
        Spacer(1, 18),
        p(tx["subject"].format(label=label), bold),
        Spacer(1, 12),
        p(tx["opening"]),
        Spacer(1, 6),
        p(tx["body"]),
        Spacer(1, 6),
        ListFlowable(
            [ListItem(p(i), leftIndent=18) for i in items],
            bulletType="1",
            leftIndent=18,
            bulletFontSize=base.fontSize,
            bulletFormat="%s.",
        ),
        Spacer(1, 10),
        p(tx["close"]),
        Spacer(1, 18),
        p(tx["regards"]),
        Spacer(1, 36),
        p(label),
        Spacer(1, 18),
        p(tx["sign"]),
    ]
    buf = io.BytesIO()
    SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=64,
        rightMargin=64,
        topMargin=72,
        bottomMargin=64,
        title=tx["subject"].format(label=label),
        invariant=1,
    ).build(story)
    return buf.getvalue()
