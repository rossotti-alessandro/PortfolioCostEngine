import { tariffOk } from "@/components/TariffFields";
import { Button, Dialog, ErrorBox, Spinner } from "@/components/ui";
import { firmSettings, settingsRole } from "@/lib/api";
import { cn } from "@/lib/format";
import { t } from "@/lib/i18n";
import type { FirmSettings } from "@/lib/types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { NavLink, Navigate, useBlocker, useParams } from "react-router-dom";
import HistorySection from "./settings/HistorySection";
import PricesSection from "./settings/PricesSection";
import { ReportSection } from "./settings/ReportSection";
import RulesSection, { amountOk } from "./settings/RulesSection";
import ServerSection from "./settings/ServerSection";
import { same } from "./settings/changes";

interface SectionProps {
  value: FirmSettings;
  onChange: (v: FirmSettings) => void;
  disabled: boolean;
}

/** One entry per section. A section that edits works on the shared draft; the page saves it. */
const SECTIONS: {
  key: string;
  /** Short name in the menu: all four must fit a phone. */
  tab: string;
  title: string;
  intro: string;
  body: (p: SectionProps) => ReactNode;
  /** Nothing to fill in here, so no word about saving. */
  readOnly?: boolean;
  /** False blocks saving, and the save bar names this section. */
  valid?: (v: FirmSettings) => boolean;
}[] = [
  {
    key: "rules",
    tab: "Rules",
    title: "Review rules",
    intro: "What a person must check before a cost review is ready. Applies to every review of your firm.",
    body: (p) => <RulesSection {...p} />,
    valid: (v) => amountOk(v.review_above_chf),
  },
  {
    key: "prices",
    tab: "Prices",
    title: "Your prices",
    intro:
      "What you and your custodian charge. Every new cost review starts from these; you can still adjust one review on its Compare page.",
    body: (p) => <PricesSection {...p} />,
    valid: (v) => !v.tariff || tariffOk(v.tariff),
  },
  {
    key: "report",
    tab: "Report",
    title: "Client report",
    intro: "Your logo, wording and sections on the PDF a client receives. No setting changes a figure.",
    body: (p) => (
      <ReportSection
        value={p.value.report}
        onChange={(report) => p.onChange({ ...p.value, report })}
        disabled={p.disabled}
      />
    ),
  },
  {
    key: "server",
    tab: "Server",
    title: "Server status",
    intro: "How this server is protected, what it sends out and how it reads documents.",
    body: () => <ServerSection />,
    readOnly: true,
  },
  {
    key: "history",
    tab: "History",
    title: "Change history",
    intro: "Who changed which setting, and when. You can bring an earlier version back.",
    body: (p) => <HistorySection current={p.value} onRestore={p.onChange} />,
    readOnly: true,
  },
];

/** Firm settings (SC-11.17, SC-11.27): one draft across the sections, saved together, every change logged. */
export default function SettingsPage() {
  const { section } = useParams();
  const qc = useQueryClient();
  const canEdit = !!settingsRole();
  const q = useQuery({ queryKey: ["settings"], queryFn: firmSettings.get });
  const [draft, setDraft] = useState<FirmSettings | null>(null);
  useEffect(() => {
    if (q.data) setDraft(q.data);
  }, [q.data]);
  const save = useMutation({
    mutationFn: firmSettings.save,
    onSuccess: (d) => {
      qc.setQueryData(["settings"], d);
      qc.invalidateQueries({ queryKey: ["settings", "history"] });
      qc.invalidateQueries({ queryKey: ["analysis"] });
      qc.invalidateQueries({ queryKey: ["prospects"] });
    },
  });
  const nav = useRef<HTMLElement>(null);
  useEffect(() => {
    if (section)
      nav.current?.querySelector('[aria-current="page"]')?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [section]);
  const changed = !!draft && !!q.data && !same(draft, q.data);
  const wrong = draft && SECTIONS.find((s) => s.valid && !s.valid(draft));
  const blocker = useBlocker(({ nextLocation }) => changed && !nextLocation.pathname.startsWith("/settings"));

  // the other sections are for those who may change settings; everyone else reads the rules and prices
  const sections = canEdit ? SECTIONS : SECTIONS.filter((s) => s.valid);
  const current = sections.find((s) => s.key === section);
  if (!current) return <Navigate to={`/settings/${sections[0].key}`} replace />;

  return (
    <div className="mx-auto max-w-[1100px] px-4 py-6 sm:px-8">
      <h1 className="text-xl font-semibold text-navy-900">{t("Settings")}</h1>
      <div className="mt-4 gap-8 md:grid md:grid-cols-[190px_minmax(0,1fr)]">
        <nav
          ref={nav}
          aria-label={t("Settings sections")}
          className="no-scrollbar -mx-4 mb-4 flex gap-1 overflow-x-auto px-4 md:mx-0 md:mb-0 md:flex-col md:px-0"
        >
          {sections.map((s) => (
            <NavLink
              key={s.key}
              to={`/settings/${s.key}`}
              className={({ isActive }) =>
                cn(
                  "flex min-h-11 shrink-0 items-center rounded-[var(--radius-control)] px-2.5 text-[13.5px] font-medium md:min-h-9 md:px-3",
                  isActive ? "bg-navy-100 text-navy-900" : "text-muted hover:bg-surface hover:text-ink",
                )
              }
            >
              {t(s.tab)}
            </NavLink>
          ))}
        </nav>
        <form
          className="min-w-0 space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (draft && changed && !wrong) save.mutate(draft);
          }}
        >
          <div>
            <h2 className="text-[16px] font-semibold text-navy-900">{t(current.title)}</h2>
            <p className="mt-0.5 text-[13.5px] text-muted">{t(current.intro)}</p>
          </div>
          {q.error ? (
            <ErrorBox error={q.error} />
          ) : !draft ? (
            <Spinner />
          ) : (
            current.body({ value: draft, onChange: setDraft, disabled: !canEdit })
          )}
          {!canEdit && (
            <p className="text-[13px] text-muted">{t("Only a senior reviewer or an admin can change these.")}</p>
          )}
          {save.error && <ErrorBox error={save.error} />}
          <output className="block text-[13px] font-medium text-teal-700">
            {save.isSuccess && !changed && t("Saved")}
          </output>
          {canEdit && !current.readOnly && !changed && !save.isSuccess && (
            <p className="text-[12.5px] text-muted">{t("Change something and a Save button appears here.")}</p>
          )}
          {changed && (
            <div className="sticky bottom-[calc(56px+env(safe-area-inset-bottom))] z-20 flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-card)] border border-line-strong bg-surface px-4 py-3 shadow-lg md:bottom-4">
              <span className="text-[13.5px] font-medium text-ink">
                {wrong
                  ? t("Complete “{section}” to save.", { section: t(wrong.title) })
                  : t("You have unsaved changes.")}
              </span>
              <span className="flex gap-2">
                <Button variant="outline" onClick={() => setDraft(q.data ?? null)}>
                  {t("Discard changes")}
                </Button>
                <Button type="submit" disabled={!!wrong} loading={save.isPending}>
                  {t("Save settings")}
                </Button>
              </span>
            </div>
          )}
        </form>
      </div>
      {blocker.state === "blocked" && (
        <Dialog
          open
          onOpenChange={(o) => !o && blocker.reset()}
          title={t("Leave without saving?")}
          description={t("Your changes to the settings will be lost.")}
        >
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => blocker.reset()}>
              {t("Keep editing")}
            </Button>
            <Button variant="danger" onClick={() => blocker.proceed()}>
              {t("Discard changes")}
            </Button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
