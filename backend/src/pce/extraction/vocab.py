"""Multilingual vocabulary (EN/DE/FR/IT, with fee words for PL/CS/SV/DA) for classification and labels.

Order matters: more specific patterns come first (e.g. "VAT on fees" before "fees").
Extend here, not in parser code, when a new bank layout uses different wording.
"""

from __future__ import annotations

import re

DOC_TYPE_KEYWORDS: dict[str, list[str]] = {
    "kid": [
        "key information document",
        "basisinformationsblatt",
        "documento contenente le informazioni chiave",
        "document d'informations clés",
        "composition of costs",
        "documento di informazioni chiave",
        "informazioni chiave",
        "document d'information clé",
        "documento de datos fundamentales",
        # insurance product sheets (Swiss FIB, Italian "set informativo")
        "produktinformationsblatt",
        "set informativo",
        # the section headings the PRIIPs template prescribes: an inner page carries no title
        "welche kosten entstehen",
        "kosten im zeitverlauf",
        "zusammensetzung der kosten",
        "performance-szenarien",
        "performance szenarien",
        "empfohlene haltedauer",
        "gesamtrisikoindikator",
        "quali sono i costi",
        "andamento dei costi nel tempo",
        "composizione dei costi",
        "scenari di performance",
        "periodo di detenzione raccomandato",
        "indicatore sintetico di rischio",
        "what are the costs",
        "costs over time",
        "performance scenarios",
        "recommended holding period",
        "summary risk indicator",
        "que va me coûter cet investissement",
        "coûts au fil du temps",
        "composition des coûts",
        "scénarios de performance",
        "période de détention recommandée",
        # Polish
        "dokument zawierający kluczowe informacje",
        "jakie są koszty",
        "koszty w czasie",
        "struktura kosztów",
        "scenariusze dotyczące wyników",
        "zalecany okres utrzymywania",
        # Czech
        "sdělení klíčových informací",
        "jaké jsou náklady",
        "náklady v průběhu času",
        "skladba nákladů",
        "scénáře výkonnosti",
        "doporučená doba držení",
        # Swedish
        "faktablad",
        "vad är kostnaderna",
        "kostnader över tid",
        "kostnadssammansättning",
        "kostnadernas sammansättning",
        "resultatscenarier",
        "rekommenderad innehavsperiod",
        "sammanfattande riskindikator",
        # Danish
        "dokument med central information",
        "hvad er omkostningerne",
        "omkostninger over tid",
        "omkostningernes sammensætning",
        "sammensætning af omkostninger",
        "anbefalet investeringsperiode",
        "anbefalet besiddelsesperiode",
        "summarisk risikoindikator",
    ],
    "termsheet": [
        "termsheet",
        "term sheet",
        "final terms",
        "endgültige bedingungen",
        "condizioni definitive",
    ],
    "cost_report": [
        "costs and charges",
        "kosten und gebühren",
        "costi e oneri",
        "coûts et frais",
        "ex-post",
        "ausweis über kosten",
        "report on costs",
        # ex-ante cost information (MiFID II / FIDLEG): what a service will cost, with an example
        "ex-ante",
        "ex ante",
        "kosteninformation",
        "kostenausweis",
        "kostenschätzung",
        "kostenübersicht",
        "kostentransparenz",
        "auswirkung der kosten",
        "auswirkungen der kosten",
        "auswirkungen der gesamtkosten",
        "illustrazione dei costi",
        "informativa sui costi",
        "informativa su costi",
        "informazioni su costi",
        "informazioni sui costi",
        "effetto dei costi",
        "effect of charges",
        "effects of charges",
        "effect of costs",
        "aggregated costs",
        "cost transparency",
        "illustration of costs",
        "information sur les coûts",
        "impact des coûts",
        "incidence des coûts",
        # Polish
        "informacja o kosztach",
        "koszty i opłaty",
        "wpływ kosztów",
        # Czech
        "informace o nákladech",
        "náklady a poplatky",
        "dopad nákladů",
        # Swedish
        "kostnader och avgifter",
        "information om kostnader",
        "kostnadernas effekt",
        # Danish
        "omkostninger og gebyrer",
        "oplysninger om omkostninger",
        "omkostningernes effekt",
    ],
    "tariff": [
        "price schedule",
        "schedule of prices",
        "tariff",
        "preisliste",
        "tariffario",
        "conditions tarifaires",
        "fee agreement",
        "valid from",
        "dienstleistungspreise",
        "preisübersicht",
        "servizi e prezzi",
        "prices and services",
        "preise und konditionen",
        "konditionen im anlagegeschäft",
        "konditionen im wertschriftengeschäft",
        "preis- und leistungsverzeichnis",
        "foglio informativo",
        "deposito titoli",
        "brochure tarifaire",
        "tarifs",
        "pricing conditions",
        # titles of Swiss price lists the list above missed (SC-17.11)
        "fee schedule",
        "grille tarifaire",
        "tarification",
        "tarif des prestations",
        "gebührentarif",
        "panoramica dei prezzi",
        "preise und tarife",
        "preise, gebühren",
        "dienstleistungen und preise",
        # titles and section words of price lists in the wording families the list above missed
        "price list",
        "pricelist",
        "list of prices",
        "fees and charges",
        "rates and charges",
        "charges and fees",
        "schedule of fees",
        "schedule of charges",
        "fees and commissions",
        "special pricing",
        "preisblatt",
        "preisverzeichnis",
        "preise für dienstleistungen",
        "preise und gebühren",
        "gebührenübersicht",
        "konditionenübersicht",
        "honorarordnung",
        "courtagetarif",
        "staffeltarif",
        "pauschaltarif",
        "entgelte und konditionen",
        "tarife",
        "tarifs et conditions",
        "prix des prestations",
        "frais et commissions",
        "condizioni economiche",
        "commissioni e spese",
        "spese e commissioni",
        "prezzi e condizioni",
        # Polish
        "tabela opłat",
        "taryfa opłat",
        "cennik",
        # Czech
        "ceník",
        "sazebník",
        # Swedish
        "prislista",
        "avgifter och priser",
        "priser och avgifter",
        # Danish
        "prisblad",
        "prisliste",
        "gebyroversigt",
        "priser og gebyrer",
    ],
    "cash_statement": [
        "estratto conto",
        "account statement",
        "kontoauszug",
        "relevé de compte",
        "movimenti",
        "transactions",
    ],
    "portfolio_statement": [
        "statement of assets",
        "vermögensausweis",
        "relevé de fortune",
        "estratto patrimoniale",
        "holdings report",
        "client valuation",
        "valuation breakdown",
        "situazione patrimoniale",
        "dossier titoli",
        "controvalore",
        "open positions",
        "portfolio report",
        "valuation of each investment",
        # what a client statement prints next to its totals; a price list never does (SC-5.66)
        "account value",
        "portfolio value",
        "account summary",
        "portfolio summary",
        "portfolio holdings",
        "account holdings",
        "statement of account",
        "vermögensübersicht",
        "depotauszug",
        "valeur du portefeuille",
        "valore del portafoglio",
        "positions",
        "market value",
    ],
}

