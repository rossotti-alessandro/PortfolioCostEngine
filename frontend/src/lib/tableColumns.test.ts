import { expect, test } from "vitest";
import { giveRole, missingRoles } from "./tableColumns";

test("a role moves to the column that was given it", () => {
  expect(giveRole(["name", "value", "ignore"], 2, "value")).toEqual(["name", "ignore", "value"]);
  expect(giveRole(["ignore", "value"], 1, "ignore")).toEqual(["ignore", "ignore"]);
});

test("a table needs its values, and names or codes", () => {
  const needed = [["value" as const], ["name" as const, "code" as const]];
  expect(missingRoles(["code", "value"], needed)).toBe(false);
  expect(missingRoles(["name", "price"], needed)).toBe(true);
});
