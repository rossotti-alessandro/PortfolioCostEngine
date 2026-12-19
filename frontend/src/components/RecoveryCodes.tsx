/** Single-use recovery codes (SC-11.24): shown once, to print or store, for the day the phone is lost. */

import { Button } from "@/components/ui";
import { t } from "@/lib/i18n";
import { Copy, Download } from "lucide-react";
import { useState } from "react";

export function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const [copied, setCopied] = useState(false);
  const text = `FeeLens recovery codes\n\n${codes.join("\n")}\n`;
  const download = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
    a.download = "feelens-recovery-codes.txt";
    a.click();
    URL.revokeObjectURL(a.href);
  };
  return (
    <div className="space-y-3 text-[13px]">
      <h2 className="text-[16px] font-semibold text-ink">{t("Save your recovery codes")}</h2>
      <p className="text-muted">
        {t(
          "If you lose your phone, type one of these codes instead of the 6-digit code. Each works once. Keep them somewhere safe, away from your phone. They are shown only now.",
        )}
      </p>
      <ul className="num grid grid-cols-2 gap-1.5 rounded-[var(--radius-control)] border border-line bg-paper p-3 text-[14px] tracking-wider">
        {codes.map((c) => (
          <li key={c}>{c}</li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => navigator.clipboard?.writeText(text).then(() => setCopied(true))}
        >
          <Copy className="h-3.5 w-3.5" /> {copied ? t("Copied") : t("Copy")}
        </Button>
        <Button type="button" variant="outline" size="sm" onClick={download}>
          <Download className="h-3.5 w-3.5" /> {t("Download")}
        </Button>
      </div>
      <Button type="button" className="w-full" onClick={onDone}>
        {t("I have saved them")}
      </Button>
    </div>
  );
}
