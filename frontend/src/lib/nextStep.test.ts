import { expect, test } from "vitest";
import { nextStep } from "./nextStep";

type A = Parameters<typeof nextStep>[0];
const o = { examples: true, canApprove: true };
const review = (x: Partial<Record<keyof A, unknown>>) =>
  ({ documents: [], holdings: [], check_plan: { to_check: [] }, requests: [], approval: null, ...x }) as unknown as A;

test("names the first open job, in the order of the steps", () => {
  const docs = [{ doc_type: "portfolio_statement" }];
  const read = { documents: docs, holdings: [{}] };
  expect(nextStep(review({}), o)).toEqual({ step: "documents", label: "Upload documents" });
  expect(nextStep(review({ documents: [{ doc_type: "kid" }] }), o).label).toBe("Add a statement of assets");
  expect(nextStep(review({ documents: docs }), o).label).toBe("Check the documents");
  const open = [{ status: "open" }, { status: "sent" }];
  expect(nextStep(review({ ...read, check_plan: { to_check: [1, 2] }, requests: open }), o)).toEqual({
    step: "review",
    label: "Check 2 figures",
  });
  expect(nextStep(review({ ...read, requests: open }), o)).toEqual({ step: "costs", label: "Ask for 1 document" });
  // a request already sent waits for the bank, not for the analyst
  expect(nextStep(review({ ...read, requests: [{ status: "sent" }] }), o).step).toBe("compare");
  expect(nextStep(review(read), { ...o, examples: false }).label).toBe("Approve the report");
  expect(nextStep(review(read), { examples: false, canApprove: false }).label).toBe("Open the report");
  expect(nextStep(review({ ...read, approval: { valid: true } }), { ...o, examples: false }).label).toBe(
    "Download the report",
  );
});
