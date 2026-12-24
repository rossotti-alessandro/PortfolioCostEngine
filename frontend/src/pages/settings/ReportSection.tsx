import { SectionChecks } from "@/components/ReportSections";
import { Button, Card, Field, inputCls } from "@/components/ui";
import { cn } from "@/lib/format";
import { t } from "@/lib/i18n";
import type { FirmReport } from "@/lib/types";
import { useRef, useState } from "react";

const LOGO_MAX_BYTES = 200_000; // pce.report_options.LOGO_MAX_BYTES

/** The firm's client PDF: logo, colour, wording and the sections a new review starts with (SC-8.45). */
export function ReportSection({
  value,
  onChange,
  disabled,
}: { value: FirmReport; onChange: (v: FirmReport) => void; disabled: boolean }) {
  const file = useRef<HTMLInputElement>(null);
  const [logoError, setLogoError] = useState(false);
  const pick = (f: File | undefined) => {
    if (!f) return;
    const ok = ["image/png", "image/jpeg"].includes(f.type) && f.size <= LOGO_MAX_BYTES;
    setLogoError(!ok);
    if (!ok) return;
    const reader = new FileReader();
    reader.onload = () => onChange({ ...value, logo: String(reader.result) });
    reader.readAsDataURL(f);
  };
  return (
    <Card className="space-y-4 px-5 py-4">
      <fieldset disabled={disabled} className="grid gap-4 sm:grid-cols-2">
        <legend className="mb-3 text-[14px] font-semibold text-navy-900">{t("Branding and wording")}</legend>
        <Field label={t("Firm name on the report")} hint={t("Empty: the name in the proposal.")}>
          <input
            className={inputCls}
            maxLength={80}
            value={value.firm_name}
            onChange={(e) => onChange({ ...value, firm_name: e.target.value })}
          />
        </Field>
        <Field label={t("Heading colour")} hint={t("Dark enough to read on white paper.")}>
          <input
            type="color"
            className={cn(inputCls, "h-10 w-20 p-1")}
            value={value.color}
            onChange={(e) => onChange({ ...value, color: e.target.value })}
          />
        </Field>
        <Field label={t("Contact")} hint={t("Name, address, phone. Printed at the end.")}>
          <textarea
            className={cn(inputCls, "h-28 py-2")}
            maxLength={300}
            value={value.contact}
            onChange={(e) => onChange({ ...value, contact: e.target.value })}
          />
        </Field>
        <Field label={t("Your legal notice")} hint={t("Added to the standard notice, never instead of it.")}>
          <textarea
            className={cn(inputCls, "h-28 py-2")}
            maxLength={1500}
            value={value.legal_note}
            onChange={(e) => onChange({ ...value, legal_note: e.target.value })}
          />
        </Field>
        <div className="sm:col-span-2">
          <div className="text-[12.5px] font-medium text-muted">{t("Logo")}</div>
          <div className="mt-1 flex flex-wrap items-center gap-3">
            {value.logo && (
              <img src={value.logo} alt={t("Logo")} className="h-10 max-w-44 border border-line bg-white p-1" />
            )}
            <input
              ref={file}
              type="file"
              accept="image/png,image/jpeg"
              className="sr-only"
              aria-label={t("Choose a logo")}
              tabIndex={-1}
              onChange={(e) => {
                pick(e.target.files?.[0]);
                e.target.value = ""; // the same file can be chosen again
              }}
            />
            <Button variant="outline" onClick={() => file.current?.click()}>
              {t(value.logo ? "Replace logo" : "Choose a logo")}
            </Button>
            {value.logo && (
              <Button variant="ghost" onClick={() => onChange({ ...value, logo: null })}>
                {t("Remove logo")}
              </Button>
            )}
          </div>
          <p className={cn("mt-1 text-[12px]", logoError ? "text-red-700" : "text-subtle")} aria-live="polite">
            {t("PNG or JPEG, up to 200 KB.")}
          </p>
        </div>
      </fieldset>
      <div>
        <h3 className="text-[13.5px] font-medium text-navy-900">{t("Sections in the PDF")}</h3>
        <p className="mt-0.5 text-[12.5px] text-muted">
          {t("Every new report starts with these. Each review can change its own. Approved reports stay as they are.")}
        </p>
        <div className="mt-2">
          <SectionChecks
            value={value.sections}
            onChange={(sections) => onChange({ ...value, sections })}
            disabled={disabled}
          />
        </div>
      </div>
    </Card>
  );
}
