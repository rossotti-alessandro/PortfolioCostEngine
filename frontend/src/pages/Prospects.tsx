import { type Reason, ReasonField } from "@/components/Erasure";
import { VerdictBadge, confidenceLine } from "@/components/Scorecard";
import {
  Badge,
  Button,
  Card,
  Dialog,
  DialogActions,
  Empty,
  ErrorBox,
  Field,
  Spinner,
  ViewSwitch,
  inputCls,
  useView,
} from "@/components/ui";
import { api, can } from "@/lib/api";
import { bps, chf, cn, knownCost, savingParts } from "@/lib/format";
import { t, tn } from "@/lib/i18n";
import { STATUSES, type Sort, type Status, hasStatus, shownReviews } from "@/lib/reviews";
import type { ProspectRow } from "@/lib/types";
import { FirmOverview } from "@/pages/FirmStats";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowDown,
  ArrowRight,
  ArrowUp,
  Building2,
  Camera,
  FlaskConical,
  Plus,
  Search,
  Trash2,
  Upload,
} from "lucide-react";
import { type ReactNode, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

const STATUS_LABEL: Record<Status, string> = {
  check: "Check",
  incomplete: "Incomplete",
  ready: "Ready",
  waiting: "Awaiting documents",
  returned: "Sent back",
  approved: "Approved",
};

const HOW_TO = [
  [
    "1 · Upload",
    "Statements of assets, annual cost reports, cash statements, fee agreements and KIDs from any bank. PDF (digital or scanned) and Excel.",
  ],
  [
    "2 · Verify",
    "Every number is extracted with its page and position. Analysts accept or correct it; missing costs stay visible as not determined.",
  ],
  [
    "3 · Compare",
    "Compare the same holdings with your price list and the custodian bank's, with switching costs and payback time, then create the client report.",
  ],
];

export default function ProspectsPage() {
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const [q, status, sort] = ["q", "status", "sort"].map((k) => params.get(k) ?? "");
  // the choice stays in the address, so Back, a reload and a shared link show the same list
  const set = (key: string, value: string) =>
    setParams(
      (p) => {
        if (value) p.set(key, value);
        else p.delete(key);
        return p;
      },
      { replace: true },
    );
  // from the phone tab bar's Scan button: pick the review, then the camera opens on its Documents page
  const scan = params.get("scan") === "1";
  const go = (p: ProspectRow) =>
    nav(scan ? `/p/${p.id}/documents?scan=1` : p.documents ? `/p/${p.id}/costs` : `/p/${p.id}/documents`);
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({ queryKey: ["prospects"], queryFn: api.prospects });
  const seed = useMutation({
    mutationFn: api.seed,
    onSuccess: (r) => {
      qc.invalidateQueries();
      nav(`/p/${r.id}/costs`);
    },
  });
  const [view, setView] = useView("reviews");
  const [open, setOpen] = useState(false);
  const [erasing, setErasing] = useState<ProspectRow | null>(null);
  const canErase = can("data.erase");
  const rows = data ? shownReviews(data, q, status, sort) : [];
  const demo = (
    <Button needs="data.write" variant="ghost" onClick={() => seed.mutate()} loading={seed.isPending}>
      <FlaskConical className="h-4 w-4" /> {t("Load synthetic demo")}
    </Button>
  );
  const th = (key: Sort, label: string, className: string) => (
    <SortHeader sort={sort} name={key} onSort={(v) => set("sort", v)} className={className}>
      {label}
    </SortHeader>
  );
  return (
    <div className="mx-auto max-w-[1440px] px-4 py-6 sm:px-8">
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-navy-900">{t("Cost reviews")}</h1>
        </div>
        <Button needs="data.write" data-tour="new-review" onClick={() => setOpen(true)}>
          <Plus className="h-4 w-4" /> {t("New prospect")}
        </Button>
      </div>
      {seed.error && <ErrorBox error={seed.error} />}
      {scan && (
        <output className="mb-3 flex items-center gap-2 rounded-[var(--radius-card)] border border-teal-700/30 bg-teal-50 px-4 py-2.5 text-[13.5px] text-ink">
          <Camera className="h-4 w-4 shrink-0 text-teal-700" aria-hidden />
          {t("Choose the cost review for this scan. The camera opens next.")}
        </output>
      )}
      {!scan && <FirmOverview />}
      {!!data?.length && (
        <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-3">
          <label className="relative w-full sm:w-64">
            <span className="sr-only">{t("Search by name or code")}</span>
            <Search
              className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-subtle"
              aria-hidden
            />
            <input
              type="search"
              className={cn(inputCls, "pl-8")}
              placeholder={t("Search by name or code")}
              value={q}
              onChange={(e) => set("q", e.target.value)}
            />
          </label>
          <StatusFilter rows={data} status={status} onChange={(v) => set("status", v)} />
          <div className="ml-auto">
            <ViewSwitch view={view} onChange={setView} />
          </div>
        </div>
      )}
      <Card>
        {isLoading ? (
          <Spinner />
        ) : error ? (
          <ErrorBox error={error} />
        ) : !data?.length ? (
          <Empty icon={<Building2 className="h-8 w-8" />} title={t("No prospects yet")}>
            {t(
              "Create a prospect and upload their statements, or load the synthetic two-bank demo to explore the workflow.",
            )}
            <div className="mt-4 flex justify-center">{demo}</div>
          </Empty>
        ) : !rows.length ? (
          <Empty title={t("No review matches")}>
            <Button variant="outline" onClick={() => setParams(scan ? { scan: "1" } : {}, { replace: true })}>
              {t("Clear search and filter")}
            </Button>
          </Empty>
        ) : view === "cards" ? (
          <ul className="divide-y divide-line sm:grid sm:grid-cols-2 sm:gap-3 sm:divide-y-0 sm:p-4 xl:grid-cols-3">
            {rows.map((p) => (
              <li key={p.id} className="relative min-w-0">
                <ReviewCard p={p} onOpen={() => go(p)} />
                {canErase && (
                  <Button
                    variant="ghost"
                    size="icon"
                    className="absolute bottom-2 right-2 max-sm:h-11 max-sm:w-11"
                    aria-label={t("Delete {code}", { code: p.code })}
                    onClick={() => setErasing(p)}
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-[13.5px]">
              <thead>
                <tr className="border-b border-line text-left text-[12.5px] font-medium text-muted">
                  {th("name", t("Prospect"), "px-5")}
                  {th("assets", t("Assets"), "text-right")}
                  {th("cost", t("Known annual cost"), "text-right")}
                  <th className="px-3 py-2.5 font-medium">{t("Evidence")}</th>
                  {th("saving", t("Saving (same holdings)"), "text-right")}
                  <th className="px-3 py-2.5 font-medium">{t("Report")}</th>
                  <th className="px-5 py-2.5" />
                </tr>
              </thead>
              <tbody>
                {rows.map((p) => (
                  <tr
                    key={p.id}
                    className="cursor-pointer border-b border-line last:border-0 hover:bg-paper/60"
                    tabIndex={0}
                    onClick={() => go(p)}
                    onKeyDown={(e) => e.key === "Enter" && go(p)}
                  >
                    <td className="px-5 py-3">
                      <div className="font-medium text-navy-900">{p.label}</div>
                      <div className="mt-0.5 flex items-center gap-2 text-[12px] text-subtle">
                        {p.code} · {t("{n} documents · domicile {code}", { n: p.documents, code: p.domicile })}
                        {p.synthetic && <Badge tone="amber">{t("Synthetic")}</Badge>}
                        {p.unassigned && <Badge tone="amber">{t("Nobody assigned")}</Badge>}
                      </div>
                    </td>
                    <td className="num px-3 py-3 text-right">{p.summary ? chf(p.summary.aum) : "–"}</td>
                    <td className="num px-3 py-3 text-right">
                      {p.summary ? (
                        <>
                          {costText(p.summary)}
                          <div className="text-[12px] text-subtle">{bps(p.summary.current_bps)}</div>
                        </>
                      ) : (
                        "–"
                      )}
                    </td>
                    <td className="px-3 py-3">
                      {!p.summary ? (
                        <Badge>{t("Awaiting documents")}</Badge>
                      ) : (
                        <VerdictBadge status={p.summary.verdict} />
                      )}
                      {p.summary && p.summary.open_requests > 0 && (
                        <div className="mt-1 text-[12px] text-subtle">
                          {tn("{n} document to ask for", "{n} documents to ask for", p.summary.open_requests)}
                        </div>
                      )}
                      {p.summary?.confidence != null && (
                        <div className="mt-1 text-[12px] text-subtle">
                          {confidenceLine(p.summary.confidence, p.summary.confidence_band)}
                        </div>
                      )}
                    </td>
                    <td className="num px-3 py-3 text-right">
                      {p.summary?.saving != null ? (
                        <>
                          <span className="text-[12px] text-subtle">
                            {Number(p.summary.saving) < 0 && `${t("costs more")} `}
                            {t(savingParts(p.summary.saving, p.summary.bound).prefix)}{" "}
                          </span>
                          <span className={Number(p.summary.saving) > 0 ? "font-medium text-teal-700" : ""}>
                            {chf(savingParts(p.summary.saving, p.summary.bound).value)}
                          </span>
                        </>
                      ) : p.summary ? (
                        <span className="text-subtle">{t("No saving is claimed")}</span>
                      ) : (
                        "–"
                      )}
                    </td>
                    <td className="px-3 py-3">
                      {p.summary?.approved ? (
                        <Badge tone="teal">{t("Approved")}</Badge>
                      ) : p.summary?.returned ? (
                        <Badge tone="amber">{t("Sent back")}</Badge>
                      ) : (
                        <Badge>{t("Draft")}</Badge>
                      )}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <div className="flex items-center justify-end gap-2">
                        {canErase && (
                          <Button
                            variant="ghost"
                            size="icon"
                            aria-label={t("Delete {code}", { code: p.code })}
                            onClick={(e) => {
                              e.stopPropagation();
                              setErasing(p);
                            }}
                            onKeyDown={(e) => e.stopPropagation()}
                          >
                            <Trash2 className="h-4 w-4" />
                          </Button>
                        )}
                        <ArrowRight className="h-4 w-4 text-subtle" />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      {erasing && <EraseDialog p={erasing} onClose={() => setErasing(null)} />}
      {data?.length === 0 ? (
        <div className="mt-6 grid gap-4 md:grid-cols-3">
          {HOW_TO.map(([h, d]) => (
            <div
              key={h}
              className="rounded-[var(--radius-card)] border border-dashed border-line-strong bg-surface/60 p-4"
            >
              <div className="text-[13px] font-semibold text-navy-900">{t(h)}</div>
              <p className="mt-1 text-[12.5px] leading-relaxed text-muted">{t(d)}</p>
            </div>
          ))}
        </div>
      ) : (
        !!data && <div className="mt-3 flex justify-end">{demo}</div>
      )}
      <NewProspectDialog open={open} onOpenChange={setOpen} />
    </div>
  );
}

/** Status chips with counts; a status nobody has is not offered. */
function StatusFilter({
  rows,
  status,
  onChange,
}: { rows: ProspectRow[]; status: string; onChange: (v: string) => void }) {
  const count = (s: Status) => rows.filter((p) => hasStatus(p, s)).length;
  const chips = [
    ["", t("All"), rows.length] as const,
    ...STATUSES.map((s) => [s, t(STATUS_LABEL[s]), count(s)] as const).filter(([s, , n]) => n > 0 || s === status),
  ];
  return (
    <fieldset className="no-scrollbar -mx-4 flex min-w-0 gap-2 overflow-x-auto px-4 max-sm:w-[calc(100%+2rem)] sm:mx-0 sm:px-0">
      <legend className="sr-only">{t("Status")}</legend>
      {chips.map(([id, label, n]) => (
        <button
          key={id}
          type="button"
          aria-pressed={status === id}
          onClick={() => onChange(id)}
          className={cn(
            "inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full border px-3 text-[13px] font-medium max-sm:h-11",
            status === id ? "border-navy-900 bg-navy-900 text-white" : "border-line-strong bg-surface text-ink",
          )}
        >
          {label} <span className={cn("num", status === id ? "text-white/80" : "text-muted")}>{n}</span>
        </button>
      ))}
    </fieldset>
  );
}

/** Column title that sorts: names from A, amounts from the largest; a second click turns it round. */
function SortHeader({
  sort,
  name,
  onSort,
  className,
  children,
}: { sort: string; name: Sort; onSort: (v: string) => void; className: string; children: ReactNode }) {
  const [up, down] = [name, `-${name}`];
  const first = name === "name" ? up : down;
  const Arrow = sort === up ? ArrowUp : ArrowDown;
  return (
    <th
      className={cn("px-3 py-2.5 font-medium", className)}
      aria-sort={sort === up ? "ascending" : sort === down ? "descending" : "none"}
    >
      <button
        type="button"
        className={cn(
          "inline-flex min-h-6 items-center gap-1 whitespace-nowrap hover:text-ink",
          (sort === up || sort === down) && "text-ink",
        )}
        onClick={() => onSort(sort === first ? (first === up ? down : up) : first)}
      >
        {children}
        <Arrow className={cn("h-3.5 w-3.5", sort !== up && sort !== down && "opacity-30")} aria-hidden />
      </button>
    </th>
  );
}

/** The known cost, or "Not determined": a zero that is only missing data is never shown as CHF 0. */
function costText(s: NonNullable<ProspectRow["summary"]>): string {
  const cost = knownCost(s.current_known, s.complete);
  return cost === null ? t("Not determined") : chf(cost);
}

function ReviewCard({ p, onOpen }: { p: ProspectRow; onOpen: () => void }) {
  const s = p.summary;
  return (
    <button
      type="button"
      onClick={onOpen}
      className="flex h-full w-full flex-col gap-3 p-4 text-left hover:bg-paper sm:rounded-[var(--radius-card)] sm:border sm:border-line"
    >
      <span className="flex w-full items-start justify-between gap-2">
        <span className="min-w-0">
          <span className="block break-words text-[14px] font-medium text-navy-900">{p.label}</span>
          <span className="block text-[12.5px] text-muted">{tn("{n} document", "{n} documents", p.documents)}</span>
        </span>
        {s ? <VerdictBadge status={s.verdict} /> : <Badge>{t("Awaiting documents")}</Badge>}
      </span>
      {s && (
        <span className="mt-auto block">
          <span className="block text-[12.5px] text-muted">{t("Known annual cost")}</span>
          <span className="num block text-[18px] font-semibold text-navy-900">{costText(s)}</span>
          <span className="num block text-[12.5px] text-muted">
            {t("Assets")} {chf(s.aum)}
          </span>
          {s.saving != null && (
            <span className="num block text-[12.5px] text-muted first-letter:uppercase">
              {Number(s.saving) < 0 ? t("costs more") : `${t("Saving")}:`}
              {t(savingParts(s.saving, s.bound).prefix)}{" "}
              <span className={cn("font-medium", Number(s.saving) > 0 ? "text-teal-700" : "text-ink")}>
                {chf(savingParts(s.saving, s.bound).value)}
              </span>
            </span>
          )}
        </span>
      )}
      {(p.synthetic || p.unassigned || s?.returned) && (
        <span className="flex flex-wrap gap-2">
          {s?.returned && <Badge tone="amber">{t("Sent back")}</Badge>}
          {p.synthetic && <Badge tone="amber">{t("Synthetic")}</Badge>}
          {p.unassigned && <Badge tone="amber">{t("Nobody assigned")}</Badge>}
        </span>
      )}
    </button>
  );
}

function NewProspectDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const nav = useNavigate();
  const qc = useQueryClient();
  const [code, setCode] = useState("");
  const [label, setLabel] = useState("");
  const [domicile, setDomicile] = useState("CH");
  const m = useMutation({
    mutationFn: () => api.createProspect({ code, label, domicile }),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ["prospects"] });
      onOpenChange(false);
      nav(`/p/${r.id}/documents`);
    },
  });
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={t("New prospect")}
      description={t("Use a pseudonymous code. Names and account numbers are not needed for the cost review.")}
    >
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          m.mutate();
        }}
      >
        <Field label={t("Prospect code")} hint={t("e.g. P-1043. Must be unique.")}>
          <input className={inputCls} value={code} onChange={(e) => setCode(e.target.value)} required maxLength={64} />
        </Field>
        <Field label={t("Display name")} hint={t("Pseudonym or initials only.")}>
          <input
            className={inputCls}
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            required
            maxLength={200}
          />
        </Field>
        <Field label={t("Client tax domicile")} hint={t("Decides whether Swiss VAT applies to proposed fees.")}>
          <select className={inputCls} value={domicile} onChange={(e) => setDomicile(e.target.value)}>
            <option value="CH">{t("Switzerland (CH)")}</option>
            <option value="IT">{t("Italy (IT)")}</option>
            <option value="DE">{t("Germany (DE)")}</option>
            <option value="FR">{t("France (FR)")}</option>
            <option value="GB">{t("United Kingdom (GB)")}</option>
            <option value="US">{t("United States (US)")}</option>
          </select>
        </Field>
        {m.error && <ErrorBox error={m.error} />}
        <DialogActions>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t("Cancel")}
          </Button>
          <Button type="submit" loading={m.isPending}>
            <Upload className="h-4 w-4" /> {t("Create and upload documents")}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

/** Erasure on request (SC-11.11): seniors only, typed code to confirm, cannot be undone. */
function EraseDialog({ p, onClose }: { p: ProspectRow; onClose: () => void }) {
  const qc = useQueryClient();
  const [confirm, setConfirm] = useState("");
  const [reason, setReason] = useState<Reason>("prospect_request");
  const [contact, setContact] = useState(true);
  const m = useMutation({
    mutationFn: () => api.eraseProspect(p.id, confirm, reason, contact),
    onSuccess: () => {
      qc.invalidateQueries();
      onClose();
    },
  });
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={t("Delete {code}", { code: p.code })}
      description={t(
        "Deletes the cost review, every document and extracted figure, reviews, proposals and reports. Only a note that a deletion happened is kept. This cannot be undone. Backups expire on their own schedule.",
      )}
    >
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          m.mutate();
        }}
      >
        <ReasonField value={reason} onChange={setReason} />
        <label className="flex items-center gap-2 text-[13px]">
          <input type="checkbox" checked={contact} onChange={(e) => setContact(e.target.checked)} />
          {t("Also delete the linked contact in Clients & pipeline")}
        </label>
        <Field label={t("Type {code} to confirm", { code: p.code })}>
          <input className={inputCls} value={confirm} onChange={(e) => setConfirm(e.target.value)} required />
        </Field>
        {m.error && <ErrorBox error={m.error} />}
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" onClick={onClose}>
            {t("Cancel")}
          </Button>
          <Button type="submit" variant="danger" loading={m.isPending} disabled={confirm !== p.code}>
            <Trash2 className="h-4 w-4" /> {t("Delete for good")}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