# Words that many document types print ("transactions" on a price list, "positions" in a custody fee):
# one of them alone does not name the type, two do.
WEAK_TYPE_KEYWORDS = frozenset(
    {"positions", "controvalore", "transactions", "movimenti", "valid from", "tarife"}
)

FEE_LABELS: list[tuple[str, re.Pattern[str]]] = [
    ("VAT_ON_FEES", re.compile(r"\b(vat|mwst|iva|tva)\b", re.I)),
    (
        "STAMP_DUTY_CH",
        re.compile(r"stamp duty|umsatzabgabe|tassa di bollo|droit de timbre|eidg\. abgabe", re.I),
    ),
    (
        "FX_COMMISSION",
        re.compile(
            r"foreign exchange|\bfx\b|devisen|cambi|opérations de change|commission de change|"
            r"currency conversion|conversione valut|währungsumrechnung",
            re.I,
        ),
    ),
    (
        "THIRD_PARTY_TRADING",
        re.compile(
            r"fremde spesen|spese di terzi|spese reclamate da terzi|frais de tiers|third[- ]party|"
            r"exchange and regulatory|regulatory fees?|börsengebühr",
            re.I,
        ),
    ),
    (
        "BROKERAGE",
        re.compile(
            r"brokerage|courtage|intermediazione|negoziazione|transaction fee|transaktionsgebühr|"
            r"^commissions?$",
            re.I,
        ),
    ),
    ("ACCOUNT_FEE", re.compile(r"tenuta conto|account maintenance|kontoführung|tenue de compte", re.I)),
    ("PLATFORM_FIXED", re.compile(r"market data|subscription|abbonament|platform fee|plattformgebühr", re.I)),
    (
        "CUSTODY_FEE",
        re.compile(r"custody|safekeeping|depotgebühr|custodia|droits? de garde|frais de garde", re.I),
    ),
    ("ALL_IN_FEE", re.compile(r"all[- ]in|forfettari|pauschal|forfait", re.I)),
    ("ADVISORY_FEE", re.compile(r"advisory|consulenza|beratung|frais de conseil", re.I)),
    (
        "MGMT_DISCRETIONARY",
        re.compile(
            r"management fee|mandate fee|gestione patrimoniale|commissione di gestione|"
            r"verwaltungs|mandatsgebühr|"
            r"frais de gestion|commission de gestion",
            re.I,
        ),
    ),
]


