"""Render SYNTHETIC ex-post cost reports and trade advices, with gold, for the families no bank publishes.

Real ex-post cost reports (FinSA/LSFin art. 8-9 information on costs, MiFID II art. 50 "costi e oneri ex
post") and contract notes are client documents: none is public for a Swiss bank. These look-alikes reuse
the statement layouts' fictitious banks (``generate.LAYOUTS``) and real public ISINs (``universe``); fund
product costs use each fund's hand-checked ongoing charge from its real KID. Every page carries the
SYNTHETIC watermark and footer. The gold is the generator's own input, so it is exact by construction.

``build(out, seed)`` writes ``<file>.pdf`` files and ``gold.json`` (one entry per document, ``fees``
with fee_code, label, value, currency, unit, page).
"""

# ruff: noqa: S311  (seeded test-data generator, not cryptography)
from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from pathlib import Path

from .generate import FX_TO_CHF, LAYOUTS, Layout, _Pdf, fmt, q
from .universe import STOCKS, funds

PCT = Decimal("0.01")
YEAR = "2025"
BY_KEY = {lay.key: lay for lay in LAYOUTS}

# Labels per language: section titles and one label per fee code.
EXPOST = {
    "en": {
        "title": f"Ex-post information on costs and charges {YEAR} (FinSA)",
        "avg": "Average portfolio value", "amount": "Amount", "pct": "% of avg. value",
        "service": "Costs of financial services", "product": "Costs of financial instruments",
        "total_service": "Total service costs", "total_product": "Total product costs",
        "total": "Total costs and charges", "retro": "Third-party payments received (included above)",
        "MGMT_DISCRETIONARY": "Asset management fee", "CUSTODY_FEE": "Custody fee",
        "BROKERAGE": "Brokerage commissions", "FX_COMMISSION": "Foreign exchange commission",
        "VAT_ON_FEES": "VAT on fees", "STAMP_DUTY_CH": "Swiss federal stamp duty",
        "FUND_ONGOING": "Ongoing costs of funds", "FUND_TRANSACTION": "Transaction costs of funds",
        "FTT_FOREIGN": "Financial transaction tax",
    },
    "de": {
        "title": f"Kostenausweis ex post {YEAR} (FIDLEG)",
        "avg": "Durchschnittlicher Depotwert", "amount": "Betrag", "pct": "in % des Ø Werts",
        "service": "Kosten der Finanzdienstleistung", "product": "Kosten der Finanzinstrumente",
        "total_service": "Total Dienstleistungskosten", "total_product": "Total Produktkosten",
        "total": "Gesamtkosten", "retro": "Von Dritten erhaltene Zahlungen (in den Kosten enthalten)",
        "MGMT_DISCRETIONARY": "Vermögensverwaltungsgebühr", "CUSTODY_FEE": "Depotgebühr",
        "BROKERAGE": "Courtagen", "FX_COMMISSION": "Devisenkommission",
        "VAT_ON_FEES": "MWST auf Gebühren", "STAMP_DUTY_CH": "Eidg. Umsatzabgabe",
        "FUND_ONGOING": "Laufende Kosten der Fonds", "FUND_TRANSACTION": "Transaktionskosten der Fonds",
    },
    "it": {
        "title": f"Rendiconto ex post dei costi e oneri {YEAR}",
        "avg": "Valore medio del portafoglio", "amount": "Importo", "pct": "% sul valore medio",
        "service": "Costi dei servizi finanziari", "product": "Costi degli strumenti finanziari",
        "total_service": "Totale costi dei servizi", "total_product": "Totale costi degli strumenti",
        "total": "Totale costi e oneri", "retro": "Pagamenti ricevuti da terzi (inclusi nei costi)",
        "MGMT_DISCRETIONARY": "Commissione di gestione patrimoniale", "CUSTODY_FEE": "Diritti di custodia",
        "BROKERAGE": "Commissioni di intermediazione", "FX_COMMISSION": "Commissione di cambio",
        "VAT_ON_FEES": "IVA sulle commissioni", "STAMP_DUTY_CH": "Tassa federale di bollo",
        "FUND_ONGOING": "Costi correnti dei fondi", "FUND_TRANSACTION": "Costi di transazione dei fondi",
        "FTT_FOREIGN": "Imposta sulle transazioni finanziarie",
    },
    "fr": {
        "title": f"Information ex post sur les coûts {YEAR} (LSFin)",
        "avg": "Valeur moyenne du portefeuille", "amount": "Montant", "pct": "% de la valeur moy.",
        "service": "Coûts des services financiers", "product": "Coûts des instruments financiers",
        "total_service": "Total coûts des services", "total_product": "Total coûts des produits",
        "total": "Total des coûts et frais", "retro": "Paiements de tiers reçus par la banque (inclus)",
        "MGMT_DISCRETIONARY": "Commission de gestion", "CUSTODY_FEE": "Droits de garde",
        "BROKERAGE": "Courtages", "FX_COMMISSION": "Commission de change",
        "VAT_ON_FEES": "TVA sur commissions", "STAMP_DUTY_CH": "Droit de timbre fédéral",
        "FUND_ONGOING": "Frais courants des fonds", "FUND_TRANSACTION": "Coûts de transaction des fonds",
    },
}  # fmt: skip

