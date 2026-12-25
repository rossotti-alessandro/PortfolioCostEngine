import { Badge, Button, Card, CardHeader, DateInput, ErrorBox, Field, Spinner, inputCls } from "@/components/ui";
import { CONTACT_FIELD } from "@/lib/activity";
import { api, can } from "@/lib/api";
import { BOUND_TEXT, assets, chf, cn, dateTime, day, knownCost } from "@/lib/format";
import { t, tn } from "@/lib/i18n";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Check, ChevronRight, FileSearch, Info, MessageSquarePlus, Trophy, XCircle } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { type ContactDetail, type StageId, crm, today } from "./api";
import { MoveDialog, StageBadge, SyntheticBanner, useMeta } from "./common";

const OPEN: StageId[] = ["lead", "qualified", "documents_received", "cost_review", "proposal_sent"];

/** Horizontal stage tracker: done / current / to do, plus Won and Lost actions. */
function StageTrack({ c, onMove }: { c: ContactDetail; onMove: (s: StageId) => void }) {
  const { data: meta } = useMeta();
  const reached = new Set(c.history.map((h) => h.to_stage));
  const far = Math.max(...c.history.map((h) => OPEN.indexOf(h.to_stage)), c.stage === "won" ? OPEN.length : -1);
  return (
    <Card className="p-4">
      <ol className="grid grid-cols-2 gap-2 sm:grid-cols-5" aria-label={t("Pipeline stages")}>
        {OPEN.map((s, i) => {
          const label = meta?.stages.find((x) => x.id === s)?.label ?? s;
          const state = c.stage === s ? "current" : i <= far || reached.has(s) ? "done" : "todo";
          return (
            <li key={s}>
              <button
                type="button"
                disabled={c.stage === s || !can("data.write")}
                onClick={() => onMove(s)}
                aria-current={state === "current" ? "step" : undefined}
                title={state === "current" ? t("Current stage") : t("Move to {stage}", { stage: t(label) })}
                className={cn(
                  "flex w-full items-center gap-2 rounded-md border px-2.5 py-2 text-left text-[12.5px] font-medium",
                  state === "current" && "border-navy-900 bg-navy-900 text-white",
                  state === "done" && "border-teal-700/30 bg-teal-50 text-teal-700 hover:border-teal-700",
                  state === "todo" && "border-line bg-surface text-muted hover:border-line-strong hover:text-ink",
                )}
              >
                <span
                  className={cn(
                    "flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px]",
                    state === "current"
                      ? "bg-white text-navy-900"
                      : state === "done"
                        ? "bg-teal-700 text-white"
                        : "ring-1 ring-line-strong",
                  )}
                >
                  {state === "done" ? <Check className="h-3 w-3" /> : i + 1}
                </span>
                {t(label)}
              </button>
            </li>
          );
        })}
      </ol>
      <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-line pt-3">
        <span className="mr-auto text-[13px] text-muted empty:hidden">
          {c.stage === "won" ? (
            <span className="font-medium text-green-700">{t("Client since {date}", { date: day(c.updated_at) })}</span>
          ) : c.stage === "lost" ? (
            <span className="font-medium text-red-700">
              {t("Lost")}: {t(meta?.lost_reasons.find((r) => r.id === c.lost_reason)?.label ?? c.lost_reason ?? "")}
            </span>
          ) : null}
        </span>
        {c.stage !== "won" && (
          <Button needs="data.write" variant="accent" size="sm" className="max-sm:flex-1" onClick={() => onMove("won")}>
            <Trophy className="h-4 w-4" /> {t("Mark as won")}
          </Button>
        )}
        {c.stage !== "lost" && c.stage !== "won" && (
          <Button
            needs="data.write"
            variant="danger"
            size="sm"
            className="max-sm:flex-1"
            onClick={() => onMove("lost")}
          >
            <XCircle className="h-4 w-4" /> {t("Mark as lost")}
          </Button>
        )}
        {(c.stage === "lost" || c.stage === "won") && (
          <Button needs="data.write" variant="outline" size="sm" onClick={() => onMove("qualified")}>
            {t("Reopen")}
          </Button>
        )}
      </div>
    </Card>
  );
}

const STEPS = [
  { to: "documents", label: "Documents", hint: "Upload statements, price lists, KIDs" },
  { to: "review", label: "Review evidence", hint: "Check each figure against its source" },
  { to: "costs", label: "Current costs", hint: "All-in annual cost and gaps" },
  { to: "compare", label: "Compare", hint: "Same holdings vs proposal" },
  { to: "report", label: "Client report", hint: "Approve and export" },
] as const;

