import { Page, PageTitle } from "@/components/Shell";
import { Badge, Button, Card, CardHeader, ErrorBox, Spinner, inputCls } from "@/components/ui";
import { api } from "@/lib/api";
import { LAYER, cn } from "@/lib/format";
import { getLang, t } from "@/lib/i18n";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink, Search } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link } from "react-router-dom";

const FAMILY: Record<string, string> = {
  holdings: "Holdings",
  cash: "Cash",
  trading: "Trading",
  fees: "Fees",
  contracts: "Contracts & price lists",
  products: "Products",
  wrappers: "Insurance wrappers",
  credit: "Credit",
  proposal: "Proposal",
  other: "Other",
};

/** Where the client pays each fee, in plain words (fee_taxonomy.csv economic_incidence). */
const PAID: Record<string, string> = {
  billed: "Billed to the client",
  billed_and_implicit: "Billed, or inside the price",
  cash_or_nav: "Billed, or inside the fund",
  credit: "Paid back to the client",
  embedded_nav: "Inside the fund's value",
  embedded_price: "Inside the product's price",
  implicit_price: "Inside the trade price",
  implicit_rate: "Inside the exchange rate",
  info: "For information only",
  policy_value: "Taken from the policy",
  tax: "Tax",
};
const WHEN: Record<string, string> = {
  recurring: "Every year",
  one_off: "Once",
  per_trade: "On each trade",
  conditional: "Only in some cases",
};

const list = (v: string) =>
  v
    .split("; ")
    .map((x) => t(x))
    .join(", ");

