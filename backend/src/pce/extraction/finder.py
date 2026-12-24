"""Layout-aware fee finder that works on any document type and any reader (SC-5.8).

The per-type parsers in ``parsers.py`` know a few layouts well. This finder knows none and
relies on page geometry instead, which is what the SC-5.6 benchmark showed is missing: values
are read almost perfectly, but linking a value to its label fails when the label is not on the
same text line (wrapped row labels, column headers, a section title above a table).

For every rate or amount on a page it builds the label from, in order:
  1. the text left of the value on the same row (the row label),
  2. the nearest label line above when the row has no text (a wrapped or vertically centred label),
  3. the column header above the value (``If you exit after 1 year``, ``Minimum``, ``p.a.``),
  4. the nearest heading above (the section the table belongs to).
A value is a fee candidate when a fee word appears in any of those, and not in a performance
scenario, an invested amount or a tier threshold. Every candidate keeps the boxes of the value,
the label and the row, so the analyst can click a number and see where it came from.

Input is ``PageInfo`` lines (pdfplumber text layer, Tesseract, or any OCR/VLM adapter that gives
boxes); optional layout regions (a layout model's table boxes) narrow the header search.
"""

from __future__ import annotations

import hashlib
import itertools
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from decimal import Decimal
from itertools import pairwise

from .layout import Cell, Line, PageInfo
from .models import Evidence, Fact
from .numbers import CCY, PrintedNumber, find_numbers, in_percent
from .vocab import (
    COST_WORDS_NORDIC_SLAVIC,
    FEE_WORDS_CS,
    FEE_WORDS_DA,
    FEE_WORDS_PL,
    FEE_WORDS_SV,
    INVESTED_NORDIC_SLAVIC,
    NET_OF_COSTS_NORDIC_SLAVIC,
    NO_PURCHASE,
    RETURN_WORDS_NORDIC_SLAVIC,
    map_fee_label,
)

FINDER_VERSION = "pce-finder-0.1"

FEE_WORDS = re.compile(
    rf"fee|{NO_PURCHASE}(?:cost|co[uû]ts?\b)|"
    r"charge|commission|expense|\bter\b|\bocf\b|spread|custody|brokerage|safekeeping|tariff|"
    r"(?<!rowe )price|pricing|minimum|maximum|geb[üu]hr|kosten|kommission|"
    r"courtage|depot|spesen|entgelt|aufschlag|preis|tarif|"
    r"minimal|maximal|frais|droits?\b|garde|tenue|commission|prix|"
    r"commission[ei]|spes[ae]|oner[ei]|custodia|diritt[oi]|tenuta|prezz[oi]|tariff|minim[oa]|"
    r"massim[oa]|incidenza|"
    # interest the client pays on a loan or margin is a cost; credit interest earned is not
    r"margin interest|debit interest|sollzins|interessi (?:passivi|debitori)|int[ée]r[êe]ts d[ée]biteurs|"
    # a KID's "reduction in yield" is the cost itself, printed as the return it takes away
    r"renditeminderung|minderung der rendite|reduction in yield|\briy\b|"
    r"(?:riduzione|diminuzione) (?:annua(?:le)? )?del rendimento|"
    r"(?:r[ée]duction|diminution) (?:annuelle )?du rendement|"
    # what the bank receives from product providers is a cost the client bears inside the product
    r"retrocession|r[ée]trocession|retrozession|inducement|indennit[àa] (?:da parte di terzi|monetarie)|"
    r"vertriebsentsch[äa]digung|"
    # German inducement and remuneration words: "Zuwendungen", "Bestandsprovision", "Verwaltungsvergütung"
    # ("Provision" alone would also read the English accounting word)
    r"zuwendung|[a-zäöü]provision|verg[üu]tung|"
    # an insurance product's premium for the death cover is taken from the investment: a cost of the product
    r"versicherungspr[äa]mie|risikopr[äa]mie|premio assicurativo|prime (?:au titre )?d(?:e l)?.assurance|"
    r"insurance premium|"
    # Spanish, Catalan and Portuguese price lists: "comisión", "comissió", "comissão"/"comissões", "gastos",
    # "despeses", "despesas", "encargos", "custos", "corretaje", "corretagem", "custòdia", "preçário",
    # "precio", "preu", accented "mínimo"/"máximo"/"mínim"/"màxim" and their short forms "Mín."/"Máx."
    r"comisi[óo]n|comision|comiss(?:i[óo]|[ãa]o|[õo]es)|gastos\b|despes[ae]s\b|encargos?\b|custos?\b|"
    r"corretaj|corretag|cust[òó]dia|pre[çc][áa]rio|precios?\b|\bpreus?\b|"
    r"m[íi]nim[oa]?s?\b|m[áàa]xim[oa]?s?\b|\bmín\.|\bmáx\.|"
    # Dutch: "tarief"/"tarieven", "provisie", "commissie", "bewaarloon", "makelaarsloon", "vergoeding"
    # (beheervergoeding, servicevergoeding), the Belgian "beurstaks" and "retributie"
    r"tarie[fv]|provisie|commissie|bewaarloon|makelaarsloon|vergoeding|beurstaks|retributie|"
    rf"{FEE_WORDS_PL}|{FEE_WORDS_CS}|{FEE_WORDS_SV}|{FEE_WORDS_DA}",
    re.I,
)
# The same wording, cut from a label before the "this row is a return" veto reads it.
# So is "costs ... return" in one phrase ("Auswirkung der Kosten auf die Rendite", "Die Kosten reduzieren
# die Rendite", "effet des coûts sur le rendement", "impact of costs on return"): the cost's effect.
# So is the effect on the return named without the cost, as a cost table's row or column ("Auswirkung auf die
# Rendite", "Impatto sul rendimento (RIY) per anno"): a fee still needs a fee word in its row or section.
REDUCTION_IN_YIELD = re.compile(
    r"minderung der rendite|reduction in yield|(?:riduzione|diminuzione) (?:annua(?:le)? )?del rendimento|"
    r"(?:r[ée]duction|diminution) (?:annuelle )?du rendement|"
    r"auswirkung(?:en)? auf die rendite|impatto sul rendimento|impact on (?:the )?returns?|"
    r"incidence sur le rendement|"
    r"\b(?:\w*kosten|costs?|charges|co[uû]ts?|frais|cost[io]|spese|oneri)\b[^.:;]{0,60}?"
    r"\b(?:rendite|returns?|yield|rendement|rendimento)\b|"
    rf"\b(?:{COST_WORDS_NORDIC_SLAVIC})[^.:;]{{0,60}}?\b(?:{RETURN_WORDS_NORDIC_SLAVIC})|"
    rf"\bwpływ\w* na (?:{RETURN_WORDS_NORDIC_SLAVIC})",
    re.I,
)
# Rows that print numbers next to fee words but are not fees: KID performance scenarios, returns,
# a bank's own fee income in an annual report.
NOT_FEE = re.compile(
    r"scenario|szenario|sc[ée]nario|stress|(?:un)?favou?rable|moderate|pessimist|optimist|"
    r"sfavorevol|favorevol|d[ée]favorable|interm[ée]diaire|mittler|"
    r"rendement|rendimento|rendite\b|average return|might get back|potreste ottenere|pourriez obtenir|"
    r"zur[üu]ckerhalten|what you get|rimborso al netto|net of costs|nach abzug der kosten|"
    r"apr[èe]s d[ée]duction|"
    r"possibile rimborso|valor(?:en)?nummer|"
    # "ISIN nacional / internacional" in a transfer price list names a market of securities, not a position
    r"isin\b(?!\s+(?:(?:inter)?nacional|(?:inter)?national|(?:inter)?nazionale|domestic|foreign|"
    r"estrangeiro|extranjero|estranger))|"
    # "volatility points" is the unit an option's cost is quoted in, not the risk figure of a factsheet; so
    # is a note that opens a bracket with it and wraps ("Transaction Costs" / "(Volatility" / "Percentage")
    r"(?<!\()volatilit(?!\w*\s+(?:percentage\s+)?points)|drawdown|sharpe|value at risk|\bvar\b|"
    # whole words: "verschlossene Umschläge" (sealed envelopes) holds no loss, "bargain" no gain; the
    # strategy name "Kapitalgewinn" (capital gain) is no gain of the client
    r"wertentwicklung|realis|realiz|\bgains?\b|\bloss(?:es)?\b|(?<!kapital)gewinn|verlust|plus-value|"
    r"moins-value|dividend|"
    r"fx rate|exchange rate|tasso di cambio|wechselkurs|taux de change|"
    r"(?:close|closing|market|last|unit) price|prezzo di (?:mercato|chiusura)|"
    r"schlusskurs|cours de cl[ôo]ture|"
    # the columns of a table that shows how an investment grows after its costs
    r"\b(?:gross|net) returns?\b|\bgrowth rates?\b|\bvalue of (?:the |your )?investment|"
    r"\brentabilidad (?:media|bruta|neta)|"
    r"\bingresos totales tras\b|\binversi[óo]n anual\b|"
    rf"\b(?:{RETURN_WORDS_NORDIC_SLAVIC}|{NET_OF_COSTS_NORDIC_SLAVIC})",
    re.I,
)
# A dividend paid is no fee, but the charge for handling one is: "Spese per stacco dividendi", "Gebühr für
# Dividendengutschrift", "frais d'encaissement de dividendes". The charge is named before the dividend in
# the row label, or the label names the handling ("Accredito dividendi") under a column titled as a charge.
_CHARGE = re.compile(
    r"spes[ae]\b|commission|diritt[oi]\b|\bfees?\b|\bcharges?\b|geb[üu]hr|spesen|\bfrais\b|entgelt|"
    r"\bpreis|\bprix\b|\bcost[oi]\b",
    re.I,
)
DIVIDEND_CHARGE = re.compile(rf"(?:{_CHARGE.pattern})[^.:;]{{0,60}}?dividend\w*", re.I)
DIVIDEND_HANDLING = re.compile(
    r"\b(?:stacco|incasso|accredito|pagamento|wiederanlage|inkasso|gutschrift|encaissement|paiement|"
    r"reinvestment|collection|crediting)\b[^.:;]{0,40}?dividend\w*|dividend\w*(?:gutschrift|inkasso)",
    re.I,
)
# A section of performance scenarios: its rows are returns, whatever cost words the title holds.
SCENARIO = re.compile(
    r"scenari|szenari|sc[ée]nari|possibile rimborso|rimborso al netto|might get back|what you get|"
    r"zur[üu]ckerhalten|pourriez obtenir|potreste ottenere",
    re.I,
)
# A security's ISIN in the label: the row is a position (its price or value), not a fee.
ISIN_CODE = re.compile(r"\b[A-Z]{2}[A-Z0-9]{9}\d\b")
# Fee words that also head the columns of a position list ("Preis", "Depot"): over a row that names a
# security they do not make its figures fees.
HOLDING_HEADER = re.compile(r"price|preis|prix|prezz[oi]|depot|custod\w*|garde|tenu\w*|m[ia][nx]im\w*", re.I)
INVESTED = re.compile(
    r"invest|anlage(?:betrag|beispiel)|placement|investiss|premio|pr[äa]mie|versamento|einmalanlage|"
    r"montant minimum|mindestanlage|importo minimo di sottoscrizione|conferimento|giacenza|"
    r"mindesteinlage|einmaleinlage|minimum deposit|d[ée]p[ôo]t minimum|"
    rf"{INVESTED_NORDIC_SLAVIC}",
    re.I,
)
# "(bis 2.000 EUR Ordervolumen)", "ab 100,01 Euro vom Kurswert": the size of the order, not its fee.
ORDER_SIZE = re.compile(
    r"\s*(?:vom\s+)?(?:ordervolumen|orderwert|kurswert|transaktionsvolumen|order (?:value|volume))\b", re.I
)
# "Initial investment amount: £5000.00", "based on an investment value of US$100,000", "Montant minimal de
# versement initial 500€": the sum put in, not its cost.
INVESTED_SUM = re.compile(
    r"\b(?:investment (?:amount|value)(?: of)?|(?:client|you) invests?|versement initial|minimumanlage|"
    r"inversi[óo]n de|mindest-?transaktionsvolumen)\W*(?:CHF|EUR|USD|GBP|US)?\W*$",
    re.I,
)
# Numbers that look like money and never are. "31.03., 30.06.": days of a quarter's end; "von 8.30 bis 17.30
# Uhr": opening hours; "101 580.000 (Fassung Feb. 2026)": the printer's code of a form; "1 800 465-3863".
_DAY_MONTH = re.compile(r"(?:0?[1-9]|[12]\d|3[01])\.(?:0[1-9]|1[0-2])")
_DAY_MONTH_END = re.compile(r"\.(?:\s*(?:,|;|und\b|and\b|e\b|et\b|bis\b|[-–])|\s*$)")
_BY_DAY = re.compile(
    r"(?:\b(?:am|zum|per|vom|bis|bis zum)|\d{1,2}\.\d{2}\.\s*(?:,|;|und|and|e|et|bis|[-–]))\s*$", re.I
)
_CLOCK = re.compile(r"(?:[01]?\d|2[0-4])[.:][0-5]\d")
_CLOCK_AFTER = re.compile(
    r"\s*(?:(?:[-–]|bis|to|und|and|alle|[àa])\s*(?:[01]?\d|2[0-4])[.:][0-5]\d\s*)?(?:Uhr|hrs|o'clock)\b", re.I
)
_FORM_CODE_AFTER = re.compile(r"\s*\((?:Fassung|Stand)\b", re.I)
# "inclusive of 7% GST": tax already in the printed price ("zzgl. 20 % USt" comes on top and stays).
# "abzgl. 15 % Viel-Trader-Rabatt": what is taken off it.
_TAX_AFTER = re.compile(r"\s*(?:GST|VAT|MwSt|USt|Mehrwertsteuer|Umsatzsteuer|IVA|TVA)\b")
_INCLUDED_BEFORE = re.compile(r"\b(?:inclusive of|incl(?:\.|uding)?|inkl\.?|inklusive)\s*$", re.I)
_REDUCTION_BEFORE = re.compile(
    r"\b(?:abzgl\.|abz[üu]glich|r[ée]duction de|sconto del|discount of|reduction of|descuento del?)\s*$", re.I
)
_PHONE_AFTER = re.compile(r"[-–]\d{4}\b")
# A label that opens with the name of a fee or a total cost states a fee, also when it ends in "investments".
FEE_NAMED = re.compile(
    r"(?:(?:your\s+)?total costs?|(?:[a-z]+\s+){0,2}(?:fees?|charges?|commissions?))\b(?!\s*:?\s*$)", re.I
)
# "ammontano a 16'500 CHF", "in Höhe von EUR 12'000", "s'élèvent à", "amount to": the verb states a sum, so
# the "a" / "von" / "à" / "to" before the figure opens no band.
AMOUNTS_TO = re.compile(
    r"(?:ammonta(?:no|re)?|in h[öo]he|bel[äa]uf\w*\s+sich|s'[ée]l[èe]ve(?:nt)?|amount(?:s|ing|ed)?)\s+"
    r"(?:a|ad|von|auf|à|to)\s*(?:CHF|EUR|USD|GBP|€|\$|£)?\s*$",
    re.I,
)
BAND_WORD = re.compile(
    r"(?:\bbis\b|up to|\bab\b|\bfrom\b|\bover\b|\babove\b|fino a|\boltre\b|jusqu|au-del|\bd[èe]s\b|"
    r"\bnext\b|\bfirst\b|n[äa]chste[nr]?\b|weitere[nr]?\b|successiv[ie]\b|suivants?\b|between|\bentre\b|\btra\b|[üu]ber|\bunter\b|below|\bsotto\b|\bda\b|[<>≤≥]|"
    r"\bvon\b|\bde\b|\bdi\b|\bto\b|\ba\b|\bà\b|\bje\b|per ogni)[^\d]{0,12}$",
    re.I,
)
# The row label of a price scale: a band word, a comparison sign or a range, with a large amount of money
# ("Bis CHF 250 000", "ab 5 Millionen", "≤ CHF 50,000", "CHF 1 – 5 Mio.", "fino a 500.000", "de 100 000 à").
SCALE_BAND = re.compile(
    r"\b(?:bis|ab|von|[üu]ber|unter|up to|from|over|above|below|under|between|first|next|more than|"
    r"less than|fino a|oltre|da|sotto|sopra|tra|fra|jusqu|au-del|d[èe]s|de|entre|plus de|moins de)\b|"
    r"[<>≤≥]|\d\s*[-–—]\s*(?:CHF|EUR|USD|GBP|€)?\s*\d",
    re.I,
)
BIG_AMOUNT = re.compile(
    r"\d{1,3}(?:[ '’‘.,  ]\d{3})+(?!\d)|\d{4,}|"
    r"\d\s*(?:mio|million|millionen|milioni|milione|mln|mn|mrd|tsd|tausend|mila|k)\b",
    re.I,
)
# Interest a client earns or a yield is no fee, however its tiers are printed.
INTEREST = re.compile(
    r"zins|interest|int[ée]r[êe]t|interess[ei]|tasso|verzinsung|r[ée]mun[ée]ration|yield|coupon|cedol|"
    r"rendite|rendement|rendimento",
    re.I,
)
PHONE = re.compile(r"(?:tel|fax|phone|t[ée]l[ée]phone|telefon)\b[^\n]{0,12}$|\+\d{0,3}\s*$", re.I)
MILLION = re.compile(r"^\s*(?:mio|million|millionen|milioni|mln|mn|mrd|bn|billion)\b", re.I)
THRESHOLD = 10_000  # a band limit is a large amount; a fee "up to EUR 300" is not
# Printed right after a rate, these make it a return, not a fee ("1.91% before costs and 1.15% after costs").
RETURN_AFTER = re.compile(
    r"\W{0,3}(?:(?:before|after) costs|(?:apr[èe]s|avant) d[ée]duction|(?:vor|nach) (?:abzug der )?kosten|"
    r"(?:prima|dopo) (?:la deduzione )?dei costi|al (?:netto|lordo) dei costi)",
    re.I,
)
# Whole francs printed the Swiss way ("50.–", "2750.-") and an amount per period ("125 p.Q.") are money
# even without a currency or a decimal.
MONEY_DASH = re.compile(r"\d[.,][-–]$")
PER_PERIOD = re.compile(r"\s*p\.\s?[aqm]\.", re.I)
# "150 kr. pr. år": the krone sign after the amount makes it money, though it names no one currency (SEK,
# DKK and NOK all print it), so the amount keeps no currency.
KRONE_AFTER = re.compile(r"\s?kr\.?(?!\w)", re.I)
# An amount charged per item or period is a price whatever the row calls it ("CHF 216.20 pro Titel",
# "Euro 12,00 trimestrale", "7.50 pro Quartal und Stück", "2,5€ a contratto"). Never "per share/unit":
# that is a quote.
PER_UNIT = re.compile(
    r"\s*(?:(?:pro|per|je|par|a|à)\s+(?:titel|position|posten|quartal|jahr|monat|auftrag|transaktion|order|"
    r"contratto|contract|kontrakt|contrat|"
    r"trade|year|quarter|month|transaction|anno|trimestre|mese|operazione|ordine|ann[ée]e|an|mois|ligne|"
    r"op[ée]ration|ordre|attestation)\b|p\.\s?[aqm]\.|trimestral|semestral|annual|annuel|jährlich|"
    r"mensil|mensuel|monatlich)",
    re.I,
)
# What is added on top of a price, said right after it or in the cell stacked under it: tax ("+ 20 % MwSt.",
# "zzgl. USt", "hors TVA") or someone else's costs ("+ fremde Spesen", "plus third-party fees"). Only a price
# has something added to it, whatever its row is called.
ON_TOP = re.compile(
    r"^\W*(?:\+|zzgl\.?|zuz[üu]glich|plus|excl(?:\.|uding)?|exkl\.?|hors|oltre|pi[ùu])\s*"
    r"(?:\d+(?:[.,]\d+)?\s?%\s*)?"
    r"(?:mwst|ust\b|mehrwertsteuer|umsatzsteuer|vat\b|tva\b|iva\b|"
    r"(?:fremde?|dritt|third.party|external|de tiers|di terzi)\w*\W{0,2}"
    r"(?:spesen|kosten|geb[üu]hren|fees|charges|costs|frais|spese|costi))",
    re.I,
)
# The base a fee is charged on, not a fee: "per ogni 100 Euro di capitale", "for every EUR 1,000".
PER_BASE = re.compile(
    r"(?:\bogni|for every|pour chaque|f[üu]r jede[nm]?)\W*(?:CHF|EUR|USD|Euro|€)?\s*$", re.I
)

