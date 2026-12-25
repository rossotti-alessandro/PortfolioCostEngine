import { NotStarted, ReadSummary } from "@/components/ReadSummary";
import { ReviewPoints } from "@/components/ReviewPoints";
import { ScorecardFold, VerdictLine } from "@/components/Scorecard";
import { PageTitle } from "@/components/Shell";
import { TraceDialog, type TraceTarget, sumOf } from "@/components/Trace";
import { ViewMenu, useHidden } from "@/components/ViewMenu";
import { Badge, Button, Card, CardHeader, ErrorBox, Fold, Money, Spinner, StatusBadge } from "@/components/ui";
import { api, can } from "@/lib/api";
import { docName, placeName } from "@/lib/docName";
import { LAYER, LAYER_ORDER, MEASUREMENT, bps, chf, cn, knownCost, num, pct } from "@/lib/format";
import { getLang, t, tm, tn } from "@/lib/i18n";
import type { Analysis, Atom, Check, MissingRequest } from "@/lib/types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronRight, Download, Info, XCircle } from "lucide-react";
import { Fragment, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Bar, BarChart, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const COST_SECTIONS = [
  { key: "layers", label: "Cost by layer" },
  { key: "ledger", label: "Cost ledger" },
  { key: "requests", label: "Documents to ask for" },
  { key: "review", label: "Points to review" },
  { key: "checks", label: "Validation and reconciliation" },
  { key: "coverage", label: "Evidence coverage by bank" },
  { key: "positions", label: "Holdings" },
];

/** A layer with no counted amount is not CHF 0 when something in it is still unknown. */
function layerFigure(known: string | undefined, unknown: boolean) {
  if (unknown && !(Number(known) > 0)) return <span className="text-red-700">{t("Not determined")}</span>;
  return chf(known ?? "0");
}

export default function CostsPage() {
  const id = Number(useParams().id);
  const q = useQuery({ queryKey: ["analysis", id], queryFn: () => api.analysis(id) });
  const [trace, setTrace] = useState<TraceTarget | null>(null);
  const [hidden, setHidden] = useHidden("costs");
  if (q.isLoading) return <Spinner label={t("Calculating")} />;
  if (q.error || !q.data) return <ErrorBox error={q.error ?? "no data"} />;
  const a = q.data;
  const L = a.current;
  const pick = (x: Atom) => setTrace({ kind: "atom", atom: x, ledger: L });
  const layer = (k: string) =>
    setTrace(sumOf(LAYER[k] ? t(LAYER[k].name) : k, L.by_layer[k] ?? "0", L, (x) => x.layer === k));
  const show = (k: string) => !hidden.includes(k);
  // Unknown costs are already listed as documents to ask for.
  const points = a.requests.length ? a.review_points.filter((p) => p.kind !== "not_determined") : a.review_points;
  return (
    <div className="space-y-4">
      <PageTitle
        title={t("Current costs")}
        subtitle={t(
          "Every cost the prospect pays today, across all banks, with its evidence. Amounts are annual and in CHF. Costs we could not verify are listed as not determined and are never counted as zero.",
        )}
        actions={<ViewMenu sections={COST_SECTIONS} hidden={hidden} onChange={setHidden} />}
      />
      {a.holdings.length === 0 ? (
        <NotStarted pid={id} docs={a.documents} />
      ) : (
        <>
          {a.scorecard && <VerdictLine v={a.scorecard.verdict} />}
          <Answer a={a} onTrace={setTrace} />
        </>
      )}
      {a.holdings.length > 0 && show("layers") && (
        // phone: the ledger right below shows the same layers and amounts
        <div className={cn(show("ledger") && "max-sm:hidden")}>
          <LayerBreakdown a={a} onLayer={layer} />
        </div>
      )}
      {a.holdings.length > 0 && show("ledger") && (
        <LedgerTable
          a={a}
          onPick={pick}
          onLayer={layer}
          onTotal={() => setTrace(sumOf(t("Known annual cost"), L.total_known, L))}
        />
      )}
      {a.holdings.length > 0 && <ReadSummary a={a} />}
      {show("requests") && a.requests.length > 0 && (
        <Fold
          title={t("Documents to ask for")}
          summary={t("{n} open", { n: a.requests.filter((r) => r.status === "open").length })}
        >
          <Requests a={a} />
        </Fold>
      )}
      {show("review") && points.length > 0 && (
        <Fold
          title={t("Points to review")}
          summary={t("{n} open, {high} important", {
            n: points.length,
            high: points.filter((p) => p.severity !== "low").length,
          })}
        >
          <ReviewPoints
            docs={a.documents}
            points={points}
            onOpen={(p) => {
              const x = p.atom_id && L.atoms.find((y) => y.id === p.atom_id);
              if (x) return pick(x);
              const c = a.checks.find((y) => `check:${y.key}` === p.key);
              if (c?.evidence?.length) return setTrace({ kind: "source", title: c.title, evidence: c.evidence });
              const found = a.unused_mentions.filter((m) => p.fact_ids.includes(m.fact_id));
              if (found.length)
                setTrace({
                  kind: "source",
                  title: t("Found in {file}, not used", {
                    file: docName({ filename: found[0].filename, name: found[0].document_name }),
                  }),
                  evidence: found,
                });
            }}
          />
        </Fold>
      )}
      {a.holdings.length > 0 && a.scorecard && <ScorecardFold s={a.scorecard} />}
      {show("checks") && (
        <Fold
          title={t("Validation and reconciliation")}
          summary={t("Checks passed: {pass} · to review: {fail}", {
            pass: a.checks.filter((c) => c.status === "pass").length,
            fail: a.checks.filter((c) => c.status === "fail" || c.status === "warn").length,
          })}
        >
          <Checks
            checks={a.checks}
            onOpen={(c) => c.evidence?.length && setTrace({ kind: "source", title: c.title, evidence: c.evidence })}
          />
        </Fold>
      )}
      {a.holdings.length > 0 && show("coverage") && (
        <Fold title={t("Evidence coverage by bank")} summary={t("Strongest evidence for each cost layer")}>
          <CoverageMatrix a={a} />
        </Fold>
      )}
      {a.holdings.length > 0 && show("positions") && (
        <Fold
          title={t("Holdings")}
          summary={t("{n} holdings from {banks} banks", { n: a.holdings.length, banks: a.institutions.length })}
        >
          <Holdings a={a} />
        </Fold>
      )}
      <TraceDialog root={trace} onClose={() => setTrace(null)} />
    </div>
  );
}

/** The answer first: the known annual cost in one sentence, then what it is made of and how well it is evidenced. */
function Answer({ a, onTrace }: { a: Analysis; onTrace: (x: TraceTarget) => void }) {
  const [hiddenOpen, setHiddenOpen] = useState(false);
  const L = a.current;
  const share = Number(L.verified_share ?? 0);
  const n = L.unknown.length;
  const known = knownCost(L.total_known, L.is_complete);
  const valued = a.aum.valued !== false && a.holdings.some((h) => h.value != null);
  const unvalued = a.holdings.filter((h) => h.value == null).length;
  const unknownBilled = L.atoms.some((x) => x.role === "unknown" && x.incidence !== "embedded");
  const unknownEmbedded = L.atoms.some((x) => x.role === "unknown" && x.incidence === "embedded");
  const sum = (title: string, amount: string, f?: (x: Atom) => boolean) => onTrace(sumOf(title, amount, L, f));
  const figure = (amount: string, unknown: boolean) =>
    unknown && !(Number(amount) > 0) ? (
      <span className="text-red-700">{t("Not determined")}</span>
    ) : (
      <Money value={chf(amount)} />
    );
  return (
    <Card className="grid lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
      <div className="px-6 py-5" data-tour="total">
        <div className="text-[13px] font-medium text-muted">
          {t("Known annual cost today")}
          {!L.is_complete && known != null && <span className="text-amber-700"> · {t("at least")}</span>}
        </div>
        <button
          type="button"
          onClick={() => sum(t("Known annual cost"), L.total_known)}
          title={t("How is this calculated?")}
          className="mt-2 block text-left text-[40px] font-semibold leading-none tracking-tight text-navy-900 decoration-dotted decoration-2 underline-offset-8 hover:underline"
        >
          {known == null ? <span className="text-red-700">{t("Not determined")}</span> : <Money value={chf(known)} />}
        </button>
        <p className="mt-3 max-w-[560px] text-[13.5px] leading-relaxed text-muted">
          {valued
            ? t("{pct} ({bps}) of {aum} across {banks} banks and {positions} holdings.", {
                pct: L.total_bps ? pct(String(Number(L.total_bps) / 100), 2) : "–",
                bps: L.total_bps ? bps(L.total_bps) : "–",
                aum: chf(a.aum.total),
                banks: a.institutions.length,
                positions: a.holdings.length,
              })
            : t(
                "{positions} holdings were read, but none is valued in CHF because no exchange rate is printed. No asset total is shown.",
                { positions: a.holdings.length },
              )}
          {valued && unvalued > 0 && (
            <>
              {" "}
              {t("{n} holdings are not valued in CHF: no exchange rate is printed for their currency.", {
                n: unvalued,
              })}
            </>
          )}{" "}
          {n > 0 ? (
            <>{t("The real figure is higher: a cost not determined is never counted as zero.")}</>
          ) : (
            t("Every cost category is evidenced.")
          )}
        </p>
      </div>
      <div className="grid grid-cols-1 divide-y divide-line border-t border-line text-[13px] lg:border-l lg:border-t-0">
        <div className="flex items-baseline justify-between gap-3 px-6 py-3.5">
          <span className="text-muted">
            {t("Debited from the accounts")}
            {L.atoms.some((x) => x.role === "counted" && x.formula?.includes("annualised")) && (
              <span className="block text-[12px]">
                {t("Fees printed for part of the year are scaled to a full year.")}
              </span>
            )}
          </span>
          <span>
            <button
              type="button"
              className="text-[17px] font-semibold text-navy-900 hover:underline"
              onClick={() => sum(t("Debited from account"), L.billed_known, (x) => x.incidence !== "embedded")}
            >
              {figure(L.billed_known, unknownBilled)}
            </button>
          </span>
        </div>
        <div className="flex items-baseline justify-between gap-3 px-6 py-3.5">
          <span className="text-muted">{t("Inside fund and product prices")}</span>
          <span>
            <button
              type="button"
              className="text-[17px] font-semibold text-navy-900 hover:underline"
              onClick={() => sum(t("Inside product price (NAV)"), L.embedded_known, (x) => x.incidence === "embedded")}
            >
              {figure(L.embedded_known, unknownEmbedded)}
            </button>
          </span>
        </div>
        {Number(L.one_off_known) > 0 && (
          <div className="flex items-baseline justify-between gap-3 px-6 py-3.5">
            <span className="text-muted">{t("Paid once, not in the annual total")}</span>
            <span>
              <button
                type="button"
                className="text-[17px] font-semibold text-navy-900 hover:underline"
                onClick={() =>
                  sum(t("Paid once, not in the annual total"), L.one_off_known, (x) => x.role === "one_off")
                }
              >
                <Money value={chf(L.one_off_known)} />
              </button>
            </span>
          </div>
        )}
        {a.hidden_range && <HiddenRow a={a} open={hiddenOpen} onToggle={() => setHiddenOpen(!hiddenOpen)} />}
        {a.possible_costs && <PossibleRow a={a} />}
        <div className="px-6 py-3.5">
          <div className="flex items-baseline justify-between gap-3">
            {/* the share covers the known amount only; saying so keeps "100%" from reading as complete */}
            <span className="text-muted">{t("Known costs read from documents")}</span>
            <span className="money num text-[17px] font-semibold text-navy-900">{(share * 100).toFixed(0)}%</span>
          </div>
          <div className="mt-2 flex h-1.5 overflow-hidden rounded-[2px] bg-paper" aria-hidden>
            <div className="bg-green-700" style={{ width: `${share * 100}%` }} />
            <div className="hatch flex-1" />
          </div>
        </div>
      </div>
      {hiddenOpen && <HiddenList a={a} />}
    </Card>
  );
}

/** Every hidden cost: its range, or the document that would show it. How a range was made opens on demand. */
function HiddenList({ a }: { a: Analysis }) {
  return (
    <ul
      aria-label={t("Hidden costs, not in the total")}
      className="divide-y divide-line border-t border-line text-[13px] lg:col-span-2"
    >
      {a.hidden_costs.map((h) => (
        <li key={h.key} className="grid gap-x-4 gap-y-1 px-6 py-3 sm:grid-cols-[1fr_auto]">
          <div className="min-w-0">
            <span className="font-medium text-ink">{t(h.label)}</span>
            <span className="text-muted"> · {h.institution}</span>
            {h.status === "range" && h.method && (
              <details className="mt-0.5 text-[12px] text-muted">
                <summary className="cursor-pointer text-teal-700">{t("How is this calculated?")}</summary>
                <span className="[overflow-wrap:anywhere]">{tm(h.method)}</span>
              </details>
            )}
          </div>
          <div className="num sm:text-right">
            {h.status === "range" ? (
              chf(h.low ?? "0") === chf(h.high ?? "0") ? (
                chf(h.high ?? "0")
              ) : (
                `${chf(h.low ?? "0")} – ${chf(h.high ?? "0")}`
              )
            ) : (
              <span className="text-amber-700">{t("not estimated; needs {doc}", { doc: t(h.needs) })}</span>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}

/** Hidden costs: a range beside the total, never in it (SC-7.14). Details stay folded. */
function HiddenRow({ a, open, onToggle }: { a: Analysis; open: boolean; onToggle: () => void }) {
  const r = a.hidden_range;
  if (!r) return null;
  return (
    <div className="px-6 py-3.5">
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-muted">{t("Hidden costs, not in the total")}</span>
        <span>
          <button
            type="button"
            className="text-right text-[17px] font-semibold text-navy-900 hover:underline"
            onClick={onToggle}
            aria-expanded={open}
          >
            {r.estimated > 0 && Number(r.high) > 0 ? (
              <>
                {r.low === r.high ? (
                  <Money value={chf(r.high)} />
                ) : (
                  <>
                    <Money value={chf(r.low)} /> – <Money value={chf(r.high)} />
                  </>
                )}
              </>
            ) : (
              <span className="text-amber-700">{t("Not determined")}</span>
            )}
          </button>
        </span>
      </div>
      {r.estimated > 0 && Number(r.high) > 0 && r.not_estimated > 0 && (
        // a 0 – 0 range with items left out would read as "no hidden costs" (missing is not zero)
        <p className="mt-0.5 text-right text-[12px] font-medium text-amber-700">
          {tn("+ {n} hidden cost not estimated", "+ {n} hidden costs not estimated", r.not_estimated)}
        </p>
      )}
    </div>
  );
}

/** Fees the reader saw but did not count: an estimate beside the total until a person accepts them (SC-7.30). */
function PossibleRow({ a }: { a: Analysis }) {
  const [open, setOpen] = useState(false);
  const r = a.possible_costs;
  if (!r) return null;
  return (
    <div className="px-6 py-3.5">
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-muted">{t("Possible further fees, not in the total")}</span>
        <span>
          <button
            type="button"
            className="text-right text-[17px] font-semibold text-navy-900 hover:underline"
            onClick={() => setOpen(!open)}
            aria-expanded={open}
          >
            {r.low === r.high ? (
              <Money value={chf(r.high)} />
            ) : (
              <>
                <Money value={chf(r.low)} /> – <Money value={chf(r.high)} />
              </>
            )}
          </button>
        </span>
      </div>
      {open && (
        <div className="mt-2 text-[12px] text-muted">
          <p>{t("Read from the documents but not yet checked. Accept them in Documents to count them.")}</p>
          <ul className="mt-1.5 space-y-1">
            {r.items.map((i) => (
              <li key={i.fact_id}>
                <span className="font-medium text-ink">{i.institution}</span> · {i.label}: {chf(i.amount)}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

/* --------------------------------------------------------------- layer chart + table twin */

function LayerBreakdown({ a, onLayer }: { a: Analysis; onLayer: (k: string) => void }) {
  const [view, setView] = useState<"chart" | "table">(
    () => (window.matchMedia("(max-width: 639px)").matches ? "table" : "chart"), // no room for the bars on a phone
  );
  const L = a.current;
  const unknownLayers = new Set(L.atoms.filter((x) => x.role === "unknown").map((x) => x.layer));
  const rows = LAYER_ORDER.filter((k) => Number(L.by_layer[k] ?? 0) > 0 || unknownLayers.has(k)).map((k) => ({
    key: k,
    name: LAYER[k] ? t(LAYER[k].name) : k,
    value: Number(L.by_layer[k] ?? 0),
    unknown: unknownLayers.has(k),
    bps: L.scope_aum ? (Number(L.by_layer[k] ?? 0) / Number(L.scope_aum)) * 10000 : null,
  }));
  return (
    <Card>
      <CardHeader
        title={t("Cost by layer")}
        subtitle={t("Counted once: fees inside a fund's ongoing charge are not added again.")}
        actions={
          <div className="hidden rounded-md border border-line p-0.5 text-[12px] sm:flex" role="tablist">
            {(["chart", "table"] as const).map((v) => (
              <button
                key={v}
                type="button"
                role="tab"
                aria-selected={view === v}
                onClick={() => setView(v)}
                className={cn(
                  "rounded px-2.5 py-1 capitalize",
                  view === v ? "bg-navy-900 text-white" : "text-muted hover:text-ink",
                )}
              >
                {t(v)}
              </button>
            ))}
          </div>
        }
      />
      <div className="p-4">
        {view === "chart" ? (
          <div style={{ height: rows.length * 44 + 20 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={rows}
                layout="vertical"
                margin={{ left: 0, right: 190, top: 4, bottom: 4 }}
                barCategoryGap={10}
              >
                <XAxis type="number" hide />
                <YAxis
                  type="category"
                  dataKey="name"
                  width={190}
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontSize: 12, fill: "var(--color-text)" }}
                />
                <Tooltip
                  cursor={{ fill: "var(--color-surface-muted)" }}
                  formatter={(v: number) => [chf(v), t("Known annual cost")]}
                  contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: "var(--color-border)" }}
                />
                <Bar
                  dataKey="value"
                  radius={[0, 4, 4, 0]}
                  minPointSize={3}
                  isAnimationActive={false}
                  cursor="pointer"
                  onClick={(_d, i) => onLayer(rows[i].key)}
                >
                  {rows.map((r) => (
                    <Cell key={r.key} fill={LAYER[r.key]?.color ?? "var(--chart-taxes)"} />
                  ))}
                  <LabelList
                    dataKey="value"
                    position="right"
                    content={(p) => {
                      const {
                        x = 0,
                        y = 0,
                        width = 0,
                        height = 0,
                        index = 0,
                      } = p as { x: number; y: number; width: number; height: number; index: number };
                      const r = rows[index];
                      return (
                        <text
                          x={Number(x) + Number(width) + 8}
                          y={Number(y) + Number(height) / 2 + 4}
                          fontSize={12}
                          fill="var(--color-text)"
                          className="num"
                        >
                          {r.value > 0 && chf(r.value)}
                          {r.unknown && (
                            <tspan fill="var(--color-danger)">
                              {r.value > 0 ? ` + ${t("not determined")}` : t("Not determined")}
                            </tspan>
                          )}
                        </text>
                      );
                    }}
                  />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <table className="w-full text-[13px]">
            <thead className="text-left text-[12.5px] font-medium text-muted">
              <tr>
                <th className="py-1.5 font-medium">{t("Layer")}</th>
                <th className="py-1.5 text-right font-medium">{t("CHF / year")}</th>
                <th className="hidden py-1.5 text-right font-medium sm:table-cell">bps</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map((r) => (
                <tr key={r.key}>
                  <td className="py-1.5 pr-3">
                    {r.name}
                    {r.unknown && r.value > 0 && (
                      <div className="text-[12px] text-red-700">{t("part not determined")}</div>
                    )}
                  </td>
                  <td className="num py-1.5 text-right">
                    <button type="button" className="hover:underline" onClick={() => onLayer(r.key)}>
                      {layerFigure(L.by_layer[r.key], r.unknown)}
                    </button>
                  </td>
                  <td className="num hidden py-1.5 text-right sm:table-cell">
                    {r.bps === null || !r.value ? "–" : r.bps.toFixed(1)}
                  </td>
                </tr>
              ))}
              <tr className="font-semibold">
                <td className="py-1.5">{t("Total known")}</td>
                <td className="num py-1.5 text-right">{chf(L.total_known)}</td>
                <td className="num hidden py-1.5 text-right sm:table-cell">
                  {L.total_bps ? Number(L.total_bps).toFixed(1) : "–"}
                </td>
              </tr>
            </tbody>
          </table>
        )}
      </div>
    </Card>
  );
}

/* --------------------------------------------------------------- coverage matrix */

const CELL: Record<string, { label: string; cls: string }> = {
  observed: { label: "Observed", cls: "bg-green-100 text-green-700" },
  contractual: { label: "Contract", cls: "bg-navy-100 text-navy-800" },
  public_tariff: { label: "Price list", cls: "bg-violet-100 text-violet-700" },
  estimated: { label: "Estimated", cls: "bg-amber-100 text-amber-700" },
  partial: { label: "Partial", cls: "bg-amber-100 text-amber-700" },
  unknown: { label: "Not determined", cls: "hatch text-red-700 font-medium" },
  not_applicable: { label: "n/a", cls: "text-subtle" },
};

function CoverageMatrix({ a }: { a: Analysis }) {
  const layers = ["L1", "L2", "L3", "L4", "L5", "L9"];
  return (
    <Card>
      <CardHeader
        title={t("Evidence coverage by bank")}
        subtitle={t(
          "Strongest evidence for each cost layer. A hatched cell is a gap to close before the comparison is final.",
        )}
      />
      <div className="overflow-x-auto p-4">
        <table className="w-full text-[12.5px]">
          <thead>
            <tr className="text-left text-[12.5px] font-medium text-muted">
              <th className="pb-2 pr-2 font-medium">{t("Bank")}</th>
              {layers.map((l) => (
                <th key={l} className="pb-2 px-1 text-center font-medium">
                  {t(LAYER[l].short)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {a.coverage.map((r) => (
              <tr key={r.institution} className="border-t border-line">
                <td className="py-2 pr-2">
                  <div className="font-medium text-ink">{r.institution}</div>
                  <div className="num text-[11.5px] text-subtle">
                    {r.valued === false ? t("Not valued in CHF") : chf(r.assets)} ·{" "}
                    {r.jurisdiction ?? t("jurisdiction not found")}
                  </div>
                </td>
                {layers.map((l) => {
                  const c = CELL[r.cells[l] ?? "not_applicable"];
                  return (
                    <td key={l} className="px-1 py-2">
                      <div className={cn("rounded px-1.5 py-1 text-center text-[11.5px]", c.cls)}>{t(c.label)}</div>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

/* --------------------------------------------------------------- ledger */

function LedgerTable({
  a,
  onPick,
  onLayer,
  onTotal,
}: { a: Analysis; onPick: (x: Atom) => void; onLayer: (k: string) => void; onTotal: () => void }) {
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [showAll, setShowAll] = useState(false);
  const groups = useMemo(() => {
    const g: Record<string, Atom[]> = {};
    for (const x of a.current.atoms) {
      if (!showAll && !["counted", "unknown"].includes(x.role ?? "")) continue;
      g[x.layer] = [...(g[x.layer] ?? []), x];
    }
    return LAYER_ORDER.filter((k) => g[k]).map((k) => ({ key: k, atoms: g[k] }));
  }, [a, showAll]);
  return (
    <Card>
      <CardHeader
        title={t("Cost ledger")}
        subtitle={t("Click any line to see the calculation and the highlighted source in the original document.")}
        actions={
          <label className="flex items-center gap-2 text-[12.5px] text-muted">
            <input
              type="checkbox"
              checked={showAll}
              onChange={(e) => setShowAll(e.target.checked)}
              className="accent-teal-700"
            />
            {t("Show linked and non-counted items")}
          </label>
        }
      />
      <div className="overflow-x-auto">
        <table className="w-full text-[13px]">
          <thead className="bg-paper text-left text-[12.5px] font-medium text-muted">
            <tr>
              <th className="px-5 py-2 font-medium">{t("Item")}</th>
              <th className="hidden px-3 py-2 font-medium sm:table-cell">{t("Bank")}</th>
              <th className="hidden px-3 py-2 font-medium sm:table-cell">{t("Evidence")}</th>
              <th className="hidden px-3 py-2 text-right font-medium sm:table-cell">{t("Rate")}</th>
              <th className="px-5 py-2 text-right font-medium">{t("CHF / year")}</th>
            </tr>
          </thead>
          <tbody>
            {groups.map((g) => {
              const isOpen = open[g.key] ?? false; // layers folded: totals first, lines on click
              return (
                <Fragment key={g.key}>
                  <tr className="border-t border-line bg-surface hover:bg-paper">
                    <td className="px-5 py-2 font-semibold text-navy-900">
                      <button
                        type="button"
                        aria-expanded={isOpen}
                        onClick={() => setOpen({ ...open, [g.key]: !isOpen })}
                        className="inline-flex items-center gap-2 text-left"
                      >
                        {isOpen ? (
                          <ChevronDown className="h-3.5 w-3.5 shrink-0" />
                        ) : (
                          <ChevronRight className="h-3.5 w-3.5 shrink-0" />
                        )}
                        <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: LAYER[g.key]?.color }} />
                        {LAYER[g.key] ? t(LAYER[g.key].name) : g.key}
                      </button>
                    </td>
                    <td colSpan={3} className="hidden sm:table-cell" />
                    <td className="num px-5 py-2 text-right font-semibold">
                      <button type="button" className="hover:underline" onClick={() => onLayer(g.key)}>
                        {layerFigure(
                          a.current.by_layer[g.key],
                          g.atoms.some((x) => x.role === "unknown"),
                        )}
                      </button>
                      {Number(a.current.by_layer[g.key] ?? 0) > 0 && g.atoms.some((x) => x.role === "unknown") && (
                        <div className="text-[12px] font-normal text-red-700">{t("part not determined")}</div>
                      )}
                    </td>
                  </tr>
                  {isOpen &&
                    g.atoms.map((x) => {
                      const muted = !["counted", "unknown"].includes(x.role ?? "");
                      return (
                        <tr
                          key={x.id}
                          tabIndex={0}
                          onClick={() => onPick(x)}
                          onKeyDown={(e) => e.key === "Enter" && onPick(x)}
                          className={cn(
                            "cursor-pointer border-t border-line/70 hover:bg-teal-50 focus:bg-teal-50 focus:outline-none",
                            muted && "text-subtle",
                          )}
                        >
                          <td className="py-2 pl-8 pr-3 sm:pl-12">
                            <div className={cn("font-medium", muted ? "text-subtle" : "text-ink")}>
                              {tm(x.label)}{" "}
                              {x.evidence &&
                                x.evidence.length > 0 &&
                                x.evidence.every((e) => e.status === "extracted") && (
                                  <Badge tone="amber">{t("unchecked")}</Badge>
                                )}
                            </div>
                            <div className="text-[12px] text-muted">
                              {tm(x.fee_label)}
                              {x.role === "included_in_parent" &&
                                ` · ${t("included in the fund's ongoing charge, not added")}`}
                              {x.role === "corroborating" &&
                                ` · ${t("second source for the same charge, counted once")}`}
                              {x.role === "one_off" && ` · ${t("paid once, not in the annual total")}`}
                              {x.role === "not_a_paid_cost" &&
                                ` · ${t("{status}, not a paid cost", { status: t(MEASUREMENT[x.measurement]?.label ?? "").toLowerCase() })}`}
                            </div>
                          </td>
                          <td className="hidden px-3 py-2 text-[12.5px] text-muted sm:table-cell">
                            {x.institution ?? "–"}
                          </td>
                          <td className="hidden px-3 py-2 sm:table-cell">
                            <StatusBadge m={x.measurement} />
                          </td>
                          <td className="num hidden px-3 py-2 text-right text-[12.5px] text-muted sm:table-cell">
                            {x.rate_bps ? `${(Number(x.rate_bps) / 100).toFixed(2)}%` : ""}
                          </td>
                          <td className="num px-5 py-2 text-right">
                            {x.amount === null ? (
                              <span className="font-medium text-red-700">{t("Not determined")}</span>
                            ) : muted ? (
                              <s>{chf(x.amount)}</s>
                            ) : (
                              chf(x.amount)
                            )}
                          </td>
                        </tr>
                      );
                    })}
                </Fragment>
              );
            })}
            <tr className="border-t-2 border-navy-900/20 bg-paper font-semibold">
              <td className="px-5 py-2.5">
                {t("Total known annual cost")}{" "}
                {!a.current.is_complete && (
                  <span className="font-normal text-amber-700">
                    {tn(
                      "(at least: {n} item not determined)",
                      "(at least: {n} items not determined)",
                      a.current.unknown.length,
                    )}
                  </span>
                )}
              </td>
              <td colSpan={3} className="hidden sm:table-cell" />
              <td className="num px-5 py-2.5 text-right">
                <button type="button" className="hover:underline" onClick={onTotal}>
                  {knownCost(a.current.total_known, a.current.is_complete) == null ? (
                    <span className="text-red-700">{t("Not determined")}</span>
                  ) : (
                    chf(a.current.total_known)
                  )}
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      {a.comparison_exclusions.length > 0 && (
        <div className="border-t border-line px-5 py-2.5 text-[12.5px] text-muted">
          {a.comparison_exclusions.map((e) => (
            <div key={`${e.fee_code}-${e.label}`}>
              <Info className="mr-1 inline h-3.5 w-3.5" />
              {t("{label} {amount} is in this total but left out of the comparison. {reason}", {
                label: tm(e.label),
                amount: chf(e.amount),
                reason: tm(e.reason),
              })}
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

/* --------------------------------------------------------------- reconciliation checks */

const CHECK_ICON = {
  pass: () => <CheckCircle2 className="h-4 w-4 text-green-700" aria-label={t("Pass")} />,
  warn: () => <AlertTriangle className="h-4 w-4 text-amber-700" aria-label={t("Warning")} />,
  fail: () => <XCircle className="h-4 w-4 text-red-700" aria-label={t("Failed")} />,
  info: () => <Info className="h-4 w-4 text-navy-700" aria-label={t("Information")} />,
};

function Checks({ checks, onOpen }: { checks: Check[]; onOpen: (c: Check) => void }) {
  const counts = { pass: 0, warn: 0, fail: 0, info: 0 };
  for (const c of checks) counts[c.status]++;
  return (
    <Card>
      <CardHeader
        title={t("Validation and reconciliation")}
        subtitle={t(
          "Independent checks across documents: totals, dates, duplicates, whether the price list applies, contract vs charged, product costs vs bank report.",
        )}
        actions={
          <div className="flex gap-1.5">
            <Badge tone="green">{t("{n} passed", { n: counts.pass })}</Badge>
            {counts.warn > 0 && <Badge tone="amber">{t("Warnings: {n}", { n: counts.warn })}</Badge>}
            {counts.fail > 0 && <Badge tone="red">{t("{n} failed", { n: counts.fail })}</Badge>}
          </div>
        }
      />
      <ul className="divide-y divide-line">
        {checks.map((c) => (
          <li key={c.key} className="flex gap-3 px-5 py-2.5 text-[13px]">
            <span className="mt-0.5 shrink-0">{CHECK_ICON[c.status]()}</span>
            <div className="min-w-0">
              <div className="font-medium text-ink">{tm(c.title)}</div>
              <div className="text-muted">{tm(c.detail)}</div>
              {!!c.evidence?.length && (
                <button
                  type="button"
                  onClick={() => onOpen(c)}
                  className="mt-0.5 text-left text-[12px] text-teal-700 hover:underline"
                >
                  {t("Sources: {list}", { list: [...new Set(c.evidence.map(placeName))].join(" · ") })}
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}

/* --------------------------------------------------------------- missing documents */

/** Open requests per bank, in rank order: one letter each (SC-8.33). A KID request goes to the bank that holds it. */
function byBank(reqs: MissingRequest[]): [string, MissingRequest[]][] {
  const out: Record<string, MissingRequest[]> = {};
  for (const r of reqs) if (r.institution) out[r.institution] = [...(out[r.institution] ?? []), r];
  return Object.entries(out);
}

const daysSince = (iso: string) => Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000));

/** Server texts arrive with or without a final full stop; joined on one line they need one. */
const sentence = (s: string) => (!s || /[.!?]$/.test(s) ? s : `${s}.`);

function Requests({ a }: { a: Analysis }) {
  const qc = useQueryClient();
  const [all, setAll] = useState(false);
  const set = useMutation({
    mutationFn: ({ key, status }: { key: string; status: string }) => api.setRequest(a.prospect.id, key, status),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["analysis", a.prospect.id] }),
  });
  const send = useMutation({
    mutationFn: ([bank, rs]: [string, MissingRequest[]]) =>
      api.downloadLetter(a.prospect.id, {
        institution: bank,
        lang: getLang() === "it" ? "it" : "en",
        keys: rs.map((r) => r.key),
        items: rs.map((r) => sentence(tm(r.ask_for))),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["analysis", a.prospect.id] }),
  });
  if (!a.requests.length) return null;
  const open = a.requests.filter((r) => r.status === "open");
  const shown = all ? a.requests : a.requests.slice(0, 5);
  return (
    <Card>
      <CardHeader
        title={t("Documents to ask for")}
        subtitle={t(
          "Costs that are not determined yet, ranked by how much of the portfolio they affect. Each request names the exact document that would close the gap.",
        )}
      />
      {open.length > 0 && can("data.write") && (
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-3 text-[13px] text-muted">
          <span>{t("Request letter for the client to sign:")}</span>
          {byBank(open).map(([bank, rs]) => (
            <Button
              key={bank}
              size="sm"
              variant="outline"
              disabled={send.isPending}
              onClick={() => send.mutate([bank, rs])}
              aria-label={t("Download request letter for {bank}", { bank })}
            >
              <Download className="h-3.5 w-3.5" /> {bank}
            </Button>
          ))}
        </div>
      )}
      <ul className="divide-y divide-line">
        {shown.map((r) => (
          <li
            key={r.key}
            className={cn(
              "flex flex-col gap-2 px-5 py-3 text-[13px] sm:flex-row sm:items-start",
              r.status !== "open" && "opacity-70",
            )}
          >
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium text-ink">{tm(r.title)}</span>
                {r.status !== "open" && (
                  <Badge tone={r.status === "sent" ? "navy" : "grey"}>
                    {r.status === "waived"
                      ? t("Not needed")
                      : r.sent_at && daysSince(r.sent_at) > 0
                        ? tn("Requested {n} day ago", "Requested {n} days ago", daysSince(r.sent_at))
                        : r.sent_at
                          ? t("Requested today")
                          : t("Requested")}
                  </Badge>
                )}
              </div>
              <p className="text-muted">{[tm(r.ask_for), tm(r.reason)].map(sentence).join(" ")}</p>
              {!!r.received?.length && (
                <p className="mt-1 flex flex-wrap items-center gap-x-1.5 text-amber-700">
                  <AlertTriangle className="h-3.5 w-3.5" aria-hidden />
                  {t("Received, but the gap is still open. Check:")}
                  {r.received.map((d) => (
                    <Link
                      key={d.document_id}
                      to={`/p/${a.prospect.id}/documents/${d.document_id}`}
                      className="underline"
                    >
                      {docName({ ...d, name: a.documents.find((x) => x.id === d.document_id)?.name })}
                    </Link>
                  ))}
                </p>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 sm:shrink-0 sm:flex-col sm:items-end sm:gap-1">
              <span className="num whitespace-nowrap text-ink">
                {r.assets_affected == null
                  ? t("not valued in CHF")
                  : t("{amount} affected", { amount: chf(r.assets_affected) })}
              </span>
              <span className="flex gap-1">
                {r.status === "open" ? (
                  <>
                    <Button
                      needs="data.write"
                      size="sm"
                      variant="outline"
                      onClick={() => set.mutate({ key: r.key, status: "sent" })}
                    >
                      {t("Mark requested")}
                    </Button>
                    <Button
                      needs="data.write"
                      size="sm"
                      variant="ghost"
                      onClick={() => set.mutate({ key: r.key, status: "waived" })}
                    >
                      {t("Mark not needed")}
                    </Button>
                  </>
                ) : (
                  <Button
                    needs="data.write"
                    size="sm"
                    variant="ghost"
                    onClick={() => set.mutate({ key: r.key, status: "open" })}
                  >
                    {t("Reopen")}
                  </Button>
                )}
              </span>
            </div>
          </li>
        ))}
      </ul>
      {a.requests.length > 5 && (
        <button
          type="button"
          onClick={() => setAll(!all)}
          className="w-full border-t border-line px-5 py-2 text-left text-[12.5px] font-medium text-teal-700 hover:bg-paper"
        >
          {all ? t("Show fewer") : t("Show all {n} documents", { n: a.requests.length })}
        </button>
      )}
    </Card>
  );
}

/* --------------------------------------------------------------- holdings */

function Holdings({ a }: { a: Analysis }) {
  return (
    <Card>
      <CardHeader
        title={t("Holdings")}
        subtitle={t(
          "As extracted from each bank's statement. A line without a printed exchange rate into CHF is not valued, and is not shown as zero.",
        )}
      />
      <div className="overflow-x-auto">
        <table className="w-full text-[13px]">
          <thead className="bg-paper text-left text-[12.5px] font-medium text-muted">
            <tr>
              <th className="px-5 py-2 font-medium">{t("Instrument")}</th>
              <th className="px-3 py-2 font-medium">ISIN</th>
              <th className="px-3 py-2 font-medium">{t("Class")}</th>
              <th className="px-3 py-2 font-medium">{t("Bank")}</th>
              <th className="px-3 py-2 text-right font-medium">{t("Weight")}</th>
              <th className="px-5 py-2 text-right font-medium">{t("Value CHF")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {a.holdings.map((h) => (
              <tr key={h.fact_id}>
                <td className="px-5 py-2 font-medium">
                  {h.name}{" "}
                  {h.status === "extracted" && (
                    <Badge tone="amber" title={t("Not yet checked by a person")}>
                      {t("unchecked")}
                    </Badge>
                  )}
                </td>
                <td className="px-3 py-2 font-mono text-[12px] text-muted">
                  {h.isin ?? "–"} {h.synthetic_isin && <Badge className="ml-1">{t("synthetic")}</Badge>}
                </td>
                <td className="px-3 py-2 text-muted">
                  {h.asset_class}
                  {h.asset_class_inferred && <span className="text-subtle"> ({t("inferred")})</span>}
                </td>
                <td className="px-3 py-2 text-muted">{h.institution}</td>
                <td className="num px-3 py-2 text-right text-muted">
                  {h.weight_pct ? `${Number(h.weight_pct).toFixed(1)}%` : "–"}
                </td>
                <td className="num px-5 py-2 text-right">
                  {h.value == null ? (
                    <span>
                      {h.value_ccy && (
                        <span className="block">
                          {h.currency} {num(h.value_ccy, 2)}
                        </span>
                      )}
                      <span className="text-[11.5px] font-medium text-amber-700">{t("Not valued in CHF")}</span>
                    </span>
                  ) : (
                    chf(h.value)
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