/** Drill-down from the contact into its cost review: progress per step, key figures, one next-step CTA. */
function CostReviewPanel({ pid, code }: { pid: number; code: string | null }) {
  const nav = useNavigate();
  const { data: a } = useQuery({ queryKey: ["analysis", pid], queryFn: () => api.analysis(pid) });
  const { data: docs } = useQuery({ queryKey: ["documents", pid], queryFn: () => api.documents(pid) });
  const ok: Record<string, boolean> = {
    documents: (docs?.length ?? 0) > 0,
    review: !!a && a.check_plan.figures > 0 && !a.check_plan.to_check.length,
    costs: !!a && a.current.is_complete,
    compare: !!a && a.scenarios.same_holdings.comparison.bound !== "indeterminate",
    report: !!a?.approval?.valid,
  };
  // A step counts as done only when every step before it is: a comparison on open figures is not finished.
  const firstOpen = STEPS.findIndex((s) => !ok[s.to]);
  const done = Object.fromEntries(STEPS.map((s, i) => [s.to, firstOpen === -1 || i < firstOpen]));
  const next = STEPS.find((s) => !done[s.to]) ?? STEPS[STEPS.length - 1];
  const cmp = a?.scenarios.same_holdings.comparison;
  const openReq = a?.requests.filter((r) => r.status === "open").length ?? 0;
  // same tick as the step bar: documents still to ask for keep that step open
  const ticked = (to: string) => done[to] && !(to === "documents" && openReq > 0);
  return (
    <Card>
      <CardHeader
        title={`${t("Cost review")} ${code ?? ""}`}
        subtitle={t("Evidence-based analysis of what this portfolio costs today, and what the proposal would cost.")}
        actions={
          <Button size="sm" onClick={() => nav(`/p/${pid}/${next.to}`)}>
            {done.report ? t("Open client report") : t("Continue: {step}", { step: t(next.label) })}{" "}
            <ArrowRight className="h-4 w-4" />
          </Button>
        }
      />
      {a && (
        <div className="grid grid-cols-2 gap-px border-b border-line bg-line sm:grid-cols-4">
          {[
            [
              t("Assets"),
              assets(
                a.aum.total,
                a.aum.valued !== false && a.holdings.some((h) => h.value != null),
                t("Not valued in CHF"),
              ),
            ],
            [
              t("Known annual cost"),
              knownCost(a.current.total_known, a.current.is_complete) == null
                ? t("Not determined")
                : a.current.total_bps
                  ? `${chf(a.current.total_known)} · ${Number(a.current.total_bps).toFixed(0)} bps`
                  : chf(a.current.total_known),
            ],
            [
              t("Saving, same holdings"),
              cmp && cmp.saving_claimed !== false
                ? `${t(BOUND_TEXT[cmp.bound] ?? "")} ${chf(cmp.annual_saving)}`.trim()
                : t("No saving is claimed"),
            ],
            [
              t("Evidence"),
              a.current.is_complete
                ? t("Complete")
                : tn("{n} cost not determined", "{n} costs not determined", a.current.unknown.length),
            ],
          ].map(([k, v]) => (
            <div key={k} className="bg-surface px-4 py-3">
              <div className="text-[11.5px] font-medium text-subtle">{k}</div>
              <div className="num mt-0.5 text-[14px] font-semibold text-navy-900">{v}</div>
            </div>
          ))}
        </div>
      )}
      <ol className="grid gap-2 p-4 sm:grid-cols-5" aria-label={t("Cost review steps")}>
        {STEPS.map((s, i) => (
          <li key={s.to}>
            <Link
              to={`/p/${pid}/${s.to}`}
              className={cn(
                "block h-full rounded-md border px-3 py-2.5 hover:border-line-strong",
                s.to === next.to && !done[s.to] ? "border-navy-900 ring-1 ring-navy-900" : "border-line",
              )}
            >
              <div className="flex items-center gap-2 text-[13px] font-medium text-ink">
                <span
                  className={cn(
                    "flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px]",
                    ticked(s.to) ? "bg-teal-700 text-white" : "ring-1 ring-line-strong text-muted",
                  )}
                >
                  {ticked(s.to) ? <Check className="h-3 w-3" /> : i + 1}
                </span>
                {t(s.label)}
              </div>
              <div className="mt-1 text-[12px] leading-snug text-muted">
                {s.to === "documents" && docs
                  ? t("{n} documents", { n: docs.length })
                  : s.to === "review" && a
                    ? tn("{n} figure to check", "{n} figures to check", a.check_plan.to_check.length)
                    : s.to === "costs" && openReq
                      ? t("{n} documents to request", { n: openReq })
                      : t(s.hint)}
              </div>
            </Link>
          </li>
        ))}
      </ol>
    </Card>
  );
}

