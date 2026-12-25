"""Client-facing PDF report. Receives the analysis WITHOUT internal economics and
renders only computed, source-linked figures, with their evidence status and caveats.

Laid out with reportlab platypus so long names and sources wrap instead of being cut, and tables
continue on the next page. English and Italian; Italian first for Lugano prospects."""

from __future__ import annotations

import csv
import io
import re
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from functools import cache
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib.colors import Color, HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from .analysis import EXCLUDED_FROM_COMPARISON
from .pii import hide_bank_numbers
from .report_options import ReportOptions, Sections, bank_rows, logo_bytes, product_rows

# docs/design/DESIGN_SYSTEM.md tokens: primary, accent, text-muted, border, warning
NAVY = HexColor("#0F2A4A")
TEAL = HexColor("#0F766E")
GREY = HexColor("#5B6676")
LINE = HexColor("#DEDAD1")
AMBER = HexColor("#B45309")
PAPER = HexColor("#F7F5F0")
# Chart pair, checked for colour-blind separation and 3 to 1 contrast on white
BAR_TODAY = HexColor("#2F5D9B")
BAR_PROPOSAL = HexColor("#0F9D8A")
PRODUCT_NAME = "FeeLens"
W, H = A4
M = 40  # page margin
# Every ledger layer (finance.ledger.Layer), so the rows always add up to the total (SC-7.15).
# A row is printed only when it holds money or an unknown.
LAYER_NAMES = {
    "L1": "Management / advisory",
    "L2": "Custody & account",
    "L3": "Trading & FX",
    "L4": "Funds & ETFs (embedded)",
    "L5": "Structured products (embedded)",
    "L6": "Implicit execution costs",
    "L7": "Insurance wrapper",
    "L8": "Financing",
    "L9": "Taxes on fees & trades",
    "L10": "One-off & switching",
    "other": "Other",
}
BOUND_WORDS = {"point": "", "at_least": "at least", "at_most": "at most", "indeterminate": "known costs only"}
STATUS = {
    "observed": "Observed",
    "contractual": "Contract",
    "public_tariff": "Public list price",
    "estimated": "Estimated",
    "unknown": "Not determined",
}

HIDDEN_NONE = (
    "Hidden costs, not in the total: none could be estimated from these documents; {n} not estimated "
    "(interest missed on cash, currency exchange, spreads, structured products without a KID)"
)

GLOSSARY = {
    "All-in cost": "Everything paid in a year: the bank's fees, the costs inside the funds and taxes.",
    "bps": "Basis points. 100 bps are 1% of the assets.",
    "Fund costs (TER/OCF)": "Annual costs a fund takes out of its own assets. They never appear on a bank "
    "invoice.",
    "KID": "Key Information Document: the official sheet that states a product's costs.",
    "Like for like": "Same holdings, same trading volume; only the service and its price change.",
    "Hidden costs": "Costs that sit inside a price or a rate and are not listed as a fee, such as a "
    "mark-up on the exchange rate.",
}