TRADE = {
    "en": {"title": "Stock exchange transaction - purchase", "trade_date": "Trade date", "qty": "Quantity",
           "price": "Price", "gross": "Gross amount", "net": "Amount debited", "BROKERAGE": "Brokerage",
           "STAMP_DUTY_CH": "Swiss federal stamp duty", "THIRD_PARTY_TRADING": "Exchange fees",
           "FX_COMMISSION": "FX commission", "FTT_FOREIGN": "Financial transaction tax"},
    "de": {"title": "Börsenabrechnung - Kauf", "trade_date": "Abschlussdatum", "qty": "Anzahl",
           "price": "Kurs", "gross": "Kurswert", "net": "Belastung", "BROKERAGE": "Courtage",
           "STAMP_DUTY_CH": "Eidg. Umsatzabgabe", "THIRD_PARTY_TRADING": "Börsengebühren",
           "FX_COMMISSION": "Devisenkommission"},
    "it": {"title": "Avviso di esecuzione - acquisto", "trade_date": "Data di esecuzione", "qty": "Quantità",
           "price": "Prezzo", "gross": "Controvalore", "net": "Importo addebitato",
           "BROKERAGE": "Commissione di intermediazione", "STAMP_DUTY_CH": "Tassa federale di bollo",
           "THIRD_PARTY_TRADING": "Spese di borsa", "FX_COMMISSION": "Commissione di cambio",
           "FTT_FOREIGN": "Imposta sulle transazioni finanziarie (Tobin tax)"},
    "fr": {"title": "Décompte de bourse - achat", "trade_date": "Date de conclusion", "qty": "Quantité",
           "price": "Cours", "gross": "Montant brut", "net": "Montant débité", "BROKERAGE": "Courtage",
           "STAMP_DUTY_CH": "Droit de timbre fédéral", "THIRD_PARTY_TRADING": "Frais de bourse",
           "FX_COMMISSION": "Commission de change"},
}  # fmt: skip


@dataclass
class DocGold:
    file: str
    family: str  # ex_post_report | trade_advice
    layout: str
    lang: str
    currency: str
    fees: list[dict] = field(default_factory=list)  # fee_code, label, value, currency, unit, page
    total: str = ""
    isin: str = ""


def _pct(amount: Decimal, base: Decimal) -> Decimal:
    return (amount / base * 100).quantize(PCT)


