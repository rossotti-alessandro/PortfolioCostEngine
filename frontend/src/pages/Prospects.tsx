import { VerdictBadge, confidenceLine } from "@/components/Scorecard";
import {
  Badge,
  Button,
  Card,
  Dialog,
  Empty,
  ErrorBox,
  Field,
  Spinner,
  ViewSwitch,
  inputCls,
  useView,
} from "@/components/ui";
import { api, getRole } from "@/lib/api";
import { bps, chf, savingParts } from "@/lib/format";
import { t, tn } from "@/lib/i18n";
import type { ProspectRow } from "@/lib/types";
import { FirmOverview } from "@/pages/FirmStats";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Building2, Camera, FlaskConical, Plus, Trash2, Upload } from "lucide-react";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

export default function ProspectsPage() {
  const nav = useNavigate();
  // from the phone tab bar's Scan button: pick the review, then the camera opens on its Documents page
  const scan = useSearchParams()[0].get("scan") === "1";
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
  const canErase = getRole() === "senior";
  return (
    <div className="mx-auto max-w-[1440px] px-4 py-6 sm:px-8">
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-navy-900">{t("Cost reviews")}</h1>
          <p className="mt-1 max-w-2xl text-[13.5px] text-muted">
            {t(
              "Upload a prospect's bank and product documents to see what their portfolio really costs today, with every number traced to its source, and how a proposal compares.",
            )}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => seed.mutate()} loading={seed.isPending}>
            <FlaskConical className="h-4 w-4" /> {t("Load synthetic demo")}
          </Button>
          <Button onClick={() => setOpen(true)}>
            <Plus className="h-4 w-4" /> {t("New prospect")}
          </Button>
        </div>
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
        <div className="mb-3 hidden justify-end sm:flex">
          <ViewSwitch view={view} onChange={setView} />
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
            <div className="mt-4 flex justify-center gap-2">
              <Button variant="accent" onClick={() => seed.mutate()} loading={seed.isPending}>
                <FlaskConical className="h-4 w-4" /> {t("Load synthetic demo")}
              </Button>
            </div>
          </Empty>
        ) : view === "cards" ? (
          <ul className="grid gap-3 p-4 sm:grid-cols-2 xl:grid-cols-3">
            {data.map((p) => (
              <li key={p.id} className="relative min-w-0">
                <ReviewCard p={p} onOpen={() => go(p)} />
                {canErase && (
                  <Button
                    variant="ghost"
                    size="icon"
                    className="absolute bottom-2 right-2 max-sm:h-11 max-sm:w-11"
                    aria-label={t("Erase {code}", { code: p.code })}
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
                  <th className="px-5 py-2.5 font-medium">{t("Prospect")}</th>
                  <th className="hidden px-3 py-2.5 text-right font-medium sm:table-cell">{t("Assets")}</th>
                  <th className="px-3 py-2.5 text-right font-medium">{t("Known annual cost")}</th>
                  <th className="hidden px-3 py-2.5 font-medium sm:table-cell">{t("Evidence")}</th>
                  <th className="hidden px-3 py-2.5 text-right font-medium sm:table-cell">
                    {t("Saving (same holdings)")}
                  </th>
                  <th className="hidden px-3 py-2.5 font-medium sm:table-cell">{t("Report")}</th>
                  <th className="px-5 py-2.5" />
                </tr>
              </thead>
              <tbody>
                {data.map((p) => (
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
                      </div>
                      {/* phone: the secondary columns are hidden, assets move under the name */}
                      {p.summary && (
                        <div className="num mt-0.5 text-[12px] text-muted sm:hidden">
                          {t("Assets")} {chf(p.summary.aum)}
                        </div>
                      )}
                    </td>
                    <td className="num hidden px-3 py-3 text-right sm:table-cell">
                      {p.summary ? chf(p.summary.aum) : "–"}
                    </td>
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
                    <td className="hidden px-3 py-3 sm:table-cell">
                      {!p.summary ? (
                        <Badge>{t("Awaiting documents")}</Badge>
                      ) : (
                        <VerdictBadge status={p.summary.verdict} />
                      )}
                      {p.summary && p.summary.open_requests > 0 && (
                        <div className="mt-1 text-[12px] text-subtle">
                          {tn("{n} document requested", "{n} documents requested", p.summary.open_requests)}
                        </div>
                      )}
                      {p.summary?.confidence != null && (
                        <div className="mt-1 text-[12px] text-subtle">
                          {confidenceLine(p.summary.confidence, p.summary.confidence_band)}
                        </div>
                      )}
                    </td>
                    <td className="num hidden px-3 py-3 text-right sm:table-cell">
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
                    <td className="hidden px-3 py-3 sm:table-cell">
                      {p.summary?.approved ? <Badge tone="teal">{t("Approved")}</Badge> : <Badge>{t("Draft")}</Badge>}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <div className="flex items-center justify-end gap-2">
                        {canErase && (
                          <Button
                            variant="ghost"
                            size="icon"
                            aria-label={t("Erase {code}", { code: p.code })}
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
      <div className="mt-6 grid gap-4 md:grid-cols-3">
        {[
          [
            "1 · Upload",
            "Statements of assets, annual cost reports, cash statements, fee agreements and KIDs from any bank. PDF (digital or scanned) and Excel.",
          ],
          [
            "2 · Verify",
            "Every number is extracted with its page and position. Analysts accept or correct it; missing costs stay visible as unknown.",
          ],
          [
            "3 · Compare",
            "Same-holdings comparison against your fee and custodian schedule, switching costs and payback, then a client-ready report.",
          ],
        ].map(([h, d]) => (
          <div
            key={h}
            className="rounded-[var(--radius-card)] border border-dashed border-line-strong bg-surface/60 p-4"
          >
            <div className="text-[13px] font-semibold text-navy-900">{t(h)}</div>
            <p className="mt-1 text-[12.5px] leading-relaxed text-muted">{t(d)}</p>
          </div>
        ))}
      </div>
      <NewProspectDialog open={open} onOpenChange={setOpen} />
    </div>
  );
}

/** The known cost, or "Not determined": a zero that is only missing data is never shown as CHF 0. */
function costText(s: NonNullable<ProspectRow["summary"]>): string {
  return Number(s.current_known) === 0 && !s.complete ? t("Not determined") : chf(s.current_known);
}

function ReviewCard({ p, onOpen }: { p: ProspectRow; onOpen: () => void }) {
  const s = p.summary;
  return (
    <button
      type="button"
      onClick={onOpen}
      className="flex h-full w-full flex-col gap-3 rounded-[var(--radius-card)] border border-line p-4 text-left hover:bg-paper"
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
        </span>
      )}
      {p.synthetic && (
        <Badge tone="amber" className="self-start">
          {t("Synthetic")}
        </Badge>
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
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t("Cancel")}
          </Button>
          <Button type="submit" loading={m.isPending}>
            <Upload className="h-4 w-4" /> {t("Create and upload documents")}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

const REASONS = [
  ["prospect_request", "The prospect asked for deletion"],
  ["no_mandate", "No mandate followed"],
  ["retention_expired", "Retention period ended"],
  ["uploaded_by_mistake", "Uploaded by mistake"],
] as const;

/** Erasure on request (SC-11.11): seniors only, typed code to confirm, cannot be undone. */
function EraseDialog({ p, onClose }: { p: ProspectRow; onClose: () => void }) {
  const qc = useQueryClient();
  const [confirm, setConfirm] = useState("");
  const [reason, setReason] = useState<(typeof REASONS)[number][0]>("prospect_request");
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
      title={t("Erase {code}", { code: p.code })}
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
        <Field label={t("Reason")}>
          <select
            className={inputCls}
            value={reason}
            onChange={(e) => setReason(e.target.value as (typeof REASONS)[number][0])}
          >
            {REASONS.map(([k, label]) => (
              <option key={k} value={k}>
                {t(label)}
              </option>
            ))}
          </select>
        </Field>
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
            <Trash2 className="h-4 w-4" /> {t("Erase")}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
