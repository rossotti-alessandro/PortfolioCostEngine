"""Hidden costs the portfolio implies but the documents do not quantify (COST_PROTOCOL.md step 6).

These rows are never ledger atoms: Ale decided (2026-11-25) that implicit costs are shown as a separate
range and never added to the headline totals. A row with the data for an estimate carries a range (cash
drag, SC-7.14: from 0 to the benchmark rate x cash); the others say the cost is not estimated and which
document would let us estimate it. A row is listed, not invented: no typical band without a recorded source.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from .implicit import SP_COST_PA, SP_SOURCE, cash_drag_range, fx_margin, spread_range, stamp_duty
from .money import ZERO, D


@dataclass(frozen=True)
class HiddenCost:
    key: str
    fee_code: str
    label: str
    institution: str
    basis: Decimal | None  # base-currency value of the holdings the cost applies to; None if unvalued
    needs: str
    note: str = ""
    status: str = "not_estimated"  # or "range": low..high is the estimate, never added to a total
    low: Decimal | None = None
    high: Decimal | None = None
    method: str = ""


def hidden_costs(
    holdings: list[dict],
    base_ccy: str,
    observed: set[tuple[str, str]],
    cash_rates: dict[str, dict] | None = None,
    trades: list[dict] | None = None,
    trade_years: dict[str, Decimal | None] | None = None,
    ref_fx: dict[str, dict[str, dict]] | None = None,
    unpriced: set[str] | None = None,
    wht: dict[str, tuple[Decimal, Decimal]] | None = None,
) -> list[HiddenCost]:
    """Expected implicit costs per institution.

    holdings: analysis holdings ({institution, asset_class, currency, value}); observed: (institution,
    fee_code) pairs already evidenced, which are not listed again; cash_rates: 12-month benchmark averages
    per currency from ``implicit.benchmark_rates``; trades: analysis transactions (SC-7.18); trade_years:
    years each bank's transaction lists cover, None when too short or unknown to annualise; ref_fx: ECB
    reference rates by date (SC-7.11); unpriced: ISINs whose product costs are unknown (SC-7.27);
    wht: per bank, CHF of foreign withholding tax lost and still reclaimable abroad, from the e-tax
    statement (SC-7.28).
    """
    by_inst: dict[str, list[dict]] = defaultdict(list)
    for h in holdings:
        by_inst[h["institution"]].append(h)

    def basis(rows: list[dict]) -> Decimal | None:
        vals = [h["value"] for h in rows if h["value"] is not None]
        return sum(vals, ZERO) if vals else None

    by_trades: dict[str, list[dict]] = defaultdict(list)
    for t in trades or []:
        by_trades[t["institution"]].append(t)
    asset_class = {h["isin"]: h["asset_class"] for h in holdings if h.get("isin")}

    def measured(
        ik: str,
        label: str,
        code: str,
        costs: list[Decimal | None],
        what: str,
        how: str,
        note: str,
        needs: str,
        base_value: Decimal | None,
    ) -> HiddenCost | None:
        """A row estimated from the trades, annualised over the period the lists cover (SC-7.23)."""
        known = [c for c in costs if c is not None]
        if not known:
            return None
        total, years = sum(known, ZERO), (trade_years or {}).get(ik)
        amount = (total / years if years else total).quantize(Decimal("0.01"))
        span = (
            "a year" if years else "over the listed trades only (period too short or unknown: a lower bound)"
        )
        skipped = len(costs) - len(known)
        return HiddenCost(
            f"hidden:{ik}:{code}", code, label, ik, base_value, needs,
            note + (f" {skipped} {what} without data for an estimate are not counted." if skipped else ""),
            "range", amount, amount, f"{len(known)} {what}: {how}, {span}",
        )  # fmt: skip

    out: list[HiddenCost] = []
    for ik in sorted(set(by_inst) | set(by_trades)):
        rows = by_inst[ik]
        ik_trades = by_trades[ik]
        foreign = [h for h in rows if (h["currency"] or base_ccy) != base_ccy]
        invested = [h for h in rows if h["asset_class"] != "CASH"]
        cash_by_ccy: dict[str, list[dict]] = defaultdict(list)
        for h in rows:
            if h["asset_class"] == "CASH":
                cash_by_ccy[h["currency"] or base_ccy].append(h)
        for ccy in sorted(cash_by_ccy):
            cash = basis(cash_by_ccy[ccy])
            ref = (cash_rates or {}).get(ccy)
            label = f"Cash drag on {ccy} cash"
            needs = "Cash account statements showing the interest credited"
            if cash is None or ref is None:
                out.append(
                    HiddenCost(
                        f"hidden:{ik}:CASH_DRAG:{ccy}",
                        "CASH_DRAG",
                        label,
                        ik,
                        cash,
                        needs,
                        "Cash earns less than the market rate when the bank credits little or no interest.",
                    )
                )
                continue
            low, high = cash_drag_range(cash, D(ref["rate_pct"]))
            first, last, n = ref["months"]
            out.append(
                HiddenCost(
                    f"hidden:{ik}:CASH_DRAG:{ccy}",
                    "CASH_DRAG",
                    label,
                    ik,
                    cash,
                    needs,
                    f"From 0 if {ik} pays the market rate to the full {ref['benchmark']} if it pays nothing. "
                    "Cash at the statement date stands in for the average cash of the year.",
                    "range",
                    low,
                    high.quantize(Decimal("0.01")),
                    f"{cash:,.2f} × 0 … {ref['benchmark']} {ref['rate_pct']}% "
                    f"(average of {n} months {first} to {last}; {ref['source']})",
                )
            )
        fx_trades = [t for t in ik_trades if t["side"] == "fx"]
        fx_row = measured(
            ik, "FX margin on currency exchanges", "FX_MARGIN",
            [fx_margin(t, base_ccy, ref_fx or {}) for t in fx_trades], "conversions",
            "|rate applied − ECB reference rate that day| × amount",
            "The ECB fixes once a day: the gap also holds the market move between the fixing and the trade.",
            "FX confirmations, or a transaction list showing the rate applied", basis(foreign),
        )  # fmt: skip
        if fx_row and (ik, "FX_MARGIN") not in observed:
            out.append(fx_row)
        elif (foreign or fx_trades) and (ik, "FX_MARGIN") not in observed:
            out.append(
                HiddenCost(
                    f"hidden:{ik}:FX_MARGIN",
                    "FX_MARGIN",
                    "FX margin on currency exchanges",
                    ik,
                    basis(foreign),
                    "FX confirmations, or a transaction list showing the rate applied",
                    f"Holdings outside {base_ccy}: any purchase, sale or income conversion pays a margin "
                    "over the reference rate.",
                )
            )
        if (ik, "BID_ASK_SPREAD") not in observed:
            spread = _spread_row(
                ik, ik_trades, asset_class, base_ccy, ref_fx or {}, (trade_years or {}).get(ik)
            )
            if spread:
                out.append(spread)
            elif invested:
                out.append(
                    HiddenCost(
                        f"hidden:{ik}:BID_ASK_SPREAD",
                        "BID_ASK_SPREAD",
                        "Spreads and dealer mark-ups on trades",
                        ik,
                        basis(invested),
                        "Transaction list for the period",
                        "Only if the portfolio traded during the year. Market cost, not bank revenue.",
                    )
                )
        stamp_row = measured(
            ik, "Swiss stamp duty on trades", "STAMP_DUTY_CH",
            [stamp_duty(t, base_ccy, ref_fx or {}) for t in ik_trades if t["side"] in ("buy", "sell")],
            "trades", "trade value × 0.075% (Swiss securities) or 0.15% (foreign), the client's half of the "
            "transfer tax (StG art. 16)",
            "Exempt trades (money-market paper, new issues) would lower it.",
            "Transaction list or trade confirmations", basis(invested),
        )  # fmt: skip
        if stamp_row and (ik, "STAMP_DUTY_CH") not in observed:
            out.append(stamp_row)
        elif (invested or ik_trades) and (ik, "STAMP_DUTY_CH") not in observed:
            out.append(
                HiddenCost(
                    f"hidden:{ik}:STAMP_DUTY_CH",
                    "STAMP_DUTY_CH",
                    "Transaction taxes (stamp duty, FTT)",
                    ik,
                    basis(invested),
                    "Transaction list or trade confirmations",
                    "A tax: any bank charges it, so it does not change a same-holdings saving.",
                )
            )
        sp = [h for h in rows if h["asset_class"] == "STRUCTURED" and h.get("isin") in (unpriced or set())]
        sp_value = basis(sp)
        if sp_value is not None:
            lo, hi = SP_COST_PA
            out.append(
                HiddenCost(
                    f"hidden:{ik}:SP_COSTS",
                    "SP_ENTRY_COST",
                    "Structured product costs (no KID)",
                    ik,
                    sp_value,
                    "The product's KID or termsheet",
                    "The issuer's margin sits inside the price. The KID "
                    "gives the exact figure; until then a market range.",
                    "range",
                    (sp_value * lo).quantize(Decimal("0.01")),
                    (sp_value * hi).quantize(Decimal("0.01")),
                    f"{len(sp)} product(s), {sp_value:,.2f} × {lo * 100}% … {hi * 100}% a year ({SP_SOURCE})",
                )
            )
        foreign = [
            h
            for h in invested
            if h.get("isin")
            and h["isin"][:2] not in ("CH", "LI", "XS")
            and h["asset_class"] in ("EQUITY", "FUND", "ETF", "BOND")
        ]
        if ik in (wht or {}) and (ik, "WHT_UNRECLAIMED") not in observed:
            lost, abroad = (wht or {})[ik]
            out.append(
                HiddenCost(
                    f"hidden:{ik}:WHT_UNRECLAIMED",
                    "WHT_UNRECLAIMED",
                    "Foreign withholding tax not reclaimed",
                    ik,
                    basis(foreign),
                    "Tax statement showing foreign tax withheld and reclaimed",
                    "From the tax already lost to that plus the tax still reclaimable abroad, which is lost "
                    "if nobody files the foreign refund claim. Tax creditable in Switzerland (DA-1) and "
                    "Swiss withholding tax come back through the tax return and are not counted.",
                    "range",
                    lost.quantize(Decimal("0.01")),
                    (lost + abroad).quantize(Decimal("0.01")),
                    f"e-tax statement (eCH-0196): {lost:,.2f} not creditable or reclaimable, "
                    f"{abroad:,.2f} reclaimable abroad",
                )
            )
        elif foreign and (ik, "WHT_UNRECLAIMED") not in observed:
            out.append(
                HiddenCost(
                    f"hidden:{ik}:WHT_UNRECLAIMED",
                    "WHT_UNRECLAIMED",
                    "Foreign withholding tax not reclaimed",
                    ik,
                    basis(foreign),
                    "Tax statement showing foreign tax withheld and reclaimed",
                    "Foreign dividends and coupons lose tax above the treaty rate unless it is reclaimed. "
                    "A tax: any bank faces it, so it does not change a same-holdings saving.",
                )
            )
    return out


def _spread_row(
    ik: str,
    trades: list[dict],
    asset_class: dict[str, str],
    base: str,
    ref_fx: dict[str, dict[str, dict]],
    years: Decimal | None,
) -> HiddenCost | None:
    """Half-spread range over the bank's buys and sells, annualised like the other trade rows (SC-7.27)."""
    trades = [t for t in trades if t["side"] in ("buy", "sell")]
    found = [spread_range(t, asset_class.get(t.get("isin") or ""), base, ref_fx) for t in trades]
    known = [f for f in found if f is not None]
    if not known:
        return None
    low, high = sum((f[0] for f in known), ZERO), sum((f[1] for f in known), ZERO)
    if years:
        low, high = low / years, high / years
    sources = sorted({f[2] for f in known if f[2]})
    skipped = len(found) - len(known)
    span = "a year" if years else "over the listed trades only (period too short or unknown: a lower bound)"
    return HiddenCost(
        f"hidden:{ik}:BID_ASK_SPREAD",
        "BID_ASK_SPREAD",
        "Spreads and dealer mark-ups on trades",
        ik,
        None,
        "Transaction list for the period",
        "Market cost, not bank revenue. Funds dealt at their NAV pay no spread."
        + (f" {skipped} trades of an unknown asset class are not counted." if skipped else ""),
        "range",
        low.quantize(Decimal("0.01")),
        high.quantize(Decimal("0.01")),
        f"{len(known)} trades: trade value × half the bid/ask spread, {span} "
        f"({'; '.join(sources) or 'at NAV'})",
    )