IT = {
    "at least {amount}": "almeno {amount}",
    "not in CHF": "non in CHF",
    "A note from {firm}": "Una nota di {firm}",
    "Annual cost by layer": "Costo annuo per livello",
    "Cost at each bank": "Costo presso ogni banca",
    "Bank": "Banca",
    "Assets": "Patrimonio",
    "Not tied to one bank": "Non legato a una sola banca",
    "Known annual cost": "Costo annuo noto",
    "bps of assets": "bps sul patrimonio",
    "What each fund and product costs": "Quanto costa ogni fondo e prodotto",
    "Fund or product": "Fondo o prodotto",
    "Value": "Valore",
    "Annual cost": "Costo annuo",
    "% a year": "% annuo",
    "These costs are taken inside the product. They are part of the total above and are not billed by the "
    "bank.": "Questi costi sono prelevati all'interno del prodotto. Fanno parte del totale indicato sopra e "
    "non sono fatturati dalla banca.",
    "Hidden costs, item by item": "Costi nascosti, voce per voce",
    "Annual range": "Intervallo annuo",
    "Document that would settle it": "Documento che lo chiarirebbe",
    "not estimated": "non stimato",
    "{low} to {high}": "da {low} a {high}",
    "If some funds were replaced": "Se alcuni fondi venissero sostituiti",
    "Held today": "Oggi in portafoglio",
    "Possible replacement": "Possibile sostituto",
    "Today, % a year": "Oggi, % annuo",
    "Then, % a year": "Dopo, % annuo",
    "Switching costs {amount}.": "Costi di trasferimento {amount}.",
    "Words used in this report": "Termini usati in questo rapporto",
    "Important information": "Informazioni importanti",
    "Your contact": "Contatto",
    "The source of every figure is available on request.": "La fonte di ogni cifra è disponibile su "
    "richiesta.",
    "The proposal changes the instruments. The difference mixes fee effects with changes in product, "
    "risk and "
    "possibly tax; it is not a like-for-like fee saving.": "La proposta cambia gli strumenti. La differenza "
    "unisce l'effetto delle commissioni e quello di cambiamenti di prodotto, di rischio ed eventualmente di "
    "imposte; non è un risparmio di commissioni a parità di condizioni.",
    "All-in cost": "Costo tutto compreso",
    "Everything paid in a year: the bank's fees, the costs inside the funds and taxes.": "Tutto "
    "ciò che si paga in un anno: le commissioni della banca, i costi interni ai fondi e le imposte.",
    "Basis points. 100 bps are 1% of the assets.": "Punti base. 100 bps sono l'1% del patrimonio.",
    "Fund costs (TER/OCF)": "Costi dei fondi (TER/OCF)",
    "Annual costs a fund takes out of its own assets. They never appear on a bank invoice.": "Costi annui "
    "che un fondo preleva dal proprio patrimonio. Non compaiono mai su una fattura della banca.",
    "Key Information Document: the official sheet that states a product's costs.": "Documento contenente le "
    "informazioni chiave: la scheda ufficiale che indica i costi di un prodotto.",
    "Like for like": "A parità di condizioni",
    "Same holdings, same trading volume; only the service and its price change.": "Stesse posizioni, stesso "
    "volume di operazioni; cambiano solo il servizio e il suo prezzo.",
    "Hidden costs": "Costi nascosti",
    "Costs that sit inside a price or a rate and are not listed as a fee, such as a mark-up on the exchange "
    "rate.": "Costi contenuti in un prezzo o in un tasso e non indicati come commissione, ad esempio il "
    "ricarico sui cambi.",
    "Mark-up on currency exchanges": "Ricarico sui cambi",
    "Swiss stamp duty on trades": "Tassa di bollo federale sulle operazioni",
    "Spreads and dealer mark-ups on trades": "Spread e ricarichi sulle operazioni",
    "Transaction taxes (stamp duty, FTT)": "Imposte sulle transazioni (bollo, FTT)",
    "Structured product costs (no KID)": "Costi dei prodotti strutturati (senza KID)",
    "Foreign withholding tax not reclaimed": "Ritenuta estera non recuperata",
    "Cash statements showing the interest credited": "Estratti conto con gli interessi accreditati",
    "FX confirmations, or a transaction list showing the rate applied": "Conferme di cambio o elenco "
    "transazioni con il cambio applicato",
    "Transaction list for the period": "Elenco delle transazioni del periodo",
    "The product's KID or termsheet": "Il KID o il termsheet del prodotto",
    "Tax statement showing foreign tax withheld and reclaimed": "Attestazione fiscale con le imposte "
    "estere trattenute e recuperate",
    "Transaction list or trade confirmations": "Elenco delle transazioni o conferme d'esecuzione",
    "Portfolio cost review": "Analisi dei costi del portafoglio",
    "Appendix – every number and its source": "Allegato – ogni cifra e la sua fonte",
    "DRAFT – not approved for client use": "BOZZA – non approvata per il cliente",
    "APPROVED by {user} on {date}": "APPROVATA da {user} il {date}",
    "Page {n}": "Pagina {n}",
    "This review compares costs on the basis of the documents provided. It is not investment, tax or "
    "legal advice. Costs not determined are shown as such, never as zero.": "Questa "
    "analisi confronta i costi "
    "sulla base dei documenti forniti. Non è una consulenza in materia di investimenti, fiscale o legale. "
    "I costi non determinati sono indicati come tali, mai come zero.",
    "All names and figures are synthetic.": "Tutti i nomi e le cifre sono fittizi.",
    "calculation": "calcolo",
    "Assets reviewed": "Patrimonio analizzato",
    "Banks: {n}": "Banche: {n}",
    "Current known annual cost": "Costo annuo noto oggi",
    "Current annual cost, all-in": "Costo annuo oggi, tutto compreso",
    "Like-for-like: {cur} today, {prop} with {firm}. Left out of this comparison "
    "because they apply with either offer: {fees} ({out}).": "A parità di condizioni: {cur} oggi, {prop} con "
    "{firm}. Esclusi dal confronto perché si applicano con entrambe le offerte: {fees} ({out}).",
    "like for like": "a parità di condizioni",
    "incomplete": "incompleto",
    "With {firm}, same holdings": "Con {firm}, stesse posizioni",
    "Annual saving": "Risparmio annuo",
    "Proposal costs more per year": "La proposta costa di più all'anno",
    "first year {amount}, five years {five}, after switching costs": (
        "primo anno {amount}, cinque anni {five}, dopo i costi di trasferimento"
    ),
    "Five years: the same assets, prices and trading every year.": (
        "Cinque anni: stesso patrimonio, stessi prezzi e stessa operatività ogni anno."
    ),
    "at least": "almeno",
    "at most": "al massimo",
    "known costs only": "solo costi noti",
    "What these figures rest on": "Su cosa si basano queste cifre",
    "{facts} values read from {docs} documents · {checked} checked by a person · {open} points still to "
    "review.": "{facts} valori letti da {docs} documenti · {checked} verificati da una persona · {open} "
    "punti ancora da verificare.",
    "Values not yet checked by a person are read automatically from the documents and shown with their "
    "page in the appendix.": "I valori non ancora verificati da una persona sono letti automaticamente dai "
    "documenti e indicati con la loro pagina nell'allegato.",
    "Annual cost by layer (like-for-like, same holdings)": "Costo annuo per livello (a parità di posizioni)",
    "Layer": "Livello",
    "Today": "Oggi",
    "Difference": "Differenza",
    "Total known": "Totale noto",
    "* leaves out costs that could not be quantified from the documents provided (see below).": "* esclude "
    "i costi che non è stato possibile quantificare dai documenti forniti (vedi sotto).",
    "printed for {days} days, scaled to a year": "indicato per {days} giorni, riportato a un anno",
    "not in the comparison": "escluso dal confronto",
    "Swiss stamp duty is a tax that applies at any Swiss bank; excluded from the like-for-like "
    "comparison.": "La tassa di bollo federale è un'imposta dovuta presso qualsiasi banca svizzera; esclusa "
    "dal confronto a parità di condizioni.",
    "Excluded from comparison: {label} {amount} – "
    "{reason}": "Escluso dal confronto: {label} {amount} – {reason}",
    "What we could not verify yet": "Cosa non abbiamo ancora potuto verificare",
    "All material cost categories are documented.": "Tutte le categorie di costo rilevanti sono documentate.",
    "not determined – not counted as zero": "non determinato – non contato come zero",
    "Documents that would complete the review": "Documenti che completerebbero l'analisi",
    "Assumptions": "Ipotesi",
    "Fund costs = current value of the holding × ongoing and transaction cost rates from each fund's "
    "dated KID.": "Costi dei fondi = valore attuale della posizione × percentuali dei costi correnti e di "
    "transazione indicate nel KID datato di ciascun fondo.",
    "Trading volume assumed equal for both scenarios: turnover {turnover}, FX volume {fx}.": "Volume di "
    "negoziazione ipotizzato uguale nei due scenari: titoli {turnover}, cambi {fx}.",
    "Switching costs {amount} (transfer fees); payback {payback}": "Costi di trasferimento {amount}; "
    "recupero {payback}",
    "{n} months.": "in {n} mesi.",
    "not reached.": "non raggiunto.",
    "Not valued in CHF": "Non valutato in CHF",
    "Client domicile {code}: Swiss VAT applied to proposed fees.": "Domicilio del cliente {code}: IVA "
    "svizzera applicata alle commissioni proposte.",
    "Client domicile {code}: Swiss VAT not applied to proposed fees.": "Domicilio del cliente {code}: IVA "
    "svizzera non applicata alle commissioni proposte.",
    "Some current costs are not determined; the true saving is likely higher than shown.": "Alcuni costi "
    "attuali non sono determinati; il risparmio reale è probabilmente superiore a quello indicato.",
    "Some proposal costs are not determined; the true saving may be lower than shown.": "Alcuni costi della "
    "proposta non sono determinati; il risparmio reale potrebbe essere inferiore a quello indicato.",
    "Both sides have costs not determined; the difference shown covers known costs only.": "Entrambi i lati "
    "hanno costi non determinati; la differenza indicata riguarda solo i costi noti.",
    "No annual saving on known costs: the proposal is not cheaper on this evidence.": "Nessun risparmio "
    "annuo sui costi noti: in base ai documenti forniti la proposta non costa meno.",
    "What cannot be claimed": "Cosa non si può affermare",
    "No CHF total: no exchange rate into CHF is printed on the documents. "
    "Assets are not shown as zero, and no saving is claimed.": "Nessun totale in CHF: nei documenti non è "
    "stampato un cambio verso il CHF. Il patrimonio non è mostrato come zero "
    "e non è indicato alcun risparmio.",
    "No saving is claimed: no current cost is known. Costs not determined are not treated as zero.": "Nessun "
    "risparmio è indicato: nessun costo attuale è noto. I costi non determinati non sono trattati come zero.",
    "Holdings read: {n}. Their market values stay in the statement currency; none is shown as assets in "
    "CHF.": "Posizioni lette: {n}. I valori di mercato restano nella valuta dell'estratto patrimoniale; "
    "nessuno è indicato come patrimonio in CHF.",
    "Cost item": "Voce di costo",
    "Status": "Stato",
    "Source": "Fonte",
    "CHF / year": "CHF / anno",
    "not determined": "non determinato",
    "Costs are not calculated yet": "I costi non sono ancora stati calcolati",
    "No statement of assets was provided. Without the holdings no cost can be put in proportion to "
    "assets, so no total is shown (not zero).": "Non è stato fornito alcun estratto patrimoniale. Senza le "
    "posizioni nessun costo può essere rapportato al patrimonio, quindi non viene mostrato alcun totale "
    "(non zero).",
    "Management / advisory": "Gestione / consulenza",
    "Custody & account": "Custodia e conto",
    "Trading & FX": "Negoziazione e cambi",
    "Funds & ETFs (embedded)": "Fondi ed ETF (costi interni)",
    "Structured products (embedded)": "Prodotti strutturati (nel prezzo)",
    "Implicit execution costs": "Costi impliciti di esecuzione",
    "Insurance wrapper": "Polizza assicurativa",
    "Financing": "Finanziamento",
    "Taxes on fees & trades": "Imposte su commissioni e operazioni",
    "One-off & switching": "Costi una tantum e di trasferimento",
    "Other": "Altro",
    "Paid once, not in the annual total: {amount}": "Pagato una volta, escluso dal totale annuo: {amount}",
    "Hidden costs, not in the total: {low} to {high} a year (interest missed on cash, currency "
    "exchange, stamp duty, spreads and structured products without a KID where the documents allow; {n} "
    "other hidden costs not "
    "estimated)": "Costi nascosti, esclusi dal totale: da {low} a {high} all'anno (rendimento mancato sulla "
    "liquidità, costi di cambio, tassa di bollo, spread e prodotti strutturati senza KID dove i documenti "
    "lo permettono; altri {n} costi nascosti non stimati)",
    HIDDEN_NONE: "Costi nascosti, esclusi dal totale: nessuno stimabile da questi documenti; {n} non stimati "
    "(mancato rendimento sulla liquidità, costi di cambio, spread, prodotti strutturati senza KID)",
    "Observed": "Osservato",
    "Contract": "Contratto",
    "Public list price": "Tariffa pubblica",
    "Estimated": "Stimato",
    "Not determined": "Non determinato",
}