# A factor, not a fee: "multiplied by 1.2" (the turnover a cost example assumes).
FACTOR_BEFORE = re.compile(
    r"(?:multiplied by|multipliziert mit|moltiplicat\w* per|multipli[ée]\w* par|pomnożon\w* przez|"
    r"vynásoben\w*|multiplicera\w* med|gange\w* med)\s*$",
    re.I,
)

# A KID's rate sentence: "0.14 of the value of your investment per year" is "0.14%" whose sign the OCR lost
# on a poor copy. Only a number with decimals, no currency and at most 100 before these words (SC-5.30).
RATE_BASE_AFTER = re.compile(
    r"\s*(?:of the (?:amount|value|notional)|of your investment|des (?:Betrags?|Werts?|Nominal)|"
    r"du montant|de la valeur|de votre investissement|dell['’]\s?importo|del valore)\b",
    re.I,
)


# The end of a sentence inside a paragraph: a stop, then a capital (or an opening mark), but not after one
# capital letter ("z. B. ISIN"); or a stop after a whole word, then a figure ("... Finanzberater. 3,00 % des
# Betrags"), which an abbreviation is not ("Nr. 3", "ca. 5 %", "max. 2 %").
SENTENCE_END = re.compile(
    r"(?<![\s.(][A-ZÄÖÜ][.])(?<=[.!?])\s+(?=[A-ZÄÖÜÀ-Þ(„«“\"])|(?<=[^\W\d_]{6}[.])\s+(?=\d)"
)


@dataclass
class _Prose:
    """A paragraph: text lines stacked without a gap in one column, in one face."""

    cells: list[Cell]
    text: str = ""  # the lines joined, a word hyphenated over a line end put back together
    starts: list[int] = field(default_factory=list)  # where each line begins in ``text``

    def around(self, cell: Cell, start: int, end: int, before: int = 140, after: int = 90) -> str:
        """The paragraph's text around ``cell.text[start:end]``, that span included."""
        k = next(n for n, c in enumerate(self.cells) if c is cell)
        a, b = self.starts[k] + start, self.starts[k] + end
        return self.text[max(0, a - before) : b + after].strip()

    def sentence(self, cell: Cell, start: int, end: int) -> tuple[str, str, int]:
        """The sentence around ``cell.text[start:end]``: its text before and after that span, and which
        line of the paragraph it begins on."""
        k = next(n for n, c in enumerate(self.cells) if c is cell)
        a, b = self.starts[k] + start, self.starts[k] + end
        s0 = max((m.end() for m in SENTENCE_END.finditer(self.text) if m.end() <= a), default=0)
        m = SENTENCE_END.search(self.text, b)
        s1 = m.start() if m else len(self.text)
        first = max((n for n, st in enumerate(self.starts) if st <= s0), default=0)
        return self.text[s0:a].strip(), self.text[b:s1].strip(), first


def _prose_blocks(lines: list[Line]) -> tuple[dict[int, _Prose], set[int]]:
    """Every cell that is a line of running text, mapped to its paragraph; and the ids of the cells that
    start a stack of lines (the first line of a paragraph, of a wrapped row label, or a line alone).

    A paragraph is a stack of text lines with the same left edge (a first line may hang or indent a
    little), the same size and weight and no gap between them. Unlike the stacked labels of a table
    column, its lines run to the column's right edge and it holds more words than a wrapped title:
    more than 20, or 16 over three lines, or 10 that end in a full stop; lines of five words or more
    on average; a comma or a stop somewhere after a word; most lines but the last at least three quarters
    as wide as the widest; under a third of the lines opening with a figure."""
    cells = sorted(
        (c for ln in lines for c in ln.cells if _has_letters(c.text)), key=lambda c: (c.bbox[1], c.bbox[0])
    )
    chains: list[list[Cell]] = []
    for c in cells:
        h = max(c.bbox[3] - c.bbox[1], 4.0)
        for chain in reversed(chains[-80:]):
            p = chain[-1]
            gap = c.bbox[1] - p.bbox[3]
            if (
                abs(p.bbox[0] - c.bbox[0]) <= 6
                and -0.5 * h < gap <= 0.6 * h
                and c.bbox[1] > p.bbox[1] + 0.5 * h
                and abs(p.size - c.size) <= 0.6
                and p.bold == c.bold
                # a numbered title in the text's own face ("III. Effetto dei costi sul rendimento") is a
                # short line over a line that opens a sentence: it heads the paragraph, it is no line of it
                and not (
                    len(chain) == 1
                    and NUMBERED.match(p.text)
                    and c.text[:1].isupper()
                    and not p.text.rstrip().endswith((".", ",", ";", ":"))
                    and p.bbox[2] - p.bbox[0] < 0.75 * (c.bbox[2] - c.bbox[0])
                )
            ):
                chain.append(c)
                break
        else:
            chains.append([c])
    out: dict[int, _Prose] = {}
    for chain in chains:
        n = sum(len(c.text.split()) for c in chain)
        widths = [c.bbox[2] - c.bbox[0] for c in chain]
        full = sum(1 for w in widths[:-1] if w >= 0.75 * max(widths))
        if (
            len(chain) < 2
            or not (n > 20 or (len(chain) >= 3 and n >= 16) or (n >= 10 and chain[-1].text.endswith(".")))
            or n < 5 * len(chain)
            or not re.search(r"[^\W\d_]{2}[.,;:](?:\s|$)", " ".join(c.text for c in chain))
            or full * 5 < 3 * (len(chain) - 1)
            or all(c.bold for c in chain)
            # the cells of a price column open with their figure ("CHF 80 pour les achats ...")
            or 3 * sum(1 for c in chain if re.match(r"\W*(?:[A-Z]{3}\s)?\d", c.text)) > len(chain)
        ):
            continue
        block = _Prose(chain)
        for c in chain:
            hyphen = re.search(r"[^\W\d_]-$", block.text) and c.text[:1].islower()
            block.text = block.text[:-1] if hyphen else f"{block.text} " if block.text else ""
            block.starts.append(len(block.text))
            block.text += c.text
        out.update((id(c), block) for c in chain)
    return out, {id(chain[0]) for chain in chains}


def _prose_header(
    lines: list[Line], top: int, block: _Prose, prose: dict[int, _Prose], vals_by_line: list[list[_Val]]
) -> Cell | None:
    """The title of the column a paragraph is printed in ("Fee description", "Erläuterung"): going up from
    the paragraph's first line, past the other paragraphs and short notes of the column, the first cell
    over it on a row of two or more cells without figures. A line of its own in another face ends the
    search: that is a section title, found as the heading."""
    first = block.cells[0]
    span = (min(c.bbox[0] for c in block.cells), max(c.bbox[2] for c in block.cells))
    for j in range(top - 1, max(-1, top - 120), -1):
        over = [
            c for c in lines[j].cells if _overlap(span, (c.bbox[0], c.bbox[2])) > 0 and _has_letters(c.text)
        ]
        if not over or id(over[0]) in prose or any(w.cell in over for w in vals_by_line[j]):
            continue
        c = over[0]
        if len(lines[j].cells) >= 2 and not vals_by_line[j] and len(c.text.split()) <= 10:
            return c
        if len(lines[j].cells) == 1 and (c.bold != first.bold or c.size > first.size + 0.6):
            return None
    return None


def _lost_percent(n: PrintedNumber, after: str) -> PrintedNumber:
    """The number as a rate when the OCR dropped its "%" in a KID rate sentence, else unchanged."""
    if n.unit or n.currency or "." not in n.text.replace(",", ".") or abs(n.value) > 100:
        return n
    return replace(n, unit="%", text=f"{n.text}%") if RATE_BASE_AFTER.match(after) else n


@dataclass
class _Val:
    num: PrintedNumber
    cell: Cell
    bbox: tuple[float, float, float, float]
    weak: bool = False  # a bare integer alone in its cell: a fee only under an amount/currency header
    unit_cell: Cell | None = None  # the cell right of the number that prints only its unit ("0.30 | %")
    ranged: bool = False  # an end of a range "0 - 1" that fills its cell: a rate under a percent header


def _has_letters(s: str) -> bool:
    return bool(re.search(r"[^\W\d_]{2,}", s))


def _overlap(a: tuple[float, float], b: tuple[float, float]) -> float:
    return max(0.0, min(a[1], b[1]) - max(a[0], b[0]))


def _num_bbox(cell: Cell, n: PrintedNumber) -> tuple[float, float, float, float]:
    """Box of the number inside its cell, by character share; the cell box when the cell is the number."""
    x0, y0, x1, y1 = cell.bbox
    t = cell.text
    if not t or (n.start == 0 and n.end >= len(t.rstrip())):
        return cell.bbox
    if cell.words:  # exact: the reader's word boxes that the number spans
        ends = [*(o for o, _ in cell.words[1:]), len(t) + 1]
        hit = [b for (o, b), e in zip(cell.words, ends, strict=True) if o < n.end and e - 1 > n.start]
        if hit:
            return (
                min(b[0] for b in hit),
                min(b[1] for b in hit),
                max(b[2] for b in hit),
                max(b[3] for b in hit),
            )
    w = (x1 - x0) / max(len(t), 1)
    return (round(x0 + w * n.start, 2), y0, round(x0 + w * n.end, 2), y1)


def _never_money(n: PrintedNumber, before: str, after: str) -> bool:
    """A day and month, a time of day, a form's print code or a phone number."""
    if n.is_rate or n.currency:
        return False
    text = n.text.strip()
    if _DAY_MONTH.fullmatch(text) and _DAY_MONTH_END.match(after) and _BY_DAY.search(before[-20:]):
        return True
    if _CLOCK.fullmatch(text) and _CLOCK_AFTER.match(after):
        return True
    return bool(_FORM_CODE_AFTER.match(after) or _PHONE_AFTER.match(after))


def _accepted(n: PrintedNumber, before: str, after: str = "", year_ok: bool = False) -> bool:
    """A rate or a money-looking amount. Bare integers (counts, years, footnotes, page numbers),
    rates above 100 % and tier thresholds are not fee values."""
    if RETURN_AFTER.match(after) or PER_BASE.search(before[-25:]) or FACTOR_BEFORE.search(before[-25:]):
        return False
    if n.unit == "bp":
        return n.value <= 1000
    if n.unit == "ct":  # "3 centesimi ogni 100 Euro": a price in cents
        return abs(n.value) < 100
    if n.is_rate:
        tax_included = _TAX_AFTER.match(after) and _INCLUDED_BEFORE.search(before[-15:])
        return abs(n.value) <= 100 and not (tax_included or _REDUCTION_BEFORE.search(before[-25:]))
    dash = bool(MONEY_DASH.search(n.text))
    if not (n.formatted or dash or PER_PERIOD.match(after) or KRONE_AFTER.match(after)):
        return False
    if (
        not year_ok
        and not dash
        and n.currency is None
        and n.value == n.value.to_integral_value()
        and 1900 <= n.value <= 2100
        and not re.search(r"\d[.,]\d{1,2}$", n.text)  # "1 965,00" is an amount: a year has no decimals
    ):
        return False  # a year printed with a separator ("2,025") is rare, a year is not
    if MILLION.match(after) or PHONE.search(before[-20:]) or _never_money(n, before, after):
        return False  # "CHF 2 million" is a band limit, "+41 61 205" a phone number
    if abs(n.value) >= THRESHOLD and (
        (BAND_WORD.search(before[-30:]) and not AMOUNTS_TO.search(before[-40:]))
        or INVESTED.search(before[-25:])
        or re.search(r"minim", before[-40:], re.I)
    ):
        return False  # "bis CHF 500'000" is a band limit, "Anlagebeispiel 10 000 CHF" the example investment
    if ORDER_SIZE.match(after) or INVESTED_SUM.search(before):
        return False
    if FEE_NAMED.match(before.strip()):
        return True  # "Trading fees - you pay these when you buy some investments | $20.00"
    return not (INVESTED.search(before[-15:]) or INVESTED.match(after.strip()[:12]))


def _bare_amount(n: PrintedNumber, cell_text: str) -> bool:
    """``600`` or ``(600)`` alone in a table cell: maybe an amount, decided later by its column header."""
    return (
        not n.is_rate
        and not n.formatted
        # a printed "0" in an amount column is a figure the document states, not a missing one
        and (n.value == 0 or 10 <= abs(n.value) < 10_000_000)
        and not 1900 <= abs(n.value) <= 2100
        # alone, or one of a keyed list of bare numbers: "A: 13 | B: 13 | C: 13"
        and all(
            re.fullmatch(r"(?:(?:[A-Za-z]\s*:\s*)?\(?-?\d+\)?-?)?", part.strip())
            for part in cell_text.split("|")
        )
    )


# The unit printed once for a whole row or column ("Einmalige Kosten ... in %", "Ongoing (%)"), SC-5.31.
# "en %" (French, Spanish) and "em %" name the unit like "in %" does.
# So does a header that opens with the sign: "% of investment", "% du montant", "% dell'importo", "% des
# Anlagebetrags", "% vom Betrag". A type cell that ends in the sign does too: "Comm. %", "Commissione %".
PERCENT_HEADER = re.compile(
    r"\(\s*%\s*\)|\[\s*%\s*\]|\b(?:in|en|em)\s*%|%\s*p\.?\s*a\.?|(?<=[^\W\d_]{2}\.|[^\W\d_]{3}) %$|"
    r"\b(?:in|en)\s+(?:prozent|percent|pourcentage|percentuale|porcentaje)\b|"
    r"^\s*%\s*(?:of|du|des?|del|dell[aeo']?|vo[nm]|der|sobre|van|over)\b",
    re.I,
)
CURRENCY_HEADER = re.compile(r"\b(?:CHF|EUR|USD|GBP)\b|€|\$|£")
# A cell that states a price in words ("Gratuita"): a table row, not a column title.
FREE = re.compile(
    r"^(?:gratuit[aeoi]?s?|gratis|kostenlos|kostenfrei|free(?: of charge)?|inklusive|inclus[aei]?s?|incluso|"
    r"offert[aei]?s?)\b|"
    # the same in a short cell: free in other words, or a price given on request, not printed
    r"^(?:included|inbegriffen|geb[üu]hrenfrei|spesenfrei|compris(?:es?)?|compres[oaie]|esent[ei]|no charge|"
    r"(?:up)?on request|auf anfrage|nach (?:aufwand|vereinbarung)|[as]u richiesta|sur demande)\b"
    r"(?=(?:\W+\w+){0,2}\W*$)",
    re.I,
)
# A cell that says no price applies: on a row of figures it fills a value cell, it heads no column.
NO_PRICE = re.compile(
    r"^(?:n\.?\s?/?\s?[ad]\.?|not applicable|non applicabile|non applicable|nicht anwendbar|entf[äa]llt|"
    r"sans objet|non previst[oa]|nicht vorgesehen|no aplica(?:ble)?|[-–—])$",
    re.I,
)
# A sub-header that is only the unit of its column.
UNIT_ONLY = ("%", "€", "$", "£")
UNIT_NOTE = re.compile(r"^%\s?[1-9¹²³*]$")
AMOUNT_HEADER = re.compile(r"\b(?:CHF|EUR|USD|GBP)\b|amount|betrag|importo|montant|€|\$|£", re.I)
# The currency printed once at the end of a row label: "Risikokosten kumuliert in CHF", "Costi (EUR)".
LABEL_CURRENCY = re.compile(r"\b(CHF|EUR|USD|GBP)\)?\s*$")
# "8.2 Condizioni per ..." or "8.2" in its own cell before the title: a section number, never an amount.
NUMBERING = re.compile(r"^\d{1,2}(?:\.\d{1,2}){1,3}\.?(?:\s+[^\W\d_]|$)")


def _section_number(line: Line, k: int, n: PrintedNumber) -> bool:
    """The number opens the line as the numbering of a heading (words follow, in this cell or the next)."""
    c = line.cells[k]
    if k or n.start or n.unit or n.currency or not NUMBERING.match(c.text.strip()):
        return False
    rest = c.text[n.end :].strip(" .") or (line.cells[1].text if len(line.cells) > 1 else "")
    return bool(re.match(r"[^\W\d_]{2,}", rest.strip()))


# "In Euro (3)", "Costs (1)": one digit in brackets after a word is a footnote mark, not a negative amount.
FOOTNOTE_MARK = re.compile(r"[^\W\d_]\s*\(\d\)$")
# what stands between the two ends of a range: a dash, or "to" in the document's language ("0,2 bis 3,0%")
BAND_TO = re.compile(r"\s+(?:bis|to|à|al?)\s+(?:(?:CHF|EUR|USD|GBP)\s+)?", re.I)
RANGE_DASH = re.compile(r"\s*[-–—]\s*|\s+(?:bis|to|à|al?)\s+", re.I)


def _range_ends(text: str, nums: list[PrintedNumber]) -> tuple[list[PrintedNumber], set[int]]:
    """The cell's numbers, with the unit a range prints once given to both ends ("0.12 - 3.14%",
    "USD 120 - 3,140"), and the indexes of the ends of a range that fills its cell and prints no unit at
    all ("0 - 1": rates under a percent header, see ``_Val.ranged``).

    A range is two numbers around a dash, the first the smaller. Inside a longer text a bare integer
    before the dash is part of the label ("Class 2 - 0.50%"), so only a figure with decimals or a currency
    opens a range there."""
    nums = list(nums)
    bare: set[int] = set()
    for k in range(len(nums) - 1):
        a, b = nums[k], nums[k + 1]
        if not RANGE_DASH.fullmatch(text[a.end : b.start]) or a.value >= b.value:
            continue
        whole = len(nums) == 2 and not text[: a.start].strip() and not text[b.end :].strip()
        if not (whole or a.formatted):
            continue
        if b.unit == "%" and not (a.unit or a.currency):
            nums[k] = replace(a, unit="%", text=f"{a.text}%")
        elif a.currency and not (b.unit or b.currency):
            nums[k + 1] = replace(b, currency=a.currency)
        elif b.currency and not (a.unit or a.currency):
            nums[k] = replace(a, currency=b.currency)
        elif whole and not (a.unit or a.currency or b.unit or b.currency):
            bare = {k, k + 1}
    return nums, bare


# The total-costs row of a KID ("Kosten insgesamt", "Costi totali"), in the languages the app reads.
TOTAL_COSTS = re.compile(
    r"total costs?\b|kosten insgesamt|gesamtkosten|costi totali|(?:co[uû]ts|frais) totaux|co[uû]t total|"
    r"cost(?:e|o)s totales|costos totals|custos totais|totale kosten|totala kostnader|"
    r"samlede omkostninger|celkov[ée] náklady|náklady celkem|łączne koszty|koszty (?:całkowite|łącznie)",
    re.I,
)


def _cost_ranges(text: str, nums: list[PrintedNumber]) -> dict[int, PrintedNumber]:
    """The ends of the money ranges in a cell of a total-costs row, by index: "307 - 339",
    "6 070 -11 850 kr" (the dash is no minus sign), whatever their size and with or without a currency."""
    out: dict[int, PrintedNumber] = {}
    for k, (a, b) in enumerate(itertools.pairwise(nums)):
        gap = text[a.end : b.start] + ("-" if b.value < 0 else "")
        if k in out or a.unit or b.unit or not RANGE_DASH.fullmatch(gap) or not 0 <= a.value < abs(b.value):
            continue
        currency = a.currency or b.currency
        out[k] = replace(a, currency=currency)
        out[k + 1] = replace(b, value=abs(b.value), text=b.text.lstrip("-–—"), currency=currency)
    return out


# A cell that is only the unit of the number printed in the cell before it: a price list sets units in
# their own column ("0.30 | %", "25 | DKK", "0.01 | USD/Share").
UNIT_CELL = re.compile(rf"(?P<unit>%|‰|(?i:bps?)|{CCY})(?:\s?/\s?[^\W\d_]+\.?)?")
# "Price < 1 CAD: 4 CAD": the number after a comparison sign is the limit of a band, not what is charged.
LIMIT_BEFORE = re.compile(rf"[^\W\d_]\s*[<>≤≥]\s*(?:{CCY}\s*)?$")


# A limit stated beside a value on its row, in its own cell: "0.05 % | min. | 3 | EUR".
ROW_LIMIT = re.compile(
    r"(?<![^\W\d_])(?:min|max|mind)\.(?:\s|$)|\b(?:minim|maxim|massim|mindest|h[öo]chst)", re.I
)


