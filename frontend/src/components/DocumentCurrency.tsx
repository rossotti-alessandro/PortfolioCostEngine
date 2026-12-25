import { api, can } from "@/lib/api";
import { t } from "@/lib/i18n";
import type { DocumentRow } from "@/lib/types";
/**
 * The currency of a document that does not print one (SC-5.82). Its amounts are in no total until a person
 * chooses; a currency that was read is never changed.
 */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";

export const CURRENCIES = ["CHF", "EUR", "USD", "GBP", "CAD", "AUD", "JPY", "NZD", "SEK", "NOK", "DKK", "SGD", "HKD"];

export function DocumentCurrency({ d }: { d: DocumentRow }) {
  const qc = useQueryClient();
  const save = useMutation({
    mutationFn: (currency: string) => api.setDocumentCurrency(d.id, currency),
    onSuccess: () => qc.invalidateQueries(),
  });
  if (!d.without_currency) return null;
  const alone = d.profile.currency_chosen; // the rows left print another currency than the one chosen
  return (
    <div className="mb-3 ml-6 mt-2 flex flex-wrap items-center gap-2 text-[12.5px] text-amber-700">
      <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden />
      <label htmlFor={`currency-${d.id}`}>
        {alone
          ? t("{n} amounts may be in another currency and are in no total. Check them one by one.", {
              n: d.without_currency,
            })
          : t("The currency of {n} amounts is not known, so they are in no total. Which currency is it?", {
              n: d.without_currency,
            })}
      </label>
      {!alone && (
        <select
          id={`currency-${d.id}`}
          className="h-8 rounded-[var(--radius-control)] border border-line-strong bg-surface px-2 text-ink"
          value=""
          disabled={!can("data.write") || save.isPending}
          onChange={(e) => save.mutate(e.target.value)}
        >
          <option value="" disabled>
            {t("Choose…")}
          </option>
          {CURRENCIES.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      )}
      {save.error && <span className="text-red-700">{String((save.error as Error).message)}</span>}
    </div>
  );
}
