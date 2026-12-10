import { Button, Card, ErrorBox, Field, Spinner, inputCls } from "@/components/ui";
import { firmSettings, settingsRole } from "@/lib/api";
import { cn } from "@/lib/format";
import { t } from "@/lib/i18n";
import type { FirmSettings } from "@/lib/types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

const POLICIES: { key: FirmSettings["review_policy"]; label: string; help: string }[] = [
  {
    key: "strict",
    label: "Strict",
    help: "A person confirms every figure in the cost before the result is ready. Recommended for the pilot.",
  },
  {
    key: "balanced",
    label: "Balanced",
    help: "Ready once every important point is cleared: flagged readings, large unchecked figures, unusual rates and fees found but not used.",
  },
  {
    key: "light",
    label: "Light",
    help: "Ready once the most serious points are cleared: uncertain readings and failed checks.",
  },
];

/** Firm settings (SC-11.17): how strict FeeLens is before a result counts as ready. */
export default function SettingsPage() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["settings"], queryFn: firmSettings.get });
  const [draft, setDraft] = useState<FirmSettings | null>(null);
  useEffect(() => {
    if (q.data) setDraft(q.data);
  }, [q.data]);
  const save = useMutation({
    mutationFn: firmSettings.save,
    onSuccess: (d) => {
      qc.setQueryData(["settings"], d);
      qc.invalidateQueries({ queryKey: ["analysis"] });
      qc.invalidateQueries({ queryKey: ["prospects"] });
    },
  });
  const canEdit = !!settingsRole();
  const changed = !!draft && !!q.data && JSON.stringify(draft) !== JSON.stringify(q.data);
  const limit = draft?.review_above_chf ?? "";
  const limitOk = limit === "" || /^\d+(\.\d{1,2})?$/.test(limit);

  return (
    <div className="mx-auto max-w-[860px] px-4 py-6 sm:px-8">
      <h1 className="text-xl font-semibold text-navy-900">{t("Settings")}</h1>
      <p className="mt-1 max-w-2xl text-[13.5px] text-muted">
        {t(
          "How strict FeeLens is before a cost review counts as ready. Applies to every review of your firm. Every change is in the activity log.",
        )}
      </p>
      <div className="mt-5 space-y-4">
        {q.isLoading || !draft ? (
          q.error ? (
            <ErrorBox error={q.error} />
          ) : (
            <Spinner />
          )
        ) : (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              if (draft && limitOk) save.mutate({ ...draft, review_above_chf: limit === "" ? null : limit });
            }}
          >
            <Card className="px-5 py-4">
              <fieldset disabled={!canEdit}>
                <legend className="text-[14px] font-semibold text-navy-900">{t("Review policy")}</legend>
                <p className="mt-0.5 text-[13px] text-muted">
                  {t("Which open points keep a result from being ready. Nothing is ever counted as zero.")}
                </p>
                <div className="mt-3 space-y-2">
                  {POLICIES.map((p) => (
                    <label
                      key={p.key}
                      className={cn(
                        "flex cursor-pointer gap-3 rounded-[var(--radius-control)] border px-3 py-2.5",
                        draft.review_policy === p.key ? "border-teal-600 bg-teal-50" : "border-line",
                      )}
                    >
                      <input
                        type="radio"
                        name="policy"
                        className="mt-1 accent-teal-600"
                        checked={draft.review_policy === p.key}
                        onChange={() => setDraft({ ...draft, review_policy: p.key })}
                      />
                      <span>
                        <span className="block text-[13.5px] font-medium text-navy-900">
                          {t(p.label)}
                          {p.key === "balanced" && <span className="font-normal text-subtle"> · {t("default")}</span>}
                        </span>
                        <span className="block text-[12.5px] text-muted">{t(p.help)}</span>
                      </span>
                    </label>
                  ))}
                </div>
              </fieldset>
            </Card>
            <Card className="space-y-4 px-5 py-4">
              <fieldset disabled={!canEdit} className="max-w-xs">
                <Field
                  label={t("A person confirms every figure above (CHF)")}
                  hint={limitOk ? t("Leave empty to switch off.") : t("Enter an amount like 5000 or 5000.50.")}
                >
                  <input
                    className={cn(inputCls, !limitOk && "border-red-700")}
                    inputMode="decimal"
                    value={limit}
                    placeholder={t("off")}
                    onChange={(e) => setDraft({ ...draft, review_above_chf: e.target.value.trim() })}
                  />
                </Field>
              </fieldset>
              <fieldset disabled={!canEdit}>
                <label className="flex cursor-pointer items-start gap-3">
                  <input
                    type="checkbox"
                    className="mt-1 accent-teal-600"
                    checked={draft.possible_costs}
                    onChange={(e) => setDraft({ ...draft, possible_costs: e.target.checked })}
                  />
                  <span>
                    <span className="block text-[13.5px] font-medium text-navy-900">
                      {t("Show possible further fees")}
                    </span>
                    <span className="block text-[12.5px] text-muted">
                      {t(
                        "Fees read with high confidence but not yet checked appear as a range beside the total, never in it.",
                      )}
                    </span>
                  </span>
                </label>
              </fieldset>
              <fieldset disabled={!canEdit}>
                <label className="flex cursor-pointer items-start gap-3">
                  <input
                    type="checkbox"
                    className="mt-1 accent-teal-600"
                    checked={draft.four_eyes}
                    onChange={(e) => setDraft({ ...draft, four_eyes: e.target.checked })}
                  />
                  <span>
                    <span className="block text-[13.5px] font-medium text-navy-900">{t("Four-eyes approval")}</span>
                    <span className="block text-[12.5px] text-muted">
                      {t("Whoever uploaded documents or corrected values cannot approve that client report.")}
                    </span>
                  </span>
                </label>
              </fieldset>
            </Card>
            {save.error && <ErrorBox error={save.error} />}
            {canEdit ? (
              <div className="flex items-center gap-3">
                <Button type="submit" disabled={!changed || !limitOk} loading={save.isPending}>
                  {t("Save settings")}
                </Button>
                {save.isSuccess && !changed && <span className="text-[13px] text-teal-700">{t("Saved")}</span>}
              </div>
            ) : (
              <p className="text-[13px] text-muted">{t("Only a senior reviewer or an admin can change these.")}</p>
            )}
          </form>
        )}
      </div>
    </div>
  );
}