# What was paid for a holding, not a cost of holding it: "cost basis", "cost base", "book cost", "costo di
# carico", "coût d'acquisition"; Morningstar's "tax cost ratio" is a tax estimate.
NO_PURCHASE = (
    r"(?!cost[- ]?(?:bas[ei]s?\b|price\b|per (?:share|unit)\b)|(?<=\bbook )cost|(?<=\bunit )cost\b|"
    r"(?<=\btax )cost ratio|(?<=\baverage )cost\b(?! (?:of|p\.a|per (?:year|annum)))|"
    r"co[uû]ts? (?:d.acquisition|de revient|moyen)|"
    r"cost[oe] (?:medio|storico|di (?:carico|acquisto)|de adquisici))"
)

# Fee words of further languages, one block per language. ``finder.FEE_WORDS`` adds them to its own
# EN/DE/FR/IT words. Stems, so that the declined forms match ("opłata", "opłaty", "opłat").
# Polish: fee, cost, commission, margin, remuneration, custody, minimum/maximum.
FEE_WORDS_PL = r"opłat|koszt|prowizj|marż[aey]|wynagrodzeni|przechowywani|minimaln|maksymaln"
# Czech: fee, cost, price list, commission, remuneration, custody, minimum/maximum.
FEE_WORDS_CS = r"poplat|náklad|\bcen(?:a|y|u|ík\w*)\b|sazebník|provize|odměn|úschov|úplat|minimáln|maximáln"
# Swedish: cost, fee, commission, price, lowest/highest.
FEE_WORDS_SV = r"kostnad|avgift|\bpris(?:er|et|lista)?\b|lägsta avgift|högsta avgift"
# Danish: cost, fee, levy, commission, price, fee (honorarium).
FEE_WORDS_DA = r"omkostning|gebyr|afgift|kurtage|\bpris(?:er|en|erne|blad|liste)?\b|honorar"
# The return an investment makes, per language (PL, CS, SV, DA): a row that names it is no fee, unless the
# row is the costs' effect on it ("Wpływ kosztów na zwrot", "kostnadernas effekt på avkastningen").
RETURN_WORDS_NORDIC_SLAVIC = (
    r"zwrot\w*|výnos\w*|výkonnost\w*|avkastning\w*|afkast\w*|"
    # the growth in value of the holdings: "wzrost wartości", "růst hodnoty", "värdeökning", "værdistigning"
    r"wzrost\w* wartości|růst\w* hodnot\w*|värdeökning\w*|værdistigning\w*"
)
# A figure "after costs" / "before costs" is a return, whatever cost word the phrase holds.
NET_OF_COSTS_NORDIC_SLAVIC = (
    r"(?:po|przed) uwzględnieni\w* koszt|po odečtení náklad|(?:efter|före) kostnad|(?:efter|før) omkostning"
)
COST_WORDS_NORDIC_SLAVIC = r"koszt\w*|opłat\w*|náklad\w*|poplat\w*|kostnad\w*|omkostning\w*"
# The money put in, per language (PL, CS): the example investment of a cost disclosure is no fee.
INVESTED_NORDIC_SLAVIC = r"inwestycj|investic"


def load_taxonomy(name: str, folder: str = "taxonomy") -> list[dict[str, str]]:
    """Rows of data/<folder>/<name>.csv (taxonomy: the research source of truth), or [] if absent."""
    import csv
    from pathlib import Path

    for parent in Path(__file__).resolve().parents:
        f = parent / "data" / folder / f"{name}.csv"
        if f.exists():
            with f.open(encoding="utf-8-sig") as fh:
                return list(csv.DictReader(fh))
    return []


FEE_LABEL_NAMES = {r["fee_code"]: r["label_en"] for r in load_taxonomy("fee_taxonomy")}

