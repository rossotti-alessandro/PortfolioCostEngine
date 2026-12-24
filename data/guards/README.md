# Test sets for masking and guardrails (SC-11.26)

- `gretel_pii_finance.jsonl.gz`: 640 generated finance documents (160 each EN, FR, DE, IT; `dev` 240, `test` 400)
  sampled from the test split of `gretelai/synthetic_pii_finance_multilingual` (Apache-2.0, revision
  `7b844d1`). SYNTHETIC: no real person. We dropped placeholder values (`[Name]`), role words tagged as names
  and addresses, dates or account numbers without a digit, and cut titles ("Dr.", "Monsieur") from names.
- `injection.json`: 64 texts that give orders to an AI (hidden in documents or typed as questions) and 40 normal
  questions, EN, IT, DE, FR, split in `dev` and `test`. SYNTHETIC, written for this project, so not independent.