def _wordy_stacks(lines: list[Line]) -> dict[int, int]:
    """Cells that are text lines of one wrapped cell, mapped to a number per stack: same left edge, no gap
    between them, and the lines hold words (a column of plain figures is a stack of rows instead)."""

    def wordy(c: Cell) -> bool:
        return len(re.findall(r"[^\W\d_]{3,}", c.text)) >= 2

    out: dict[int, int] = {}
    for j, ln in enumerate(lines):
        for c in ln.cells:
            if not _has_letters(c.text):
                continue
            h = max(c.bbox[3] - c.bbox[1], 4.0)
            up = next(
                (
                    d
                    for k in range(j - 1, max(-1, j - 3), -1)
                    for d in lines[k].cells
                    if id(d) in out
                    and abs(d.bbox[0] - c.bbox[0]) < 3
                    and -0.5 * h < c.bbox[1] - d.bbox[3] <= 0.6 * h
                ),
                None,
            )
            # a line of few words goes on a cell only after a line that ends mid-sentence ("... massimo")
            if up is not None and (wordy(c) or up.text.rstrip()[-1:].isalpha()):
                out[id(c)] = out[id(up)]
            elif wordy(c):
                out[id(c)] = len(out)
    return out


def _limit_in_cell(lines: list[Line], i: int, cell: Cell, reach: int = 2) -> bool:
    """A value cell wrapped over text lines states a limit on another of its lines: "0,70 % calcolato sul
    controvalore di / mercato (minimo 11,93 Euro massimo / 999.999,99 Euro)". The lines of one cell share
    their left edge and are stacked without a gap; every figure of such a cell is part of the price."""
    h = max(cell.bbox[3] - cell.bbox[1], 4.0)
    for step in (-1, 1):
        last = cell
        for j in range(i + step, max(-1, min(len(lines), i + step * (reach + 1))), step):
            c = next((d for d in lines[j].cells if abs(d.bbox[0] - cell.bbox[0]) < 3), None)
            if c is None:
                continue
            gap = (last.bbox[1] - c.bbox[3]) if step < 0 else (c.bbox[1] - last.bbox[3])
            if not -0.5 * h < gap <= 0.6 * h:
                break
            if ROW_LIMIT.search(c.text):
                return True
            last = c
    return False


def _unit_from_cell(line: Line, k: int, n: PrintedNumber) -> tuple[PrintedNumber, Cell | None]:
    """The number with the unit of the next cell, when the number fills its cell and prints none."""
    c = line.cells[k]
    if n.unit or n.currency or c.text.strip() != n.text or k + 1 >= len(line.cells):
        return n, None
    nxt = line.cells[k + 1]
    m = UNIT_CELL.fullmatch(nxt.text.strip())
    if not m:
        return n, None
    read = find_numbers(f"{n.text} {m.group('unit')}")
    if len(read) != 1 or not (read[0].unit or read[0].currency):
        return n, None
    return replace(n, unit=read[0].unit, currency=read[0].currency, text=f"{n.text} {nxt.text.strip()}"), nxt


# A row label that is only the limit word: the row prints the minimum (or maximum) price of each column.
LIMIT_LABEL = re.compile(
    r"(?:min|max)\.?|minim(?:um|o|a|al)|maxim(?:um|al)|massim[oa]|mindestens|h[öo]chstens", re.I
)


# "$0 - $10,000", "$100,001 and above" alone in the first cell of a row: a band of the sum traded.
_MONEY = r"(?:CHF|EUR|USD|GBP|€|\$|£)?\s*\d[\d.,'’ ]*"
SUM_BAND = re.compile(
    rf"\s*{_MONEY}\s*[-–—]\s*{_MONEY}\s*|\s*{_MONEY}\s*(?:and|or) (?:above|more|over)\s*", re.I
)


def _sum_band(line: Line) -> bool:
    """The row opens with a band of sums and prints its price in a further cell."""
    first = line.cells[0].text if line.cells else ""
    if len(line.cells) < 2 or not SUM_BAND.fullmatch(first):
        return False
    nums = [n.value for n in find_numbers(first)]
    return bool(nums) and max(nums) >= 1000 and (len(nums) == 1 or nums[0] < nums[-1])


# The words of a row label that is only a band of money: "Da 1.001 a 1.500 EUR", "Fino a 500 EUR", "Oltre
# 2.000 EUR", "Bis CHF 500", "From 501 to 1,000", "De 501 à 1 000 €".
BAND_ONLY = re.compile(
    r"bis|ab|von|und|[üu]ber|unter|zwischen|up|to|from|over|above|below|under|between|and|more|less|than|"
    r"fino|a|ad|al|oltre|da|sotto|sopra|tra|fra|e|ed|jusqu|au|del[àa]|d[èe]s|de|à|et|entre|plus|moins|"
    r"desde|hasta|m[áa]s|menos|y|que|[<>≤≥]",
    re.I,
)


def _band_label(cell: Cell) -> bool:
    """The cell is a band of money and nothing else: band words, amounts and currencies, with both ends
    ("25 001 bis 50 000") or opened by a band word ("Oltre 2.000 EUR"). "EUR 43 bis" opens with its one
    amount: the low end of a cost range whose high end is printed under it."""
    nums = find_numbers(cell.text)
    if len(nums) < 2 and not (nums and _has_letters(CURRENCY_HEADER.sub(" ", cell.text[: nums[0].start]))):
        return False
    rest = cell.text
    for n in reversed(nums):
        rest = rest[: n.start] + " " + rest[n.end :]
    words = [w for w in re.split(r"[\s'’.,:;–—-]+", CURRENCY_HEADER.sub(" ", rest)) if w]
    return bool(nums) and bool(words) and all(BAND_ONLY.fullmatch(w) for w in words)


def _values(line: Line, above: list[_Val] | None = None) -> list[_Val]:
    """The fee values of a line. ``above``: the values of the valued row printed right over it."""
    out = []
    yearish = []  # amounts between 1,900 and 2,100: fee values only on a row of other amounts
    high = []  # rates above 100 % alone in their cell: fee values only beside other rates of the row
    left = ""
    # "Minimum | CHF 9'000 | CHF 11'000 | CHF 12'500" under the rate bands of a grid: minimum fees, of
    # any size. "Minimum investment | CHF 750'000" names the money put in and stays a base.
    limit_row = len(line.cells) >= 3 and bool(LIMIT_LABEL.fullmatch(line.cells[0].text.strip(" :")))
    totals = bool(line.cells) and bool(TOTAL_COSTS.match(line.cells[0].text.strip()))
    band = _sum_band(line)
    for k, c in enumerate(line.cells):
        if band and not k:
            left = c.text
            continue
        nums, bare = _range_ends(c.text, find_numbers(c.text))
        costs = _cost_ranges(c.text, nums) if totals and k else {}
        for at, n in enumerate(nums):
            if at in costs:
                out.append(_Val(costs[at], c, _num_bbox(c, costs[at])))
                continue
            n = _lost_percent(n, c.text[n.end :])
            n, unit_cell = _unit_from_cell(line, k, n)
            if _section_number(line, k, n) or FOOTNOTE_MARK.search(c.text[: n.end]):
                continue
            if LIMIT_BEFORE.search(c.text[: n.start]) and not n.is_rate:
                continue
            if n.unit == "" and n.currency is None and MILLION.match(c.text[n.end :]):
                continue
            # "25 001 bis 50 000": the lower end of a band of large amounts, written with a word
            upper = nums[at + 1] if at + 1 < len(nums) else None
            if (
                upper is not None
                and not (n.unit or n.currency or upper.is_rate)
                and n.value < upper.value >= THRESHOLD
                and BAND_TO.fullmatch(c.text[n.end : upper.start])
            ):
                continue
            if _accepted(n, f"{left} {c.text[: n.start]}", c.text[n.end :]):
                out.append(_Val(n, c, _num_bbox(c, n), unit_cell=unit_cell))
            elif _bare_amount(n, c.text):
                out.append(_Val(n, c, _num_bbox(c, n), weak=True))
            elif at in bare and abs(n.value) <= 100:
                out.append(_Val(n, c, _num_bbox(c, n), weak=True, ranged=True))
            elif n.unit == "%" and 100 < abs(n.value) <= 1000 and c.text.strip() == n.text.strip():
                high.append(_Val(n, c, c.bbox))
            elif c.text.strip() == n.text.strip() and _accepted(
                n, f"{left} {c.text[: n.start]}", c.text[n.end :], year_ok=True
            ):
                yearish.append(_Val(n, c, _num_bbox(c, n)))
        if not (limit_row and k == 0):
            left = f"{left} {c.text}"
    # "Da 1.001 a 1.500 EUR | 9,9 USD": the amounts in a first cell that is only a band are the row
    # label of the prices printed beside it
    lead = line.cells[0] if line.cells else None
    if any(v.cell is not lead for v in out) and any(v.cell is lead for v in out) and _band_label(lead):
        out = [v for v in out if v.cell is not lead]
    # a cost grid of a leveraged product prints "-198.01%" beside "-99.01%": the same column kind
    # "2.000" alone in its cell on a row of money amounts ("2.000 | 8.000 | 2.500") is an amount, not a year
    if yearish and sum(1 for v in out if not v.weak and not v.num.is_rate and v.num.formatted) >= 2:
        out = sorted([*out, *yearish], key=lambda v: v.bbox[0])
    # ... and a column of rates runs past 100 % down a cost grid ("100.00%" over "125.00%"): each high rate
    # stands under a rate of the row above
    under = [w for w in above or [] if w.num.unit == "%"]
    if high and (
        sum(1 for v in out if v.num.unit == "%") >= 2
        or (
            len(high) >= 2
            and all(
                any(_overlap((v.bbox[0], v.bbox[2]), (w.bbox[0], w.bbox[2])) > 0 for w in under) for v in high
            )
        )
    ):
        out = sorted([*out, *high], key=lambda v: v.bbox[0])
    # a band range "500'000 - 1'000'000" is a label, both ends; a hyphen after a space and right before
    # the next figure is its minus sign ("-87,071.73 -11.66": debits on a statement row), not a range
    big = [v for v in out if not v.num.is_rate and abs(v.num.value) >= THRESHOLD]
    if len(big) >= 2 and not totals and re.search(r"\d(?:\s*–\s*|\s*-\s+|-)(?:CHF|EUR|USD)?\s*\d", line.text):
        out = [v for v in out if v not in big]
    return out


def _height(line: Line) -> float:
    return max(line.bbox[3] - line.bbox[1], 4.0)


def _in(
    box: tuple[float, float, float, float], region: tuple[float, float, float, float], pad: float = 3
) -> bool:
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return region[0] - pad <= cx <= region[2] + pad and region[1] - pad <= cy <= region[3] + pad


def _same_column(a: Cell, b: Cell) -> bool:
    """Two cells of one text column: same left edge, or same centre (lines of a centred label)."""
    return abs(a.bbox[0] - b.bbox[0]) < 4 or abs(a.bbox[0] + a.bbox[2] - b.bbox[0] - b.bbox[2]) < 4


def _block(column: list[Cell], anchor: Cell, h: float, valued: set[int]) -> list[Cell]:
    """The anchor plus the tightly stacked lines of the same cell above and below it (a wrapped label).
    Growth stops at a gap of about half a line, or at a line that has a value in the same column as the
    value being labelled (that line is another row of the table). A label set with wide line spacing still
    grows downwards while its lines are clearly closer to each other than the table's rows are."""
    i = column.index(anchor)
    block = [anchor]
    pitch = anchor.bbox[1] - column[i - 1].bbox[1] if i else 0.0  # from the row above to this row
    for step in (-1, 1):
        j, last = i + step, anchor
        while 0 <= j < len(column):
            c = column[j]
            gap = (last.bbox[1] - c.bbox[3]) if step < 0 else (c.bbox[1] - last.bbox[3])
            spaced = step > 0 and gap <= 0.8 * h and c.bbox[1] - last.bbox[1] <= 0.7 * pitch
            if (gap > 0.45 * h and not spaced) or gap < -h or id(c) in valued:
                break
            block.append(c)
            last, j = c, j + step
    return sorted(block, key=lambda c: c.bbox[1])


def _label_cells(
    text_cells: list[Cell],
    v: _Val,
    h: float,
    rows: dict[int, list[tuple[float, float]]],
    alone: frozenset[int] = frozenset(),
    bare: tuple[tuple[float, list[tuple[float, float]]], ...] = (),
) -> tuple[list[Cell], list[Cell]]:
    """(label cells, description cells) for a value.

    Label: the text cells left of the value on its row, one block per column (each grown over wrapped
    lines). When the row has no text, the nearest label lines within ~1.5 lines above or below, per
    column (a label printed beside a block of values, or values centred against a wrapped label).
    Long blocks (more than 12 words) are descriptions: kept as context, not as the label.
    ``alone`` holds the ids of the cells that are the only cell of their text line. ``bare`` lists the
    value lines that print no label of their own (y-centre, x-spans of their values): such a line takes
    the label lines nearest to it, so a label line nearer to another bare line of the value's column is
    that row's label, not more of this one ("Costs for the period in EUR" around one line of figures,
    "Costs for the period in %" around the next)."""
    yc = (v.bbox[1] + v.bbox[3]) / 2
    col_x = (v.bbox[0] - 2, v.bbox[2] + 2)
    peers = [y for y, spans in bare if abs(y - yc) > 0.6 * h and any(_overlap(col_x, sp) > 0 for sp in spans)]

    def theirs(c: Cell) -> bool:
        cy = (c.bbox[1] + c.bbox[3]) / 2
        return any(abs(cy - y) < abs(cy - yc) - 0.5 for y in peers)

    left = [c for c in text_cells if c.bbox[2] <= v.bbox[0] + 1]
    same = [c for c in left if abs((c.bbox[1] + c.bbox[3]) / 2 - yc) <= 0.6 * h]
    near = [c for c in left if abs((c.bbox[1] + c.bbox[3]) / 2 - yc) <= 1.6 * h and not theirs(c)]
    pool = same or near
    if same and all(LABEL_CURRENCY.fullmatch(c.text.strip()) for c in same):
        # "EUR | 500.--" names no fee: the label is the line printed alone at mid-height beside the row
        pool = same + [c for c in near if id(c) in alone and c not in same]
    label: list[Cell] = []
    desc: list[Cell] = []
    if same:  # a group label printed once beside several rows ("Einmalige Kosten / ohne Risikokosten in %")
        first = min(c.bbox[0] for c in same)
        over = [c for c in left if c.bbox[2] < first and c.bbox[1] < yc and c.bbox[3] >= v.bbox[1] - 0.3 * h]
        if over:
            anchor = max(over, key=lambda c: c.bbox[3])
            column = sorted((d for d in left if _same_column(d, anchor)), key=lambda d: d.bbox[1])
            block = [d for d in _block(column, anchor, h, set()) if d.bbox[1] <= anchor.bbox[1]]
            if sum(len(d.text.split()) for d in block) <= 12:
                label.extend(block)
    taken: set[int] = set()
    for c in sorted(pool, key=lambda c: c.bbox[0]):
        if id(c) in taken:
            continue
        col = [d for d in pool if _same_column(d, c)]
        anchor = min(col, key=lambda d: abs((d.bbox[1] + d.bbox[3]) / 2 - yc))
        column = sorted((d for d in left if _same_column(d, anchor)), key=lambda d: d.bbox[1])
        other_rows = {
            cid
            for cid, spans in rows.items()
            if cid != id(anchor) and any(_overlap(col_x, sp) > 0 for sp in spans)
        } | {
            id(d)
            for d in column
            # ... and so is a dash-led item that prints a figure of its own ("- vendita automatica | 5,00")
            if d is not anchor and (theirs(d) or (rows.get(id(d)) and CHILD_ROW.match(d.text)))
        }
        # centred lines of one wrapped label start at different x: the block was taken with its first line
        block = [d for d in _block(column, anchor, h, other_rows) if id(d) not in taken and d not in label]
        taken.update(id(d) for d in (*col, *block))
        words = sum(len(d.text.split()) for d in block)
        if words <= 12:
            label.extend(block)
            continue
        # a row label wrapped into a long note ("Spese di custodia ... / comprensive delle operazioni ...")
        # keeps its own line as the label; the rest is description (SC-5.41)
        own = abs((anchor.bbox[1] + anchor.bbox[3]) / 2 - yc) <= 0.6 * h and len(anchor.text.split()) <= 12
        label.extend([anchor] if own else [])
        desc.extend(d for d in block if not (own and d is anchor))
    return label, desc


def _title_row(line: Line) -> bool:
    """A row of two or more short column titles: words, maybe with a number each ("1 an | 2 ans | 5 ans").
    One number alone is a key and its value ("Anlagehorizont | 10 Jahre"), not a series of titles."""
    short = all(
        len(c.text.split()) <= 5 and (_has_letters(c.text) or c.text.strip() in UNIT_ONLY) for c in line.cells
    )
    return len(line.cells) >= 2 and short and sum(1 for c in line.cells if find_numbers(c.text)) != 1


def _fullest(vals_by_line: list[list[_Val]], i: int, reach: int = 15) -> list[_Val]:
    """The values of the fullest row near row ``i`` (itself on a tie): the grid's columns, when some rows
    leave cells empty."""
    near = range(max(0, i - reach), min(len(vals_by_line), i + reach + 1))
    return max((vals_by_line[k] for k in near), key=lambda vs: (len(vs), vs is vals_by_line[i]))


def _column_index(v: _Val, columns: list[_Val]) -> int | None:
    """Which of the grid's columns (the values of its fullest row) the value sits in."""
    span = (v.bbox[0], v.bbox[2])
    best = max(range(len(columns)), key=lambda k: _overlap(span, (columns[k].bbox[0], columns[k].bbox[2])))
    return best if _overlap(span, (columns[best].bbox[0], columns[best].bbox[2])) > 0 else None


