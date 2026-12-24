import { expect, test } from "vitest";
import { ACTION, about, byDay, toCsv } from "./activity";
import type { ActivityEvent } from "./api";
import { IT } from "./it";

const ev = (action: string, detail: Record<string, unknown> = {}, at = "2026-12-24T10:00:00") =>
  ({ id: 1, at, user: "m.rossi", action, prospect_id: null, detail }) as ActivityEvent;

const NOT_ACTIONS =
  /^(\w+\.id|audit\.read|report\.approve|data\.\w+|settings\.(read|edit)|internal\.read|document\.(expert|pdf))$/;

test("every action the server can write has a label in English and Italian", () => {
  const files = import.meta.glob<string>("../../../backend/src/pce/{*,crm/*}.py", {
    query: "?raw",
    import: "default",
    eager: true,
  });
  const found = new Set(["fact.accept", "fact.correct", "fact.reject", "fact.reset"]);
  for (const source of Object.values(files))
    for (const m of source.matchAll(
      /"((?:auth|documents?|upload|report|user|audit|settings|prospect|client|internal|proposal|request|fact|crm)\.[a-z_.]+)"/g,
    ))
      if (!NOT_ACTIONS.test(m[1])) found.add(m[1]);
  expect(found.size).toBeGreaterThan(30);
  expect([...found].filter((a) => !ACTION[a])).toEqual([]);
  expect(Object.values(ACTION).filter((label) => !IT[label])).toEqual([]);
});

test("details name the person or file, never a hash or an id", () => {
  expect(about(ev("document.uploaded", { filename: "a.pdf", sha256: "ff", facts: 3 }))).toBe("a.pdf");
  expect(about(ev("auth.login", { sid: "abc" }))).toBe("");
  expect(about({ ...ev("prospect.created", { code: "P-2077" }), review: "P-2077" })).toBe(""); // the link names it
  expect(about(ev("user.updated", { username: "l.bianchi", after: { roles: ["viewer"], active: true } }))).toMatch(
    /^l\.bianchi · /,
  );
});

test("days group in order and a CSV cell cannot start a formula", () => {
  const events = [ev("auth.login"), ev("auth.logout"), ev("auth.login", {}, "2026-12-23T10:00:00")];
  expect(byDay(events).map(([d, e]) => [d, e.length])).toEqual([
    ["24.12.2026", 2],
    ["23.12.2026", 1],
  ]);
  expect(toCsv([ev("document.uploaded", { filename: '=1+1".pdf' })])).toContain(`"'=1+1"".pdf"`);
});