def expost(path: Path, lay: Layout, seed: int) -> DocGold:
    """One-page annual cost report: service costs, fund product costs, totals in amount and percent."""
    rng = random.Random(seed)
    lab = EXPOST[lay.lang]
    avg = Decimal(rng.randint(8, 60)) * 50_000 + Decimal(rng.randint(0, 99_999)) / 100
    service: list[tuple[str, Decimal]] = [
        ("MGMT_DISCRETIONARY", q(avg * Decimal(rng.choice(["0.0060", "0.0075", "0.0090", "0.0100"])))),
        ("CUSTODY_FEE", q(avg * Decimal(rng.choice(["0.0015", "0.0020", "0.0025"])))),
        ("BROKERAGE", q(avg * Decimal(rng.randint(5, 30)) / 10_000)),
        ("FX_COMMISSION", q(avg * Decimal(rng.randint(1, 8)) / 10_000)),
    ]
    if lay.ccy == "CHF":
        service.append(("VAT_ON_FEES", q((service[0][1] + service[1][1]) * Decimal("0.081"))))
        service.append(("STAMP_DUTY_CH", q(avg * Decimal(rng.randint(2, 9)) / 10_000)))
    else:
        service.append(("FTT_FOREIGN", q(avg * Decimal(rng.randint(1, 4)) / 10_000)))
    held = rng.sample([f for f in funds() if f.ocf_pct is not None], 4)
    weight = Decimal(rng.randint(30, 70)) / 100  # share of the portfolio in funds
    ongoing = q(sum((avg * weight / 4 * f.ocf_pct / 100 for f in held), Decimal(0)))
    product = [
        ("FUND_ONGOING", ongoing),
        ("FUND_TRANSACTION", q(avg * weight * Decimal(rng.randint(3, 15)) / 10_000)),
    ]
    retro = q(ongoing * Decimal(rng.choice(["0.20", "0.30", "0.40"])))

    gold = DocGold(path.name, "ex_post_report", lay.key, lay.lang, lay.ccy)
    pdf = _Pdf(path, lay)
    pdf.c.setTitle(f"SYNTHETIC ex-post cost report - {lay.bank}")
    pdf.new_page()
    pdf.y -= 10
    pdf.text(40, lab["title"], 13, bold=True)
    pdf.y -= 20
    pdf.text(40, f"{lab['avg']}: {lay.ccy} {fmt(avg, lay.numfmt)}", 9)
    pdf.y -= 26
    pdf.text(360, lab["amount"] + f" {lay.ccy}", 8.5, bold=True, right=True)
    pdf.text(520, lab["pct"], 8.5, bold=True, right=True)
    pdf.y -= 18

    def row(code: str | None, label: str, amount: Decimal, bold: bool = False) -> None:
        pct = _pct(amount, avg)
        pdf.text(48 if code else 40, label, 8.8, bold=bold)
        pdf.text(360, fmt(amount, lay.numfmt), 8.8, bold=bold, right=True)
        pdf.text(520, fmt(pct, lay.numfmt) + " %", 8.8, bold=bold, right=True)
        key = code or label
        gold.fees.append({"fee_code": key, "label": label, "value": str(amount), "currency": lay.ccy,
                          "unit": "amount", "page": pdf.page})  # fmt: skip
        gold.fees.append({"fee_code": key, "label": label, "value": str(pct), "currency": None,
                          "unit": "pct", "page": pdf.page})  # fmt: skip
        pdf.y -= 15

    for title, items, total_label in (
        (lab["service"], service, lab["total_service"]),
        (lab["product"], product, lab["total_product"]),
    ):
        pdf.text(40, title, 9.5, bold=True)
        pdf.y -= 16
        for code, amount in items:
            row(code, lab[code], amount)
        row(None, total_label, sum((a for _, a in items), Decimal(0)), bold=True)
        pdf.y -= 10
    total = sum((a for _, a in service + product), Decimal(0))
    pdf.c.line(36, pdf.y + 10, 560, pdf.y + 10)
    row(None, lab["total"], total, bold=True)
    pdf.y -= 10
    row("RETRO_RECEIVED", lab["retro"], retro)
    gold.total = str(total)
    pdf.c.save()
    return gold