def _shared_title(titles: list, n: int, idx: int | None):
    """``n`` columns under ``m`` titles, ``n`` a multiple of ``m``: every title heads ``n / m`` columns
    (an amount and a percent column per period), wherever it is printed over them. None otherwise."""
    m = len(titles)
    if idx is None or m < 2 or n < 2 * m or n % m:
        return None
    return titles[idx // (n // m)]


def _band_cell(line: Line, vals: list[_Val], v: _Val, first_x: float, columns: list[_Val]) -> Cell | None:
    """The title that owns the value's x-position on a row of column titles. When the grid has a whole
    multiple of columns per title ("0 giorni | 1 giorno" over "0 | 0% | -3.20 | -6.17%") the titles share
    the columns evenly. Otherwise a title owns the band from its left edge to the next title's left edge,
    so a left-aligned title sits over right-aligned figures it does not overlap. Only on a row of two or
    more short titles without figures; never the title of the row-label column (the one that starts where
    the value's row starts)."""
    if vals or len(line.cells) < 2:
        return None
    if columns and _title_row(line):
        over = [c for c in line.cells if c.bbox[2] > columns[0].bbox[0] - 2]
        shared = _shared_title(over, len(columns), _column_index(v, columns))
        if shared is not None:
            return shared
    # a number in every title is a series ("3 mesi | 1 anno | 2 anni"); one in some is a row of figures
    series = _title_row(line) and sum(1 for c in line.cells if find_numbers(c.text)) >= len(line.cells) - 1
    if any(
        len(c.text.split()) > 5 or not _has_letters(c.text) or (find_numbers(c.text) and not series)
        for c in line.cells
    ):
        return None
    if len(columns) >= 2 and line.bbox[2] <= columns[0].bbox[0]:
        # every word ends left of the grid's first figure column: a justified row label split into
        # words ("(Atene), | Irlanda | (Dublino), | Lussemburgo"), not titles over several columns
        return None
    xc = (v.bbox[0] + v.bbox[2]) / 2
    owner = next((c for c in reversed(line.cells) if c.bbox[0] <= xc), None)
    if owner is None or abs(owner.bbox[0] - first_x) < 4:
        return None
    return owner


def _header_above(
    lines: list[Line], i: int, v: _Val, vals_by_line: list[list[_Val]], region: tuple | None
) -> tuple[str, Cell | None, str, str]:
    """Column header: the nearest text above that sits over the value's column, on a line without values
    in that column, or that owns the column's band on a row of titles. Inside a detected table region the
    search stops at the region's top.
    Returns that cell's text, the cell, the whole header when it wraps over several lines, and the group
    title printed above it (see ``_group_header``). The whole header is the cell plus the cells stacked
    tightly around it ("Sie lösen den Vertrag nach / 1 Jahr auf.") and the lines of the same title right
    above it ("COMMISSIONE" over "MINIMA"); the group title is "" when it is already one of those."""
    col = (v.bbox[0] - 2, v.bbox[2] + 2)
    first_x = lines[i].bbox[0]
    other = 0  # lines passed that are not rows of the grid: the header is at most 20 of those away
    for j in range(i - 1, -1, -1):
        if (region and not _in(lines[j].bbox, region, pad=12)) or other >= 20:
            break
        if any(_overlap(col, (w.bbox[0], w.bbox[2])) > 0 for w in vals_by_line[j]) or any(
            (FREE.match(c.text.strip()) or (vals_by_line[j] and NO_PRICE.match(c.text.strip())))
            and _overlap(col, (c.bbox[0], c.bbox[2])) > 0
            for c in lines[j].cells
        ):
            # a value of the same column on an earlier row ("gratuite" is a price too, and on a row of
            # figures "not applicable" stands where a price would be)
            continue
        # a line that prints figures in the grid's other columns is still a row of this grid
        other += not vals_by_line[j]
        hits = [
            c
            for c in lines[j].cells
            # words, maybe with a number in them ("dopo 1 anno", "2024 average"); never a line of figures
            if _overlap(col, (c.bbox[0], c.bbox[2])) > 0
            # ... or only the unit, on a row of sub-headers ("% | amount | % | amount")
            and (_has_letters(c.text) or (c.text.strip() in UNIT_ONLY and _title_row(lines[j])))
            and (
                not find_numbers(c.text)
                or (not vals_by_line[j] and (len(c.text.split()) >= 3 or _title_row(lines[j])))
            )
        ]
        hit = (
            hits[0] if hits else _band_cell(lines[j], vals_by_line[j], v, first_x, _fullest(vals_by_line, i))
        )
        if hit is None or (not hits and _other_title_over(lines, j, hit, col, vals_by_line)):
            continue  # the next lines up hold the title printed over the column itself
        if hit is not lines[j].cells[0] and lines[j].cells[0].text.rstrip().endswith(":"):
            continue  # the words after a key ("Product: | Sample share") are its value, no column title
        if _value_cell_line(lines, j, hit, vals_by_line) or _note_across(lines, j, hit, col, i, vals_by_line):
            continue  # a line of a table row, not a title over the column
        block = {id(c): c for c in _header_block(lines, j, i, hit, col, vals_by_line)}
        grid = _grid_title(lines, j, hit, vals_by_line)
        if not grid and not _has_letters(hit.text):
            continue  # a bare unit names a column only under its group title
        if grid:  # the lines above are the group title, not more of this sub-header
            own = " ".join(c.text for c in block.values() if c.bbox[1] >= hit.bbox[1] - 1)
            return hit.text, hit, own, grid
        block.update((id(c), c) for c in _titles_above(lines, j, hit, vals_by_line))
        group = [c for c in _group_header(lines, j, i, v, vals_by_line, hit) if id(c) not in block]
        whole = " ".join(c.text for c in sorted(block.values(), key=lambda c: c.bbox[1]))
        return hit.text, hit, whole, " ".join(c.text for c in group)
    return "", None, "", ""


def _label_of_another_row(
    lines: list[Line], i: int, v: _Val, header: Cell | None, vals_by_line: list[list[_Val]]
) -> bool:
    """The rate stands inside the label of its row ("VAT 8.1% on fees | 1'030.44"): the text above it is the
    label of the row before ("Swiss federal stamp duty | 424.72"), no column title."""
    row = vals_by_line[i]
    inside = v.cell is lines[i].cells[0] and _has_letters(v.cell.text[: v.num.start])
    if header is None or not inside or all(w.cell is v.cell for w in row):
        return False
    return any(vals_by_line[j] and lines[j].cells[0] is header for j in range(i))


def _value_cell_line(lines: list[Line], j: int, c: Cell, vals_by_line: list[list[_Val]]) -> bool:
    """Cell ``c`` on line ``j`` is one more line of a table cell that prints a value, not a column title:

    - stacked without a gap under a value in the same cell, directly or under other such lines
      ("0.50% per" / "annum"; "0.35%" / "(subject to" / "a minimum" / "fee of US$" / "75)");
    - the opening line of a cell whose value is printed right under it ("Up to" / "0.50%"), on a line
      that prints values in other columns: a row of the table, where a header is never printed.

    Only short lines under or over a cell that opens with its figure: a paragraph under a sentence with a
    figure in it is running text, and may well be the nearest thing to a header a price list has."""
    h = max(c.bbox[3] - c.bbox[1], 4.0)

    def stacked(low: Cell, up: Cell) -> bool:
        return abs(low.bbox[0] - up.bbox[0]) < 4 and -h < low.bbox[1] - up.bbox[3] <= 0.45 * h

    def figure(w: _Val) -> bool:
        return len(w.cell.text.split()) <= 4 and not _has_letters(w.cell.text[: w.num.start])

    if len(c.text.split()) > 4:
        return False
    if vals_by_line[j] and any(
        figure(w) and stacked(w.cell, c)
        for k in range(j + 1, min(len(lines), j + 3))
        for w in vals_by_line[k]
    ):
        return True
    cur = c
    for k in range(j - 1, max(-1, j - 8), -1):
        if cur.bbox[1] - lines[k].bbox[3] > h:
            break
        up = next((d for d in lines[k].cells if stacked(cur, d)), None)
        if up is None:
            continue
        if any(w.cell is up and figure(w) for w in vals_by_line[k]):
            return True
        if len(up.text.split()) > 4:
            return False
        cur = up
    return False


def _note_across(
    lines: list[Line], j: int, c: Cell, col: tuple[float, float], i: int, vals_by_line: list[list[_Val]]
) -> bool:
    """Cell ``c`` on line ``j`` is a sentence printed across two or more of the value columns of row ``i``,
    right under a row of figures of the column: a row of the table that states its "value" in words ("See
    the annex ..."), not a title over the rows below it."""
    span = (c.bbox[0], c.bbox[2])
    over = sum(1 for w in vals_by_line[i] if _overlap(span, (w.bbox[0], w.bbox[2])) > 0)
    if len(c.text.split()) <= 6 or over < 2:
        return False
    h = max(c.bbox[3] - c.bbox[1], 4.0)
    return any(
        _overlap(col, (w.bbox[0], w.bbox[2])) > 0
        for k in range(max(0, j - 3), j)
        if c.bbox[1] - lines[k].bbox[3] <= 1.5 * h
        for w in vals_by_line[k]
    )


def _other_title_over(
    lines: list[Line], j: int, band: Cell, col: tuple[float, float], vals_by_line: list[list[_Val]]
) -> bool:
    """A title band is only a fallback: when the header lines right above print another title over the
    value's column itself ("If the product is called ..." above and beside "Scenarios"), that one is the
    header. A cell over the band's own title is the same title stacked, not another one."""
    low = lines[j]
    titles = lines[j].cells
    # a series of period titles ("3 mesi | 1 anno | 2 anni | 3 anni") under one title centred between them
    # ("HOLDING PERIOD"): that one heads the whole series, it is not the title of the column under it
    series = _title_row(lines[j]) and sum(1 for c in titles if find_numbers(c.text)) >= len(titles) - 1
    for k in range(j - 1, max(-1, j - 4), -1):
        up = lines[k]
        if vals_by_line[k] or low.bbox[1] - up.bbox[3] > 0.6 * _height(low):
            return False
        if any(
            _overlap(col, (c.bbox[0], c.bbox[2])) > 0
            and _has_letters(c.text)
            and _overlap((band.bbox[0], band.bbox[2]), (c.bbox[0], c.bbox[2])) <= 0
            and not (
                series
                and c is up.cells[-1]
                and any(d.bbox[2] <= c.bbox[0] for d in titles[1:])
                and any(d.bbox[0] >= c.bbox[2] for d in titles)
            )
            for c in up.cells
        ):
            return True
        low = up
    return False


def _titles_above(lines: list[Line], j: int, hit: Cell, vals_by_line: list[list[_Val]]) -> list[Cell]:
    """The lines of a column title stacked right above it on rows of titles ("COMMISSIONE" over "MINIMA"):
    tight lines of two or more cells without values, whose cell over the title has words and no number."""
    out: list[Cell] = []
    low, span = lines[j], (hit.bbox[0], hit.bbox[2])
    for k in range(j - 1, max(-1, j - 4), -1):
        up = lines[k]
        tight = up.bbox[3] <= low.bbox[1] + 1 and low.bbox[1] - up.bbox[3] <= 0.6 * _height(low)
        above = next(
            (
                c
                for c in up.cells
                if _overlap(span, (c.bbox[0], c.bbox[2])) > 0
                and _has_letters(c.text)
                and not find_numbers(c.text)
            ),
            None,
        )
        if not tight or vals_by_line[k] or len(up.cells) < 2 or above is None:
            break
        out.append(above)
        low = up
    return out


def _header_block(
    lines: list[Line], j: int, i: int, hit: Cell, col: tuple[float, float], vals_by_line: list[list[_Val]]
) -> list[Cell]:
    """A column header wrapped over lines ("Sie lösen den Vertrag nach / 1 Jahr auf."): the cell found plus
    the tightly stacked cells over the same column above and below it, up to the value's row."""
    h = max(hit.bbox[3] - hit.bbox[1], 4.0)
    span = (hit.bbox[0], hit.bbox[2])
    block = [hit]
    for step, stop in ((-1, max(-1, j - 4)), (1, min(i, j + 4))):
        last = hit
        for k in range(j + step, stop, step):
            if any(_overlap(col, (w.bbox[0], w.bbox[2])) > 0 for w in vals_by_line[k]):
                break
            c = next(
                (
                    c
                    for c in lines[k].cells
                    if _overlap(span, (c.bbox[0], c.bbox[2])) > 0
                    and _overlap(col, (c.bbox[0], c.bbox[2])) > 0
                    and _has_letters(c.text)
                ),
                None,
            )
            gap = (last.bbox[1] - c.bbox[3]) if c and step < 0 else (c.bbox[1] - last.bbox[3] if c else h)
            if c is None or gap > 0.45 * h or gap < -h:
                break
            block.append(c)
            last = c
    return sorted(block, key=lambda c: c.bbox[1])


def _group_header(
    lines: list[Line], j: int, i: int, v: _Val, vals_by_line: list[list[_Val]], sub: Cell
) -> list[Cell]:
    """The title a multi-row table header prints above the column's own header ``sub`` on line ``j``:
    "Laufende Kosten" over "in EUR | in %", "1 an" over "en EUR | en %", or the first half of a header
    wrapped over two lines. Returns its cells, top to bottom ([] when there is none).

    The title lines sit right above (each within about one line of the next), without values. Their cells
    over the value columns are grouped into titles (cells stacked over each other are one wrapped title);
    a title of the row-label column is left out. The value's title is, in this order: the only one printed
    across the value's x-centre; the one that shares the sub-headers evenly (ten sub-headers under five
    titles: two each); the last one starting at or left of the value's centre (a title is printed at the
    left edge of the band it owns)."""
    row = vals_by_line[i]
    left = min(w.bbox[0] for w in row) - 2 if row else lines[j].bbox[0]
    cells: list[Cell] = []
    low = lines[j]
    for k in range(j - 1, max(-1, j - 5), -1):
        up = lines[k]
        # table cells are padded: the titles sit up to about a line above the sub-headers
        if vals_by_line[k] or low.bbox[1] - up.bbox[3] > (1.25 if k == j - 1 else 0.8) * _height(low):
            break
        if len(up.cells) == 1 and len(up.text.split()) > 10:
            # a sentence or a section title, not a row of column titles; a sentence that ends in a colon
            # right above the header ("... will be as follows:") is the caption the table hangs on
            caption = k == j - 1 and up.text.rstrip().endswith(":") and len(up.text.split()) <= 25
            return [up.cells[0]] if caption else []
        cells.extend(
            c
            for c in up.cells
            if c.bbox[2] > left and _has_letters(c.text) and len(c.text.split()) <= 10 and c is not sub
        )
        low = up
    titles: list[list[Cell]] = []
    for c in sorted(cells, key=lambda c: c.bbox[0]):
        last = titles[-1] if titles else None
        if last is not None:
            a = (min(d.bbox[0] for d in last), max(d.bbox[2] for d in last))
            share = _overlap(a, (c.bbox[0], c.bbox[2]))
            if share > 0.5 * min(a[1] - a[0], c.bbox[2] - c.bbox[0]):
                last.append(c)
                continue
        titles.append([c])
    if len(titles) < 2 or any(find_numbers(c.text) and len(t) > 1 for t in titles for c in t):
        return []
    xc = (v.bbox[0] + v.bbox[2]) / 2
    spans = [(min(c.bbox[0] for c in t), max(c.bbox[2] for c in t)) for t in titles]
    across = [t for t, sp in zip(titles, spans, strict=True) if sp[0] - 2 <= xc <= sp[1] + 2]
    subs = [c for c in lines[j].cells if c.bbox[2] > left]
    own = across[0] if len(across) == 1 else None
    if own is None and sub in subs:
        own = _shared_title(titles, len(subs), subs.index(sub))
    if own is None:
        own = next(
            (t for t, sp in zip(reversed(titles), reversed(spans), strict=True) if sp[0] <= xc + 2), None
        )
    return sorted(own, key=lambda c: c.bbox[1]) if own else []


def _reading_order(cells: list[Cell]) -> list[Cell]:
    """Top to bottom, and left to right among cells of one line (their tops differ by a fraction of a
    point when one carries a footnote mark)."""
    rows: list[list[Cell]] = []
    for c in sorted(cells, key=lambda c: c.bbox[1]):
        if rows and abs(rows[-1][0].bbox[1] - c.bbox[1]) < 1.5:
            rows[-1].append(c)
        else:
            rows.append([c])
    return [c for row in rows for c in sorted(row, key=lambda c: c.bbox[0])]


def _grid_title(lines: list[Line], j: int, hit: Cell, vals_by_line: list[list[_Val]]) -> str:
    """The group title of a sub-header in a regular two-level table header, else "".

    "1 an | 2 ans | 3 ans" over "en EUR | en % | en EUR | en % | en EUR | en %": m titles over m x k
    sub-headers, so the n-th title heads the n-th run of k sub-columns, wherever it is printed over them
    (left, centred, right: a centred title overlaps none of its sub-columns). A title wrapped over lines
    is one title; a one-line title beside wrapped ones sits at mid-height on a text line of its own, so
    every cell of the tight lines above is stacked by x-overlap. Each title's centre must lie over its own
    run of sub-columns; the deepest stack of lines that fits wins, up to a line that spans several titles
    (the table's own title)."""
    if vals_by_line[j]:
        return ""
    best = ""
    titles: list[list[Cell]] = []
    low = lines[j]
    for k in range(j - 1, max(-1, j - 6), -1):
        up = lines[k]
        # a figure in the title of the row-label column ("(500.000 euro)" under "Mandate line") is part
        # of that title; a figure over the sub-headers is a row of another table
        figures = any(w.bbox[2] > lines[j].cells[0].bbox[0] - 2 for w in vals_by_line[k])
        if figures or low.bbox[1] - up.bbox[3] > 1.2 * _height(lines[j]):
            break
        low = up
        spans = False
        for c in up.cells:
            # stacked over a line of the title, or printed on its line less than a space after it: the
            # reader split "TOTAL COSTS" from its footnote mark or last word
            over = [
                t
                for t in titles
                if any(
                    _overlap((c.bbox[0], c.bbox[2]), (d.bbox[0], d.bbox[2])) > 0
                    or (abs(d.bbox[1] - c.bbox[1]) < 1 and 0 <= c.bbox[0] - d.bbox[2] < 3)
                    for d in t
                )
            ]
            spans = spans or len(over) > 1
            if over:
                over[0].append(c)
            else:
                titles.append([c])
        if spans:  # a line over several titles is the table's title, not one more line of theirs
            break
        titles.sort(key=lambda t: min(c.bbox[0] for c in t))
        for subs in (lines[j].cells, lines[j].cells[1:]):  # maybe after the title of the row-label column
            # ... which may have no sub-header under it ("Time / Period" left of the first "Amount")
            over = [t for t in titles if max(c.bbox[2] for c in t) > subs[0].bbox[0] - 2] if subs else []
            m = len(over)
            if hit not in subs or m < 2 or len(subs) <= m or len(subs) % m:
                continue
            per = len(subs) // m
            runs = [subs[n * per : (n + 1) * per] for n in range(m)]
            centred = all(
                r[0].bbox[0] - 2
                <= (min(c.bbox[0] for c in t) + max(c.bbox[2] for c in t)) / 2
                <= r[-1].bbox[2] + 2
                for t, r in zip(over, runs, strict=True)
            )
            if centred and all(_has_letters(c.text) for t in over for c in t):
                mine = over[subs.index(hit) // per]
                best = " ".join(c.text for c in _reading_order(mine))
                break
    return best


def _label_column_header(lines: list[Line], i: int, cell: Cell, vals_by_line: list[list[_Val]]) -> str:
    """Title of the row-label column ("Voci di costo", "Gebühren"): the nearest line above with two or more
    cells, no values and no "free" cells, whose cell over the label column has words and no number."""
    col = (cell.bbox[0] - 2, cell.bbox[2] + 2)
    for j in range(i - 1, max(-1, i - 30), -1):
        ln = lines[j]
        if vals_by_line[j] or len(ln.cells) < 2 or any(FREE.match(c.text.strip()) for c in ln.cells):
            continue
        hit = next((c for c in ln.cells if _overlap(col, (c.bbox[0], c.bbox[2])) > 0), None)
        if hit is not None and _has_letters(hit.text) and not find_numbers(hit.text):
            return hit.text
    return ""


def _band_column_title(lines: list[Line], i: int, band: Cell, vals_by_line: list[list[_Val]]) -> str:
    """Title of the column a tier band is printed in ("Kurswert pro Transaktion in CHF" over "1 bis 25 000"):
    the cell over the band on the first line above the scale's rows, when that line is a row of column
    titles. Rows with values and lines that print nothing over the band's column are passed; any other
    line first (a heading, a note, another band) means the column has no title."""
    col = (band.bbox[0] - 2, band.bbox[2] + 2)
    for j in range(i - 1, max(-1, i - 30), -1):
        hit = next((c for c in lines[j].cells if _overlap(col, (c.bbox[0], c.bbox[2])) > 0), None)
        if vals_by_line[j] or hit is None:
            continue
        if len(lines[j].cells) >= 2 and _has_letters(hit.text) and not find_numbers(hit.text):
            return hit.text
        break
    return ""


def _table_caption(lines: list[Line], i: int, cell: Cell, vals_by_line: list[list[_Val]]) -> str:
    """A table's caption printed in the header cell over its row-label column ("ESEMPIO 2: operazione
    avente ad oggetto obbligazioni" / "Italia quotate su MOT" beside "HOLDING PERIOD | 3 mesi | 1 anno"):
    the nearest header line above the row, with the lines of the same cell stacked tightly over it. Five
    words or more: a shorter cell names the column ("Voci di costo"), not the table."""
    col = (cell.bbox[0] - 2, cell.bbox[2] + 2)

    def over(ln: Line) -> Cell | None:
        return next((c for c in ln.cells if _overlap(col, (c.bbox[0], c.bbox[2])) > 0), None)

    for j in range(i - 1, max(-1, i - 30), -1):
        ln = lines[j]
        if vals_by_line[j] or any(FREE.match(c.text.strip()) for c in ln.cells):
            continue
        hit = over(ln)
        if hit is None and len(ln.cells) >= 2:
            continue  # a row of column titles under the caption's last line
        if hit is None or not _has_letters(hit.text) or hit is not ln.cells[0]:
            return ""
        parts, top, titled = [hit.text], ln, len(ln.cells) >= 2
        for k in range(j - 1, max(-1, j - 4), -1):
            up = lines[k]
            c = over(up)
            if vals_by_line[k] or c is None or c is not up.cells[0] or not _tight(up, top):
                break
            parts.insert(0, c.text)
            top, titled = up, titled or len(up.cells) >= 2
        text = " ".join(parts)
        return text if titled and len(text.split()) >= 5 else ""
    return ""


def _fee_rows_around(lines: list[Line], i: int, v: _Val, vals_by_line: list[list[_Val]]) -> str:
    """The labels of the rows right above and below row ``i`` in the value's column, when both name a fee:
    a row between two fee rows of one table ("Foreign currency versus euro" between "Fund costs" and
    "Total costs") is a line of the same cost table. "" when either neighbour is missing, further than
    about two lines away, or names no fee."""
    col = (v.bbox[0] - 2, v.bbox[2] + 2)
    h = _height(lines[i])
    found: list[str] = []
    for step in (-1, 1):
        last = lines[i]
        for k in range(i + step, i + 7 * step, step):
            if not 0 <= k < len(lines):
                return ""
            ln = lines[k]
            if (last.bbox[1] - ln.bbox[3] if step < 0 else ln.bbox[1] - last.bbox[3]) > 2.5 * h:
                return ""
            first = next((w for w in vals_by_line[k] if _overlap(col, (w.bbox[0], w.bbox[2])) > 0), None)
            if first is not None:
                text = " ".join(c.text for c in ln.cells if c.bbox[2] <= first.bbox[0] + 1)
                if not FEE_WORDS.search(text):
                    return ""
                found.append(text)
                break
            last = ln
        else:
            return ""
    return " ".join(found)


def _stacked_under(lower: Line, upper: Line) -> bool:
    """``lower`` is one cell printed right under a cell of ``upper``: same left edge or centre, same face,
    no gap."""
    c = lower.cells[0]
    h = max(c.bbox[3] - c.bbox[1], 4.0)
    return len(lower.cells) == 1 and any(
        _same_column(u, c) and -h < c.bbox[1] - u.bbox[3] <= 0.45 * h and (u.bold, u.size) == (c.bold, c.size)
        for u in upper.cells
    )


def _tight(a: Line, b: Line) -> bool:
    """Two lines printed without a gap between them (they may share a baseline band)."""
    lo, hi = (a, b) if a.bbox[1] <= b.bbox[1] else (b, a)
    return hi.bbox[1] - lo.bbox[3] <= 0.45 * _height(hi)


def _grid_cell_line(lines: list[Line], j: int, vals_by_line: list[list[_Val]]) -> bool:
    """A one-cell line that is a cell of a table, not a title over it:

    - one line of a row label wrapped around its values ("Coûts et frais liés au(x)" above the figures,
      "service(s) d'investissement" below them): tight to a grid row (two or more values, every cell a
      figure) and printed left of its first value;
    - a header cell centred between the lines of the headers beside it: tight to a line of two or more
      titles above it and to another one below it (no values on either)."""
    ln = lines[j]
    near = [k for k in (j - 1, j + 1) if 0 <= k < len(lines) and _tight(ln, lines[k])]
    for k in near:
        vs = vals_by_line[k]
        figures = all(find_numbers(c.text) and len(c.text.split()) <= 3 for c in lines[k].cells)
        if len(vs) >= 2 and figures and ln.bbox[2] <= min(w.bbox[0] for w in vs):
            return True
    return len(near) == 2 and all(len(lines[k].cells) >= 2 and not vals_by_line[k] for k in near)


def _wrapped_rows(lines: list[Line], vals_by_line: list[list[_Val]]) -> list[bool]:
    """Per line: is it the wrapped rest of a table row's label ("Einmalige Kosten / ohne Risikokosten") or
    another lone cell of a table (see ``_grid_cell_line``)? The first is one cell stacked under a row with
    values or several cells, or under another such line; or one cell printed at mid-height of such a row
    (half a line up or down: its own text line): the half of a label wrapped around its values, or a
    one-line column title beside two-line ones."""
    out: list[bool] = []
    for j, ln in enumerate(lines):
        # "Azioni:" over "- via telefono | 0,30%": a line that ends in a colon and opens a list of dash
        # rows is their parent label, however tightly it follows the last row of the list before
        opens = (
            len(ln.cells) == 1
            and not vals_by_line[j]
            and ln.text.rstrip().endswith(":")
            and j + 1 < len(lines)
            and bool(vals_by_line[j + 1])
            and bool(DASH_ROW.match(lines[j + 1].cells[0].text))
        )
        out.append(
            not opens
            and (
                any(
                    (vals_by_line[k] or len(lines[k].cells) >= 2 or out[k]) and _stacked_under(ln, lines[k])
                    for k in range(max(0, j - 3), j)
                )
                or (len(ln.cells) == 1 and _mid_row(lines, j, vals_by_line))
                or (len(ln.cells) == 1 and not vals_by_line[j] and _grid_cell_line(lines, j, vals_by_line))
                or (len(ln.cells) == 1 and not vals_by_line[j] and _text_row_cell(lines, j, vals_by_line))
            )
        )
    return out


def _text_row_cell(lines: list[Line], j: int, vals_by_line: list[list[_Val]]) -> bool:
    """A one-cell line that is a cell of a table row without figures: printed beside another one-cell line
    at mid-height (a row label and the sentence that stands for its value), between two rows of values."""
    ln = lines[j]
    h = _height(ln)
    y, x = (ln.bbox[1], ln.bbox[3]), (ln.bbox[0], ln.bbox[2])
    near = range(max(0, j - 3), min(len(lines), j + 4))
    beside = any(
        k != j
        and len(lines[k].cells) == 1
        and not vals_by_line[k]
        and _overlap(y, (lines[k].bbox[1], lines[k].bbox[3])) >= h / 3
        and _overlap(x, (lines[k].bbox[0], lines[k].bbox[2])) <= 0
        for k in near
    )
    above = any(vals_by_line[k] and 0 <= y[0] - lines[k].bbox[3] <= 2 * h for k in near if k < j)
    below = any(vals_by_line[k] and 0 <= lines[k].bbox[1] - y[1] <= 2 * h for k in near if k > j)
    return beside and above and below


def _mid_row(lines: list[Line], j: int, vals_by_line: list[list[_Val]]) -> bool:
    """Line ``j`` shares at least a third of its height with a nearby line of values or of several cells."""
    top, bottom = lines[j].bbox[1], lines[j].bbox[3]
    return any(
        k != j
        and (vals_by_line[k] or len(lines[k].cells) >= 2)
        and _overlap((top, bottom), (lines[k].bbox[1], lines[k].bbox[3])) >= (bottom - top) / 3
        for k in range(max(0, j - 3), min(len(lines), j + 4))
    )


def _owner(line: Line, x: float) -> Cell | None:
    """The cell of a row of titles that owns x: the last one starting at or left of it."""
    return next((c for c in reversed(line.cells) if c.bbox[0] <= x + 1), None)


def _panel_row(line: Line, vals: list[_Val]) -> bool:
    """A row of bold titles printed side by side, one per panel or column ("Offer Solo | Offer Uno")."""
    cells = [c for c in line.cells if _has_letters(c.text)]
    return len(cells) >= 2 and not vals and all(c.bold and len(c.text.split()) <= 10 for c in cells)


# The number of a section printed in its own cell before the title: "ii)", "(a)", "3.", "4.2", "4.2.", "B.",
# "§ 3". Never a bare letter or number: "G" before "+ 2 days" is a value date, "5" before "years" a figure.
ENUMERATOR = re.compile(
    r"\(?(?:[ivxlIVXL]{1,5}|[A-Za-z]|\d{1,2}(?:\.\d{1,2}){0,3})[.)]|\d{1,2}(?:\.\d{1,2}){1,2}|§\s?\d+\.?"
)
NUMBERED = re.compile(rf"\s*(?:{ENUMERATOR.pattern})\s+[^\W\d_]")  # a line that opens with its number


def _repeated_header_titles(lines: list[Line], vals_by_line: list[list[_Val]]) -> dict[int, str]:
    """Section titles printed in the first cell of a header row, by line index. A table split in sections
    repeats its column headers and opens each repeat with the section's name ("Einmalige Kosten | Anteil |
    Betrag" ... "Laufende Kosten | Anteil | Betrag"). A header row is one of those when another header row
    prints two or more of its column headers again, same words in the same columns, behind a different
    first cell. A header row printed once has the title of the label column there ("Leistung")."""

    def rows_under(k: int) -> bool:
        """The next line with figures prints its label under the title: a cell that states a price in
        words ("None", "free") fills a row whose own label is further right, and heads nothing."""
        nxt = next((j for j in range(k + 1, min(k + 4, len(lines))) if vals_by_line[j]), None)
        first = lines[k].cells[0]
        return nxt is not None and any(
            abs(c.bbox[0] - first.bbox[0]) < 12 and _has_letters(c.text) for c in lines[nxt].cells[:1]
        )

    heads = [
        (k, ln)
        for k, ln in enumerate(lines)
        if not vals_by_line[k]
        and len(ln.cells) >= 3
        and _has_letters(ln.cells[0].text)
        and not any(FREE.match(c.text.strip()) or NO_PRICE.match(c.text.strip()) for c in ln.cells)
        and rows_under(k)
    ]

    def repeats(a: Line, b: Line) -> bool:
        if a.cells[0].text.strip() == b.cells[0].text.strip():
            return False
        return (
            sum(
                any(c.text.strip() == d.text.strip() and abs(c.bbox[2] - d.bbox[2]) < 3 for d in b.cells[1:])
                for c in a.cells[1:]
            )
            >= 2
        )

    return {
        k: ln.cells[0].text
        for k, ln in heads
        if len(ln.cells[0].text.split()) <= 10 and any(repeats(ln, other) for j, other in heads if j != k)
    }


# A run-in title: it opens in capitals and goes on in lower case on the same line ("MERCADOS DE DERIVADOS
# EXTRANJEROS. - Compra o venta de futuros ..."), maybe over two lines.
RUN_IN = re.compile(r"(?:[A-ZÀ-ÖØ-Þ]{2,}\W+){3}")


def _heading_above(
    lines: list[Line],
    i: int,
    vals_by_line: list[list[_Val]],
    top: float,
    wrapped: list[bool],
    limit: int = 120,
    x: float | None = None,
    label_x: float | None = None,
    skip: str = "",
    value_x1: float | None = None,
    sections: dict[int, str] | None = None,
) -> str:
    """Section path above the row: the nearest title line (one cell, short, no values) and, when that
    title has no fee word, the nearest fee-word title above it ("Transaction fees › Equities and bonds").
    Only lines above ``top`` (the top of the row's label) count: a wrapped label is not its own title.

    With ``x`` (the value's x-centre) and ``label_x`` (left edge of its row label) the path also follows
    panels printed side by side: on a row of bold titles the one that owns x is the value's panel title
    when the row label sits inside its band too (a title left of the label heads a column, not a panel).
    The topmost and the nearest panel title are added ("Offer Uno › Custody fees p.a."), up to the next
    full-width title; a one-cell title under another panel's title is not this value's section. Titles
    already in ``skip`` (the column header) are not repeated. ``sections`` holds the section titles
    printed in a header row (``_repeated_header_titles``): each counts like a title line of its own."""
    path: list[tuple[int, str]] = []
    panel: list[tuple[int, str]] = []
    nearest: tuple[int, str] | None = None
    parent: tuple[int, str] | None = None  # the first title above the nearest one
    closed = False  # the one-cell titles of the path are complete
    sealed = x is None or label_x is None  # a full-width title was crossed: panel titles above are not ours
    owners: dict[int, Cell] = {}
    run_in: set[int] = set()
    if not sealed:
        for j in range(i - 1, max(-1, i - limit), -1):
            if lines[j].bbox[3] <= top + 1 and _panel_row(lines[j], vals_by_line[j]):
                own = _owner(lines[j], x)
                if own is not None and _has_letters(own.text) and label_x >= own.bbox[0] - 2:
                    owners[j] = own
    for j in range(i - 1, max(-1, i - limit), -1):
        if closed and (sealed or not any(k <= j for k in owners)) and not (panel and not sealed):
            break
        ln = lines[j]
        section = (sections or {}).get(j)
        t = section or ln.text
        if ln.bbox[3] > top + 1:
            continue
        if section and not wrapped[j]:
            # the first cell of a repeated header row: a section title, never a panel or a wrapped one
            if closed:
                break
            if not path or FEE_WORDS.search(t):
                path.append((j, t))
                closed = bool(FEE_WORDS.search(t))
            continue
        if j in owners:
            if not sealed and owners[j].text not in skip:
                panel.append((j, owners[j].text))
                nearest = nearest or (panel[0] if not path else None)
            continue
        # Titles are short; an all-caps title may be long ("BUONI ORDINARI DEL TESORO ... COMMISSIONE ...")
        # and so may one printed after its number in a cell of its own ("ii)" then the title).
        numbered = bool(NUMBERED.match(t))
        if vals_by_line[j] or len(ln.cells) != 1 or not _has_letters(t):
            continue
        if j in run_in:
            continue  # the first line of a run-in title already read with its second line
        # a run-in title set apart from the text under it is a title at any length a line or two can
        # hold: its own line, or the line right above this one when that opens it
        apart = j + 1 < len(lines) and not _tight(ln, lines[j + 1])
        first = lines[j - 1] if j else None
        if (
            apart
            and first is not None
            and len(first.cells) == 1
            and not vals_by_line[j - 1]
            and RUN_IN.match(first.text)
            and not first.text.isupper()
            and _tight(first, ln)
            and first.cells[0].size == ln.cells[0].size
        ):
            t = f"{first.text} {t}"
            run_in.add(j - 1)
        elif not (apart and RUN_IN.match(t) and not t.isupper()):
            long = len(t.split()) > (20 if t.isupper() else 16 if numbered else 10)
            if long or wrapped[j] or (numbered and t.rstrip().endswith(".")):
                continue
        if DASH_ROW.match(t):
            continue  # "— Keine": a part-row without figures, not a title
        if INVESTED.search(t) and any(n.currency or n.formatted for n in find_numbers(t)):
            continue  # "Einmaleinlage CHF 60 000.–": the money put in is no fee value and no title either
        if value_x1 is not None and label_x is not None and j:
            # a note in the value column under a row of the table, flush right with it ("No minimum")
            row = lines[j - 1].cells
            flush = abs(ln.bbox[2] - value_x1) < 3 and abs(row[-1].bbox[2] - value_x1) < 3
            if ln.bbox[0] > label_x + 2 and flush and len(row) > 1:
                continue
        # a title wrapped over two lines is read whole when the two are still a title, not a paragraph
        up = lines[j - 1] if j else None
        if up and not vals_by_line[j - 1] and len(up.cells) == 1 and _stacked_under(ln, up):
            both = f"{up.text} {t}"
            t = both if len(both.split()) <= 20 else t
        above = [k for k in owners if k < j]
        if any(ln.bbox[2] < owners[k].bbox[0] and lines[k].cells[0] is not owners[k] for k in above):
            continue  # a title in another panel, left of this value's panel
        own = owners[max(above)] if above else None
        inside = own is not None and lines[max(above)].cells[0] is not own and ln.bbox[0] >= own.bbox[0] - 2
        if closed:  # the section the panels sit in
            if panel:
                path.append((j, t))
            break
        if not path:
            path.append((j, t))
            closed = bool(FEE_WORDS.search(t))
        elif FEE_WORDS.search(t):
            path.append((j, t))
            closed = True
        elif parent is None:
            # only lines of words alone lie between the two: no row of figures, no row of column titles
            between = range(j + 1, path[0][0])
            parent = (j, t if all(len(lines[k].cells) == 1 and not vals_by_line[k] for k in between) else "")
        sealed = sealed or not inside
    if parent and parent[1] and not closed and not panel:
        # no title above names a fee: the title right above the nearest one is still the block it sits in
        # ("Net transactions" over "Order size" over the rows of a price scale)
        path.append(parent)
    if path and not panel and not any(NUMBERED.match(t) for _, t in path):
        # the numbered section the titles sit in ("II) Cost items" over "Entry costs (one-off)"): the
        # nearest numbered title above them, bold and set larger than they are
        first = min(k for k, _ in path)
        size = lines[first].cells[0].size
        for j in range(first - 1, max(-1, i - limit), -1):
            ln = lines[j]
            if vals_by_line[j] or len(ln.cells) != 1 or wrapped[j] or not NUMBERED.match(ln.text):
                continue
            c = ln.cells[0]
            if c.bold and c.size > size + 0.5 and len(ln.text.split()) <= 16:
                path.append((j, ln.text))
            break
    if path and not panel and not NUMBERED.match(path[0][1]):  # a numbered title opens its own section
        opener = _block_opener(lines, max(k for k, _ in path), vals_by_line, wrapped)
        if opener is not None and all(k != opener for k, _ in path):
            path.append((opener, lines[opener].text))
    if path and not panel and not any("?" in t for _, t in path):
        # the question a regulated information sheet puts over each section ("Per quanto tempo devo
        # detenerlo?", "What are the costs?"): the nearest one above, set bolder or larger than the titles
        first = min(k for k, _ in path)
        size = lines[first].cells[0].size
        for j in range(first - 1, max(-1, i - limit), -1):
            ln = lines[j]
            c = ln.cells[0]
            if vals_by_line[j] or len(ln.cells) != 1 or wrapped[j] or not ln.text.rstrip().endswith("?"):
                continue
            if c.bold and c.size > size + 0.5 and len(ln.text.split()) <= 16:
                path.append((j, ln.text))
            break
    found = {*path, *panel[-1:], *([nearest] if nearest else [])}
    return " › ".join(dict.fromkeys(t for _, t in sorted(found)))


def _block_opener(
    lines: list[Line], k: int, vals_by_line: list[list[_Val]], wrapped: list[bool]
) -> int | None:
    """A sub-title printed between the rows of a block set without a gap ("Ausland" after the rows under
    "Inland") shares the title that opens the block ("Kauf, Verkauf, Bezug von Aktien ..."): the line of
    words alone at the top of the lines stacked evenly down to title ``k``, all starting at its left edge,
    with a row of figures in between and the first sub-title right under it. None when the block opens
    with anything else."""
    x = lines[k].bbox[0]
    j, rows = k, False
    while (
        j
        and abs(lines[j - 1].bbox[0] - x) < 4
        and lines[j].bbox[1] - lines[j - 1].bbox[3] <= 0.6 * _height(lines[j])
    ):
        j -= 1
        rows = rows or bool(vals_by_line[j])
    top = lines[j]
    if not rows or vals_by_line[j] or len(top.cells) != 1 or wrapped[j]:
        return None
    if vals_by_line[j + 1] or len(lines[j + 1].cells) != 1:
        return None  # rows right under it: the block's first sub-title ("Guidance Basic"), not its title
    return j if _has_letters(top.text) and len(top.text.split()) <= 20 else None


# A row that is a part of the row above it: its label opens with a dash or bullet ("— Provision",
# "• Imposte", "└ davon ...") or with "of which" in the document's language.
CHILD_ROW = re.compile(
    r"^\s*(?:[—–•·▪■└↳-]\s+(?=[^\W\d_])|[•·▪■└↳—–]\s*$|"
    r"(?:davon|darin enthalten|dont|di cui|of which|thereof|de los cuales)\b)",
    re.I,
)


# A dash opens a list item ("— Keine", "- none"); a bullet may open a heading too ("• Trading on line:").
DASH_ROW = re.compile(r"^\s*[—–-]\s+(?=[^\W\d_])")


def _parent_row(lines: list[Line], i: int, vals_by_line: list[list[_Val]], wrapped: list[bool]) -> str:
    """Label of the row a part-row belongs to ("Im Fall einer Veräußerung 140,80 EUR" over
    "— Provision 25,00 EUR"): the nearest row above with figures whose label is no part-row itself and
    starts at or left of this one. "" when the row is no part-row or a title comes first (the title is the
    row's section already)."""
    first = lines[i].cells[0]
    if not CHILD_ROW.match(first.text):
        return ""
    for j in range(i - 1, max(-1, i - 15), -1):
        c = lines[j].cells[0]
        if wrapped[j] or (not vals_by_line[j] and DASH_ROW.match(c.text)):
            continue
        if not vals_by_line[j]:
            return ""  # a title, a bullet heading or a sentence: the group's section, already in the path
        if CHILD_ROW.match(c.text) or c.bbox[0] > first.bbox[0] + 4:
            continue
        return c.text if _has_letters(c.text) and len(c.text.split()) <= 12 else ""
    return ""


def _row_group(lines: list[Line], i: int, label_x: float) -> str:
    """The row-group label of a table whose first column is printed once for several rows
    ("VIAC 3a | Opening | free" then "| Flat fee | 0.40%"): the nearest first cell above that starts left
    of this row's label, on a row that also has a cell in the label column. A title line in between (one
    cell, left of the label, no values) ends the group: nothing is returned."""
    if any(c.bbox[0] < label_x - 10 for c in lines[i].cells):
        return ""  # the row has its own first-column cell
    for j in range(i - 1, max(-1, i - 25), -1):
        cells = lines[j].cells
        first = cells[0]
        if first.bbox[0] >= label_x - 10:
            continue
        up = lines[j - 1].cells if j else []
        if (
            len(cells) == 1
            and len(up) > 1
            and abs(up[0].bbox[0] - first.bbox[0]) < 4
            and first.bbox[1] - up[0].bbox[3] <= 0.45 * _height(lines[j])
            and any(abs(c.bbox[0] - label_x) < 4 for c in up[1:])
            and _has_letters(up[0].text)
            and not find_numbers(up[0].text)
            and len(f"{up[0].text} {first.text}".split()) <= 12
        ):
            # the group label wraps under its first row, alone on its line: "Commission de conseil |
            # < 1 million | 0,30%" over "(calculée sur la valeur du dépôt-titres)"
            return f"{up[0].text} {first.text}"
        if len(cells) == 1 or ENUMERATOR.fullmatch(first.text.strip()):
            return ""  # a title, also one printed after its number ("ii)" then the title): no group label
        own = any(abs(c.bbox[0] - label_x) < 4 for c in cells[1:])
        if own and _has_letters(first.text) and not find_numbers(first.text) and len(first.text.split()) <= 8:
            return first.text
        if (
            not own
            and len(up) > 1
            and abs(up[0].bbox[0] - first.bbox[0]) < 4
            and first.bbox[1] - up[0].bbox[3] <= 0.45 * _height(lines[j])
            and any(abs(c.bbox[0] - label_x) < 4 for c in up[1:])
            and _has_letters(up[0].text)
            and len(f"{up[0].text} {first.text}".split()) <= 8
            and not find_numbers(up[0].text)
        ):
            return f"{up[0].text} {first.text}"  # the group label wraps onto the row in between
        return ""
    return ""


def _centred_group(lines: list[Line], i: int, label_x: float, vals_by_line: list[list[_Val]]) -> str:
    """The row-group label printed once at mid-height of its rows, in a column left of the row labels
    ("Commissioni di / collocamento e / raccolta ordini" beside ten rows of prices): the nearest stack of
    short lines that end left of the label column, with about as many rows above it as below. The rows
    run up and down to a title line (one cell that starts left of the label column and runs into it) or
    to another such stack. A label printed on the first of its rows is found by ``_row_group``."""

    def left(j: int) -> Cell | None:
        c = lines[j].cells[0]
        return c if c.bbox[2] < label_x - 4 and _has_letters(c.text) and not find_numbers(c.text) else None

    def title(j: int) -> bool:
        c = lines[j].cells[0]
        return (
            len(lines[j].cells) == 1 and not vals_by_line[j] and c.bbox[0] < label_x - 4 and left(j) is None
        )

    lo = hi = i
    while lo > 0 and i - lo < 40 and not title(lo - 1):
        lo -= 1
    while hi + 1 < len(lines) and hi - i < 40 and not title(hi + 1):
        hi += 1
    stack: list[Cell] = []
    for j in range(lo, hi + 1):
        c = left(j)
        if c is None:
            continue
        if stack and not (
            c.bbox[1] - stack[-1].bbox[3] <= 0.6 * _height(lines[j]) and _same_column(c, stack[-1])
        ):
            return ""  # two labels in the column: each heads its own rows, top-aligned or not
        stack.append(c)
    if not stack or sum(len(c.text.split()) for c in stack) > 8:
        return ""
    h = _height(lines[i])
    mid = (stack[0].bbox[1] + stack[-1].bbox[3]) / 2
    above, below = mid - lines[lo].bbox[1], lines[hi].bbox[3] - mid
    if min(above, below) < 2 * h or min(above, below) < 0.6 * max(above, below):
        return ""
    return " ".join(c.text for c in stack)


def _shared_labels(
    lines: list[Line], vals_by_line: list[list[_Val]], text_cells: list[Cell]
) -> dict[int, list[Cell]]:
    """Value cells that share one label printed at mid-height beside them, by cell id: three or more
    one-cell lines of values stacked without a gap in one column ("0,05% per BOT ... / 0,10% per BOT ... /
    0,20% ..."), with a single label line left of them inside their height ("Asta BOT")."""
    out: dict[int, list[Cell]] = {}
    stack: list[Cell] = []

    def close() -> None:
        if len(stack) >= 3:
            top, bottom, x0 = stack[0].bbox[1], stack[-1].bbox[3], min(c.bbox[0] for c in stack)
            beside = [
                c
                for c in text_cells
                if c.bbox[2] <= x0 and top - 1 <= (c.bbox[1] + c.bbox[3]) / 2 <= bottom + 1
            ]
            if len(beside) == 1 and len(beside[0].text.split()) <= 12:
                out.update((id(c), beside) for c in stack)
        stack.clear()

    for ln, vs in zip(lines, vals_by_line, strict=True):
        if not vs:
            continue  # a label line between the lines of values
        c = vs[0].cell
        if len(ln.cells) != 1 or _has_letters(c.text[: vs[0].num.start]):
            close()
            continue
        if stack and not (
            c.bbox[1] - stack[-1].bbox[3] <= 0.6 * _height(ln)
            and (abs(c.bbox[0] - stack[-1].bbox[0]) < 3 or abs(c.bbox[2] - stack[-1].bbox[2]) < 3)
        ):
            close()
        stack.append(c)
    close()
    return out


def _union(boxes: list[tuple[float, float, float, float]]) -> list[float]:
    return [
        round(min(b[0] for b in boxes), 2),
        round(min(b[1] for b in boxes), 2),
        round(max(b[2] for b in boxes), 2),
        round(max(b[3] for b in boxes), 2),
    ]


def _decimal_style(lines: list[Line]) -> str | None:
    """The page's decimal separator, from numbers that can only be read one way ("0,85", "12.50")."""
    commas = dots = 0
    for ln in lines:
        commas += len(re.findall(r"(?<![\d.,])\d+,\d{1,2}(?![\d.,])", ln.text))
        dots += len(re.findall(r"(?<![\d.,])\d+\.\d{1,2}(?![\d.,])", ln.text))
    if commas > 2 * dots:
        return ","
    if dots > 2 * commas:
        return "."
    return None


def _ambiguous(n: PrintedNumber, style: str | None) -> bool:
    """ "1.250" or "1,250" as an amount: thousands (1250) or decimals (1.25)? Read as thousands; ambiguous
    unless the page prints its decimals with the other separator."""
    m = re.fullmatch(r"\d{1,3}([.,])\d{3}", re.sub(r"[^\d.,]", "", n.text))
    return bool(m) and not n.is_rate and style in (None, m.group(1))


def _key(page: int, label: str, value: str, y: float) -> str:
    """Stable across re-extraction of the same file: page, label, value and row position."""
    h = hashlib.sha256(f"{page}|{label.lower()}|{value}|{round(y / 4)}".encode()).hexdigest()[:12]
    return f"fee:p{page}:{h}"


def _money_column(v: _Val, i: int, money: list[tuple[tuple[float, float, float, float], int]]) -> bool:
    """A printed "0" (on line ``i``) sits in a column that prints money on another row: "0" over or under
    "-51.32". Such a grid needs no unit header to say that the zero is an amount. The money is printed
    centred or right-aligned with the zero, or within 15 lines of it over the same x-span. Only the zero:
    other bare numbers there are year indexes, counts or page numbers."""
    b = v.bbox
    return v.num.value == 0 and any(
        k != i
        and _overlap((b[0], b[2]), (m[0], m[2])) > 0
        and (abs(k - i) <= 15 or abs(b[0] + b[2] - m[0] - m[2]) < 8 or abs(b[2] - m[2]) < 3)
        for m, k in money
    )


def _amount_column(
    v: _Val,
    i: int,
    vals: list[_Val],
    money: list[tuple[tuple[float, float, float, float], int]],
    nearest: str,
    header_of: Callable[[_Val], str],
) -> bool:
    """A bare integer (on line ``i``, a row that also prints a rate or a formatted amount) sits in a money
    column: an illustration grid prints "125" over "1,250" and gives neither a currency. The column is one
    when a formatted amount on a row nearby is right-aligned with the integer, or when a formatted amount
    of the same row stands under a column header with the same words ("Cost | % | Cost | %": the first
    "Cost" column may never reach a thousand). Count and year columns print no formatted amount."""
    if v.ranged or all(w.weak for w in vals):
        return False
    if any(k != i and abs(k - i) <= 15 and abs(v.bbox[2] - m[2]) < 2 for m, k in money):
        return True
    return bool(nearest) and any(not w.weak and not w.num.is_rate and header_of(w) == nearest for w in vals)


def _free_grid_row(lines: list[Line], i: int, vals_by_line: list[list[_Val]]) -> bool:
    """Row ``i`` is a row of a price grid that prints no currency: it states a price in words ("Gratis")
    beside its bare numbers, or one of its bare numbers sits in a column that does so on another row of
    the grid ("100 | 200 | 500" over "50 | 100 | Gratis"). The numbers of such a row are prices. The grid
    ends at a title (one cell, no figures) or at a gap of several lines."""
    if any(FREE.match(c.text.strip()) for c in lines[i].cells[1:]):
        return True
    spans = [(w.bbox[0], w.bbox[2]) for w in vals_by_line[i] if w.weak]
    h = _height(lines[i])
    for step in (-1, 1):
        last = lines[i]
        for k in range(i + step, i + 9 * step, step):
            if not 0 <= k < len(lines):
                break
            ln = lines[k]
            gap = last.bbox[1] - ln.bbox[3] if step < 0 else ln.bbox[1] - last.bbox[3]
            if gap > 4 * h or (len(ln.cells) == 1 and not vals_by_line[k]):
                break
            if any(
                FREE.match(c.text.strip()) and any(_overlap(sp, (c.bbox[0], c.bbox[2])) > 0 for sp in spans)
                for c in ln.cells[1:]
            ):
                return True
            last = ln
    return False


def _added_on_top(lines: list[Line], i: int, v: _Val) -> bool:
    """The value states what is added on top of it (``ON_TOP``): in the rest of its cell after the number
    and its unit words, or in the cell stacked right under it on the next line."""
    if not (v.num.is_rate or v.num.currency) or v.weak:
        return False
    rest = v.cell.text[v.num.end :]
    if any(ON_TOP.match(rest[m.start() :]) for m in re.finditer(r"(?:^|\s)(?=\S)", rest[:40])):
        return True
    if i + 1 >= len(lines) or lines[i + 1].bbox[1] - lines[i].bbox[3] > _height(lines[i]):
        return False
    return any(abs(c.bbox[0] - v.cell.bbox[0]) < 3 and ON_TOP.match(c.text) for c in lines[i + 1].cells)


def _header_unit(n: PrintedNumber, label: str, header: str) -> str:
    """ "%" for a bare number whose row label or column header prints the percent unit, else "".

    The marker must be in the same text as the label or header the value belongs to, once, with no currency
    there: "Kosten in CHF / in %" is ambiguous, and a header cell printing "(%)" twice spans several columns
    (OCR merged "Weight (%) Purchase (%)"), so it may sit over a "($)" column too. The number must fit a rate.
    """
    if n.currency or abs(n.value) > 100:
        return ""
    for text in (header, label):
        if PERCENT_HEADER.search(text):
            ok = len(PERCENT_HEADER.findall(text)) == 1 and not CURRENCY_HEADER.search(text)
            return "%" if ok else ""
    return ""


def _unit_over(lines: list[Line], i: int, v: _Val, vals_by_line: list[list[_Val]]) -> str:
    """ "%" when the nearest unit printed over the value's own x-span, in the header lines above its
    column, is the percent sign; "" when it is a currency or there is none.

    Cost illustrations print amount and percent columns in pairs and name the unit once: in a row of
    units ("USD | % | USD | %") or on one line of a wrapped title ("% of" over "Investment" beside
    "Amount" over "(GBP)"). The column header found for the value may be another line of that title.
    Only a short cell counts, with one marker and no currency beside it, as in ``_header_unit``; a longer
    cell with a marker, or one with two, may span columns and ends the search."""
    if v.num.unit or v.num.currency or abs(v.num.value) > 100:
        return ""
    col = (v.bbox[0], v.bbox[2])
    other = 0
    for j in range(i - 1, -1, -1):
        # an earlier row of the column: its figure may be printed left of this one in a wider cell
        if any(_overlap(col, (w.cell.bbox[0], w.cell.bbox[2])) > 0 for w in vals_by_line[j]):
            continue
        other += 1
        if other > 8:
            break
        for c in lines[j].cells:
            # the sign with its footnote mark ("%2", "%¹"), as OCR boxes it apart from "in", is the sign
            text = UNIT_NOTE.sub("%", c.text.strip())
            # a cell with a figure ("0,40 % p. a.") is a value, never the unit printed over a column
            if _overlap(col, (c.bbox[0], c.bbox[2])) <= 0 or find_numbers(text):
                continue
            marks = 1 if text == "%" else len(PERCENT_HEADER.findall(text))
            short = len(text.split()) <= 4
            if (short and CURRENCY_HEADER.search(text)) or marks > 1 or (marks and not short):
                return ""  # a currency, or a cell that may span columns with other units
            if marks:
                return "%"
    return ""


def _numbered_title(ln: Line) -> Line:
    """ "4.2. | Cash withdrawals": the numbering and the title beside it are one title, so one cell. Only
    on a line of exactly these two cells, the title in words without a figure."""
    if len(ln.cells) != 2:
        return ln
    a, b = ln.cells
    if not ENUMERATOR.fullmatch(a.text.strip()) or not _has_letters(b.text) or find_numbers(b.text):
        return ln
    words = [*a.words, *((o + len(a.text) + 1, box) for o, box in b.words)]
    return replace(ln, cells=[Cell(f"{a.text} {b.text}", ln.bbox, words, b.size, b.bold)])


# A footnote mark as a title or label carries it: "1", "1)", "1,2", "1), 2)".
NOTE_MARK = re.compile(r"\d{1,2}\)?(?:\s*[,/]\s*\d{1,2}\)?)*")


def _is_mark(c: Cell, word: Cell) -> bool:
    """``c`` is a superscript footnote mark set right after ``word``: digits, clearly smaller, touching."""
    return (
        NOTE_MARK.fullmatch(c.text.strip()) is not None
        and word.text[-1:].isalpha()
        and 0 <= c.bbox[0] - word.bbox[2] <= 4
        and c.bbox[3] - c.bbox[1] <= 0.75 * (word.bbox[3] - word.bbox[1])
    )


def _without_marks(lines: list[Line]) -> list[Line]:
    """The lines without their superscript footnote marks ("Custody prices per year ¹ ²"). A mark is no
    figure and no cell of a row: with it a title is not a title line and a row label not the row's first
    cell. Only on a text layer, where a cell's height is its font size; a raised mark may also have come
    out as a line of its own just above the line it belongs to."""
    out: list[Line] = []
    for k, ln in enumerate(lines):
        if ln.engine != "pdfplumber-text":
            out.append(ln)
            continue
        nxt = lines[k + 1] if k + 1 < len(lines) else None
        if len(ln.cells) == 1 and nxt is not None and nxt.bbox[1] - ln.bbox[1] <= 4:
            if any(_is_mark(ln.cells[0], w) for w in nxt.cells):
                continue
        cells = [
            c for a, c in zip([None, *ln.cells], ln.cells, strict=False) if a is None or not _is_mark(c, a)
        ]
        out.append(ln if len(cells) == len(ln.cells) else replace(ln, cells=cells))
    return out


def _gutters(lines: list[Line], width: float, lo: float = 0.0) -> list[tuple[float, float]]:
    """The gaps of 12 points or more near the middle of the page that no cell crosses, widest first.
    With ``lo`` the page is the band from ``lo`` to ``width``: one column of a page already cut."""
    spans = sorted((c.bbox[0], c.bbox[2]) for ln in lines for c in ln.cells if c.bbox[0] >= lo)
    found, reach = [], spans[0][1] if spans else 0.0
    for x0, x1 in spans[1:]:
        if x0 - reach >= 12 and lo + 0.3 * (width - lo) <= (reach + x0) / 2 <= lo + 0.7 * (width - lo):
            found.append((reach, x0))
        reach = max(reach, x1)
    return sorted(found, key=lambda g: g[0] - g[1])


def _own_rows(side: list[tuple[Line, list[Cell]]], whole: bool) -> int:
    """Rows of a table that lives on one side of the gutter: a worded label, then a figure in a later
    cell of the same side. With ``whole`` only the lines that have no cell on the other side."""
    n = 0
    for ln, cs in side:
        if len(cs) < 2 or not _has_letters(cs[0].text) or (whole and len(cs) < len(ln.cells)):
            continue
        n += any(v.cell is not cs[0] for v in _values(replace(ln, cells=cs)))
    return n


def _between(ln: Line, side: list[tuple[Line, list[Cell]]]) -> bool:
    """``ln`` has lines of ``side`` above it and below it."""
    return any(o.bbox[3] <= ln.bbox[1] for o, _ in side) and any(o.bbox[1] >= ln.bbox[3] for o, _ in side)


def _cut(
    lines: list[Line], across: list[Line], edge: float, spread: bool | None = None
) -> list[list[Line]] | None:
    """The two page columns left and right of ``edge``, or None when the page is one block there.
    ``across`` are the lines that cross the edge; ``lines`` the others."""
    left = [(ln, [c for c in ln.cells if c.bbox[2] <= edge]) for ln in lines]
    right = [(ln, [c for c in ln.cells if c.bbox[0] >= edge]) for ln in lines]
    left = [(ln, cs) for ln, cs in left if cs]
    right = [(ln, cs) for ln, cs in right if cs]
    if len(left) < 6 or len(right) < 6:
        return None
    shared = sum(1 for ln, cs in right if len(cs) < len(ln.cells))
    worded = sum(1 for _, cs in right if _has_letters(cs[0].text) and len(cs[0].text.split()) >= 2)
    # two tables of one kind side by side: rows on both sides of the edge open with the same word
    # ("Over | 2,000,000 | 0.90 % || Over | 2,000,000 | 1.38 %"), which the columns of one table never do
    first = {id(ln): cs[0].text.strip() for ln, cs in left}
    twins = (
        spread is not None
        and sum(
            1
            for ln, cs in right
            if cs[0].text.strip() == first.get(id(ln))
            and _has_letters(cs[0].text)
            and not UNIT_CELL.fullmatch(cs[0].text.strip())
        )
        >= 3
        and min(_own_rows(side, False) for side in (left, right)) >= 3
    )
    if any(_between(a, left) and _between(a, right) for a in across):
        return None
    if worded * 2 < len(right) and not twins:
        return None
    # columns set on one baseline grid share their baselines as the rows of a wide table do, but each
    # side is a table of its own, with rows on lines the other side leaves empty; or the right side is
    # such a table and the left side is running text (notes beside a price table, a spread)
    if shared * 2 >= min(len(left), len(right)):
        own = [(_own_rows(side, False) >= 3 and _own_rows(side, True) >= 1) for side in (left, right)]
        prose = sum(1 for _, cs in left if sum(len(c.text.split()) for c in cs) >= 6) * 2 >= len(left)
        # the two pages of a spread are set on one grid too, whatever each of them prints
        if not (own[1] and (own[0] or prose)) and not twins and not spread:
            return None
    # a title printed above where the right column begins heads the page, so both columns: the left one
    # alone would leave the right column's rows without their section ("13. Other bank fees")
    # (a running header far above the right column's first block is not where the column begins)
    tops = sorted(min(c.bbox[1] for c in cs) for _, cs in right)
    top = next((a for a, b in pairwise(tops) if b - a <= 60), tops[0])
    bottom = max(c.bbox[3] for _, cs in right for c in cs)
    heads = [
        (ln, cs)
        for ln, cs in left
        if ln.bbox[3] <= top and len(ln.cells) == 1 and len(ln.text.split()) <= 10 and not _values(ln)
    ]
    sides = [[replace(ln, cells=cs) for ln, cs in side] for side in (left, heads + right)]
    over = [a for a in across if a.bbox[1] < bottom and not _between(a, right) and not _values(a)]
    return [sorted([*across, *sides[0]], key=lambda ln: (ln.bbox[1], ln.bbox[0])), [*over, *sides[1]]]


def _page_columns(page: PageInfo, lines: list[Line]) -> list[list[Line]]:
    """The page's lines, split in two when the page is a spread or prints two columns side by side.

    A reader joins what shares a baseline, so the left column's table rows and the right column's
    paragraph end up interleaved and each side's titles head the other side's rows. The page is cut at
    its widest gutter near the middle that no cell crosses when the right side is a block of its own
    (most of its lines open with words, not with figures, as the value columns of a table do) and the
    two sides do not share their baselines (the rows of one table do).

    Two cases a price list prints often are read as columns too. Lines that cross the gutter above and
    below the columns (the page title, a footnote across the foot) do not hide it: they head both sides
    or stay with the left one. And two columns set on one baseline grid share most baselines, yet each
    is a table of its own: both sides have rows with a label and a figure, some of them on a line the
    other side leaves empty, which the rows of one wide table never do. There the gutter between the two
    tables need not be the widest one (a table's own label and value columns may stand further apart)."""
    gutters = _gutters(lines, page.width)
    if gutters:
        edge = sum(gutters[0]) / 2
        # a landscape page with a gutter over its middle is a spread, two pages printed side by side,
        # when the gutter is the two inner margins: at least as wide as the two outer margins together
        xs = [x for ln in lines for c in ln.cells for x in (c.bbox[0], c.bbox[2])]
        spread = (
            page.width > 1.2 * page.height
            and gutters[0][0] < page.width / 2 < gutters[0][1]
            and gutters[0][1] - gutters[0][0] >= max(min(xs), 0) + max(page.width - max(xs), 0)
        )
        sides = _cut(lines, [], edge, spread or None)
        if sides is None:  # only two tables on one grid are looked for at the narrower gutters
            for g in gutters[1:]:
                edge = sum(g) / 2
                halves = [
                    [(ln, cs) for ln in lines if (cs := [c for c in ln.cells if (c.bbox[0] >= edge) == r])]
                    for r in (False, True)
                ]
                if min(_own_rows(h, True) for h in halves):
                    sides = _cut(lines, [], edge)
                if sides is not None:
                    break
        if sides is None or not spread or edge != sum(gutters[0]) / 2:
            return sides or [lines]
        # each page of a spread may print two columns of its own: each side is cut once more the same way
        # (a title that heads both sides stays out of the band the right side is measured in)
        out: list[list[Line]] = []
        for side, lo, hi in ((sides[0], 0.0, edge), (sides[1], edge, page.width)):
            body = [ln for ln in side if all(lo <= c.bbox[0] and c.bbox[2] <= hi for c in ln.cells)]
            again = next(
                (cut for g in _gutters(body, hi, lo) if (cut := _cut(body, [], sum(g) / 2, False))),
                None,
            )
            if again is None:
                out.append(side)
            else:
                heads = [ln for ln in side if all(ln is not b for b in body)]
                out.extend([[*heads, *again[0]], [*heads, *again[1]]])
        return out
    # no gutter: the few lines that cross the middle may be titles and footers over two columns
    xs = [page.width * (0.3 + 0.01 * k) for k in range(41)]
    cross = [[ln for ln in lines if any(c.bbox[0] < x < c.bbox[2] for c in ln.cells)] for x in xs]
    seen: list[list[Line]] = []
    for across in sorted((c for c in cross if 0 < len(c) <= 4), key=len):
        if across in seen:
            continue
        seen.append(across)
        body = [ln for ln in lines if all(ln is not a for a in across)]
        for g in _gutters(body, page.width) if len(body) >= 12 else []:
            sides = _cut(body, across, sum(g) / 2)
            if sides is not None:
                return sides
    return [lines]


# The header of a holdings table ("Quantity | Price | Value") and of an account's movements ("Debit | Credit |
# Balance"), EN DE FR IT ES PT. A price list titles columns "Preis" or "Valore" too, but never a quantity.
_QUANTITY = re.compile(
    r"\b(?:quantity|units|shares|no\. of units|st[üu]cke?|stückzahl|anzahl|nominale?|nennwert|quantit[àé]|"
    r"nombre de (?:parts|titres)|cantidad|quantidade)\b",
    re.I,
)
_QUOTE = re.compile(
    r"\b(?:(?:price|value)(?:on)?|valuation|cost basis|transaction type|reinvestment|\w*kurs|"
    r"kurswert|marktwert|preis|wert|prezzo|controvalore|valore|cours|"
    r"valeur|valorisation|precio|valor|pre[çc]o)\b",
    re.I,
)
_MOVEMENT = re.compile(
    r"\b(?:debits?|credits?|paid (?:in|out)|money (?:in|out)|withdrawals?|soll|haben|belastung|gutschrift|"
    r"dare|avere|addebit[oi]|accredit[oi]|d[ée]bits?|cr[ée]dits?|d[ée]bito|cr[ée]dito)\b",
    re.I,
)
_BALANCE = re.compile(r"(?:(?:running|account) )?balance|(?:konto)?saldo|solde", re.I)
# Titles that make a table one of an account's movements or of its sums per period, and a column one of what
# a holding is worth.
_DATE_TITLE = re.compile(
    r"(?:(?:trade|settlement|booking|post(?:ing)?|value) )?date|datum|buchungstag|data|fecha", re.I
)
_PERIOD_TITLE = re.compile(
    r"\b(?:this|current|statement) period\b|\byear[- ]to[- ]date\b|\b(?:credits|debits) (?:this|year)\b", re.I
)
_WORTH_TITLE = re.compile(  # "0.40 % of market value" names the base of a rate, not a column
    r"(?<!\bof )(?<!\bon )(?<!\bthe )\bmarket (?:value|price)\b|(?<!\bvom )(?<!\bdes )\bmarktwert\b|"
    r"(?<!\bsul )(?<!\bdel )\bcontrovalore\b|\bvaleur de march[ée]\b|\bvalor de mercado\b|"
    r"\b(?:book|unit) cost\b|\bcost basis\b|\ballocation\b|\baverage value\b|"
    r"\bpercent of (?:account|portfolio|holdings)\b|"
    r"(?<!\bof )(?<!\bon )(?<!\bthe )\b(?:portfolio|transfer) value\b|"
    r"(?<!\bof )(?<!\bon )(?<!\bthe )\baverage ?daily balance\b|(?<!\bof )(?<!\bthe )\binvestment amount\b",
    re.I,
)
# What was paid for a holding, beside what it gained: only a list of holdings titles its columns so.
_COST_BASIS = re.compile(r"\b(?:cost basis|book ?cost)\b|\bgain ?/ ?\(?loss\b|\bunreali[sz]ed\b", re.I)
_STATEMENT_TITLES = (_QUANTITY, _QUOTE, _MOVEMENT, _BALANCE, _DATE_TITLE, _PERIOD_TITLE, _WORTH_TITLE)
_FEE_COLUMN = re.compile(
    r"\bfees?\b|\bcharges?\b|commission|geb[üu]hr|spesen|kosten|entgelt|courtage|provision|\bfrais\b|"
    r"\bspese\b|\boneri\b|gastos|comisi[óo]n|comiss[ãa]o|\bTER\b|\bOCF\b|ongoing|\bfund expenses\b",
    re.I,
)


# "% vom Kurswert / Mindestentgelt pro Transaktion in Euro" over cells "0,90/25,00": a rate and its minimum
_PAIR_TITLE = re.compile(r"%[^/]*/[^/]*(?:mindest|minim|\bmin\b|entgelt|\bfee\b|commission)", re.I)
_PAIR_CELL = re.compile(r"(\d{1,2}[.,]\d{1,3})\s*/\s*(\d{1,4}[.,]\d\d)")
_PAIR_CURRENCY = (("CHF", r"\bCHF\b|Franken"), ("EUR", r"\bEUR\b|Euro\b|€"), ("USD", r"\bUSD\b"))


def _pair_title(lines: list[Line], i: int) -> int | None:
    """The line just above row ``i`` of "rate/minimum" cells that names both parts."""
    if not any(_PAIR_CELL.fullmatch(c.text.strip()) for c in lines[i].cells):
        return None
    return next((j for j in range(i - 1, max(-1, i - 4), -1) if _PAIR_TITLE.search(lines[j].text)), None)


def _labelled_pairs(lines: list[Line]) -> list[Line]:
    """The row label of a pair row is printed beside its title, one to three lines higher: it joins the
    row."""
    out = list(lines)
    for i, ln in enumerate(lines):
        title = None if _has_letters(ln.text) else _pair_title(lines, i)
        if title is None:
            continue
        left = [c for up in lines[title:i] for c in up.cells if c.bbox[2] <= ln.cells[0].bbox[0]]
        if not left:
            continue
        for j in range(title, i):
            keep = [c for c in lines[j].cells if c not in left]
            out[j] = replace(lines[j], cells=keep or lines[j].cells)
        text = " ".join(c.text for c in left)
        x0, x1 = min(c.bbox[0] for c in left), max(c.bbox[2] for c in left)
        out[i] = replace(ln, cells=[Cell(text, (x0, ln.bbox[1], x1, ln.bbox[3])), *ln.cells])
    return out


def _pair_values(lines: list[Line], i: int) -> list[_Val]:
    """The two figures of each "rate/minimum" cell of a row, when a title just above names both parts."""
    pairs = [(c, m) for c in lines[i].cells if (m := _PAIR_CELL.fullmatch(c.text.strip()))]
    title = _pair_title(lines, i)
    if title is None:
        return []
    text = " ".join(ln.text for ln in lines[title:i])
    currency = next((code for code, words in _PAIR_CURRENCY if re.search(words, text)), None)
    out = []
    for c, m in pairs:
        lead = len(c.text) - len(c.text.lstrip())
        for group, unit in ((1, "%"), (2, "")):
            value = Decimal(m.group(group).replace(",", "."))
            start, end = lead + m.start(group), lead + m.end(group)
            n = PrintedNumber(m.group(group), value, unit, None if unit else currency, start, end)
            out.append(_Val(n, c, _num_bbox(c, n)))
    return out


# "OPENING BALANCE 1,204.10": a row of an account's activity that states what is on the account
_BALANCE_ROW = re.compile(
    r"\b(?:opening|closing|beginning|ending|previous) balance\b|"
    r"\b(?:anfangs|end|schluss|er[öo]ffnungs)saldo\b|\bsaldo (?:iniziale|finale|precedente)\b|"
    r"\b(?:ancien |nouveau )?solde (?:initial|final|pr[ée]c[ée]dent)\b|"
    # the lines of a trade note that state the trade, its tax and its settlement, and a worked example's value
    r"^\s*(?:kurswert\s*:|kest\b[^:]*:|zu (?:gunsten|lasten)\s+(?:iban|konto)\b|"
    r"(?:total )?(?:portfolio|account) value\b)",
    re.I,
)


def _column_titles(line: Line) -> list[Cell]:
    """The column titles of a statement's table: at least two short texts, a comment beside them left out.
    One digit may be a footnote mark; more digits are figures."""
    if len(line.cells) < 2 or re.search(r"\d\d|\d[.,]|[.,]\d", line.text):
        return []
    titles = [c for c in line.cells if _has_letters(c.text) and len(c.text.split()) <= 4]
    return titles if len(titles) >= 2 else []


def _joined_titles(header: list[Cell], cells: list[Cell]) -> list[Cell]:
    """The titles of a header printed over several lines: each new part joins the title it stands under."""
    out = list(header)
    for c in cells:
        at = next(
            (k for k, h in enumerate(out) if _overlap((h.bbox[0], h.bbox[2]), (c.bbox[0], c.bbox[2]))), None
        )
        if at is None:
            out.append(c)
            continue
        h = out[at]
        box = (min(h.bbox[0], c.bbox[0]), h.bbox[1], max(h.bbox[2], c.bbox[2]), c.bbox[3])
        out[at] = Cell(f"{h.text} {c.text}", box)
    return out


def _own_label(line: Line, val: _Val) -> str:
    """The words of the value's own row: those of its cell and of the cells to its left, back to the figures
    of a table printed beside it ("Insured Cash Account | 1 | Management Fees | 1,324")."""
    words: list[str] = [val.cell.text]
    for c in reversed([c for c in line.cells if c.bbox[0] < val.cell.bbox[0]]):
        if _has_letters(c.text):
            words.append(c.text)
        elif len(words) > 1:
            break
    return " ".join(reversed(words))


def _without_statement_columns(lines: list[Line], vals_by_line: list[list[_Val]]) -> list[list[_Val]]:
    """The values without those of a client statement's own columns (SC-5.58): the quantities, prices and
    values of a table of holdings or transactions, and the running balance beside debits and credits. Of a
    table with a fee column that column stays (SC-5.59), and a row that names a fee keeps all its values. So
    do the figures of a column titled as a holding's worth, and of a table of movements or of sums per period
    that no title calls fees (SC-5.63)."""
    out: list[list[_Val]] = []
    holdings = movements = strong = False
    balance: Cell | None = None
    header: list[Cell] = []
    filled = True  # a row of values was printed since the last header line
    fee_title = -9  # the last line without values that names fees
    for i, (ln, vals) in enumerate(zip(lines, vals_by_line, strict=True)):
        periods = [c for c in ln.cells if _PERIOD_TITLE.search(c.text)]
        cells = periods if vals and len(periods) >= 2 else [] if vals else _column_titles(ln)
        known = all(any(p.search(c.text) for p in (*_STATEMENT_TITLES, _FEE_COLUMN)) for c in cells)
        near = bool(header) and not filled and ln.bbox[1] - max(c.bbox[3] for c in header) < 6
        if strong and not near and len(cells) == 2 and not known:
            cells = []  # "ABC CO | Security Identifier: ABC" inside the table is no new header
        if cells:
            header = _joined_titles(header, cells) if near else cells
            filled = False
            titles = " | ".join(c.text for c in header)
            holdings = bool(
                _QUOTE.search(titles) and (_QUANTITY.search(titles) or _COST_BASIS.search(titles))
            )
            balance = next((c for c in header if _BALANCE.fullmatch(c.text.strip())), None)
            balance = balance if _MOVEMENT.search(titles) else None
            dated = any(_DATE_TITLE.fullmatch(c.text.strip()) for c in header)
            movements = dated or sum(bool(_PERIOD_TITLE.search(c.text)) for c in header) >= 2
            movements = movements and not _FEE_COLUMN.search(titles) and i - fee_title > 4
            strong = holdings or movements or bool(_WORTH_TITLE.search(titles))
        elif not vals and _FEE_COLUMN.search(ln.text):
            holdings = movements = False  # a title or sentence about fees ends the holdings
        if not vals and _FEE_COLUMN.search(ln.text):
            fee_title = i
        if vals and header:
            filled = True
            over = {id(v): min(header, key=lambda c: abs(c.bbox[2] - v.bbox[2])) for v in vals}
            own = {id(v): _FEE_COLUMN.search(_own_label(ln, v)) for v in vals}
            if holdings or movements:
                vals = [v for v in vals if own[id(v)] or _FEE_COLUMN.search(over[id(v)].text)]
            worth = {
                k: _WORTH_TITLE.search(c.text) and not _FEE_COLUMN.search(c.text) for k, c in over.items()
            }
            vals = [v for v in vals if own[id(v)] or not worth[id(v)]]
            vals = [v for v in vals if over[id(v)] is not balance]
        if _BALANCE_ROW.search(ln.text) and not any(_FEE_COLUMN.search(c.text) for c in ln.cells[:3]):
            vals = []
        out.append(vals)
    return out


# Charges that are a percentage by definition, also where the table prints no "%" ("AMC 0.73"; SC-5.60).
_YEARLY_RATE = re.compile(
    r"\b(?:AMC|OCF|TER|MER)\b|"
    r"\b(?i:ongoing charges?|annual management charges?|management expense ratio|gesamtkostenquote)\b"
)
_SMALL_FIGURE = re.compile(r"\d\.\d{2,3}|\d,\d{2}")


def _yearly_rates(lines: list[Line], vals_by_line: list[list[_Val]]) -> list[list[_Val]]:
    """The values, with "%" for the small figures of a column headed by a yearly charge that prints no unit.

    The charge is named over the column, or in the title of a table that holds nothing but such figures. A
    currency printed there, or a column with another kind of figure, leaves the values as they are."""

    def small(v: _Val) -> bool:
        plain = v.num.unit == "" and v.num.currency is None
        return plain and bool(_SMALL_FIGURE.fullmatch(v.cell.text.strip()))

    rates: set[int] = set()
    seen: set[int] = set()
    for i, vals in enumerate(vals_by_line):
        for v in vals:
            if id(v) in seen:
                continue
            column = [(k, w) for k in range(i, len(lines)) for w in vals_by_line[k] if _same_edge(v, w)]
            seen.update(id(w) for _, w in column)
            if len(column) < 3 or not all(small(w) for _, w in column):
                continue
            above = [lines[k] for k in range(max(0, i - 6), i)]
            span = (v.bbox[0], v.bbox[2])
            header = " ".join(
                c.text for ln in above for c in ln.cells if _overlap(span, (c.bbox[0] - 8, c.bbox[2] + 8)) > 0
            )
            title = " ".join(ln.text for ln in above if len(ln.cells) == 1)
            alone = all(small(w) for k, _ in column for w in vals_by_line[k])
            named = header if _YEARLY_RATE.search(header) else title if alone else ""
            if _YEARLY_RATE.search(named) and not CURRENCY_HEADER.search(named):
                rates.update(id(w) for _, w in column)
    return [
        [replace(v, num=replace(v.num, unit="%")) if id(v) in rates else v for v in vals]
        for vals in vals_by_line
    ]


def _same_edge(a: _Val, b: _Val) -> bool:
    return abs(a.bbox[2] - b.bbox[2]) <= 3 or abs(a.bbox[0] - b.bbox[0]) <= 1


def rate_or_amount(unit: str, value: Decimal) -> tuple[str, str]:
    """The field and value of a printed figure. Every rate is stated in percent: 0.45 per mille is 0.045 %,
    25 bp are 0.25 %; the printed form stays in the evidence."""
    return ("rate_pct" if unit in ("%", "‰", "bp") else "amount"), str(in_percent(value, unit))


def find_fees(
    pages: list[PageInfo],
    regions: dict[int, list[tuple[str, tuple[float, float, float, float]]]] | None = None,
    price_list: bool = False,
) -> list[Fact]:
    """Fee candidates on every page, each with value, label, row boxes and the label's provenance.

    ``regions`` maps a page number to layout regions ``(label, bbox)`` in PDF points (top-left origin),
    from a layout model; only ``table`` regions are used. Without regions the finder uses geometry alone.
    ``price_list``: the document is a price schedule. A labelled row that prints an amount with its
    currency and names no fee ("Raccomandata | € 6,50") is then kept when the amount stands in the column
    of a fee found nearby, marked ``fee_context="column"`` so that it always goes to review.
    """
    facts: list[Fact] = []
    for page in pages:
        ordered = _without_marks(sorted(page.lines, key=lambda ln: (ln.bbox[1], ln.bbox[0])))
        for lines in _page_columns(page, ordered):
            lines = _labelled_pairs([_numbered_title(ln) for ln in lines])
            tables = [b for lab, b in (regions or {}).get(page.number, []) if "table" in lab.lower()]
            vals_by_line: list[list[_Val]] = []
            for i, ln in enumerate(lines):
                over = next((vs for vs in reversed(vals_by_line[-2:]) if vs), None)
                vals_by_line.append(_values(ln, over) or _pair_values(lines, i))
            vals_by_line = _yearly_rates(lines, _without_statement_columns(lines, vals_by_line))
            style = _decimal_style(lines)
            wrapped = _wrapped_rows(lines, vals_by_line)
            value_cells = {id(c) for vs in vals_by_line for v in vs for c in (v.cell, v.unit_cell) if c}
            # a section title in a header row heads the rows under it: it is no line of their labels
            sections = _repeated_header_titles(lines, vals_by_line)
            titles = {id(lines[k].cells[0]) for k in sections}
            text_cells = [
                c
                for ln in lines
                for c in ln.cells
                if id(c) not in value_cells and id(c) not in titles and _has_letters(c.text)
            ]
            # for every cell, the x-spans of the values printed on its line (to tell rows apart)
            rows: dict[int, list[tuple[float, float]]] = {}
            for ln, vs in zip(lines, vals_by_line, strict=True):
                for c in ln.cells:
                    rows[id(c)] = [(w.bbox[0], w.bbox[2]) for w in vs]
            alone = frozenset(id(ln.cells[0]) for ln in lines if len(ln.cells) == 1)
            # value lines without a label of their own: no words before the first value, in its cell or
            # left of it
            stack = _wordy_stacks(lines)
            shared = _shared_labels(lines, vals_by_line, text_cells)
            bare_lines = tuple(
                (
                    (ln.bbox[1] + ln.bbox[3]) / 2,
                    [(w.bbox[0], w.bbox[2]) for w in vs],
                    stack.get(id(vs[0].cell)),
                )
                for ln, vs in zip(lines, vals_by_line, strict=True)
                if vs
                and not _has_letters(vs[0].cell.text[: vs[0].num.start])
                and not any(_has_letters(c.text) and c.bbox[2] <= vs[0].bbox[0] + 1 for c in ln.cells)
            )
            # a column that prints "gratuit" / "kostenlos" on some rows is a price column on the others
            free = [
                (c.bbox, k > 0) for ln in lines for k, c in enumerate(ln.cells) if FREE.match(c.text.strip())
            ]
            # box and line of every printed money amount: they type the bare zeros of their column
            money = [
                (w.bbox, k)
                for k, vs in enumerate(vals_by_line)
                for w in vs
                if not w.weak and not w.num.is_rate
            ]
            # running text: a figure in a sentence is labelled by its sentence, and a line of a paragraph
            # is never the title of what is printed under it
            prose, heads = _prose_blocks(lines)
            line_of = {id(c): k for k, ln in enumerate(lines) for c in ln.cells}
            no_title = [
                w or (len(ln.cells) == 1 and id(ln.cells[0]) in prose)
                for w, ln in zip(wrapped, lines, strict=True)
            ]
            # nor is a line of a note set in brackets over several lines under a title ("(as well as
            # similar securities, listed" ... "option certificates and structured products)")
            open_at: int | None = None
            for k, ln in enumerate(lines):
                t = ln.text.strip()
                if len(ln.cells) != 1 or vals_by_line[k]:
                    open_at = None
                elif open_at is None and t.startswith("(") and ")" not in t:
                    open_at = k
                elif open_at is not None and ")" in t:
                    if t.endswith(")") and "(" not in t:
                        for n in range(open_at, k + 1):
                            no_title[n] = True
                    open_at = None
            # Rows that name a security by its ISIN are holdings in a position list and per-fund cost rows
            # in a cost report. Their figures are held back and kept only in a fee column: one whose own
            # header names a cost, or where a row that names a fee prints its value (line, right edge).
            held: list[tuple[int, Fact]] = []
            fee_cells: list[tuple[int, float]] = []
            # the same for a price list's rows that name no fee: line and value box, against the line,
            # left edge, right edge and cell centre of every fee kept on its own words
            unnamed: list[tuple[int, Fact, float]] = []
            fee_columns: list[tuple[int, float, float, float]] = []
            for i, ln in enumerate(lines):
                h = _height(ln)
                for v in vals_by_line[i]:
                    # the other lines of the value's own wrapped cell are no rows of their own
                    own_stack = stack.get(id(v.cell))
                    bare = tuple((y, sp) for y, sp, g in bare_lines if g is None or g != own_stack)
                    region = next((t for t in tables if _in(v.bbox, t)), None)
                    block = prose.get(id(v.cell))
                    sentence = ""  # the whole sentence of a figure in running text
                    if block is not None:
                        # a paragraph in a table cell starts on its row: the row label is beside its first
                        # line. The label keeps the words next to the figure; the snippet has the sentence.
                        before, rest, k = block.sentence(v.cell, v.num.start, v.num.end)
                        # the words printed around the figure name a fee as before, whichever sentence they
                        # are in ("... charges of 76.88 EUR. As a proportion of your investment, 1.54%")
                        sentence = f"{block.around(v.cell, v.num.start, v.num.end)} {before} {rest}"
                        top_line = line_of[id(block.cells[0])]
                        # ... or, when it runs past several rows, where a row label starts beside it: the
                        # nearest such line at or above the one the sentence begins on
                        first = next(
                            (
                                c
                                for c in reversed(block.cells[1 : k + 1])
                                if any(
                                    id(d) in heads
                                    and d.bbox[2] <= c.bbox[0]
                                    and _has_letters(d.text)
                                    and abs(d.bbox[1] + d.bbox[3] - c.bbox[1] - c.bbox[3]) <= 2.6 * h
                                    for n in range(max(0, line_of[id(c)] - 1), line_of[id(c)] + 2)
                                    for d in lines[min(n, len(lines) - 1)].cells
                                )
                            ),
                            block.cells[0],
                        )
                        at = _Val(v.num, first, first.bbox)
                        label_cells, desc_cells = _label_cells(
                            text_cells, at, _height(lines[line_of[id(first)]]), rows, alone, bare
                        )
                        own = " ".join(before.strip(" :-–|").split()[-10:])
                        own = own if len(own.split()) >= 2 else " ".join(rest.split()[:10])
                    else:
                        label_cells, desc_cells = _label_cells(text_cells, v, h, rows, alone, bare)
                        if not label_cells and id(v.cell) in shared:
                            label_cells = list(shared[id(v.cell)])
                        own = v.cell.text[: v.num.start].strip(" :-–|")
                        # a band limit printed in a cell of its own, right-aligned after "≤ CHF" or "bis":
                        # it is the rest of the row label, not a figure of its own
                        for prev, c in zip(ln.cells, ln.cells[1:], strict=False):
                            if (
                                prev in label_cells
                                and c.bbox[2] <= v.bbox[0] + 1
                                and id(c) not in value_cells
                                and not _has_letters(c.text)
                                and find_numbers(c.text)
                                and BAND_WORD.search(prev.text)
                            ):
                                label_cells.insert(label_cells.index(prev) + 1, c)
                    if _has_letters(own):
                        label_cells = [*label_cells, v.cell]
                    label = " ".join(c.text if c is not v.cell else own for c in label_cells).strip()
                    lead = ln.cells[0]
                    if block is None and not label_cells and lead is not v.cell and id(lead) in value_cells:
                        # "Tax report (min. 12.50 / max. 125) | 0,03 %": the row label prints limits of its
                        # own, and is still the label of the rate beside it
                        cut = min(w.num.start for w in vals_by_line[i] if w.cell is lead)
                        words = lead.text[:cut].strip(" :-–|(")
                        if _has_letters(words) and lead.bbox[2] <= v.bbox[0]:
                            label_cells, label = [lead], words
                    if block is None and not FEE_WORDS.search(label):
                        # "August 26 | Periodic Fee: Taken Quarterly $250.00 (04/01 to | -250.00": the entry's
                        # own words name the fee, and print an amount too
                        for w in vals_by_line[i]:
                            words = w.cell.text[: w.num.start].strip(" :-–|(")
                            if w.cell.bbox[2] <= v.bbox[0] and FEE_WORDS.search(words):
                                label_cells = [*label_cells, w.cell]
                                label = f"{label} {words}".strip()
                                break
                    if block is None and label_cells and not FEE_WORDS.search(label) and i + 1 < len(lines):
                        # the label goes on in lowercase on the next line, which prints its own value:
                        # "In alternativa su indicazione del Cliente 8,00 Euro / commissione fissa per
                        # ordine ..."
                        first = min(label_cells, key=lambda c: c.bbox[0])
                        c = lines[i + 1].cells[0]
                        if (
                            abs(c.bbox[0] - first.bbox[0]) < 4
                            and -h < c.bbox[1] - first.bbox[3] <= 0.45 * h
                            and c.text[:1].islower()
                            and id(c) not in value_cells
                            and FEE_WORDS.search(c.text)
                        ):
                            label_cells = [*label_cells, c]
                            label = f"{label} {c.text}"
                    if block is None and label_cells and not FEE_WORDS.search(label) and i:
                        # ... or began on the line above, which prints its own value: "Flat fee * | 1.20%"
                        # over "(self-directed) | min. EUR 5'000"
                        first = min(label_cells, key=lambda c: c.bbox[0])
                        c = next((d for d in lines[i - 1].cells if abs(d.bbox[0] - first.bbox[0]) < 4), None)
                        if (
                            c is not None
                            and vals_by_line[i - 1]
                            and first is not v.cell
                            and -h < first.bbox[1] - c.bbox[3] <= 0.45 * h
                            and (first.text[:1].islower() or first.text[:1] == "(")
                            and id(c) not in value_cells
                            and FEE_WORDS.search(c.text)
                        ):
                            label_cells = [c, *label_cells]
                            label = f"{c.text} {label}"
                    yc = (v.bbox[1] + v.bbox[3]) / 2
                    on_row = any(abs((c.bbox[1] + c.bbox[3]) / 2 - yc) <= 0.6 * h for c in label_cells)
                    source = "row" if on_row else ("near" if label else "header")
                    # ``nearest`` is the header cell right above, ``wrapped_header`` the whole header when it
                    # wraps, ``header`` that with the group title of a two-row table header in front
                    if block is None:
                        nearest, header_cell, wrapped_header, group_title = _header_above(
                            lines, i, v, vals_by_line, region
                        )
                        if _label_of_another_row(lines, i, v, header_cell, vals_by_line):
                            nearest, header_cell, wrapped_header, group_title = "", None, "", ""
                    else:  # the line above a sentence is more of its paragraph, not a column header
                        header_cell = _prose_header(lines, top_line, block, prose, vals_by_line)
                        nearest = wrapped_header = header_cell.text if header_cell else ""
                        group_title = ""
                    header = f"{group_title} {wrapped_header}".strip()
                    label_ccy = LABEL_CURRENCY.search(label) if v.weak else None
                    unit = (
                        v.num.unit
                        or _header_unit(v.num, label, wrapped_header)
                        or (block is None and _unit_over(lines, i, v, vals_by_line))
                        or ""
                    )
                    if v.weak and not (
                        unit == "%"
                        if v.ranged
                        else AMOUNT_HEADER.search(header)
                        or label_ccy
                        or _money_column(v, i, money)
                        or _free_grid_row(lines, i, vals_by_line)
                        or _amount_column(
                            v,
                            i,
                            vals_by_line[i],
                            money,
                            nearest,
                            lambda w: _header_above(lines, i, w, vals_by_line, region)[0],  # noqa: B023
                        )
                    ):
                        continue
                    top = min([v.bbox[1], *(c.bbox[1] for c in label_cells)])
                    if block is not None:
                        top = min(top, block.cells[0].bbox[1])
                    heading = _heading_above(
                        lines,
                        i if block is None else top_line,
                        vals_by_line,
                        top,
                        no_title,
                        x=(v.bbox[0] + v.bbox[2]) / 2,
                        label_x=max((c.bbox[0] for c in label_cells if c is not v.cell), default=None),
                        skip=header,
                        value_x1=v.cell.bbox[2],
                        sections=sections,
                    )
                    group = (
                        _row_group(lines, i, min(c.bbox[0] for c in label_cells))
                        if label_cells and on_row
                        else ""
                    )
                    if not group and block is None and any(c is not v.cell for c in label_cells):
                        group = _centred_group(
                            lines, i, min(c.bbox[0] for c in label_cells if c is not v.cell), vals_by_line
                        )
                    parent = _parent_row(lines, i, vals_by_line, wrapped) if on_row else ""
                    caption = (
                        _table_caption(lines, i, label_cells[0], vals_by_line)
                        if block is None and on_row and label_cells[0] is not v.cell
                        else ""
                    )
                    if caption and (caption in heading or caption.split()[0] in header.split()):
                        caption = ""
                    heading = " › ".join(x for x in (heading, caption, group, parent) if x)
                    context = " ".join(x for x in (label, sentence, header, heading) if x)
                    if label_cells and not FEE_WORDS.search(context):  # a row of a "costs" table (SC-5.41)
                        context = f"{context} {_label_column_header(lines, i, label_cells[0], vals_by_line)}"
                    if label_cells and on_row and not FEE_WORDS.search(context):
                        context = f"{context} {_fee_rows_around(lines, i, v, vals_by_line)}"
                    # "0.30 | % | min. | 12 | EUR": a row that states a minimum or maximum is a price row
                    limited = bool(label_cells and on_row and ROW_LIMIT.search(ln.text)) or bool(
                        label_cells and block is None and _limit_in_cell(lines, i, v.cell)
                    )
                    if block is None and not FEE_WORDS.search(context) and no_title != wrapped:
                        # the text above the table may name the fee where no title does ("... i titoli
                        # immessi nel deposito" over "Canone annuo | 1,00%"): it counts, but is no title
                        context = f"{context} {_heading_above(lines, i, vals_by_line, top, wrapped)}"
                    # A fee label wins over a column header found further away ("Einstiegskosten" under
                    # "Max. Gewinn (%)" in a two-column factsheet); header and section title ("Possibile
                    # rimborso al netto dei costi" over KID scenario rows) veto only a row that names no fee.
                    # in running text the sentence says what the figure is, not the row it is printed beside
                    named = label if block is None else own
                    # a charge for handling dividends is a fee; a dividend is not
                    named = DIVIDEND_CHARGE.sub("", named)
                    # ... and so is the handling itself in a price list ("Accredito dividendi | 2,98 Euro"
                    # under "Pagamento cedole e dividendi")
                    if price_list or _CHARGE.search(nearest):
                        named = DIVIDEND_HANDLING.sub("", named)
                    over = DIVIDEND_HANDLING.sub("", nearest) if price_list else nearest
                    vetoed = NOT_FEE.search(REDUCTION_IN_YIELD.sub("", named)) or (
                        not FEE_WORDS.search(label)
                        and (
                            # "Auswirkung auf" over "die Rendite": the whole wrapped header is the cost effect
                            (
                                NOT_FEE.search(REDUCTION_IN_YIELD.sub("", over))
                                and not REDUCTION_IN_YIELD.search(wrapped_header)
                            )
                            or SCENARIO.search(heading)
                        )
                    )
                    cb = v.cell.bbox
                    # a price column prints rates too ("4% du montant"); a free cell printed beside its row
                    # label marks the column for every cell under it, also one alone on its text line (a
                    # price centred against the two lines of its label)
                    priced = (
                        (not v.num.is_rate and PER_UNIT.match(v.cell.text[v.num.end :]))
                        or any(
                            (beside or len(ln.cells) >= 2)
                            and (abs(b[0] - cb[0]) < 3 or abs(b[2] - cb[2]) < 3)
                            for b, beside in free
                        )
                        or _added_on_top(lines, i, v)
                    )
                    # A large amount on a row that names the money put in ("Einmaleinlage CHF 60 000") and
                    # no fee is the base, not a cost, whatever the column header above it says.
                    base = (
                        abs(v.num.value) >= THRESHOLD
                        and v.num.unit != "%"
                        and INVESTED.search(label)
                        and not FEE_WORDS.search(label)
                    )
                    # A rate alone in its cell on a row labelled by a band of money ("Bis CHF 1 Mio. | 0,30%",
                    # "≤ CHF 50,000 | 1.00%") is a line of a price scale, also where the scale sits under a
                    # product name that says no fee word ("Beratung Basic"). Interest tiers are no fees.
                    scale = (
                        block is None
                        and not v.weak
                        and v.num.is_rate
                        and on_row
                        and not _has_letters(own)
                        and len(ln.cells) >= 2
                        and SCALE_BAND.search(label)
                        and BIG_AMOUNT.search(label)
                        and not INTEREST.search(context)
                    )
                    named_fee = FEE_WORDS.search(context) or priced or limited or scale
                    by_column = (
                        price_list
                        and not named_fee
                        and block is None
                        and on_row
                        and bool(label_cells)
                        and v.cell is not ln.cells[0]
                        and v.num.currency is not None
                    )
                    if not (named_fee or by_column) or vetoed or base:
                        continue
                    fund_row = bool(ISIN_CODE.search(label))
                    in_table = region is not None or len(ln.cells) >= 2
                    # a tier band left of the value ("1 bis 25 000 | 1,6%") is read whole only with the title
                    # of its own column, which says what is tiered ("Kurswert pro Transaktion in CHF")
                    strong = {id(w.cell) for w in vals_by_line[i] if not w.weak}
                    band = next(
                        (c for c in reversed(ln.cells) if c.bbox[2] <= v.bbox[0] + 1 and id(c) not in strong),
                        None,
                    )
                    band_title = (
                        _band_column_title(lines, i, band, vals_by_line)
                        if block is None and band is not None and BIG_AMOUNT.search(band.text)
                        else ""
                    )
                    if band_title and any(band_title in x for x in (heading, header, label)):
                        band_title = ""
                    full = " › ".join(
                        x for x in (heading, band_title, " | ".join(y for y in (label, header) if y)) if x
                    )
                    code = map_fee_label(full) or map_fee_label(heading)
                    ccy = v.num.currency or (label_ccy.group(1) if label_ccy else None)
                    field_name, stated = rate_or_amount(unit, v.num.value)
                    fact = Fact(
                        key=_key(page.number, label, v.num.text, v.bbox[1]),
                        kind="fee_mention",
                        field=field_name,
                        label=full[:200],
                        value=stated,
                        currency=ccy,
                        fee_code=code,
                        measurement="observed_in_document",
                        extra={
                            "printed": v.num.text,
                            "heading": heading[:160],
                            "unit": unit,
                            "label_source": source,
                            "separator_ambiguous": _ambiguous(v.num, style),
                            # where the fee word came from: row label, column header or only the section
                            "fee_context": "label"
                            if FEE_WORDS.search(label)
                            else ("header" if FEE_WORDS.search(header) else "heading"),
                        },
                        evidence=Evidence(
                            page=page.number,
                            bbox=[round(x, 2) for x in v.bbox],
                            page_width=page.width,
                            page_height=page.height,
                            snippet=" ".join(
                                [
                                    ln.text
                                    if block is None
                                    else block.around(v.cell, v.num.start, v.num.end),
                                    header,
                                    *(c.text for c in desc_cells),
                                ]
                            ).strip()[:300],
                            engine=ln.engine,
                            confidence=ln.confidence,
                            label_bbox=_union([c.bbox for c in label_cells]) if label_cells else None,
                            row_bbox=_union([ln.bbox] + [c.bbox for c in label_cells]),
                            region="table" if in_table else "text",
                        ),
                    )
                    if header_cell is not None:
                        fact.extra["header_bbox"] = [round(x, 2) for x in header_cell.bbox]
                    if fund_row and not FEE_WORDS.search(HOLDING_HEADER.sub("", header)):
                        held.append((i, fact))
                        continue
                    centre = (cb[0] + cb[2]) / 2
                    if by_column:
                        fact.extra["fee_context"] = "column"
                        unnamed.append((i, fact, centre))
                        continue
                    facts.append(fact)
                    if not fund_row and fact.extra["fee_context"] == "label":
                        fee_cells.append((i, v.bbox[2]))
                    if not fund_row and v.cell is not ln.cells[0]:
                        fee_columns.append((i, v.bbox[0], v.bbox[2], centre))
            facts.extend(
                f
                for i, f in held
                if any(abs(i - k) <= 15 and abs(f.evidence.bbox[2] - x) < 2 for k, x in fee_cells)
            )
            facts.extend(
                f
                for i, f, centre in unnamed
                if any(
                    abs(i - k) <= 15
                    and (
                        abs(f.evidence.bbox[0] - x0) < 2
                        or abs(f.evidence.bbox[2] - x1) < 2
                        or abs(centre - xc) < 2
                    )
                    for k, x0, x1, xc in fee_columns
                )
            )
    return _dedupe(facts)


def _dedupe(facts: list[Fact]) -> list[Fact]:
    """One value printed twice at the same spot is one value: PDFs with hidden or duplicated text
    layers draw the same string several times over itself."""
    out: list[Fact] = []
    for f in facts:
        b = f.evidence.bbox
        dup = next(
            (
                g
                for g in out
                if g.evidence.page == f.evidence.page
                and g.value == f.value
                and b
                and g.evidence.bbox
                and _overlap((b[0], b[2]), (g.evidence.bbox[0], g.evidence.bbox[2])) > 0.5 * (b[2] - b[0])
                and _overlap((b[1], b[3]), (g.evidence.bbox[1], g.evidence.bbox[3])) > 0.5 * (b[3] - b[1])
            ),
            None,
        )
        if dup is None:
            out.append(f)
        else:
            dup.extra["duplicates"] = dup.extra.get("duplicates", 0) + 1
    return out
