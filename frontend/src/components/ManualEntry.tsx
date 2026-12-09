import { Button, Dialog, ErrorBox, Field, inputCls } from "@/components/ui";
import { api } from "@/lib/api";
import { cn } from "@/lib/format";
import { t } from "@/lib/i18n";
import type { ManualEntryIn } from "@/lib/types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

const EMPTY: ManualEntryIn = {
  kind: "position",
  institution: "",
  label: "",
  amount: "",
  currency: "CHF",
  isin: "",
  fee_code: "",
  source: "",
};
const AMOUNT = /^\d+(\.\d{1,2})?$/;

/** Type a missing position or annual cost, with where it comes from (SC-8.34). Counted as estimated. */
export function ManualEntryDialog({
  pid,
  open,
  onOpenChange,
}: { pid: number; open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState<ManualEntryIn>(EMPTY);
  const tax = useQuery({ queryKey: ["taxonomy"], queryFn: api.taxonomy, staleTime: Number.POSITIVE_INFINITY });
  const amount = f.amount.replace(/['\s]/g, "");
  const fee = f.kind === "fee";
  const ok =
    f.institution.trim() &&
    (fee ? f.fee_code : f.label.trim()) &&
    AMOUNT.test(amount) &&
    Number(amount) > 0 &&
    f.source.trim().length >= 3;
  const save = useMutation({
    mutationFn: () =>
      api.addManual(pid, {
        ...f,
        amount,
        label: fee ? (tax.data?.fee_labels[f.fee_code ?? ""] ?? f.fee_code ?? "") : f.label,
        isin: !fee && f.isin?.trim() ? f.isin.trim().toUpperCase() : null,
        fee_code: fee ? f.fee_code : null,
      }),
    onSuccess: () => {
      qc.invalidateQueries();
      setF(EMPTY);
      onOpenChange(false);
    },
  });
  const set = (k: keyof ManualEntryIn) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={t("Add a figure by hand")}
      description={t(
        "For a figure the prospect gave you without a document, or one the reader missed. It counts as estimated, never as charged. A document for the same bank and cost replaces it.",
      )}
    >
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (ok) save.mutate();
        }}
      >
        <div className="flex gap-1 rounded-[var(--radius-control)] bg-paper p-1">
          {(["position", "fee"] as const).map((k) => (
            <button
              key={k}
              type="button"
              aria-pressed={f.kind === k}
              onClick={() => setF({ ...f, kind: k })}
              className={cn(
                "flex-1 rounded-[var(--radius-control)] px-3 py-1.5 text-[13px] font-medium",
                f.kind === k ? "bg-surface text-navy-900 shadow-sm" : "text-muted",
              )}
            >
              {k === "position" ? t("A position or the portfolio value") : t("An annual cost")}
            </button>
          ))}
        </div>
        <Field label={t("Bank")}>
          <input className={inputCls} value={f.institution} onChange={set("institution")} maxLength={120} />
        </Field>
        {fee ? (
          <Field label={t("Cost type")}>
            <select className={inputCls} value={f.fee_code ?? ""} onChange={set("fee_code")}>
              <option value="">{t("Choose…")}</option>
              {Object.entries(tax.data?.fee_labels ?? {})
                .sort((a, b) => a[1].localeCompare(b[1]))
                .map(([code, label]) => (
                  <option key={code} value={code}>
                    {label}
                  </option>
                ))}
            </select>
          </Field>
        ) : (
          <>
            <Field label={t("Name")} hint={t("A single position, or the whole portfolio if that is all you have.")}>
              <input className={inputCls} value={f.label} onChange={set("label")} maxLength={200} />
            </Field>
            <Field label={t("ISIN (optional)")}>
              <input className={inputCls} value={f.isin ?? ""} onChange={set("isin")} maxLength={12} />
            </Field>
          </>
        )}
        <div className="grid grid-cols-[1fr_96px] gap-3">
          <Field label={fee ? t("Annual amount") : t("Value")}>
            <input className={inputCls} inputMode="decimal" value={f.amount} onChange={set("amount")} />
          </Field>
          <Field label={t("Currency")}>
            <input
              className={inputCls}
              value={f.currency}
              maxLength={3}
              onChange={(e) => setF({ ...f, currency: e.target.value.toUpperCase() })}
            />
          </Field>
        </div>
        <Field
          label={t("Where does this figure come from?")}
          hint={t("Required. Shown with the figure wherever it is used.")}
        >
          <textarea className={cn(inputCls, "h-16 py-2")} value={f.source} onChange={set("source")} maxLength={500} />
        </Field>
        {save.error && <ErrorBox error={save.error} />}
        <div className="flex justify-end gap-2 pt-1">
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            {t("Cancel")}
          </Button>
          <Button type="submit" disabled={!ok} loading={save.isPending}>
            {t("Add figure")}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