def trade_advice(path: Path, lay: Layout, seed: int) -> DocGold:
    """One purchase contract note: gross amount, every charge on its own line, net amount debited."""
    rng = random.Random(seed)
    lab = TRADE[lay.lang]
    inst = rng.choice([s for s in STOCKS if s.currency in ("CHF", "EUR", "USD")])
    qty = Decimal(rng.randint(2, 40) * 25)
    gross_local = q(qty * inst.price)
    rate = (FX_TO_CHF[inst.currency] / FX_TO_CHF[lay.ccy]).quantize(Decimal("0.0001"))
    gross = q(gross_local * rate)
    charges: list[tuple[str, Decimal]] = [("BROKERAGE", max(q(gross * Decimal("0.008")), Decimal("40.00")))]
    if lay.ccy == "CHF":  # Swiss securities dealer: client half of the stamp duty, 0.075% CH / 0.15% foreign
        charges.append(
            ("STAMP_DUTY_CH", q(gross * Decimal("0.00075" if inst.isin.startswith("CH") else "0.0015")))
        )
        charges.append(("THIRD_PARTY_TRADING", q(gross * Decimal("0.0001")) + Decimal("1.00")))
    elif inst.isin.startswith("IT"):
        charges.append(("FTT_FOREIGN", q(gross * Decimal("0.001"))))
    if inst.currency != lay.ccy:
        charges.append(("FX_COMMISSION", q(gross * Decimal("0.0025"))))
    net = gross + sum((a for _, a in charges), Decimal(0))

    gold = DocGold(path.name, "trade_advice", lay.key, lay.lang, lay.ccy, total=str(net), isin=inst.isin)
    pdf = _Pdf(path, lay)
    pdf.c.setTitle(f"SYNTHETIC trade advice - {lay.bank}")
    pdf.new_page()
    pdf.y -= 10
    pdf.text(40, lab["title"], 13, bold=True)
    pdf.y -= 22
    day = f"{rng.randint(1, 28):02d}.{rng.randint(1, 12):02d}.{YEAR}"
    for left, right in (
        (lab["trade_date"], day),
        ("ISIN", inst.isin),
        (inst.name, ""),
        (lab["qty"], fmt(qty, lay.numfmt, 0)),
        (lab["price"], f"{inst.currency} {fmt(inst.price, lay.numfmt)}"),
    ):
        pdf.text(40, left, 9)
        pdf.text(300, right, 9)
        pdf.y -= 14
    if inst.currency != lay.ccy:
        pdf.text(40, f"{inst.currency}/{lay.ccy}", 9)
        pdf.text(300, fmt(rate, lay.numfmt, 4), 9)
        pdf.y -= 14
    pdf.y -= 10
    pdf.text(40, lab["gross"], 9)
    pdf.text(520, f"{lay.ccy} {fmt(gross, lay.numfmt)}", 9, right=True)
    pdf.y -= 15
    for code, amount in charges:
        pdf.text(40, lab[code], 9)
        pdf.text(520, f"{lay.ccy} {fmt(amount, lay.numfmt)}", 9, right=True)
        gold.fees.append({"fee_code": code, "label": lab[code], "value": str(amount), "currency": lay.ccy,
                          "unit": "amount", "page": pdf.page})  # fmt: skip
        pdf.y -= 15
    pdf.c.line(36, pdf.y + 10, 560, pdf.y + 10)
    pdf.text(40, lab["net"], 9.5, bold=True)
    pdf.text(520, f"{lay.ccy} {fmt(net, lay.numfmt)}", 9.5, bold=True, right=True)
    pdf.c.save()
    return gold


PLAN = [  # (family, layout) pairs: Swiss reports and notes in all four languages, one Italian bank in EUR
    *[("ex_post_report", k) for k in ("ch_ticino_it", "ch_cantonal_de", "ch_romand_fr", "ch_private_en")],
    ("ex_post_report", "it_bank_eur"), ("ex_post_report", "ch_ticino_it"),
    *[("trade_advice", k) for k in ("ch_ticino_it", "ch_cantonal_de", "ch_romand_fr", "ch_private_en")],
    ("trade_advice", "it_bank_eur"), ("trade_advice", "ch_cantonal_de"),
]  # fmt: skip


def build(out: Path, seed: int = 2026) -> list[DocGold]:
    """Write the twelve documents of ``PLAN`` and their ``gold.json`` into ``out``."""
    out.mkdir(parents=True, exist_ok=True)
    golds = []
    for i, (family, key) in enumerate(PLAN):
        make = expost if family == "ex_post_report" else trade_advice
        slug = family.replace("_", "-")
        golds.append(make(out / f"synthetic-{slug}-{i + 1:02d}-{key}.pdf", BY_KEY[key], seed + i))
    (out / "gold.json").write_text(json.dumps([asdict(g) for g in golds], indent=1), encoding="utf-8")
    return golds