# Sentences the engine builds around a name, as in SERVER_MESSAGES of frontend/src/lib/it.ts.
IT_PATTERNS = [
    (r"Interest missed on ([A-Z]{3}) cash", r"Mancato rendimento sulla liquidità in \1"),
    (r"KID for (.+)", r"KID per \1"),
    (
        r"Key Information Document \(PRIIPs KID or FinSA BIB\) for ISIN (\S+), exact share class, "
        r"current version",
        r"Documento contenente le informazioni chiave (KID PRIIPs o FIB LSerFi) per l'ISIN \1, classe di "
        r"quote esatta, versione attuale",
    ),
    (r"Product documentation for (.+)", r"Documentazione del prodotto per \1"),
    (r"(.+): annual cost report", r"\1: rendiconto annuale dei costi"),
    (
        r"Annual cost report \(ex-post costs and charges\) for the last 12 months, or all fee debit advices "
        r"for the same period, plus the mandate or advisory agreement",
        r"Rendiconto annuale dei costi (costi e oneri ex post) degli ultimi 12 mesi, o tutti gli avvisi di "
        r"addebito "
        r"delle commissioni dello stesso periodo, più il contratto di mandato o di consulenza",
    ),
    (
        r"(.+): price list of the Swiss booking entity",
        r"\1: tariffario dell'entità svizzera che contabilizza il conto",
    ),
    (
        r"Individual fee agreement or current price list issued by the (.+) entity "
        r"that books the account",
        r"Accordo commissionale individuale o tariffario attuale emesso dall'entità \1 che contabilizza il "
        r"conto",
    ),
    (r"Issuer cost data for (.+)", r"Dati sui costi dell'emittente per \1"),
    (
        r"Issuer KID or SSPA cost data showing the issue price and the fair value for ISIN (\S+)",
        r"KID dell'emittente o dati SSPA con prezzo di emissione e fair value per l'ISIN \1",
    ),
    (
        r"(.+): ([A-Z]{3})/([A-Z]{3}) exchange rate at the valuation date",
        r"\1: cambio \2/\3 alla data di valutazione",
    ),
    (
        r"Statement page showing the ([A-Z]{3})/([A-Z]{3}) rate used for the valuation",
        r"Pagina dell'estratto con il cambio \1/\2 usato per la valutazione",
    ),
    (r"(.+) · product costs", r"\1 · costi dei prodotti"),
]


