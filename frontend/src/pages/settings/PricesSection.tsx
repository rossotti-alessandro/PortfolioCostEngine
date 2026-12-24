import { BandFields, EMPTY_TARIFF, RateFields, tariffOk } from "@/components/TariffFields";
import { Button, Card, Empty } from "@/components/ui";
import { t } from "@/lib/i18n";
import type { FirmSettings, Tariff } from "@/lib/types";
import { Tag } from "lucide-react";

/** The firm's own prices, set once: every new cost review starts its proposal from them (SC-11.28). */
export default function PricesSection({
  value,
  onChange,
  disabled,
}: { value: FirmSettings; onChange: (v: FirmSettings) => void; disabled: boolean }) {
  const tariff = value.tariff;
  if (!tariff)
    return (
      <Card>
        <Empty icon={<Tag className="h-8 w-8" />} title={t("Your prices are not entered yet")}>
          {t("Until then, a new cost review starts from example prices that you replace by hand.")}
          {!disabled && (
            <div className="mt-4">
              <Button onClick={() => onChange({ ...value, tariff: EMPTY_TARIFF })}>{t("Enter your prices")}</Button>
            </div>
          )}
        </Empty>
      </Card>
    );
  const patch = (p: Partial<Tariff>) => onChange({ ...value, tariff: { ...tariff, ...p } });
  return (
    <Card className="px-5 py-4">
      <fieldset disabled={disabled} className="grid min-w-0 gap-6 lg:grid-cols-2">
        <div className="min-w-0 space-y-3">
          <BandFields value={tariff} onChange={patch} />
        </div>
        <div className="grid min-w-0 grid-cols-2 content-start gap-3">
          <RateFields value={tariff} onChange={patch} />
        </div>
      </fieldset>
      {!tariffOk(tariff) && (
        <p className="mt-4 text-[12.5px] text-amber-700">
          {t(
            "Fill in every price. Type 0 for a service you do not charge. Each band must end above the one before it.",
          )}
        </p>
      )}
    </Card>
  );
}
