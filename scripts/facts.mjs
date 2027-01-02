#!/usr/bin/env node
/**
 * @module scripts/facts
 *
 * Checks that every current document agrees with `data/facts.json`. Run by `scripts/local-gate.sh`.
 * Fails when: a sum or a gold count is off, a current document still shows a replaced number (`was`), the
 * feature map calls something open whose stories are all Done, or docs/ACCURACY.md is out of date.
 * It only knows the old numbers listed in `was`; it cannot tell that a new number is wrong.
 *
 * Usage:
 *   node scripts/facts.mjs                     check
 *   node scripts/facts.mjs --write             refresh the tables in docs/ACCURACY.md, then check
 *   node scripts/facts.mjs --private <file>    also check the documents that a private facts file lists
 */

import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { loadTasks, normId } from "./lib/backlog-frontmatter.mjs";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const PAGE = "docs/ACCURACY.md";
/** Documents people quote from. Logs of past runs (GOLD_SET, MODEL_FACTORY, stories) keep their old numbers. */
const CURRENT = [
  "README.md",
  PAGE,
  "docs/DEMO_SCRIPT.md",
  "docs/GO_LIVE.md",
  "docs/READINESS.md",
  "docs/app/FEATURE_MAP.md",
  "docs/design/SYSTEM_DESIGN.md",
  "docs/research/INFRA_AND_MODELS.md",
];
const errors = [];
const read = (path) => readFileSync(resolve(root, path), "utf8");
const json = (path) => JSON.parse(read(path));