def italian(en: str) -> str:
    """A fixed sentence, else a sentence around a name; English stays when neither is known."""
    if en in IT:
        return IT[en]
    for pattern, it in IT_PATTERNS:
        if m := re.fullmatch(pattern, en):
            return m.expand(it)
    return en


def chf(v, dec: int = 0) -> str:
    if v is None:
        return "–"
    d = Decimal(str(v)).quantize(Decimal(1).scaleb(-dec), rounding=ROUND_HALF_UP)  # as on the screen
    return f"CHF {d:,.{dec}f}".replace(",", "'")


def swiss_day(iso: str) -> str:
    """24.12.2026 from an ISO date or date-time."""
    return ".".join(reversed(iso[:10].split("-")))


def saving_parts(amount: str, bound: str) -> tuple[bool, str, str, str]:
    """(saves, label, bound word, amount). A dearer proposal is never a saving: it reads
    'proposal costs more', and the bound flips with the sign (saving at least -X = costs at most X more)."""
    d = Decimal(str(amount))
    if d >= 0:
        return d > 0, "Annual saving", BOUND_WORDS.get(bound, ""), str(d)
    flip = {"at_least": "at_most", "at_most": "at_least"}
    return False, "Proposal costs more per year", BOUND_WORDS.get(flip.get(bound, bound), ""), str(-d)


def _styles(main: Color):
    base = ParagraphStyle("base", fontName="Helvetica", fontSize=8.5, leading=11, textColor=NAVY)
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=7.5, leading=9.5, textColor=GREY),
        "h1": ParagraphStyle(
            "h1", parent=base, fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=main
        ),
        "h2": ParagraphStyle(
            "h2",
            parent=base,
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=14,
            textColor=main,
            spaceBefore=10,
            spaceAfter=5,
        ),
        "foot": ParagraphStyle("foot", parent=base, fontSize=6.5, leading=8, textColor=GREY),
        "kpi_label": ParagraphStyle("kl", parent=base, fontSize=7.5, leading=9, textColor=GREY),
        "kpi": ParagraphStyle("kv", parent=base, fontName="Helvetica-Bold", fontSize=12.5, leading=15),
        "cell": ParagraphStyle("cell", parent=base, fontSize=7.5, leading=9.5),
        "cell_r": ParagraphStyle("cellr", parent=base, fontSize=7.5, leading=9.5, alignment=2),
        "head": ParagraphStyle("head", parent=base, fontName="Helvetica-Bold", fontSize=7.5, textColor=GREY),
        "head_r": ParagraphStyle(
            "headr", parent=base, fontName="Helvetica-Bold", fontSize=7.5, textColor=GREY, alignment=2
        ),
    }


