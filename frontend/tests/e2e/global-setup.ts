/** Signs in once with the throwaway E2E account (playwright.config.ts) and saves the session for every test. */
import { writeFileSync } from "node:fs";
import { request } from "@playwright/test";
import { E2E_ADMIN, E2E_PASSWORD, STORAGE } from "../../playwright.config";

const BASE = "http://127.0.0.1:5173";

export default async function globalSetup() {
  const ctx = await request.newContext({ baseURL: BASE });
  const r = await ctx.post("/api/auth/login", { data: { username: E2E_ADMIN, password: E2E_PASSWORD } });
  if (!r.ok()) throw new Error(`E2E sign-in failed: ${r.status()}`);
  // The guided tour (SC-8.49) opens for a new person; tour.spec.ts tests it, every other test starts without it.
  const state = await ctx.storageState();
  state.origins = [{ origin: BASE, localStorage: [{ name: `feelens.tour.${E2E_ADMIN}`, value: "seen" }] }];
  writeFileSync(STORAGE, JSON.stringify(state));
  await ctx.dispose();
}