function StartCostReview({ c }: { c: ContactDetail }) {
  const qc = useQueryClient();
  const nav = useNavigate();
  const m = useMutation({
    mutationFn: () => crm.costReview(c.id),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ["crm"] });
      if (r.prospect) nav(`/p/${r.prospect.id}/documents`);
    },
  });
  return (
    <Card className="flex flex-wrap items-center justify-between gap-3 p-5">
      <div>
        <h2 className="text-[15px] font-semibold text-navy-900">{t("No cost review yet")}</h2>
        <p className="mt-0.5 text-[13px] text-muted">
          {t("Start one to upload this contact's bank documents, validate each figure and compare with your proposal.")}
        </p>
        {m.error && <ErrorBox error={m.error} />}
      </div>
      <Button needs="data.write" onClick={() => m.mutate()} loading={m.isPending}>
        <FileSearch className="h-4 w-4" /> {t("Start cost review")}
      </Button>
    </Card>
  );
}

function NextAction({ c }: { c: ContactDetail }) {
  const qc = useQueryClient();
  const [text, setText] = useState(t(c.next_action));
  const [due, setDue] = useState(c.next_action_due ?? "");
  const m = useMutation({
    mutationFn: () => crm.patch(c.id, { next_action: text, next_action_due: due || "" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["crm"] }),
  });
  const dirty = text !== t(c.next_action) || due !== (c.next_action_due ?? "");
  return (
    <Card>
      <CardHeader title={t("Next action")} />
      <form
        className="space-y-3 px-5 py-4"
        onSubmit={(e) => {
          e.preventDefault();
          m.mutate();
        }}
      >
        <Field label={t("What")}>
          <textarea
            className={cn(inputCls, "h-16 py-2")}
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={500}
            readOnly={!can("data.write")}
          />
        </Field>
        <Field label={t("Due")}>
          <DateInput value={due} onChange={setDue} readOnly={!can("data.write")} />
        </Field>
        {c.next_action_due && c.next_action_due < today() && <Badge tone="amber">{t("Overdue")}</Badge>}
        {m.error && <ErrorBox error={m.error} />}
        {dirty && (
          <Button type="submit" size="sm" loading={m.isPending}>
            {t("Save next action")}
          </Button>
        )}
      </form>
    </Card>
  );
}

function Timeline({ c }: { c: ContactDetail }) {
  const qc = useQueryClient();
  const { data: meta } = useMeta();
  const [kind, setKind] = useState("note");
  const [summary, setSummary] = useState("");
  const m = useMutation({
    mutationFn: () => crm.addActivity(c.id, { kind, summary }),
    onSuccess: () => {
      setSummary("");
      qc.invalidateQueries({ queryKey: ["crm"] });
    },
  });
  const names = [...(meta?.kinds ?? []), ...(meta?.sources ?? [])];
  const shown = (v: unknown) =>
    Array.isArray(v) ? v.join(", ") || "–" : t(names.find((n) => n.id === v)?.label ?? String(v ?? "")) || "–";
  const items = [
    ...c.history.map((h) => ({
      at: h.at,
      key: `s-${h.at}-${h.to_stage}`,
      title: h.from_stage
        ? t("Moved to {stage}", { stage: t(h.to_label) })
        : t("Created as {stage}", { stage: t(h.to_label) }),
      body: h.note,
      user: h.user,
      stage: true,
    })),
    ...c.activities.map((a) => ({
      at: a.at,
      key: `a-${a.id}`,
      title: a.changes.length ? t("Details changed") : t(a.kind),
      body: a.changes.length
        ? a.changes.map(([f, x, y]) => `${t(CONTACT_FIELD[f] ?? f)}: ${shown(x)} → ${shown(y)}`).join("\n")
        : a.summary,
      user: a.user,
      stage: false,
    })),
  ].sort((a, b) => b.at.localeCompare(a.at));
  return (
    <Card>
      <CardHeader title={t("Activity and stage history")} subtitle={t("Every change is recorded with who and when.")} />
      {can("data.write") && (
        <form
          className="flex flex-wrap gap-2 border-b border-line px-5 py-3"
          onSubmit={(e) => {
            e.preventDefault();
            m.mutate();
          }}
        >
          <label>
            <span className="sr-only">{t("Activity type")}</span>
            <select className={cn(inputCls, "w-28")} value={kind} onChange={(e) => setKind(e.target.value)}>
              {meta?.activity_kinds.map((k) => (
                <option key={k} value={k}>
                  {t(k.charAt(0).toUpperCase() + k.slice(1))}
                </option>
              ))}
            </select>
          </label>
          <label className="min-w-[200px] flex-1">
            <span className="sr-only">{t("Activity summary")}</span>
            <input
              className={inputCls}
              placeholder={t("Log a call, meeting or note")}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              maxLength={2000}
              required
            />
          </label>
          <Button type="submit" variant="outline" loading={m.isPending}>
            <MessageSquarePlus className="h-4 w-4" /> {t("Add")}
          </Button>
        </form>
      )}
      <ol className="divide-y divide-line">
        {items.map((it) => (
          <li key={it.key} className="flex gap-3 px-5 py-3">
            <span
              className={cn("mt-1.5 h-2 w-2 shrink-0 rounded-full", it.stage ? "bg-navy-900" : "bg-teal-700")}
              aria-hidden
            />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <span className="text-[13.5px] font-medium text-ink first-letter:uppercase">{it.title}</span>
                <span className="num text-[12px] text-subtle">
                  {dateTime(it.at)} · {it.user}
                </span>
              </div>
              {it.body && <p className="mt-0.5 whitespace-pre-line break-words text-[13px] text-muted">{it.body}</p>}
            </div>
          </li>
        ))}
      </ol>
    </Card>
  );
}