def _hide_bank_numbers(v):
    """Every string the report could print, with IBANs and account numbers hidden (SC-11.14)."""
    if isinstance(v, str):
        return hide_bank_numbers(v)
    if isinstance(v, dict):
        return {k: _hide_bank_numbers(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_hide_bank_numbers(x) for x in v]
    return v


@cache
def _fee_labels_it() -> dict[str, str]:
    """Italian fee names from the taxonomy (``label_it``): the Italian PDF must not fall back to English."""
    path = Path(__file__).resolve().parents[3] / "data" / "taxonomy" / "fee_taxonomy.csv"
    with path.open(encoding="utf-8") as f:
        return {row["fee_code"]: row["label_it"] for row in csv.DictReader(f) if row["label_it"]}


def _bars(rows: list[tuple[str, list[tuple[Decimal, str]]]], names: list[str], width: float) -> Drawing:
    """Yearly cost per layer as thin bars, one per side, on one scale; the table repeats them."""
    bar, gap, pad, left, right = 7, 2, 9, width * 0.34, 62
    step = len(names) * (bar + gap) + pad
    d = Drawing(width, step * len(rows) + 16)
    top = max((v for _, vals in rows for v, _ in vals), default=Decimal(0)) or Decimal(1)
    x = left
    for name, color in zip(names, (BAR_TODAY, BAR_PROPOSAL), strict=False):
        d.add(Rect(x, d.height - 8, 7, 7, fillColor=color, strokeColor=None))
        d.add(String(x + 11, d.height - 7.5, name, fontName="Helvetica", fontSize=7.5, fillColor=GREY))
        x += 11 + stringWidth(name, "Helvetica", 7.5) + 16
    y = d.height - 16 - pad / 2
    for label, vals in rows:
        mid = y - (len(vals) * (bar + gap) - gap) / 2
        d.add(String(2, mid - 2.5, label, fontName="Helvetica", fontSize=7.5, fillColor=NAVY))
        for (v, text), color in zip(vals, (BAR_TODAY, BAR_PROPOSAL), strict=False):
            w = float(max(v, Decimal(0)) / top) * (width - left - right)
            if w:
                d.add(Rect(left, y - bar, w, bar, fillColor=color, strokeColor=None))
            d.add(String(left + w + 4, y - bar + 1, text, fontName="Helvetica", fontSize=7, fillColor=GREY))
            y -= bar + gap
        y -= pad
    return d


def render_client_report(r: dict, lang: str = "en", brand: ReportOptions | None = None) -> bytes:
    assert "internal" not in r, "internal economics must never reach the client report"
    r = _hide_bank_numbers(r)

    def tr(en: str, **kw) -> str:
        s = italian(en) if lang == "it" else en
        return s.format(**kw) if kw else s

    def fee_label(a: dict) -> str:
        return (lang == "it" and _fee_labels_it().get(a.get("fee_code") or "")) or a["fee_label"]

    brand = brand or ReportOptions()
    own = r.get("report") or {"sections": {}, "note": ""}
    show = Sections.model_validate(own["sections"])
    main = HexColor(brand.color)
    listed = Counter(
        (a["institution"], a.get("fee_code"))
        for a in r["current"]["atoms"]
        if a["role"] in ("counted", "unknown") and not a.get("instrument_id")
    )

    def item_name(a: dict) -> str:
        """A bank fee by its taxonomy name in the report's language. The words the bank printed, in the
        document's language, are added only where they tell two lines of the same bank apart."""
        bank = a["institution"]
        if a.get("instrument_id") or not a["label"].startswith(f"{bank} · "):
            return f"{tr(a['label'])} · {fee_label(a)}"
        if listed[(bank, a.get("fee_code"))] > 1:
            return f"{bank} · {fee_label(a)} · {a['label'].removeprefix(f'{bank} · ')}"
        return f"{bank} · {fee_label(a)}"

    S = _styles(main)

    def p(text: str, style: str = "base", color=None) -> Paragraph:
        st = S[style] if color is None else ParagraphStyle(f"{style}-c", parent=S[style], textColor=color)
        return Paragraph(escape(text), st)

    synthetic = r.get("synthetic") or r["prospect"].get("synthetic")
    approved = bool(r.get("approval") and r["approval"]["valid"])
    firm = brand.firm_name or r["proposal_inputs"].get("firm_name", "Proposal")
    same = r["scenarios"]["same_holdings"]["comparison"]
    cur = r["scenarios"]["current_comparable"]
    allin = r["current"]
    prop = r["scenarios"]["same_holdings"]["ledger"]
    state = (
        tr("APPROVED by {user} on {date}", user=r["approval"]["user"], date=swiss_day(r["approval"]["at"]))
        if approved
        else tr("DRAFT – not approved for client use")
    )

    logo = ImageReader(io.BytesIO(logo_bytes(brand.logo))) if brand.logo else None

    def frame(c, doc):
        n = doc.page
        c.saveState()
        if synthetic:
            c.setFillColor(Color(0.8, 0.15, 0.15, alpha=0.10))
            c.setFont("Helvetica-Bold", 60)
            c.translate(W / 2, H / 2)
            c.rotate(35)
            c.drawCentredString(0, 0, "SYNTHETIC DEMO")
            c.rotate(-35)
            c.translate(-W / 2, -H / 2)
        c.setFillColor(main)
        c.rect(0, H - 6, W, 6, fill=1, stroke=0)
        c.setFont("Helvetica-Bold", 9)
        c.drawString(M, H - 30, firm)
        if logo:
            c.drawImage(
                logo, W - M - 130, H - 44, 130, 30, mask="auto", preserveAspectRatio=True, anchor="ne"
            )
        if n == 1:  # later pages carry their own heading in the flow (overflow pages need none)
            c.setFont("Helvetica-Bold", 18)
            c.drawString(M, H - 62, tr("Portfolio cost review"))
        c.setFont("Helvetica", 9)
        c.setFillColor(TEAL if approved else AMBER)
        c.drawString(M, H - 78 if n == 1 else H - 44, f"{r['prospect']['label']} · {state}")
        c.setFont("Helvetica", 6.5)
        c.setFillColor(GREY)
        note = p(
            tr(
                "This review compares costs on the basis of the documents provided. It is not investment, "
                "tax or legal advice. Costs not determined are shown as such, never as zero."
            ),
            "foot",
        )
        note.wrap(W - 2 * M, 20)
        note.drawOn(c, M, 27)
        c.drawString(
            M,
            19,
            f"{tr('Page {n}', n=n)} · {PRODUCT_NAME} · "
            f"{tr('calculation')} {r['engine_version']} · ID {r['snapshot_hash'][:12]}"
            + (f" · {tr('All names and figures are synthetic.')}" if synthetic else ""),
        )
        c.restoreState()

    def table(rows, widths, right_from: int, zebra: bool = False, total: bool = False) -> Table:
        t = Table(rows, colWidths=widths, repeatRows=1)
        style = [
            ("LINEBELOW", (0, 0), (-1, 0), 0.6, LINE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 2),
            ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ]
        if total:
            style.append(("LINEABOVE", (0, -1), (-1, -1), 0.6, NAVY))
        if zebra:
            style += [("BACKGROUND", (0, i), (-1, i), PAPER) for i in range(2, len(rows), 2)]
        t.setStyle(TableStyle(style))
        return t

    story: list = []
    usable = W - 2 * M

    def bold(cells: list[str], right_from: int) -> list[Paragraph]:
        return [
            Paragraph(f"<b>{escape(x)}</b>", S["cell_r"] if i >= right_from else S["cell"])
            for i, x in enumerate(cells)
        ]

    def cells(row: list[str], right_from: int, color=None) -> list[Paragraph]:
        return [p(x, "cell_r" if i >= right_from else "cell", color) for i, x in enumerate(row)]

    def lines(text: str, style: str) -> list[Paragraph]:
        return [p(x, style) if x.strip() else Spacer(1, 5) for x in text.splitlines()]

    def cost_text(row: dict) -> str:
        """A row of ``report_options``: unknown stays a word, a partly known cost says 'at least'."""
        if row["certainty"] == "unknown":
            return tr("not determined")
        return (
            tr("at least {amount}", amount=chf(row["cost"]))
            if row["certainty"] == "at_least"
            else chf(row["cost"])
        )

    if own["note"]:
        story += [p(tr("A note from {firm}", firm=firm), "h2"), *lines(own["note"], "base"), Spacer(1, 6)]

    closing: list = []
    if show.glossary and r.get("holdings"):
        terms = [
            Paragraph(f"<b>{escape(tr(k))}</b>: {escape(tr(v))}", S["small"])
            for k, v in GLOSSARY.items()
            if show.comparison or k != "Like for like"
        ]
        closing.append(KeepTogether([p(tr("Words used in this report"), "h2"), *terms]))
    if brand.legal_note:
        closing += [p(tr("Important information"), "h2"), *lines(brand.legal_note, "small")]
    if brand.contact:
        closing.append(KeepTogether([p(tr("Your contact"), "h2"), *lines(brand.contact, "base")]))

    if not r.get("holdings"):
        # No positions: nothing to put costs in proportion to. Say so; never print CHF 0 as a cost.
        story += [
            p(tr("Costs are not calculated yet"), "h2"),
            p(
                tr(
                    "No statement of assets was provided. Without the holdings no cost can be put in "
                    "proportion to assets, so no total is shown (not zero)."
                )
            ),
            *closing,
        ]
    else:
        valued = bool(r.get("aum", {}).get("valued", True))
        claimed = bool(same.get("saving_claimed", True))
        saves = False
        if not claimed:
            # No CHF base, or no known current cost: say what is refused. Do not print a saving or CHF 0.
            story.append(p(tr("What cannot be claimed"), "h2"))
            for caveat in same["caveats"]:
                story.append(p(tr(caveat)))
            if not valued:
                story.append(
                    p(
                        tr(
                            "Holdings read: {n}. Their market values stay in the statement currency; "
                            "none is shown as assets in CHF.",
                            n=len(r["holdings"]),
                        )
                    )
                )
        if claimed:
            saves, label, word, amount = saving_parts(same["annual_saving"], same["bound"])
            assets_kpi = chf(r["aum"]["total"]) if valued else tr("Not valued in CHF")
            kpis = [
                (tr("Assets reviewed"), assets_kpi, tr("Banks: {n}", n=len(r["institutions"])), NAVY),
                (
                    tr("Current annual cost, all-in"),
                    chf(allin["total_known"]),
                    f"{allin['total_bps']} bps" + ("" if allin["is_complete"] else f" · {tr('incomplete')}"),
                    NAVY,
                ),
            ]
            if show.comparison:
                kpis += [
                    (
                        tr("With {firm}, same holdings", firm=firm),
                        chf(prop["total_known"]),
                        f"{prop['total_bps']} bps"
                        + ("" if prop["is_complete"] else f" · {tr('incomplete')}"),
                        NAVY,
                    ),
                    (
                        tr(label),
                        f"{tr(word)} {chf(amount)}".strip() if word else chf(amount),
                        tr("like for like")
                        + (
                            " · "
                            + tr(
                                "first year {amount}, five years {five}, after switching costs",
                                amount=chf(same["first_year_net"]),
                                five=chf(same["five_year_net"]),
                            )
                            if saves
                            else ""
                        ),
                        TEAL if saves else NAVY,
                    ),
                ]
            box = [
                [
                    p(k, "kpi_label"),
                    Spacer(1, 3),
                    p(v.replace("CHF ", "CHF\u00a0"), "kpi", col),
                    Spacer(1, 2),
                    p(sub, "small"),
                ]
                for k, v, sub, col in kpis
            ]
            kt = Table([box], colWidths=[usable / len(kpis)] * len(kpis))
            kt.setStyle(
                TableStyle(
                    [("BOX", (i, 0), (i, 0), 0.6, LINE) for i in range(len(kpis))]
                    + [
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 7),
                        ("TOPPADDING", (0, 0), (-1, -1), 7),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                    ]
                )
            )
            story += [Spacer(1, 4), kt, Spacer(1, 4)]
            # The headline is the dashboard's all-in total; the saving compares like-for-like costs only.
            left_out = sorted(
                {fee_label(a) for a in allin["atoms"] if a.get("fee_code") in EXCLUDED_FROM_COMPARISON}
            )
            if show.comparison and left_out and allin["total_known"] != cur["total_known"]:
                story.append(
                    p(
                        tr(
                            "Like-for-like: {cur} today, {prop} with {firm}. Left out of this comparison "
                            "because they apply with either offer: {fees} ({out}).",
                            out=chf(Decimal(allin["total_known"]) - Decimal(cur["total_known"])),
                            cur=chf(cur["total_known"]),
                            prop=chf(prop["total_known"]),
                            firm=firm,
                            fees=", ".join(left_out),
                        ),
                        "small",
                    )
                )

        # As on the report screen: an unknown cost is a document to ask for, not also a point to review.
        points = [
            x for x in r.get("review_points", []) if not (r["requests"] and x["kind"] == "not_determined")
        ]
        rv = r.get("review") or {"facts": 0, "reviewed": 0, "rejected": 0}
        checked = rv["reviewed"] + rv["rejected"]
        story += [
            p(tr("What these figures rest on"), "h2"),
            p(
                tr(
                    "{facts} values read from {docs} documents · {checked} checked by a "
                    "person · {open} points "
                    "still to review.",
                    facts=rv["facts"],
                    docs=len(r.get("documents", [])),
                    checked=checked,
                    open=len(points),
                ),
                color=TEAL if rv["facts"] and checked >= rv["facts"] else AMBER,
            ),
        ]
        if checked < rv["facts"] and show.sources:
            story.append(
                p(
                    tr(
                        "Values not yet checked by a person are read automatically from the "
                        "documents and shown "
                        "with their page in the appendix."
                    ),
                    "small",
                )
            )

        def missing(ledger: dict) -> set[str]:
            return {x["layer"] for x in ledger["atoms"] if x["role"] == "unknown"}

        # Alone, today's costs are the all-in total of the headline; beside the proposal, like for like.
        sides = [cur, prop] if show.comparison else [allin]
        gaps = [missing(s) for s in sides]
        unknown_layers = set().union(*gaps)
        if claimed:
            shown = [
                (layer, tr(name), [Decimal(s["by_layer"].get(layer, "0")) for s in sides])
                for layer, name in LAYER_NAMES.items()
                if layer in unknown_layers or any(Decimal(s["by_layer"].get(layer, "0")) for s in sides)
            ]

            def money(layer: str, side: int, v: Decimal) -> str:
                return tr("not determined") if v == 0 and layer in gaps[side] else chf(v)

            names = [tr("Today"), firm][: len(sides)]
            title = "Annual cost by layer" + (" (like-for-like, same holdings)" if show.comparison else "")
            story.append(p(tr(title), "h2"))
            if show.chart:
                bars = [
                    (name, [(v, money(layer, k, v)) for k, v in enumerate(vals)])
                    for layer, name, vals in shown
                ]
                story += [_bars(bars, names, usable), Spacer(1, 6)]
            rows = [[p(tr("Layer"), "head"), *(p(n, "head_r") for n in names)]]
            for layer, name, vals in shown:
                row = [name + (" *" if layer in unknown_layers else "")]
                row += [money(layer, k, v) for k, v in enumerate(vals)]
                if show.comparison:
                    either_unknown = tr("not determined") in row
                    row.append("–" if either_unknown else chf(vals[0] - vals[1]))
                rows.append(cells(row, 1))
            total = [tr("Total known"), *(chf(s["total_known"]) for s in sides)]
            if show.comparison:
                rows[0].append(p(tr("Difference"), "head_r"))
                total.append(chf(same["annual_saving"]))
            rows.append(bold(total, 1))
            rest = len(total) - 1
            widths = [usable * (1 - 0.19 * rest), *[usable * 0.19] * rest]
            story += [table(rows, widths, 1, total=True), Spacer(1, 3)]
            if unknown_layers:
                story.append(
                    p(
                        tr(
                            "* leaves out costs that could not be quantified from the documents "
                            "provided (see below)."
                        ),
                        "small",
                        AMBER,
                    )
                )
        if Decimal(cur.get("one_off_known", "0")) > 0:
            # Paid once (e.g. a structured product's entry margin): shown, never in the annual total.
            story.append(
                p(
                    tr("Paid once, not in the annual total: {amount}", amount=chf(cur["one_off_known"])),
                    "small",
                )
            )
        hr = r.get("hidden_range")
        if hr and hr["estimated"] and not Decimal(hr["high"]):
            # Missing is never zero: a range of 0 to 0 reads as "no hidden costs" (frontend.md § 5).
            story.append(
                p(
                    tr(HIDDEN_NONE, n=str(hr["not_estimated"])),
                    "small",
                )
            )
        elif hr and hr["estimated"]:
            # Implicit costs (SC-7.14): a range beside the total, never in it.
            story.append(
                p(
                    tr(
                        "Hidden costs, not in the total: {low} to {high} a year (interest missed on cash, "
                        "currency exchange, stamp duty, spreads and structured products without a KID where "
                        "the "
                        "documents allow; {n} other hidden costs not estimated)",
                        low=chf(hr["low"]),
                        high=chf(hr["high"]),
                        n=str(hr["not_estimated"]),
                    ),
                    "small",
                )
            )
        by_label = {a["label"]: item_name(a) for a in allin["atoms"]}
        for ex in r.get("comparison_exclusions", []) if show.comparison else []:
            story.append(
                p(
                    tr(
                        "Excluded from comparison: {label} {amount} – {reason}",
                        label=by_label.get(ex["label"], ex["label"]),
                        amount=chf(ex["amount"]),
                        reason=tr(ex["reason"]),
                    ),
                    "small",
                )
            )

        def section(title: str, body: list) -> None:
            """A heading never stays alone at the foot of a page."""
            story.append(KeepTogether([p(tr(title), "h2"), *body]))

        def rate(row: dict, percent: bool = False) -> str:
            if row["bps"] is None:
                return "–"
            return f"{row['bps'] / 100:.2f}%" if percent else f"{row['bps']}"

        banks = bank_rows(r)
        if show.banks and len(banks) > 1:  # one bank: the total above already says it
            rows = [
                [p(tr("Bank"), "head")]
                + [p(tr(x), "head_r") for x in ("Assets", "Known annual cost", "bps of assets")]
            ]
            for b in banks:
                assets = chf(b["assets"]) if b["assets"] else tr("not in CHF")
                rows.append(cells([b["name"], assets, cost_text(b), rate(b)], 1))
            rest = Decimal(allin["total_known"]) - sum(Decimal(b["cost"] or 0) for b in banks)
            if rest:  # the rows always add up to the headline
                rows.append(cells([tr("Not tied to one bank"), "", chf(rest), ""], 1))
            section(
                "Cost at each bank",
                [table(rows, [usable * 0.4, usable * 0.2, usable * 0.24, usable * 0.16], 1)],
            )

        products = product_rows(r)
        if show.products and products:
            rows = [
                [p(tr("Fund or product"), "head"), p("ISIN", "head")]
                + [p(tr(x), "head_r") for x in ("Value", "Annual cost", "% a year")]
            ]
            for x in products:
                value = chf(x["value"]) if x["value"] is not None else tr("not in CHF")
                rows.append(cells([x["name"], x["isin"], value, cost_text(x), rate(x, percent=True)], 2))
            section(
                "What each fund and product costs",
                [
                    table(rows, [usable * w for w in (0.36, 0.17, 0.16, 0.2, 0.11)], 2),
                    p(
                        tr(
                            "These costs are taken inside the product. They are part of the total above and "
                            "are not billed by the bank."
                        ),
                        "small",
                    ),
                ],
            )

        if show.hidden_costs and r.get("hidden_costs"):
            heads = [p(tr("Cost item"), "head"), p(tr("Document that would settle it"), "head")]
            rows = [[*heads, p(tr("Annual range"), "head_r")]]
            open_items: dict[tuple[str, str], list[str]] = {}  # same gap at several banks: one line
            for x in r["hidden_costs"]:
                # "margin" in a client report is the bank's mark-up, never to be read as the firm's own
                item = x["label"].replace("FX margin", "Mark-up")
                if x["low"] is None or not Decimal(x["high"]):
                    open_items.setdefault((item, x["needs"]), []).append(x["institution"])
                    continue
                band = tr("{low} to {high}", low=chf(x["low"]), high=chf(x["high"]))
                rows.append(cells([f"{tr(item)} · {x['institution']}", tr(x["needs"]), band], 2))
            for (item, needs), at in open_items.items():
                rows.append(cells([f"{tr(item)} · {', '.join(at)}", tr(needs), tr("not estimated")], 2))
            section(
                "Hidden costs, item by item", [table(rows, [usable * 0.42, usable * 0.34, usable * 0.24], 2)]
            )

        other = r["scenarios"].get("optimized") or {}
        if show.other_funds and show.comparison and claimed and other.get("swaps"):
            diff = other["comparison"]
            rows = [
                [p(tr("Held today"), "head"), p(tr("Possible replacement"), "head")]
                + [p(tr(x), "head_r") for x in ("Today, % a year", "Then, % a year")]
            ]
            for x in other["swaps"]:
                old = f"{x['from_rate_pct']}%" if x["from_rate_pct"] is not None else tr("not determined")
                rows.append(cells([x["from_name"], x["to_name"], old, f"{x['to_rate_pct']}%"], 2))
            _, label, word, total_diff = saving_parts(diff["annual_saving"], diff["bound"])
            result = (
                f"{tr(label)}: {tr(word)} {chf(total_diff)}" if word else f"{tr(label)}: {chf(total_diff)}"
            )
            section(
                "If some funds were replaced",
                [
                    table(rows, [usable * 0.35, usable * 0.35, usable * 0.15, usable * 0.15], 2),
                    p(f"{result}. {tr('Switching costs {amount}.', amount=chf(diff['migration_one_off']))}"),
                    *(p(tr(c), "small") for c in diff["caveats"]),
                ],
            )

        story.append(p(tr("What we could not verify yet"), "h2"))
        unknowns = [a for a in cur["atoms"] if a["role"] == "unknown"]
        if not unknowns:
            story.append(p(tr("All material cost categories are documented."), color=TEAL))
        for a in unknowns:
            story.append(
                Table(
                    [
                        [
                            p(f"• {item_name(a)}"),
                            p(tr("not determined – not counted as zero"), "small", AMBER),
                        ]
                    ],
                    colWidths=[usable * 0.68, usable * 0.32],
                    style=[
                        ("LEFTPADDING", (0, 0), (-1, -1), 6),
                        ("TOPPADDING", (0, 0), (-1, -1), 1),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ],
                )
            )

        if show.documents_needed and r["requests"]:
            story.append(p(tr("Documents that would complete the review"), "h2"))
            for i, q in enumerate(r["requests"], 1):
                story.append(
                    KeepTogether(
                        [
                            Paragraph(f"<b>{i}. {escape(tr(q['title']))}</b>", S["base"]),
                            p(tr(q["ask_for"]), "small"),
                            Spacer(1, 3),
                        ]
                    )
                )

        pi = r["proposal_inputs"]
        notes = [
            tr(
                "Fund costs = current value of the holding × ongoing and transaction cost "
                "rates from each fund's dated KID."
            )
        ]
        if show.comparison:
            notes += [
                tr(
                    "Trading volume assumed equal for both scenarios: turnover {turnover}, FX volume {fx}.",
                    turnover=chf(pi["annual_turnover_chf"]),
                    fx=chf(pi["fx_notional_chf"]),
                ),
                tr(
                    "Switching costs {amount} (transfer fees); payback {payback}",
                    amount=chf(same["migration_one_off"]),
                    payback=tr("{n} months.", n=same["payback_months"])
                    if same.get("payback_months")
                    else tr("not reached."),
                ),
                tr(
                    "Client domicile {code}: Swiss VAT applied to proposed fees."
                    if r["client_domicile"] == "CH"
                    else "Client domicile {code}: Swiss VAT not applied to proposed fees.",
                    code=r["client_domicile"],
                ),
                *([tr("Five years: the same assets, prices and trading every year.")] if saves else []),
                *(tr(x) for x in same["caveats"]),
            ]
        if not show.sources:
            notes.append(tr("The source of every figure is available on request."))
        section("Assumptions", [p(f"• {n}", "small") for n in notes])
        story += closing

        # Appendix: every counted or unknown line, full name, status and the page it was read from.
        if show.sources:
            story += [PageBreak(), p(tr("Appendix – every number and its source"), "h1"), Spacer(1, 8)]
            rows = [
                [
                    p(tr("Cost item"), "head"),
                    p(tr("Status"), "head"),
                    p(tr("Source"), "head"),
                    p(tr("CHF / year"), "head_r"),
                ]
            ]
            for a in allin["atoms"]:  # the all-in ledger, so the lines add up to the headline
                if a["role"] not in ("counted", "unknown"):
                    continue
                unknown = a["role"] == "unknown"
                notes = []
                if m := re.search(r"annualised × 365/(\d+)", a.get("formula") or ""):
                    notes.append(tr("printed for {days} days, scaled to a year", days=m[1]))
                if show.comparison and a.get("fee_code") in EXCLUDED_FROM_COMPARISON:
                    notes.append(tr("not in the comparison"))
                ev = a.get("evidence_sources") or []
                name = item_name(a)
                rows.append(
                    [
                        p(name + (f" ({', '.join(notes)})" if notes else ""), "cell"),
                        p(
                            tr(STATUS.get(a["measurement"], a["measurement"])),
                            "cell",
                            AMBER if unknown else GREY,
                        ),
                        p("; ".join(ev) if ev else "–", "cell", GREY),
                        p(
                            tr("not determined")
                            if a["amount"] is None
                            else chf(a["amount"], 2).replace("CHF ", ""),
                            "cell_r",
                        ),
                    ]
                )
            rows.append(
                bold([tr("Total known"), "", "", chf(allin["total_known"], 2).replace("CHF ", "")], 3)
            )
            story.append(
                table(
                    rows,
                    [usable * 0.42, usable * 0.13, usable * 0.32, usable * 0.13],
                    3,
                    zebra=True,
                    total=True,
                )
            )

    buf = io.BytesIO()
    doc = BaseDocTemplate(
        buf,
        pagesize=A4,
        title=f"{PRODUCT_NAME} – {tr('Portfolio cost review')} – {r['prospect']['label']}",
        invariant=1,
    )

    def page(name: str, top: float) -> PageTemplate:
        body = Frame(M, 48, usable, H - 48 - top, 0, 0, 0, 0)
        return PageTemplate(name, [body], onPage=frame)

    doc.addPageTemplates([page("first", 92), page("later", 62)])
    doc.build([NextPageTemplate("later"), *story])
    return buf.getvalue()
