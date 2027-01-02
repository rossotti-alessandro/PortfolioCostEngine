/** The first open job of a cost review (SC-8.63): one answer for the review header and the client record. */
import { t, tn } from "@/lib/i18n";
import type { Analysis } from "@/lib/types";

export type Step = "documents" | "review" | "costs" | "compare" | "report";

export function nextStep(
  a: Pick<Analysis, "documents" | "holdings" | "check_plan" | "requests" | "approval">,
  o: { examples: boolean; canApprove: boolean },
): { step: Step; label: string } {
  if (!a.documents.length) return { step: "documents", label: t("Upload documents") };
  if (!a.holdings.length)
    return {
      step: "documents",
      label: a.documents.some((d) => d.doc_type === "portfolio_statement")
        ? t("Check the documents")
        : t("Add a statement of assets"),
    };
  const check = a.check_plan.to_check.length;
  if (check) return { step: "review", label: tn("Check {n} figure", "Check {n} figures", check) };
  const ask = a.requests.filter((r) => r.status === "open").length;
  if (ask) return { step: "costs", label: tn("Ask for {n} document", "Ask for {n} documents", ask) };
  if (o.examples) return { step: "compare", label: t("Enter your figures") };
  if (a.approval?.valid) return { step: "report", label: t("Download the report") };
  return { step: "report", label: o.canApprove ? t("Approve the report") : t("Open the report") };
}