export default function ContactPage() {
  const id = Number(useParams().id);
  const { data: c, isLoading, error } = useQuery({ queryKey: ["crm", "contact", id], queryFn: () => crm.contact(id) });
  const { data: meta } = useMeta();
  const [to, setTo] = useState<StageId | null>(null);
  if (isLoading) return <Spinner />;
  if (error || !c) return <ErrorBox error={error ?? t("Contact not found")} />;
  const label = (list: { id: string; label: string }[] | undefined, v: string) =>
    list?.find((x) => x.id === v)?.label ?? v;
  return (
    <div>
      {c.synthetic && <SyntheticBanner />}
      <div className="border-b border-line bg-surface">
        <div className="mx-auto max-w-[1440px] px-4 py-4 sm:px-8">
          <div className="flex items-center gap-1.5 text-[12px] text-subtle">
            <Link to="/crm" className="hover:text-ink">
              {t("Clients & pipeline")}
            </Link>
            <ChevronRight className="h-3 w-3" />
            <span>{t(c.lifecycle === "client" ? "Client" : c.lifecycle === "lost" ? "Lost" : "Prospect")}</span>
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-3">
            <h1 className="text-xl font-semibold text-navy-900">{c.name}</h1>
            <StageBadge stage={c.stage} label={t(c.stage_label)} />
          </div>
          <div className="mt-1 flex flex-wrap gap-x-3 text-[13px] text-muted">
            <span className="num font-medium text-ink">
              {c.estimated_aum ? chf(c.estimated_aum) : t("Assets not estimated")}
            </span>
            <span>{t(label(meta?.kinds, c.kind))}</span>
            <span>{t("Domicile {code}", { code: c.domicile })}</span>
            <span>
              {t("Source")}: {t(label(meta?.sources, c.source))}
            </span>
            <span>
              {t("Owner")}: {c.owner}
            </span>
          </div>
        </div>
      </div>
      <div className="mx-auto flex max-w-[1440px] flex-col gap-4 px-4 py-6 sm:px-8">
        <div className="max-lg:order-1">
          <StageTrack c={c} onMove={setTo} />
        </div>
        {c.prospect ? <CostReviewPanel pid={c.prospect.id} code={c.prospect.code} /> : <StartCostReview c={c} />}
        {/* phone: one column with the next action on top; desktop: it sits beside the history */}
        <div className="contents lg:grid lg:grid-cols-[1fr_340px] lg:gap-4">
          <div className="max-lg:order-2">
            <Timeline c={c} />
          </div>
          <div className="contents lg:block lg:space-y-4">
            <div>
              <NextAction key={`${c.id}-${c.updated_at}`} c={c} />
            </div>
            <Card>
              <details>
                <summary className="flex cursor-pointer items-center gap-2 px-5 py-3.5 text-[15px] font-semibold text-navy-900">
                  <Info className="h-4 w-4 text-subtle" /> {t("Details")}
                </summary>
                <dl className="grid grid-cols-[110px_1fr] gap-y-2 px-5 py-4 text-[13px]">
                  <dt className="text-subtle">{t("Current banks")}</dt>
                  <dd>{c.current_banks.join(", ") || "–"}</dd>
                  <dt className="text-subtle">{t("Email")}</dt>
                  <dd className="break-all">{c.email || "–"}</dd>
                  <dt className="text-subtle">{t("Phone")}</dt>
                  <dd>{c.phone || "–"}</dd>
                  <dt className="text-subtle">{t("Created")}</dt>
                  <dd className="num">{day(c.created_at)}</dd>
                </dl>
              </details>
            </Card>
          </div>
        </div>
      </div>
      <MoveDialog contactId={c.id} to={to} onClose={() => setTo(null)} />
    </div>
  );
}