/** Every document type and every fee the system knows: what each proves and cannot prove. */
export default function CataloguePage() {
  const q = useQuery({ queryKey: ["taxonomy"], queryFn: api.taxonomy, staleTime: Number.POSITIVE_INFINITY });
  const [tab, setTab] = useState<"docs" | "fees" | "sources">("docs");
  const [filter, setFilter] = useState("");
  if (q.isLoading) return <Spinner />;
  if (q.error || !q.data) return <ErrorBox error={q.error ?? "no data"} />;
  const f = filter.toLowerCase();
  const it = getLang() === "it";
  const name = (r: { label_en: string; label_it: string }) => (it ? r.label_it : r.label_en);
  const match = (...v: string[]) => !f || v.some((x) => x.toLowerCase().includes(f));
  const feeName = (code: string) => {
    const row = q.data.fees.find((r) => r.fee_code === code);
    return row ? name(row) : t(q.data.fee_labels[code] ?? "");
  };
  return (
    <Page>
      <PageTitle
        title={t("Library")}
        subtitle={t("What each document proves, how each fee is paid, and the official price lists we checked.")}
        actions={
          <Link to="/how-it-works">
            <Button variant="outline">{t("How it works")}</Button>
          </Link>
        }
      />
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div
          className="flex max-w-full overflow-x-auto rounded-md border border-line bg-surface p-0.5 text-[13px] no-scrollbar"
          role="tablist"
        >
          {(
            [
              ["docs", t("Documents ({n})", { n: q.data.document_types.length - 1 })],
              ["fees", t("Fees ({n})", { n: q.data.fees.length })],
              ["sources", t("Sources ({n})", { n: q.data.public_sources.length })],
            ] as const
          ).map(([k, l]) => (
            <button
              key={k}
              type="button"
              role="tab"
              aria-selected={tab === k}
              onClick={() => setTab(k)}
              className={cn(
                "shrink-0 rounded px-3 py-1.5 font-medium max-sm:min-h-11",
                tab === k ? "bg-navy-900 text-white" : "text-muted hover:text-ink",
              )}
            >
              {l}
            </button>
          ))}
        </div>
        <label className="relative w-full sm:max-w-xs">
          <Search className="absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-subtle" />
          <input
            className={cn(inputCls, "pl-8")}
            placeholder={t("Search the library")}
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            aria-label={t("Search the library")}
          />
        </label>
      </div>

      {tab === "docs" && (
        <Card>
          <p className="border-b border-line px-4 py-3 text-[12.5px] text-muted">
            {t("Fees to confirm: FeeLens finds the fees, and none counts until a person confirms it.")}
          </p>
          <Head cols={DOC_COLS} labels={[t("Document"), t("Proves"), t("Cannot prove"), t("How FeeLens reads it")]} />
          <ul className="divide-y divide-line" aria-label={t("Document types")}>
            {q.data.document_types
              .filter((d) => d.document_type !== "unknown" && match(d.label_en, d.label_it, t(FAMILY[d.family] ?? "")))
              .map((d) => (
                <li key={d.document_type} className={cn("px-4 py-3 text-[13px]", DOC_COLS)}>
                  <div>
                    <div className="font-medium text-ink">{name(d)}</div>
                    <div className="text-[12.5px] text-muted">{t(FAMILY[d.family] ?? "")}</div>
                  </div>
                  <Cell label={t("Proves")}>{list(d.proves)}</Cell>
                  <Cell label={t("Cannot prove")}>{list(d.cannot_prove)}</Cell>
                  <div className="max-sm:mt-1.5">
                    {d.parser ? (
                      <Badge tone="green">{t("Read automatically")}</Badge>
                    ) : d.cannot_prove.split("; ").includes("costs") ? (
                      <Badge>{t("For information only")}</Badge>
                    ) : (
                      <Badge>{t("Fees to confirm")}</Badge>
                    )}
                  </div>
                </li>
              ))}
          </ul>
        </Card>
      )}

      {tab === "fees" && (
        <Card>
          <Head cols={FEE_COLS} labels={[t("Fee"), t("Layer"), t("How it is paid"), t("When"), t("Best evidence")]} />
          <ul className="divide-y divide-line" aria-label={t("Fees")}>
            {q.data.fees
              .filter((r) => match(r.label_en, r.label_it, r.fee_code, t(LAYER[r.layer]?.short ?? "")))
              .map((r) => (
                <li key={r.fee_code} className={cn("px-4 py-3 text-[13px]", FEE_COLS)}>
                  <div className="font-medium text-ink">{name(r)}</div>
                  <div className="inline-flex items-center gap-1.5 text-[12.5px] text-muted">
                    <span className="h-2.5 w-2.5 rounded-sm" style={{ background: LAYER[r.layer]?.color }} />
                    {t(LAYER[r.layer]?.short ?? r.layer)}
                  </div>
                  <Cell label={t("How it is paid")}>{t(PAID[r.economic_incidence] ?? "")}</Cell>
                  <Cell label={t("When")}>{t(WHEN[r.recurrence] ?? "")}</Cell>
                  <Cell label={t("Best evidence")}>{list(r.primary_evidence)}</Cell>
                </li>
              ))}
          </ul>
        </Card>
      )}

      {tab === "sources" && (
        <Card>
          <CardHeader
            title={t("Official public documents")}
            subtitle={t(
              "Real published price lists and KIDs, quoted with page and URL. Public price lists are weak evidence for a specific client (status: public price list) and never replace the client's own documents.",
            )}
          />
          <ul className="divide-y divide-line">
            {q.data.public_sources
              .filter((s) => match(s.issuer, s.document, feeName(s.fee_code), s.figure))
              .map((s, i) => (
                <li key={`${s.source_id}-${i}`} className="grid gap-1 px-5 py-3 text-[13px] md:grid-cols-[1fr_1.3fr]">
                  <div>
                    <div className="font-medium text-ink">{s.issuer}</div>
                    <div className="text-[12.5px] text-muted">{s.document}</div>
                    <a
                      href={s.url}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="mt-0.5 inline-flex items-center gap-1 text-[12px] text-teal-700 hover:underline"
                    >
                      {s.page ? t("Source, page {page}", { page: s.page }) : t("Source")}{" "}
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                  <div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-[12.5px] font-medium text-ink">{feeName(s.fee_code)}</span>
                      <Badge tone={s.jurisdiction === "CH" ? "navy" : "amber"}>
                        {t("Booked in {code}", { code: s.jurisdiction })}
                      </Badge>
                    </div>
                    <div className="mt-0.5">{s.figure}</div>
                  </div>
                </li>
              ))}
          </ul>
        </Card>
      )}
    </Page>
  );
}

const DOC_COLS = "sm:grid sm:grid-cols-[1.2fr_1.2fr_1fr_13rem] sm:items-start sm:gap-4";
const FEE_COLS = "sm:grid sm:grid-cols-[1.5fr_1fr_1.1fr_0.8fr_1.4fr] sm:items-start sm:gap-4";

/** Column titles; on a phone each value carries its own label instead. */
function Head({ cols, labels }: { cols: string; labels: string[] }) {
  return (
    <div aria-hidden className={cn("max-sm:hidden bg-paper px-4 py-2 text-[12.5px] font-medium text-muted", cols)}>
      {labels.map((l) => (
        <div key={l}>{l}</div>
      ))}
    </div>
  );
}

function Cell({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="text-[12.5px] text-muted max-sm:mt-1 sm:first-letter:uppercase">
      <span className="font-medium text-ink sm:sr-only">{label}: </span>
      {children}
    </div>
  );
}
