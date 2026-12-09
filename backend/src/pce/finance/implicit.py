"""Implicit costs estimated from data, shown as a range and never added to a total (SC-7.14).

Cash drag: cash earns the interest the bank credits, which is somewhere between nothing and the market
rate. With the credited rate unknown, the yearly cost of holding the cash is a range with no assumption in
it: from 0 (the bank pays the market rate) to market rate x cash (the bank pays nothing). The market rate is
the overnight benchmark of the cash currency (SARON, ESTR, SOFR, SONIA, TONA), averaged over the 12 months
up to the valuation date. A negative benchmark gives no drag.

The benchmark averages come from the SNB data portal (cube ``zimoma``, monthly averages), the same host as
the approved SNB reference rates (Ale, 2026-11-25 and 2026-11-26). The request carries no client data, only
a month range. Answers are cached on disk; ``PCE_REFERENCE_FX=0`` turns this lookup off too.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import threading
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx

from pce import egress

from .fx import enabled
from .money import ZERO, D

log = logging.getLogger(__name__)

SNB_URL = "https://data.snb.ch/api/cube/zimoma/data/csv/en"
SOURCE = "SNB data portal, money market rates (zimoma), monthly averages"
BENCHMARK = {"CHF": "SARON", "EUR": "ESTR", "USD": "SOFR", "GBP": "SONIA", "JPY": "TONA"}
MONTHS = 12
TIMEOUT = 10.0
_LOCK = threading.Lock()


def _month(d: date, back: int) -> str:
    y, m = divmod(d.year * 12 + d.month - 1 - back, 12)
    return f"{y:04d}-{m + 1:02d}"


def _fetch(client: httpx.Client, first: str, last: str) -> dict[str, dict[str, Decimal]]:
    """{benchmark: {month: percent}} from the SNB CSV (a few header lines, then Date;D0;Value)."""
    r = client.get(SNB_URL, params={"fromDate": first, "toDate": last})
    r.raise_for_status()
    body = r.text.replace("\r\n", "\n").split("\n\n", 1)[-1]
    out: dict[str, dict[str, Decimal]] = {}
    for row in csv.DictReader(io.StringIO(body), delimiter=";"):
        if row.get("Value"):
            out.setdefault(row["D0"], {})[row["Date"]] = D(row["Value"])
    return out


def _cache_path() -> Path:
    from ..db import data_dir

    return data_dir() / "money_market_rates.json"


def benchmark_rates(
    as_of: str, client: httpx.Client | None = None, cache: Path | None = None
) -> dict[str, dict]:
    """Average benchmark per currency over the 12 months up to ``as_of``.

    {ccy: {benchmark, rate_pct, months: [first, last, count], source, url}}. A currency with no published
    month in the window is absent; so is everything after a network error.
    """
    if not enabled():
        return {}
    d = date.fromisoformat(as_of)
    first, last = _month(d, MONTHS - 1), _month(d, 0)
    key = f"{first}:{last}"
    path = cache or _cache_path()
    with _LOCK:
        known: dict[str, dict] = json.loads(path.read_text()) if path.exists() else {}
    if key not in known:
        own = client is None
        client = client or egress.client(
            timeout=TIMEOUT, headers={"User-Agent": "FeeLens money market rates"}
        )
        try:
            series = _fetch(client, first, last)
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            log.warning("money market rates lookup failed: %s", type(exc).__name__)
            return {}
        finally:
            if own:
                client.close()
        out = {}
        for ccy, name in BENCHMARK.items():
            months = sorted(series.get(name, {}))
            if not months:
                continue
            avg = sum((series[name][m] for m in months), ZERO) / len(months)
            out[ccy] = {
                "benchmark": name,
                "rate_pct": str(avg.quantize(Decimal("0.0001"))),
                "months": [months[0], months[-1], len(months)],
                "source": SOURCE,
                "url": f"{SNB_URL}?fromDate={first}&toDate={last}",
            }
        known[key] = out
        with _LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(known, indent=1, sort_keys=True))
    return known[key]


def cash_drag_range(cash: Decimal, benchmark_pct: Decimal) -> tuple[Decimal, Decimal]:
    """Yearly cost of holding ``cash``: 0 if the bank pays the benchmark, benchmark x cash if it pays 0."""
    return ZERO, max(ZERO, benchmark_pct) * cash / Decimal(100)


# ---------------------------------------------------------------- trades (SC-7.23)
# Swiss securities transfer tax (StG SR 641.10 art. 16; SOURCE_REGISTER SRC-CH-STG): 1.5‰ on Swiss and 3‰ on
# foreign securities, half charged to each party, so the client of a Swiss dealer pays 0.75‰ or 1.5‰ of the
# trade value. Eurobonds (XS ISINs) are exempt; other exemptions are not visible on a trade line.
STAMP_CLIENT_SHARE = {"domestic": Decimal("0.00075"), "foreign": Decimal("0.0015")}
DOMESTIC_PREFIXES = ("CH", "LI")


def ref_rate(ccy: str, day: str | None, base: str, ref_fx: dict[str, dict[str, dict]]) -> Decimal | None:
    """Units of ``base`` per one ``ccy`` on ``day`` from the ECB reference (SC-7.11 format)."""
    if ccy == base:
        return Decimal(1)
    hit = ref_fx.get(day or "", {}).get(ccy)
    return D(hit["rate"]) if hit else None


def fx_margin(trade: dict, base: str, ref_fx: dict[str, dict[str, dict]]) -> Decimal | None:
    """|applied rate − ECB reference| × amount, in ``base``. None without a printed rate or a reference.

    The ECB fixes once a day (14:10 CET), so the gap also holds the market move between the fixing and
    the trade: an estimate of the margin, not a measurement.
    """
    if not trade.get("pair") or not trade.get("rate"):
        return None
    b, q = trade["pair"]
    rb, rq = (ref_rate(c, trade["booking_date"], base, ref_fx) for c in (b, q))
    if rb is None or rq is None:
        return None
    return abs(D(trade["rate"]) - rb / rq) * D(trade["gross"]) * rq


def stamp_duty(trade: dict, base: str, ref_fx: dict[str, dict[str, dict]]) -> Decimal | None:
    """The client's half of the Swiss transfer tax on a buy or sell booked in Switzerland, in ``base``."""
    if trade["side"] not in ("buy", "sell") or not trade.get("isin") or trade.get("jurisdiction") != "CH":
        return None
    if trade["isin"].startswith("XS"):
        return ZERO
    r = ref_rate(trade["currency"], trade["booking_date"], base, ref_fx)
    if r is None:
        return None
    share = STAMP_CLIENT_SHARE["domestic" if trade["isin"][:2] in DOMESTIC_PREFIXES else "foreign"]
    return D(trade["gross"]) * r * share


