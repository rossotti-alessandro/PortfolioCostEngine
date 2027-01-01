import { NotStarted, UnknownCosts } from "@/components/ReadSummary";
import { PageTitle } from "@/components/Shell";
import { BandFields, RateFields } from "@/components/TariffFields";
import { TraceDialog, type TraceTarget, sumOf } from "@/components/Trace";
import {
  Button,
  Card,
  CardHeader,
  ErrorBox,
  Field,
  Fold,
  Folds,
  Kpi,
  Spinner,
  StatGrid,
  StatusBadge,
  inputCls,
  scrollable,
} from "@/components/ui";
import { api, firmSettings } from "@/lib/api";
import { BOUND_TEXT, LAYER, LAYER_ORDER, chf, cn, dateTime, layerCell, savingParts } from "@/lib/format";
import { t, tm, tn } from "@/lib/i18n";
import type { Analysis, Atom, Comparison, ExampleInput, Ledger, ProposalConfig } from "@/lib/types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowRight, History } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

export default function ComparePage() {
  const pid = Number(useParams().id);
  const q = useQuery({ queryKey: ["analysis", pid], queryFn: () => api.analysis(pid) });
  const [mode, setMode] = useState<"same" | "optimized">("same");
  const [trace, setTrace] = useState<TraceTarget | null>(null);
  if (q.isLoading) return <Spinner label={t("Calculating")} />;
  if (q.error || !q.data) return <ErrorBox error={q.error ?? "no data"} />;
  const a = q.data;
  if (a.holdings.length === 0)
    return (
      <div className="space-y-4">
        <PageTitle title={t("Compare with the proposal")} />
        <NotStarted pid={pid} docs={a.documents} />
      </div>
    );
  const sc = mode === "same" ? a.scenarios.same_holdings : a.scenarios.optimized;
  const cmp = sc.comparison;
  const claimed = cmp.saving_claimed !== false;
  const sv = savingParts(cmp.annual_saving, cmp.bound);
  const firm = tm(a.proposal_inputs.firm_name);
  const today = sumOf(t("Today (comparable)"), cmp.current_known, a.scenarios.current_comparable);
  const withFirm = sumOf(t("With {firm}", { firm }), cmp.proposal_known, sc.ledger);
  const pick = (x: Atom) => setTrace({ kind: "atom", atom: x, ledger: sc.ledger });
  return (
    <div className="space-y-4">
      <PageTitle
        title={t("Compare with the proposal")}
        subtitle={t(
          "Same assets, same trading volume, same period. The proposal includes the external asset manager fee and the partner custodian's fees.",
        )}
        actions={
          <div
            className="flex rounded-md border border-line bg-surface p-0.5 text-[13px]"
            role="tablist"
            aria-label={t("Scenario")}
          >
            {(
              [
                ["same", "Same holdings"],
                ["optimized", "With product changes"],
              ] as const
            ).map(([k, l]) => (
              <button
                key={k}
                type="button"
                role="tab"
                aria-selected={mode === k}
                onClick={() => setMode(k)}
                className={cn(
                  "rounded px-3 py-1.5 font-medium",
                  mode === k ? "bg-navy-900 text-white" : "text-muted hover:text-ink",
                )}
              >
                {t(l)}
              </button>
            ))}
          </div>
        }
      />
      <ExampleNote pid={pid} />
      {!claimed && (
        <Card>
          <CardHeader title={t("No saving is claimed")} />
          <div className="space-y-2 p-5 text-[13.5px] leading-relaxed text-ink">
            {cmp.caveats.map((c) => (
              <p key={c}>{tm(c)}</p>
            ))}
            {a.aum.valued === false && (
              <p>
                {t(
                  "{n} holdings were read. Their market values stay in the statement currency; none is shown as assets in CHF.",
                  { n: a.holdings.length },
                )}
              </p>
            )}
          </div>
        </Card>
      )}
      {claimed && !cmp.like_for_like && (
        <div
          className="flex gap-2.5 rounded-[var(--radius-card)] border border-amber-700/25 bg-amber-50 px-4 py-3 text-[13px] text-amber-700"
          role="note"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          {t(
            "Not like-for-like: this scenario replaces instruments. The difference mixes fee savings with changes in product and risk, and needs suitability review before it is shown to a client.",
          )}
        </div>
      )}
      {claimed && (
        <>
          <StatGrid data-tour="comparison">
            <Kpi
              label={t(sv.label)}
              tone={sv.saves ? "teal" : undefined}
              onClick={() =>
                setTrace({
                  kind: "diff",
                  title: t("Annual saving"),
                  amount: cmp.annual_saving,
                  prefix: t(BOUND_TEXT[cmp.bound]),
                  left: today,
                  right: withFirm,
                })
              }
              value={
                <>
                  <span className="mr-1 text-[14px] font-medium">{t(sv.prefix)}</span>
                  {chf(sv.value)}
                </>
              }
              sub={[
                cmp.annual_saving_bps && t("{bps} bps of assets", { bps: Number(cmp.annual_saving_bps).toFixed(1) }),
                sv.saves &&
                  Number(cmp.five_year_net) > 0 &&
                  t("{amount} in 5 years after switching costs", {
                    amount: `${t(sv.prefix)} ${chf(cmp.five_year_net)}`.trim(),
                  }),
              ]
                .filter(Boolean)
                .join(" · ")}
            />
            <Kpi
              label={t("Today (comparable)")}
              value={chf(cmp.current_known)}
              onClick={() => setTrace(today)}
              sub={a.scenarios.current_comparable.is_complete ? t("complete") : t("known costs only, at least")}
            />
            <Kpi
              label={t("With {firm}", { firm })}
              value={chf(cmp.proposal_known)}
              onClick={() => setTrace(withFirm)}
              sub={[
                sc.ledger.total_bps && `${Number(sc.ledger.total_bps).toFixed(1)} bps`,
                !sc.ledger.is_complete && t("known costs only, at least"),
              ]
                .filter(Boolean)
                .join(" · ")}
            />
            <Kpi
              label={t("Switching cost")}
              value={chf(cmp.migration_one_off)}
              sub={
                cmp.payback_months
                  ? t("Paid back in {months} months · first year {amount}", {
                      months: cmp.payback_months,
                      amount: chf(cmp.first_year_net),
                    })
                  : t("Not paid back by the saving")
              }
            />
          </StatGrid>

          <LayerCompare cur={a.scenarios.current_comparable} prop={sc.ledger} cmp={cmp} firm={firm} />
          {cmp.caveats.length + a.comparison_exclusions.length > 0 && (
            <Card>
              <CardHeader title={t("What the saving leaves out")} />
              <ul className="space-y-2 p-5 text-[13px] text-ink">
                {cmp.caveats.map((c) => (
                  <li key={c} className="flex gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-700" />
                    {tm(c)}
                  </li>
                ))}
                {a.comparison_exclusions.map((e) => (
                  <li key={`${e.fee_code}-${e.label}`} className="flex gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-navy-700" />
                    {t("{label} ({amount}) is left out of both sides: {reason}", {
                      label: tm(e.label),
                      amount: chf(e.amount),
                      reason: tm(e.reason),
                    })}
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </>
      )}
      {!claimed && (
        <Card>
          <CardHeader title={t("Not yet verified")} />
          <div className="p-5">
            <UnknownCosts atoms={a.current.atoms} />
          </div>
        </Card>
      )}

      {claimed && mode === "optimized" && (
        <Card>
          <CardHeader
            title={t("Instrument changes")}
            subtitle={t(
              "The cost of the trades that rebuild the portfolio, {amount}, is included in switching costs.",
              {
                amount: chf(a.scenarios.optimized.rebuild_trading_cost),
              },
            )}
          />
          <table className="w-full text-[13px]">
            <thead className="bg-paper text-left text-[12.5px] font-medium text-muted">
              <tr>
                <th className="px-5 py-2 font-medium">{t("From")}</th>
                <th />
                <th className="px-3 py-2 font-medium">{t("To")}</th>
                <th className="px-3 py-2 text-right font-medium">{t("Value")}</th>
                <th className="px-5 py-2 text-right font-medium">{t("Product cost p.a.")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {a.scenarios.optimized.swaps.map((s) => (
                <tr key={s.from}>
                  <td className="px-5 py-2">
                    <div className="font-medium">{s.from_name}</div>
                    <div className="font-mono text-[11.5px] text-subtle">{s.from}</div>
                  </td>
                  <td>
                    <ArrowRight className="h-4 w-4 text-subtle" />
                  </td>
                  <td className="px-3 py-2">
                    <div className="font-medium">{s.to_name}</div>
                    <div className="font-mono text-[11.5px] text-subtle">{s.to}</div>
                  </td>
                  <td className="num px-3 py-2 text-right">{chf(s.value)}</td>
                  <td className="num px-5 py-2 text-right">
                    {s.from_rate_pct ? `${s.from_rate_pct}%` : t("not determined")} → {s.to_rate_pct}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      <Folds>
        {claimed && (
          <Fold title={t("What the comparison assumes")} summary={t("VAT, horizon and switching fees")}>
            <Card>
              <ul className="space-y-2 p-5 text-[13px] text-ink">
                {cmp.bound === "at_least" && !sc.ledger.is_complete && (
                  <li className="flex gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-navy-700" />
                    {t(
                      "Costs not determined on both sides belong to the same products, so they do not change the saving.",
                    )}
                  </li>
                )}
                <li className="flex gap-2">
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-navy-700" />
                  {a.client_domicile === "CH"
                    ? t(
                        "Client domicile {code}: Swiss VAT {pct}% applies to management and custody fees on both sides.",
                        {
                          code: a.client_domicile,
                          pct: a.proposal_inputs.vat_pct,
                        },
                      )
                    : t(
                        "Client domicile {code}: Swiss VAT does not apply to management and custody fees on both sides.",
                        {
                          code: a.client_domicile,
                        },
                      )}
                </li>
                {sv.saves && (
                  <li className="flex gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-navy-700" />
                    {t("5 years: the same assets, prices and trading every year.")}
                  </li>
                )}
                {Object.entries(a.scenarios.same_holdings.migration_items).map(([k, v]) => (
                  <li key={k} className="flex gap-2 text-muted">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-line-strong" />
                    {t("Switching: {item} {amount}", { item: t(k.replaceAll("_", " ")), amount: chf(v) })}
                  </li>
                ))}
              </ul>
            </Card>
          </Fold>
        )}
        {claimed && <ProposalLines ledger={sc.ledger} onPick={pick} firm={firm} />}
        <ProposalEditor a={a} />
      </Folds>
      <TraceDialog root={trace} onClose={() => setTrace(null)} />
    </div>
  );
}

/** Paired bars per layer with values printed beside them (the numbers are the table twin). */
function LayerCompare({ cur, prop, cmp, firm }: { cur: Ledger; prop: Ledger; cmp: Comparison; firm: string }) {
  const sv = savingParts(cmp.annual_saving, cmp.bound);
  const unknown = new Set(cur.atoms.filter((x) => x.role === "unknown").map((x) => x.layer));
  const unknownProp = new Set(prop.atoms.filter((x) => x.role === "unknown").map((x) => x.layer));
  const nd = t("Not determined");
  const rows = LAYER_ORDER.map((k) => ({
    k,
    a: Number(cur.by_layer[k] ?? 0),
    b: Number(prop.by_layer[k] ?? 0),
    u: unknown.has(k),
    pu: unknownProp.has(k),
  })).filter((r) => r.a || r.b || r.u);
  const max = Math.max(...rows.flatMap((r) => [r.a, r.b]), 1);
  return (
    <Card>
      <CardHeader
        title={t("Cost by layer, today vs proposal")}
        actions={
          <div className="hidden flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-muted lg:flex">
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-[var(--chart-taxes)]" /> {t("Today")}
            </span>
            {rows.some((r) => r.u && r.a > 0) && (
              <span className="hidden items-center gap-1.5 sm:flex">
                <span className="hatch h-2.5 w-2.5 rounded-sm" /> {t("part not determined")}
              </span>
            )}
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-teal-700" /> {firm}
            </span>
          </div>
        }
      />
      <div className="overflow-x-auto" {...scrollable}>
        <table className="w-full text-[13px]">
          <thead className="text-left text-[12.5px] font-medium text-muted">
            <tr>
              <th className="px-3 pt-3 pb-1 font-medium lg:min-w-[170px] sm:px-5">{t("Layer")}</th>
              <th className="hidden w-[36%] min-w-[120px] px-2 pt-3 pb-1 font-medium lg:table-cell" />
              <th className="px-2 pt-3 pb-1 text-right font-medium">{t("Today")}</th>
              <th className="px-2 pt-3 pb-1 text-right font-medium">{t("Proposal")}</th>
              <th className="hidden px-5 pt-3 pb-1 text-right font-medium sm:table-cell">{t("Difference")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.k} className="border-t border-line/70">
                <td className="px-3 py-2.5 sm:px-5">
                  {t(LAYER[r.k].name)}
                  {/* the difference column has no room on a phone */}
                  {!((r.u && r.a === 0) || (r.pu && r.b === 0)) && (
                    <div className="num text-[11.5px] text-muted sm:hidden">
                      {t("Difference")}{" "}
                      <span className={cn("whitespace-nowrap font-medium", r.a - r.b > 0 && "text-teal-700")}>
                        {chf(r.a - r.b)}
                      </span>
                    </div>
                  )}
                  {r.u && r.a > 0 && (
                    <div className="text-[11.5px] text-red-700">
                      {t(r.pu ? "part not determined on both sides" : "today: part not determined")}
                    </div>
                  )}
                </td>
                <td className="hidden px-2 py-2.5 lg:table-cell">
                  <div className="space-y-1">
                    {r.a > 0 && (
                      <div className="flex">
                        <div
                          className={cn("h-2 min-w-0.5 bg-[var(--chart-taxes)]", !r.u && "rounded-r")}
                          style={{ width: `${(r.a / max) * 92}%` }}
                        />
                        {/* a short hatched end: more cost, amount unknown */}
                        {r.u && <div className="hatch h-2 w-[6%] rounded-r" />}
                      </div>
                    )}
                    {r.b > 0 && (
                      <div className="flex">
                        <div
                          className={cn("h-2 min-w-0.5 bg-teal-700", !r.pu && "rounded-r")}
                          style={{ width: `${(r.b / max) * 92}%` }}
                        />
                        {r.pu && <div className="hatch h-2 w-[6%] rounded-r" />}
                      </div>
                    )}
                  </div>
                </td>
                <td className="num px-2 py-2.5 text-right">{layerCell(r.a, r.u, nd)}</td>
                <td className="num px-2 py-2.5 text-right">{layerCell(r.b, r.pu, nd)}</td>
                {(r.u && r.a === 0) || (r.pu && r.b === 0) ? (
                  <td className="num hidden px-5 py-2.5 text-right text-muted sm:table-cell">{nd}</td>
                ) : (
                  <td
                    className={cn(
                      "num hidden px-5 py-2.5 text-right font-medium sm:table-cell",
                      r.a - r.b >= 0 ? "text-teal-700" : "text-red-700",
                    )}
                  >
                    {chf(r.a - r.b)}
                  </td>
                )}
              </tr>
            ))}
            <tr className="border-t-2 border-navy-900/20 bg-paper font-semibold">
              <td className="px-3 py-2.5 sm:px-5">
                {t("Total")}
                <div className="num text-[11.5px] font-normal text-muted sm:hidden">
                  {t("Difference")} {sv.prefix && t(sv.prefix)}{" "}
                  <span className="whitespace-nowrap">{chf(cmp.annual_saving)}</span>
                </div>
              </td>
              <td className="hidden lg:table-cell" />
              <td className="num px-2 py-2.5 text-right">{chf(cmp.current_known)}</td>
              <td className="num px-2 py-2.5 text-right">{chf(cmp.proposal_known)}</td>
              <td className={cn("num hidden px-5 py-2.5 text-right sm:table-cell", sv.saves && "text-teal-700")}>
                {sv.prefix && <span className="block text-[11.5px] font-normal lg:mr-1 lg:inline">{t(sv.prefix)}</span>}
                {sv.saves ? "" : `${t("costs more")} `}
                {chf(sv.value)}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function ProposalLines({ ledger, onPick, firm }: { ledger: Ledger; onPick: (a: Atom) => void; firm: string }) {
  const [openUnknown, setOpenUnknown] = useState(false);
  const counted = ledger.atoms.filter((x) => x.role === "counted");
  const unknown = ledger.atoms.filter((x) => x.role === "unknown");
  const atoms = openUnknown ? [...counted, ...unknown] : counted;
  return (
    <Fold
      title={t("{firm}: every line of the proposal", { firm })}
      summary={t("{n} lines", { n: counted.length + unknown.length })}
    >
      <Card className="overflow-x-auto" {...scrollable}>
        <p className="border-b border-line px-3 py-3 text-[13px] text-muted sm:px-5">
          {t("Service fees come from the proposal inputs below; product costs reuse the same KID evidence as today.")}
        </p>
        <table className="w-full text-[13px]">
          <tbody className="divide-y divide-line">
            {atoms.map((x) => (
              <tr
                key={x.id}
                tabIndex={0}
                onClick={() => onPick(x)}
                onKeyDown={(e) => e.key === "Enter" && onPick(x)}
                className="cursor-pointer hover:bg-teal-50 focus:bg-teal-50 focus:outline-none"
              >
                <td className="px-3 py-2 sm:px-5">
                  <div className="font-medium">{tm(x.label)}</div>
                  {tm(x.fee_label) !== tm(x.label) && <div className="text-[12px] text-muted">{tm(x.fee_label)}</div>}
                  <div className="font-mono text-[11.5px] text-subtle [overflow-wrap:anywhere]">
                    {tm(x.formula ?? "")}
                  </div>
                </td>
                <td className="hidden px-3 py-2 text-[12.5px] text-muted sm:table-cell">
                  {LAYER[x.layer] && t(LAYER[x.layer].short)}
                </td>
                <td className="hidden px-3 py-2 sm:table-cell">
                  <StatusBadge m={x.measurement} />
                </td>
                <td className="num whitespace-nowrap px-3 py-2 text-right sm:px-5">
                  {x.amount === null ? <span className="text-red-700">{t("Not determined")}</span> : chf(x.amount, 2)}
                </td>
              </tr>
            ))}
            {unknown.length > 0 && (
              <tr>
                <td colSpan={4} className="px-5 py-2">
                  <button
                    type="button"
                    aria-expanded={openUnknown}
                    onClick={() => setOpenUnknown(!openUnknown)}
                    className="text-[12.5px] font-medium text-teal-700 hover:underline"
                  >
                    {openUnknown
                      ? t("Hide lines not determined")
                      : tn("Show {n} line not determined", "Show {n} lines not determined", unknown.length)}
                  </button>
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </Card>
    </Fold>
  );
}

const VOLUMES: { k: "annual_turnover_chf" | "fx_notional_chf"; label: string; hint?: string }[] = [
  { k: "annual_turnover_chf", label: "Annual turnover (CHF)", hint: "Same volume assumed today and in the proposal" },
  { k: "fx_notional_chf", label: "Annual FX volume (CHF)" },
];

const EXAMPLE: Record<ExampleInput, string> = {
  prices: "prices",
  turnover: "annual turnover",
  fx_volume: "annual FX volume",
};

/** A real client's saving must not rest on the demo's figures unnoticed (SC-11.28). */
function ExampleNote({ pid }: { pid: number }) {
  const { data } = useQuery({ queryKey: ["proposal", pid], queryFn: () => api.proposal(pid) });
  const inputs = data?.example_inputs ?? [];
  if (!inputs.length) return null;
  return (
    <div
      role="note"
      className="rounded-[var(--radius-card)] border border-amber-700/20 bg-amber-50 px-4 py-3 text-[13px] text-amber-700"
    >
      <span className="font-medium">
        {t("Still example figures: {list}.", { list: inputs.map((x) => t(EXAMPLE[x])).join(", ") })}
      </span>{" "}
      {t("Enter the real ones under Proposal inputs before you use this comparison.")}
    </div>
  );
}

function ProposalEditor({ a }: { a: Analysis }) {
  const pid = a.prospect.id;
  const qc = useQueryClient();
  const p = useQuery({ queryKey: ["proposal", pid], queryFn: () => api.proposal(pid) });
  const [cfg, setCfg] = useState<ProposalConfig | null>(null);
  useEffect(() => {
    if (p.data) setCfg(p.data.config);
  }, [p.data]);
  const firm = useQuery({ queryKey: ["settings"], queryFn: firmSettings.get });
  const tariff = firm.data?.tariff;
  const save = useMutation({
    mutationFn: (c: ProposalConfig) => api.saveProposal(pid, c),
    onSuccess: () => qc.invalidateQueries(),
  });
  if (!cfg) return null;
  const patch = (x: Partial<ProposalConfig>) => setCfg({ ...cfg, ...x });
  const dirty = JSON.stringify(cfg) !== JSON.stringify(p.data?.config);
  return (
    <Fold
      title={t("Proposal inputs")}
      summary={t("Prices, turnover and versions")}
      defaultOpen={!!p.data?.example_inputs.length} // the next job of a new review
    >
      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-3">
          <p className="mr-auto text-[13px] text-muted">
            {t("Each save creates a new version; the comparison above recalculates from these inputs.")}
          </p>
          {tariff && (
            <Button needs="data.write" variant="outline" size="sm" onClick={() => patch(tariff)}>
              {t("Use your firm's prices")}
            </Button>
          )}
          <Button
            needs="data.write"
            variant="primary"
            size="sm"
            disabled={!dirty}
            loading={save.isPending}
            onClick={() => save.mutate(cfg)}
          >
            {t("Save as new version")}
          </Button>
        </div>
        {save.error && <ErrorBox error={save.error} />}
        <div className="grid grid-cols-[minmax(0,1fr)] gap-6 p-5 lg:grid-cols-[1fr_1fr_260px]">
          <div className="space-y-3">
            <Field label={t("Firm name (shown to the client)")}>
              <input
                className={inputCls}
                value={cfg.firm_name}
                onChange={(e) => patch({ firm_name: e.target.value })}
              />
            </Field>
            <BandFields value={cfg} onChange={patch} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <RateFields value={cfg} onChange={patch} />
            {VOLUMES.map((f) => (
              <Field key={f.k} label={t(f.label)} hint={f.hint && t(f.hint)}>
                <input
                  className={inputCls}
                  inputMode="decimal"
                  value={cfg[f.k]}
                  onChange={(e) => patch({ [f.k]: e.target.value })}
                />
              </Field>
            ))}
          </div>
          <div>
            <div className="flex items-center gap-1.5 text-[12.5px] font-medium">
              <History className="h-3.5 w-3.5" /> {t("Versions")}
            </div>
            <ul className="mt-2 space-y-1.5 text-[12.5px]">
              {(p.data?.history ?? []).length === 0 && (
                <li className="text-subtle">{t("Default inputs, not yet saved.")}</li>
              )}
              {p.data?.history.map((h) => (
                <li key={h.version} className="rounded-md bg-paper px-2.5 py-1.5">
                  <div className="flex justify-between">
                    <span className="font-medium">v{h.version}</span>
                    <span className="text-subtle">{dateTime(h.at)}</span>
                  </div>
                  <div className="text-muted">
                    {h.user} · {t("saving")} {t(BOUND_TEXT[h.summary.bound] ?? "")} {chf(h.summary.annual_saving)}
                  </div>
                </li>
              ))}
            </ul>
            <Link
              to={`/p/${pid}/internal`}
              className="mt-3 block text-[12.5px] font-medium text-teal-700 hover:underline"
            >
              {t("Internal costs and margin")}
            </Link>
          </div>
        </div>
      </Card>
    </Fold>
  );
}
