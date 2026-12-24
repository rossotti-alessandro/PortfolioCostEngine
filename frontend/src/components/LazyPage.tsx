/** Each page is downloaded when it is first opened, so a phone gets the first screen without the rest. */
import { t } from "@/lib/i18n";
import type { ComponentType } from "react";
import { useEffect } from "react";
import { useNavigation, useRouteError } from "react-router-dom";
import { Button } from "./ui";

/** Route `lazy` for a page module. The router keeps the current page on screen until the next one is ready. */
export function page(load: () => Promise<{ default: ComponentType }>) {
  return async () => ({ Component: (await load()).default });
}

/** A thin line at the top while the next page downloads, so a tap on a slow phone line shows an answer. */
export function PageLoading() {
  if (useNavigation().state === "idle") return null;
  return <output aria-label={t("Loading")} className="fixed inset-x-0 top-0 z-50 h-0.5 animate-pulse bg-teal-600" />;
}

const RELOADED = "feelens.reloaded-at";

/** After an update the server no longer has the page files an open tab asks for: reload once, then say so. */
export function LoadError() {
  const error = useRouteError();
  const missingFile = /import|module script|preload/i.test(String(error));
  const reload = missingFile && Date.now() - Number(sessionStorage.getItem(RELOADED) ?? 0) > 60_000;
  useEffect(() => {
    if (!reload) return;
    sessionStorage.setItem(RELOADED, String(Date.now()));
    window.location.reload();
  }, [reload]);
  if (reload) return null;
  return (
    <main className="mx-auto max-w-md px-4 py-16 text-center">
      <h1 className="text-xl font-semibold">{t("This page could not be shown")}</h1>
      <p className="mt-2 text-muted">{t("Reload the page to go on. Everything you saved is still there.")}</p>
      <Button className="mt-4" onClick={() => window.location.reload()}>
        {t("Reload")}
      </Button>
    </main>
  );
}