# ---------------------------------------------------------------- spreads and product margins (SC-7.27)
# Half the bid/ask spread is what one trade pays against the mid price. Bands are (low, high) fractions of
# trade value, each from a public source recorded in SOURCE_REGISTER.md; a band is a range, never a figure.
HALF_SPREAD: dict[str, tuple[Decimal, Decimal, str]] = {
    # median quoted spread, STOXX Europe Large 200 (EEA30), 6 to 16 bps Jun 2023 to Jun 2025
    "EQUITY": (Decimal("0.0003"), Decimal("0.0008"), "ESMA TRV 2/2025 chart 7 (SRC-ESMA-TRV-SPREAD)"),
    # ETFplus market spread at EUR 25,000, narrowest segment 0.03 % to widest 0.93 %, October 2026
    "ETF": (Decimal("0.00015"), Decimal("0.00465"), "Borsa Italiana ETFplus spreads (SRC-BIT-ETF-SPREAD)"),
    # US corporate bond effective spread, blocks 21.2 bps to trades of 100k or less 46.6 bps, 2023-2024
    "BOND": (Decimal("0.00106"), Decimal("0.00233"), "MSRB/TRACE effective spreads 2025 (SRC-MSRB-SPREAD)"),
}
NO_SPREAD = ("FUND",)  # dealt at NAV: no spread; entry and exit charges come from the KID

# Structured products: summary cost indicator a year over the holding period from PRIIPs KIDs, 10th to
# 90th percentile of autocalls, barrier reverse and reverse convertibles (read from chart, ±0.1 pp).
SP_COST_PA = (Decimal("0.0020"), Decimal("0.0160"))
SP_SOURCE = "ESMA costs and performance of EU retail investment products 2026, chart MR-CP.34 (SRC-ESMA-SRP)"


def spread_range(
    trade: dict, asset_class: str | None, base: str, ref_fx: dict[str, dict[str, dict]]
) -> tuple[Decimal, Decimal, str] | None:
    """(low, high, source) half-spread cost of a buy or sell in ``base``; zero at NAV; None if unknown."""
    if trade["side"] not in ("buy", "sell"):
        return None
    if asset_class in NO_SPREAD:
        return ZERO, ZERO, ""
    band = HALF_SPREAD.get(asset_class or "")
    r = ref_rate(trade["currency"], trade["booking_date"], base, ref_fx)
    if band is None or r is None:
        return None
    value = abs(D(trade["gross"])) * r
    return value * band[0], value * band[1], band[2]
