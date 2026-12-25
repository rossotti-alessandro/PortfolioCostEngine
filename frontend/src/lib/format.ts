import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export const cn = (...v: ClassValue[]) => twMerge(clsx(v));

/** Swiss formatting with apostrophe thousands separator. Inputs are decimal strings from the API. */
export function chf(v: string | number | null | undefined, decimals = 0, prefix = "CHF "): string {
  if (v === null || v === undefined || v === "") return "–";
  const n = typeof v === "number" ? v : Number(v);
  if (!Number.isFinite(n)) return "–";
  const s = Math.abs(n)
    .toFixed(decimals)
    .replace(/\B(?=(\d{3})+(?!\d))/g, "'");
  return `${n < 0 ? "−" : ""}${prefix}${s}`;
}

/** Until a position is valued in CHF the total is 0, which would read as an empty portfolio; say so instead. */
export const assets = (total: string | null | undefined, valued: boolean, notValued: string) =>
  valued ? chf(total) : notValued;

/**
 * A known total of 0 while the ledger is still incomplete is a gap, not a cost of zero.
 * Returns null so the caller can print "Not determined".
 */
export function knownCost(total: string | null | undefined, complete: boolean): string | null {
  if (!complete && (total == null || total === "" || Number(total) === 0)) return null;
  return total ?? null;
}

/**
 * Format a CHF amount that may be absent. A missing key is not zero: the caller
 * passes the already-translated words to show instead ("Not estimated", "–").
 */
export const moneyOr = (v: string | null | undefined, unset: string) => (v == null || v === "" ? unset : chf(v));

/** A layer amount where the layer has an undetermined cost: a 0 there is "unknown", not "free" (missing is never zero). */
export const layerCell = (v: number, unknown: boolean, notDetermined: string) =>
  unknown && v === 0 ? notDetermined : chf(v);

/** A date the Swiss way, 24.12.2026, from an ISO date or date-time (local time). Anything else passes through. */
export function day(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (m) return `${m[3]}.${m[2]}.${m[1]}`; // a plain date has no time zone
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${two(d.getDate())}.${two(d.getMonth() + 1)}.${d.getFullYear()}`;
}

const two = (n: number) => String(n).padStart(2, "0");

/** 21:05 in local time. */
export function clock(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : `${two(d.getHours())}:${two(d.getMinutes())}`;
}

export const dateTime = (iso: string) => `${day(iso)} ${clock(iso)}`.trim();

export const num = (v: string | number | null | undefined, decimals = 0) => chf(v, decimals, "");

export function bps(v: string | null | undefined): string {
  if (v === null || v === undefined) return "–";
  return `${Number(v).toFixed(0)} bps`;
}

export function pct(v: string | null | undefined, d = 1): string {
  if (v === null || v === undefined) return "–";
  return `${Number(v).toFixed(d)}%`;
}

/** Cost layers (data/taxonomy/fee_taxonomy.csv). Colours: DESIGN_SYSTEM.md §1 chart palette, via CSS variables. */
export const LAYER: Record<string, { name: string; short: string; color: string }> = {
  L1: { name: "Management / advisory", short: "Service", color: "var(--chart-service)" },
  L2: { name: "Custody & account", short: "Custody", color: "var(--chart-custody)" },
  L3: { name: "Trading & FX", short: "Trading", color: "var(--chart-trading)" },
  L4: { name: "Funds & ETFs (in NAV)", short: "Funds", color: "var(--chart-product)" },
  L5: { name: "Structured products (in price)", short: "Structured", color: "var(--chart-product-tx)" },
  L6: { name: "Implicit execution", short: "Implicit", color: "var(--chart-implicit)" },
  L7: { name: "Insurance wrapper", short: "Wrapper", color: "var(--chart-wrapper)" },
  L8: { name: "Financing", short: "Financing", color: "var(--chart-implicit)" },
  L9: { name: "Taxes on fees & trades", short: "Taxes", color: "var(--chart-taxes)" },
  L10: { name: "One-off & switching", short: "One-off", color: "var(--chart-taxes)" },
  other: { name: "Other", short: "Other", color: "var(--chart-taxes)" },
};

/** Display order of every layer. Group rows iterate all of them so they add up to the total (SC-7.15). */
export const LAYER_ORDER = Object.keys(LAYER);

/** Evidence status: DESIGN_SYSTEM.md §1 fixed mapping (label + icon + tone, never colour alone). */
export const MEASUREMENT: Record<string, { label: string; it: string; tone: string; icon: string; help: string }> = {
  observed: {
    label: "Observed",
    it: "Rilevato",
    tone: "green",
    icon: "observed",
    help: "Charged and documented in a bank statement or cost report.",
  },
  contractual: {
    label: "Contractual",
    it: "Contrattuale",
    tone: "navy",
    icon: "contractual",
    help: "Derived from the client's fee agreement or price list.",
  },
  public_tariff: {
    label: "Public price list",
    it: "Tariffa pubblica",
    tone: "violet",
    icon: "contractual",
    help: "The bank's public price list: weak evidence for this client.",
  },
  estimated: {
    label: "Estimated",
    it: "Stimato",
    tone: "amber",
    icon: "estimated",
    help: "Estimated: the yearly rate in a dated document, such as the KID, × the value of the holding.",
  },
  illustrative: {
    label: "Illustrative",
    it: "Illustrativo",
    tone: "grey",
    icon: "illustrative",
    help: "Manufacturer example; never a cost actually paid.",
  },
  maximum: {
    label: "Maximum",
    it: "Massimo",
    tone: "grey",
    icon: "illustrative",
    help: "Disclosed upper bound (e.g. 'up to 3%'); not counted.",
  },
  unknown: {
    label: "Not determined",
    it: "Non determinato",
    tone: "red",
    icon: "unknown",
    help: "The cost applies but there is no evidence yet. Never counted as zero.",
  },
  not_applicable: { label: "Not applicable", it: "Non applicabile", tone: "grey", icon: "na", help: "Does not apply." },
};

export const BOUND_TEXT: Record<string, string> = {
  point: "",
  at_least: "at least",
  at_most: "at most",
  indeterminate: "known costs only",
};

/**
 * How a saving reads to a person. A negative "saving" is never shown as a saving: it becomes
 * "the proposal costs more", and the bound flips with the sign (saving at least -X means
 * the proposal costs at most X more). Untranslated strings; callers pass them through t().
 */
export function savingParts(
  amount: string,
  bound: string,
): { saves: boolean; label: string; prefix: string; value: string } {
  const saves = Number(amount) > 0;
  if (saves || Number(amount) === 0)
    return { saves, label: "Annual saving", prefix: BOUND_TEXT[bound] ?? "", value: amount };
  const flip: Record<string, string> = { at_least: "at_most", at_most: "at_least" };
  return {
    saves: false,
    label: "Proposal costs more per year",
    prefix: BOUND_TEXT[flip[bound] ?? bound] ?? "",
    value: amount.replace(/^-/, ""),
  };
}

export const DOC_TYPES: Record<string, string> = {
  portfolio_statement: "Statement of assets",
  cost_report: "Cost report",
  cash_statement: "Cash statement",
  tariff: "Price list",
  kid: "KID (product)",
  termsheet: "Termsheet",
  unknown: "Unclassified",
};
