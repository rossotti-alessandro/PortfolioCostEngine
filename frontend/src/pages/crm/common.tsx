import { Badge, Button, Dialog, DialogActions, ErrorBox, Field, inputCls } from "@/components/ui";
import { cn } from "@/lib/format";
import { t } from "@/lib/i18n";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BarChart3, FolderOpen, KanbanSquare, List, Plus, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { type ContactInput, STAGE_TONE, type StageId, crm } from "./api";

export const useMeta = () =>
  useQuery({ queryKey: ["crm", "meta"], queryFn: crm.meta, staleTime: Number.POSITIVE_INFINITY });

export function StageBadge({ stage, label }: { stage: StageId; label: string }) {
  return <Badge tone={STAGE_TONE[stage]}>{label}</Badge>;
}

export function SyntheticBanner() {
  return (
    <div className="border-b border-amber-700/20 bg-amber-50 px-4 py-1 text-center text-[12.5px] text-amber-700">
      {t("SYNTHETIC demo data. Contacts, banks and amounts are invented.")}
    </div>
  );
}

const tabCls = ({ isActive }: { isActive: boolean }) =>
  cn(
    "inline-flex min-h-9 shrink-0 items-center justify-center gap-1.5 border-b-2 pointer-coarse:min-h-11 pointer-coarse:min-w-11 px-1 pb-1.5 text-[13.5px] font-medium",
    isActive ? "border-navy-900 text-navy-900" : "border-transparent text-muted hover:text-ink",
  );

/** Four views of the same clients. */
const VIEWS = [
  ["/crm", "Board", KanbanSquare],
  ["/crm/list", "List", List],
  ["/prospects", "Cost reviews", FolderOpen],
  ["/crm/funnel", "Funnel", BarChart3],
] as const;

/** Header shared by the client pages: title, views of the same clients, and the one primary action. */
export function CrmHeader({ synthetic }: { synthetic?: boolean }) {
  return (
    <>
      {synthetic && <SyntheticBanner />}
      <div className="border-b border-line bg-surface">
        <div className="mx-auto max-w-[1440px] px-4 pt-5 sm:px-8">
          <div className="flex items-center justify-between gap-3">
            <h1 className="text-xl font-semibold text-navy-900">{t("Clients")}</h1>
            <NewClientButton />
          </div>
          <nav
            data-tour="clients"
            aria-label={t("Client views")}
            className="no-scrollbar -mx-4 mt-2 flex gap-5 overflow-x-auto px-4 sm:mx-0 sm:px-0"
          >
            {VIEWS.map(([to, label, Icon]) => (
              <NavLink key={to} to={to} end className={tabCls}>
                <Icon className="h-4 w-4 max-sm:hidden" aria-hidden /> {t(label)}
              </NavLink>
            ))}
          </nav>
        </div>
      </div>
    </>
  );
}

function NewClientButton() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button needs="data.write" data-tour="new-review" onClick={() => setOpen(true)}>
        <Plus className="h-4 w-4" /> {t("New client")}
      </Button>
      {open && <NewClientDialog onClose={() => setOpen(false)} />}
    </>
  );
}

