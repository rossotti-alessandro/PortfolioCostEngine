import { t, tm, tn } from "@/lib/i18n";
import type { Atom } from "@/lib/types";
import { FileText } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { ManualEntryDialog } from "./ManualEntry";
import { Button, Card, Empty } from "./ui";

/**
 * No holdings valued yet, so there is nothing to put costs in proportion to and no total is shown at all.
 * Either no statement of assets was uploaded, or its positions could not be valued in CHF (a currency
 * without a rate on the documents, say): the second case points to the checks instead of asking for
 * a statement that is already there.
 */
export function NotStarted({ pid, docs }: { pid: number; docs: { doc_type: string }[] }) {
  const [hand, setHand] = useState(false);
  const statements = docs.filter((d) => d.doc_type === "portfolio_statement").length;
  return (
    <Card>
      <Empty icon={<FileText className="h-8 w-8" />} title={t("Costs are not calculated yet")}>
        <p className="mx-auto max-w-[520px]">
          {statements
            ? t(
                statements === 1
                  ? "A statement of assets is uploaded, but none of its holdings could be valued in CHF, for example because a currency has no exchange rate on the documents. “Automatic checks” on the Costs page says why. No total is shown (not zero)."
                  : "{n} statements of assets are uploaded, but none of their holdings could be valued in CHF, for example because a currency has no exchange rate on the documents. “Automatic checks” on the Costs page says why. No total is shown (not zero).",
                { n: statements },
              )
            : docs.length
              ? t(
                  "None of the {n} documents is a statement of assets. Without the holdings no cost can be put in proportion to assets, so no total is shown (not zero).",
                  { n: docs.length },
                )
              : t("Upload a statement of assets for each bank to start.")}
        </p>
        <div className="mt-3 flex flex-wrap justify-center gap-2">
          <Link to={`/p/${pid}/documents`}>
            <Button>{t("Upload documents")}</Button>
          </Link>
          <Button variant="outline" onClick={() => setHand(true)}>
            {t("Enter the value by hand")}
          </Button>
        </div>
        {hand && <ManualEntryDialog pid={pid} open onOpenChange={setHand} />}
      </Empty>
    </Card>
  );
}

/** Costs that are not determined: one line with the count, the list on demand (never counted as zero). */
export function UnknownCosts({ atoms }: { atoms: Atom[] }) {
  const [open, setOpen] = useState(false);
  const unknown = atoms.filter((x) => x.role === "unknown");
  if (!unknown.length) return null;
  return (
    <div className="text-[13px]">
      <p className="text-ink">
        <span className="font-medium text-red-700">
          {tn("{n} cost is not determined yet.", "{n} costs are not determined yet.", unknown.length)}
        </span>{" "}
        <span className="text-muted">{t("Not counted as zero.")}</span>{" "}
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="font-medium text-teal-700 hover:underline"
        >
          {open ? t("Hide the list") : t("Show the list")}
        </button>
      </p>
      {open && (
        <ul className="mt-1.5 space-y-0.5 text-muted">
          {unknown.map((x) => (
            <li key={x.id}>
              {tm(x.label)}: {tm(x.fee_label)}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