/** One spelling for 3,206 / 3'206 / 3.206 and for 89,4 % / 89.4%. */
const normal = (text) =>
  text
    .replace(/(?<=\d)[\u00a0\u202f'’,.](?=\d{3}(?!\d))/g, "")
    .replace(/(?<=\d),(?=\d)/g, ".")
    .replace(/(?<=\d)\s*([%/])\s*/g, "$1")
    .toLowerCase();

function findReplaced(path, facts) {
  const lines = read(path).split("\n").map(normal);
  for (const [id, fact] of Object.entries(facts))
    for (const old of fact.was ?? []) {
      const text = normal(old).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const pattern = new RegExp(`(?<![\\d.])${text}(?![\\d])`);
      lines.forEach((line, i) => {
        if (pattern.test(line)) errors.push(`${path}:${i + 1}: "${old}" was replaced, see ${id}`);
      });
    }
}

const { facts, methods } = json("data/facts.json");
const n = (x) => x.toLocaleString("en-US");
const pct = (part, total) => `${((100 * part) / total).toFixed(1)}%`;

function checkSums() {
  const fees = facts.fees_new_pages;
  for (const key of ["found", "total", "pages"]) {
    const sum = fees.sets.reduce((a, s) => a + s[key], 0);
    if (sum !== fees[key]) errors.push(`fees_new_pages.${key} is ${fees[key]}, its sets add up to ${sum}`);
  }
  const rates = fees.sets.map((s) => Math.round((100 * s.found) / s.total));
  if (Math.min(...rates) !== fees.set_low || Math.max(...rates) !== fees.set_high)
    errors.push(`fees_new_pages: sets run from ${Math.min(...rates)} to ${Math.max(...rates)}%`);
  for (const s of fees.sets) {
    const pages = Object.values(json(`data/gold/fresh/${s.set}/fees.json`).pages);
    const labels = pages.reduce((a, p) => a + p.items.length, 0);
    if (pages.length !== s.pages) errors.push(`${s.set}: gold has ${pages.length} pages, facts say ${s.pages}`);
    if (labels !== (s.labels_now ?? s.total)) errors.push(`${s.set}: gold has ${labels} fees, facts say ${s.labels_now ?? s.total}`);
  }
  const gold = new Map();
  const sets = readdirSync(join(root, "data/gold/fresh")).map((s) => `data/gold/fresh/${s}/fees.json`);
  for (const file of ["data/specimens/ocrbench/groundtruth.json", "data/gold/fees.json", "data/gold/tune/fees.json", ...sets])
    for (const [id, page] of Object.entries(json(file).pages)) gold.set(id, page.items.length);
  for (const id of gold.keys()) if (/^h(19|[23]\d)(_\w+)?-/.test(id)) gold.delete(id); // holdings only, their fees are not labelled
  const figures = [...gold.values()].reduce((a, b) => a + b, 0);
  if (gold.size !== facts.gold_set.pages || figures !== facts.gold_set.figures)
    errors.push(`gold_set: the gold files have ${gold.size} pages and ${figures} figures`);
  const pinned = read("backend/tests/test_pipeline.py");
  for (const key of ["known", "comparable", "proposal", "saving_at_least"])
    if (!pinned.includes(`"${facts.demo_p1042[key]}"`)) errors.push(`demo_p1042.${key} is not the value pinned in test_pipeline.py`);
}

function checkFeatureMap() {
  const status = new Map(loadTasks(join(root, "backlog/tasks")).map((t) => [normId(t.data.id), t.data.status]));
  for (const line of read("docs/app/FEATURE_MAP.md").split("\n")) {
    const cells = line.split("|").map((c) => c.trim());
    if (!/^\d+[a-z]?$/.test(cells[1] ?? "") || /^Done/.test(cells[3])) continue;
    const stories = cells[5]?.match(/SC-\d+(\.\d+)*/g) ?? [];
    if (stories.length && stories.every((s) => status.get(normId(s)) === "Done"))
      errors.push(`docs/app/FEATURE_MAP.md row ${cells[1]}: "${cells[3]}", but ${stories.join(", ")} is Done`);
  }
}

function numbersTable() {
  const f = facts;
  const ci = (x) => ` [${x.ci_pct.join(", ")}]`;
  const rows = [
    [f.fees_new_pages, `**${pct(f.fees_new_pages.found, f.fees_new_pages.total)}** (${n(f.fees_new_pages.found)} of ${n(f.fees_new_pages.total)}, ${f.fees_new_pages.pages} pages), ${f.fees_new_pages.set_low} to ${f.fees_new_pages.set_high}% per set`],
    [f.reader_progress, `${f.reader_progress.before_pct}%, then ${f.reader_progress.after_pct}%`],
    [f.statement_accepted, `**${f.statement_accepted.right} of ${f.statement_accepted.accepted}**`],
    [f.unchecked_right, `${pct(f.unchecked_right.right, f.unchecked_right.total)} (${f.unchecked_right.right} of ${f.unchecked_right.total})`],
    [f.holdings_client, `**${pct(f.holdings_client.found, f.holdings_client.total)}**${ci(f.holdings_client)} (${f.holdings_client.found} of ${f.holdings_client.total}, ${f.holdings_client.documents} documents); ${f.holdings_client.read_wrong} of ${f.holdings_client.read} read were wrong`],
    [f.holdings_managers, `**${pct(f.holdings_managers.found, f.holdings_managers.total)}**${ci(f.holdings_managers)} (${f.holdings_managers.found} of ${f.holdings_managers.total}, ${f.holdings_managers.documents} documents); ${f.holdings_managers.read_wrong} of ${f.holdings_managers.read} read were wrong`],
    [f.holdings_accounts, `${pct(f.holdings_accounts.found, f.holdings_accounts.total)}${ci(f.holdings_accounts)} (${f.holdings_accounts.found} of ${f.holdings_accounts.total}, ${f.holdings_accounts.documents} documents); ${pct(f.holdings_accounts.assisted_found, f.holdings_accounts.total)} (${f.holdings_accounts.assisted_found} of ${f.holdings_accounts.total}) after a person confirms the proposed columns`],
    [f.holdings_funds, `${pct(f.holdings_funds.found, f.holdings_funds.total)}${ci(f.holdings_funds)} (${f.holdings_funds.found} of ${f.holdings_funds.total}, ${f.holdings_funds.documents} documents)`],
    [f.name_masking, `${pct(f.name_masking.hidden, f.name_masking.total)} (${n(f.name_masking.hidden)} of ${n(f.name_masking.total)})`],
    [f.gold_set, `${n(f.gold_set.pages)} pages, ${n(f.gold_set.figures)} figures`],
    [f.kid_costs, `${f.kid_costs.right} of ${f.kid_costs.total}`],
    [f.copies, `digital ${f.copies.digital_pct}%, scan ${f.copies.scan_pct}%, photo ${f.copies.photo_pct}%, dark photo ${f.copies.dark_photo_pct}%, fax ${f.copies.fax_pct}%`],
  ];
  return [
    "| What | Result | Date | Note |",
    "|---|---|---|---|",
    ...rows.map(([x, result]) => `| ${x.what} | ${result} | ${x.date} | ${x.note ?? ""} |`),
  ].join("\n");
}

function methodsTable() {
  return [
    methods.yardstick,
    "",
    "| Method | Fees found | Sure but wrong |",
    "|---|---|---|",
    ...methods.rows.map((m) => `| ${m.in_app ? `**${m.name}** (in the app)` : m.name} | ${m.found_pct.toFixed(1)}%${m.in_app ? ` [${methods.interval_top_pct.map((x) => x.toFixed(1)).join(", ")}]` : ""} | ${m.sure_wrong} |`),
    "",
    "Measured on other pages, so not in the ranking:",
    "",
    "| Method | Result | Compared with | Pages | Decision |",
    "|---|---|---|---|---|",
    ...methods.other.map((m) => `| ${m.name} | ${m.result} | ${m.against} | ${m.pages} | ${m.decision} |`),
  ].join("\n");
}

function checkPage(write) {
  let page = read(PAGE);
  for (const [name, table] of [["numbers", numbersTable()], ["methods", methodsTable()]])
    page = page.replace(new RegExp(`(<!-- facts:${name} -->\n)[\\s\\S]*?(<!-- /facts -->)`), (_, a, b) => `${a}${table}\n${b}`);
  if (page === read(PAGE)) return;
  if (write) writeFileSync(join(root, PAGE), page);
  else errors.push(`${PAGE} is out of date: node scripts/facts.mjs --write`);
}

const args = process.argv.slice(2);
checkPage(args.includes("--write"));
checkSums();
checkFeatureMap();
for (const path of CURRENT) findReplaced(path, facts);
if (args.includes("--private")) {
  const file = resolve(args[args.indexOf("--private") + 1] ?? "");
  const own = JSON.parse(readFileSync(file, "utf8"));
  for (const path of own.documents.map((d) => resolve(dirname(file), d))) {
    if (existsSync(path)) findReplaced(path, { ...facts, ...own.facts });
    else errors.push(`${path} does not exist`);
  }
}
if (errors.length) {
  console.error(`✗ ${errors.length} problem(s) with quoted numbers:\n${errors.map((e) => `  ${e}`).join("\n")}`);
  process.exit(1);
}
console.log("facts OK");