/** The one form for a new client: a name and a domicile, then straight to the documents (SC-8.64). */
function NewClientDialog({ onClose }: { onClose: () => void }) {
  const nav = useNavigate();
  const qc = useQueryClient();
  const { data: meta } = useMeta();
  const [f, setF] = useState<ContactInput>({ name: "", kind: "family", source: "referral", domicile: "CH" });
  const [banks, setBanks] = useState("");
  const set = (k: keyof ContactInput) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const made = useRef<number | null>(null); // a retry after a failed second call must not add the client twice
  const m = useMutation({
    mutationFn: async (upload: boolean) => {
      made.current ??= (
        await crm.create({
          ...f,
          stage: upload ? "documents_received" : "lead",
          estimated_aum: f.estimated_aum ? f.estimated_aum.replace(/['\s,]/g, "") : null,
          current_banks: banks
            .split(",")
            .map((b) => b.trim())
            .filter(Boolean),
        })
      ).id;
      if (!upload) return `/crm/c/${made.current}`;
      const c = await crm.costReview(made.current);
      return `/p/${c.prospect?.id}/documents`;
    },
    onSuccess: (to) => {
      qc.invalidateQueries({ queryKey: ["crm"] });
      qc.invalidateQueries({ queryKey: ["prospects"] });
      onClose();
      nav(to);
    },
  });
  const busy = (upload: boolean) => m.isPending && m.variables === upload;
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={t("New client")}>
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          m.mutate(true);
        }}
      >
        <Field label={t("Name")} hint={t("Initials or a code are enough.")}>
          <input className={inputCls} value={f.name} onChange={set("name")} required maxLength={200} />
        </Field>
        <Field label={t("Client tax domicile")} hint={t("Decides whether Swiss VAT applies to proposed fees.")}>
          <select className={inputCls} value={f.domicile} onChange={set("domicile")}>
            <option value="CH">{t("Switzerland (CH)")}</option>
            <option value="IT">{t("Italy (IT)")}</option>
            <option value="DE">{t("Germany (DE)")}</option>
            <option value="FR">{t("France (FR)")}</option>
            <option value="GB">{t("United Kingdom (GB)")}</option>
            <option value="US">{t("United States (US)")}</option>
          </select>
        </Field>
        <details>
          <summary className="cursor-pointer py-1 text-[13px] font-medium text-teal-700">
            {t("More details (optional)")}
          </summary>
          <div className="mt-2 grid gap-3 sm:grid-cols-2">
            <Field label={t("Type")}>
              <select className={inputCls} value={f.kind} onChange={set("kind")}>
                {meta?.kinds.map((k) => (
                  <option key={k.id} value={k.id}>
                    {t(k.label)}
                  </option>
                ))}
              </select>
            </Field>
            <Field label={t("Source")}>
              <select className={inputCls} value={f.source} onChange={set("source")}>
                {meta?.sources.map((k) => (
                  <option key={k.id} value={k.id}>
                    {t(k.label)}
                  </option>
                ))}
              </select>
            </Field>
            <Field
              label={t("Estimated assets (CHF)")}
              hint={t("Leave empty if you do not know it. It is not counted as zero.")}
            >
              <input
                className={inputCls}
                inputMode="decimal"
                value={f.estimated_aum ?? ""}
                onChange={set("estimated_aum")}
              />
            </Field>
            <Field label={t("Current banks")} hint={t("Comma separated.")}>
              <input className={inputCls} value={banks} onChange={(e) => setBanks(e.target.value)} />
            </Field>
            <Field label={t("Email")}>
              <input className={inputCls} type="email" value={f.email ?? ""} onChange={set("email")} />
            </Field>
          </div>
        </details>
        {m.error && <ErrorBox error={m.error} />}
        <DialogActions>
          <Button
            variant="outline"
            loading={busy(false)}
            disabled={m.isPending}
            onClick={(e) => e.currentTarget.form?.reportValidity() && m.mutate(false)}
          >
            {t("Save without documents")}
          </Button>
          <Button type="submit" loading={busy(true)} disabled={m.isPending}>
            <Upload className="h-4 w-4" /> {t("Add documents")}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

/** Move a contact; asks for a reason when it is lost. Used on the board and the contact page. */
export function MoveDialog({ contactId, to, onClose }: { contactId: number; to: StageId | null; onClose: () => void }) {
  const qc = useQueryClient();
  const { data: meta } = useMeta();
  const [note, setNote] = useState("");
  const [reason, setReason] = useState("");
  const m = useMutation({
    mutationFn: () => crm.move(contactId, { to_stage: to as StageId, note, lost_reason: reason || undefined }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["crm"] });
      setNote("");
      setReason("");
      onClose();
    },
  });
  const label = meta?.stages.find((s) => s.id === to)?.label ?? to ?? "";
  // The same words as the button that opened the dialog.
  const title =
    to === "lost" ? t("Mark as lost") : to === "won" ? t("Mark as won") : t("Move to {stage}", { stage: t(label) });
  return (
    <Dialog open={to !== null} onOpenChange={(o) => !o && onClose()} title={title}>
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          m.mutate();
        }}
      >
        {to === "lost" && (
          <Field label={t("Why was it lost?")}>
            <select className={inputCls} value={reason} onChange={(e) => setReason(e.target.value)} required>
              <option value="">{t("Choose a reason")}</option>
              {meta?.lost_reasons.map((r) => (
                <option key={r.id} value={r.id}>
                  {t(r.label)}
                </option>
              ))}
            </select>
          </Field>
        )}
        <Field label={t("Note (optional)")}>
          <textarea
            className={cn(inputCls, "h-20 py-2")}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            maxLength={1000}
          />
        </Field>
        {m.error && <ErrorBox error={m.error} />}
        <DialogActions>
          <Button variant="outline" onClick={onClose}>
            {t("Cancel")}
          </Button>
          <Button type="submit" variant={to === "lost" ? "danger" : "primary"} loading={m.isPending}>
            {title}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
