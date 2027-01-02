import { Button, Dialog } from "@/components/ui";
import { t } from "@/lib/i18n";
import { Smartphone } from "lucide-react";
import { useState, useSyncExternalStore } from "react";

/** Chrome and Edge offer the installation once, as an event; iPhones have no such event, only the share menu. */
interface InstallEvent extends Event {
  prompt: () => Promise<{ outcome: string }>;
}
let offer: InstallEvent | null = null;
const subs = new Set<() => void>();
const set = (e: InstallEvent | null) => {
  offer = e;
  for (const f of subs) f();
};
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault(); // no banner over the work: the account menu offers it
  set(e as InstallEvent);
});
window.addEventListener("appinstalled", () => set(null));
const subscribe = (cb: () => void) => {
  subs.add(cb);
  return () => subs.delete(cb);
};

const installed = () => matchMedia("(display-mode: standalone)").matches;
/** An iPad says it is a Mac; only its touch screen tells. */
const apple = () =>
  /iPhone|iPad/.test(navigator.userAgent) || (/Mac/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);

/** "Install the app" in the account menu, where the device can do it and has not done it yet (SC-8.61). */
export function InstallApp() {
  const ready = useSyncExternalStore(subscribe, () => offer);
  const [help, setHelp] = useState(false);
  if (installed() || (!ready && !apple())) return null;
  return (
    <>
      <button
        type="button"
        onClick={() => (ready ? ready.prompt().then(() => set(null)) : setHelp(true))}
        className="flex min-h-9 w-full items-center gap-1.5 pointer-coarse:min-h-11 rounded-[var(--radius-control)] px-1.5 text-[12.5px] font-medium text-muted hover:bg-paper hover:text-ink"
      >
        <Smartphone className="h-3.5 w-3.5" /> {t("Install the app")}
      </button>
      <Dialog open={help} onOpenChange={setHelp} title={t("Install the app")}>
        <ol className="list-decimal space-y-2 pl-5 text-[14px] text-ink">
          <li>{t("Open the browser menu and tap “Share”.")}</li>
          <li>{t("Choose “Add to Home Screen”.")}</li>
          <li>{t("Tap “Add”. FeeLens then opens from its own icon, in full screen.")}</li>
        </ol>
        <div className="mt-4 flex justify-end">
          <Button onClick={() => setHelp(false)}>{t("Close")}</Button>
        </div>
      </Dialog>
    </>
  );
}