QUARTER_WORDS = re.compile(r"trimestre|quarter|quartal|vierteljahr", re.I)
JURISDICTION_HINTS: list[tuple[str, re.Pattern[str]]] = [
    ("LU", re.compile(r"luxembourg|luxemburg|lussemburgo", re.I)),
    ("LI", re.compile(r"liechtenstein|vaduz", re.I)),
    (
        "CH",
        re.compile(
            r"switzerland|schweiz|svizzera|suisse|lugano|locarno|bellinzona|chiasso|zurich|zürich|geneva|genève|"
            r"basel|\bbern\b|luzern|st\. ?gallen",
            re.I,
        ),
    ),
    ("IT", re.compile(r"\bitalia\b|\bitaly\b|\bmilano\b|\bmilan\b|\broma\b|\btorino\b", re.I)),
    ("US", re.compile(r"united states|new york|\busa\b", re.I)),
]
FX_RATE = re.compile(
    r"(?:fx rate|exchange rate|tasso di cambio|cambio|wechselkurs|devisenkurs|taux de change)\s+"
    r"([A-Z]{3})\s*/\s*([A-Z]{3})\b[^:]*:\s*([0-9][0-9.,']*)",
    re.I,
)
FEE_SECTION = re.compile(
    r"fees and commissions|commissioni e spese|gebühren und kommissionen|frais et commissions", re.I
)
LANG_HINTS = {
    "it": re.compile(r"\b(periodo|conto|cliente|commissione|movimenti|addebito)\b", re.I),
    "de": re.compile(r"\b(konto|gebühr|vermögen|datum|betrag)\b", re.I),
    "fr": re.compile(r"\b(compte|frais|relevé|montant)\b", re.I),
}
DATE_DMY = re.compile(r"\b(\d{2})\.(\d{2})\.(\d{4})\b")
DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
DATE_SLASH = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
# Grouped (1'500.00, 1,234.56) or a short number. The second branch is 6400.00: OCR often
# drops the thousands separator, and that amount is unambiguous once it has a decimal.
AMOUNT = re.compile(
    r"^[-−(]?\s*(?:CHF|EUR|USD)?\s*"
    r"(?:\d{1,3}(?:['’ ,.]\d{3})*(?:[.,]\d{1,2})?|\d{4,}[.,]\d{1,2})"
    r"\)?-?$"
)
PERCENT = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")


# OCR on photos adds accents to a plain "i" ("Commissioní"); no fee word in the four languages needs them.
_OCR_I = str.maketrans("íìï", "iii")


def ocr_clean(text: str) -> str:
    return text.translate(_OCR_I)


def map_fee_label(text: str) -> str | None:
    text = ocr_clean(text)
    for code, pat in FEE_LABELS:
        if pat.search(text):
            return code
    return None


_MONTHS = {
    m: i
    for i, names in enumerate(
        [
            "january januar gennaio janvier jan",
            "february februar febbraio février feb",
            "march märz marzo mars mar",
            "april aprile avril apr",
            "may mai maggio",
            "june juni giugno juin jun",
            "july juli luglio juillet jul",
            "august agosto août aug",
            "september settembre septembre sep sept",
            "october oktober ottobre octobre oct okt",
            "november novembre nov",
            "december dezember dicembre décembre dec dez",
        ],
        start=1,
    )
    for m in names.split()
}
DATE_WORDS = re.compile(r"\b(?:(\d{1,2})\.?\s+)?([a-zäéû]{3,9})\.?\s+(\d{4})\b", re.I)


def find_dates(text: str) -> list[str]:
    """ISO dates found in text: 30.09.2026, 30/09/2026 (day first), 2026-09-30, 3 September 2026,
    1. Januar 2025, and month-year forms such as June 2025 (taken as the first of the month)."""
    out = [f"{y}-{m}-{d}" for d, m, y in DATE_DMY.findall(text)]
    out += [f"{y}-{m}-{d}" for y, m, d in DATE_ISO.findall(text)]
    out += [f"{y}-{int(m):02d}-{int(d):02d}" for d, m, y in DATE_SLASH.findall(text) if int(m) <= 12]
    if not out:
        for d, mon, y in DATE_WORDS.findall(text):
            if mon.lower() in _MONTHS:
                out.append(f"{y}-{_MONTHS[mon.lower()]:02d}-{int(d or 1):02d}")
    return out


_DATE_MONTH_FIRST = re.compile(r"\b([a-z]{3,9})\.? (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})\b", re.I)


def printed_dates(text: str) -> list[str]:
    """``find_dates`` plus the American forms: "September 28, 2018", and 12/31/2017 when a date of the
    text can only be month first."""
    slashes = DATE_SLASH.findall(text)
    if any(int(m) > 12 for _, m, _ in slashes):
        return [f"{y}-{int(a):02d}-{int(b):02d}" for a, b, y in slashes if int(a) <= 12]
    named = [
        f"{y}-{_MONTHS[mon.lower()]:02d}-{int(d):02d}"
        for mon, d, y in _DATE_MONTH_FIRST.findall(text)
        if mon.lower() in _MONTHS
    ]
    return named or find_dates(text)


_ONE_DATE = (
    r"(?:\d{1,2}[./]\d{1,2}[./]\d{4}|\d{4}-\d{2}-\d{2}|(?:\d{1,2}\.? )?[^\W\d_]{3,9}\.?(?: \d{1,2},?)? \d{4})"
)
# "July 01, 2016 to September 30, 2016", "01.01.2026 - 30.09.2026", "From 1 April 2025 to 31 March 2026"
DATE_RANGE = re.compile(rf"{_ONE_DATE}\s*(?:-|–|—|to|through|bis|al|au)\s*{_ONE_DATE}", re.I)
