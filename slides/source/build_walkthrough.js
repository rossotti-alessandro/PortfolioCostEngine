// Builds "FeeLens in pratica / FeeLens in practice" (v2): the app on one complete SYNTHETIC run, then the
// accuracy report with charts and 95% bounds, then the decisions asked of the reader.
// One source, two languages:
//   DECK_LANG=it node build_walkthrough.js   -> ../FeeLens_InPratica_IT.pptx
//   DECK_LANG=en node build_walkthrough.js   -> ../FeeLens_InPractice_EN.pptx
// Screenshots: full-page PNGs (1440 CSS px wide, @2x) taken on main 023a115 on 2026-12-11 by
// frontend/tests/e2e/walkthrough.spec.ts on the SC-16.3 pack (two SYNTHETIC banks + 16 public KIDs, 18 files).
// Only the crops used here are committed (img/walkthrough/<lang>/<name>.jpg). To re-cut them after retaking
// the screenshots: DECK_LANG=it node build_walkthrough.js --crop <dir with the PNGs>.
// Callout boxes are drawn as shapes from CSS-pixel rectangles, so they stay editable.
// Accuracy numbers: walkthrough_numbers.json, re-measured on main 023a115 on 2026-12-11 (definitions in
// docs/research/GOLD_SET.md).
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const sharp = require("sharp");
const N = require("./walkthrough_numbers.json");

const LANG = (process.env.DECK_LANG || "it").toLowerCase() === "en" ? "en" : "it";
const T = (it, en) => (LANG === "it" ? it : en);
const OUT = path.resolve(__dirname, "..", LANG === "it" ? "FeeLens_InPratica_IT.pptx" : "FeeLens_InPractice_EN.pptx");
const IMG = (n) => path.join(__dirname, "img", "walkthrough", LANG, n + ".jpg");
const fmt = (x) => (LANG === "it" ? String(x).replace(".", ",") : String(x));
const pct = (k, n, d = 1) => fmt(((100 * k) / n).toFixed(d)) + "%";
const chf = (s) => (LANG === "it" ? s : s.replace(/'/g, ","));

// Two colours carry the deck: navy for text and structure, teal for what to look at. Red only for a failure.
const X = {
  ink: "0F2A4A", body: "26303D", muted: "667085", rule: "D0D5DD", faint: "EEF0F3", panel: "F6F7F9",
  teal: "0F766E", tealMid: "5FA8A1", red: "B42318", white: "FFFFFF", navySoft: "9FB3C8",
};
const FONT = "Calibri";

// Crops of the full screenshots, in CSS px [x, y, w, h], and the callout boxes on them (CSS px, same page).
const CROPS = {
  board: { src: "01-crm-board", rect: [256, 40, 1170, 790], boxes: [[272, 174, 1136, 268], [272, 461, 1136, 116], [272, 598, 1136, 230]] },
  documents: { src: "05-documents", rect: [256, 120, 1170, 590], boxes: [[272, 186, 820, 88], [272, 290, 820, 402], [1108, 188, 300, 520]] },
  reading: { src: "06-reading-pipeline", rect: [256, 125, 1170, 740], boxes: [[272, 340, 1136, 132], [272, 600, 1136, 136], [272, 748, 1136, 104]] },
  review: { src: "07-review", rect: [248, 108, 1188, 590], boxes: [[310, 462, 624, 24], [1052, 186, 340, 54], [1052, 256, 372, 132], [1052, 606, 336, 46]] },
  costs: { src: "08-costs", rect: [256, 125, 1170, 690], boxes: [[272, 186, 1136, 66], [272, 268, 663, 232], [935, 268, 473, 232], [272, 615, 1136, 200]] },
  traceTotal: { src: "09-trace-total", rect: [845, 100, 590, 620], boxes: [[1136, 232, 80, 466]] },
  traceLine: { src: "10-trace-line-evidence", rect: [845, 280, 590, 560], boxes: [[858, 334, 566, 90], [858, 482, 566, 230]] },
  compare: { src: "12-compare", rect: [256, 125, 1170, 630], boxes: [[846, 188, 276, 114], [272, 320, 634, 432], [920, 320, 488, 432]] },
  report: { src: "14-report", rect: [256, 125, 1170, 590], boxes: [[296, 350, 754, 78], [1088, 186, 320, 274], [1088, 474, 320, 172]] },
  settings: { src: "15-settings", rect: [430, 20, 820, 710], boxes: [[456, 120, 768, 290], [456, 455, 336, 70], [456, 555, 768, 46], [456, 610, 768, 44]] },
  activity: { src: "17-activity", rect: [256, 0, 1170, 700], boxes: [] },
  phoneCosts: { src: "20-phone-costs", rect: [0, 0, 390, 844], boxes: [] },
  phoneCrm: { src: "21-phone-crm", rect: [0, 0, 390, 844], boxes: [] },
};

async function cropAll(dir) {
  fs.mkdirSync(path.dirname(IMG("x")), { recursive: true });
  for (const [, c] of Object.entries(CROPS)) {
    const f = path.join(dir, c.src + ".png");
    const meta = await sharp(f).metadata();
    const k = meta.width / (c.src.includes("phone") ? 390 : 1440);
    const [x, y, w, h] = c.rect.map((v) => Math.round(v * k));
    await sharp(f).extract({ left: x, top: y, width: Math.min(w, meta.width - x), height: Math.min(h, meta.height - y) })
      .jpeg({ quality: 84, mozjpeg: true }).toFile(IMG(c.src));
    console.log("cropped", c.src);
  }
}

(async () => {
  const ci = process.argv.indexOf("--crop");
  if (ci > 0) return cropAll(process.argv[ci + 1]);

  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5 in
  pres.title = T("FeeLens in pratica · come funziona e quanto è affidabile", "FeeLens in practice · how it works and how far to trust it");
  pres.author = "FeeLens"; pres.company = "FeeLens";
  pres.theme = { headFontFace: FONT, bodyFontFace: FONT };

  const FOOT = T("FeeLens in pratica · dati cliente SINTETICI, documenti pubblici reali · misurato l'11.12.2026",
    "FeeLens in practice · SYNTHETIC client data, real public documents · measured 11 Dec 2026");
  pres.defineSlideMaster({ title: "Dark", background: { color: X.ink }, objects: [] });
  pres.defineSlideMaster({
    title: "Content", background: { color: X.white },
    objects: [{ text: { text: FOOT, options: { x: 0.6, y: 7.05, w: 10, h: 0.25, fontSize: 9, color: X.muted, margin: 0, fontFace: FONT } } }],
    slideNumber: { x: 12.2, y: 7.05, w: 0.55, h: 0.25, fontSize: 9, color: X.muted, align: "right", fontFace: FONT },
  });

  const sections = new Set();
  const add = (master, section) => {
    if (section && !sections.has(section)) { pres.addSection({ title: section }); sections.add(section); }
    return pres.addSlide({ masterName: master, sectionTitle: section });
  };
  const tb = (o) => Object.assign({ margin: 0, fontSize: 14, color: X.body, valign: "top", fontFace: FONT }, o);
  const line = (s, x, y, w, h, color = X.rule, width = 0.75) => s.addShape(pres.shapes.LINE, { x, y, w, h, line: { color, width } });
  const rect = (s, x, y, w, h, o = {}) => s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: o.fill ? { color: o.fill } : { type: "none" }, line: o.line ? { color: o.line, width: o.lw || 0.75 } : { type: "none" } });

  // Slide header: small grey kicker, one-line message title. The title states the finding, not the topic.
  let SECTION = "";
  const slide = (kicker, title) => {
    const s = add("Content", SECTION);
    s.addText(kicker.toUpperCase(), tb({ x: 0.6, y: 0.38, w: 11.5, h: 0.25, fontSize: 10.5, bold: true, color: X.muted, charSpacing: 1.5 }));
    s.addText(title, tb({ x: 0.6, y: 0.66, w: 12.1, h: 0.85, fontSize: 25, bold: true, color: X.ink }));
    return s;
  };
  const tag = (s, x, y, n, d = 0.3, fill = X.teal) => {
    rect(s, x, y, d, d, { fill });
    s.addText(String(n), tb({ x, y, w: d, h: d, fontSize: d > 0.29 ? 13 : 11, bold: true, color: X.white, align: "center", valign: "middle" }));
  };
  // Screenshot crop fitted into a box, top-left aligned, with its callout boxes drawn on top.
  const shot = (s, key, box, numbered = true, start = 1) => {
    const c = CROPS[key];
    const [cx, cy, cw, ch] = c.rect;
    const r = Math.min(box.w / cw, box.h / ch);
    const rr = { x: box.x + (box.align === "center" ? (box.w - cw * r) / 2 : 0), y: box.y, w: cw * r, h: ch * r };
    s.addImage({ path: IMG(c.src), ...rr, altText: c.src });
    rect(s, rr.x, rr.y, rr.w, rr.h, { line: X.rule });
    if (numbered) c.boxes.forEach(([bx, by, bw, bh], i) => {
      const x = rr.x + (bx - cx) * r, y = rr.y + (by - cy) * r;
      rect(s, x, y, bw * r, bh * r, { line: X.teal, lw: 2 });
      tag(s, x - 0.13, y - 0.13, start + i, 0.26);
    });
    return rr;
  };
  // Right column of a screen slide: numbered points matching the boxes on the screenshot.
  const points = (s, items, x = 9.55, y = 1.75, w = 3.2, gap = 1.45) => items.forEach(([head, body], i) => {
    tag(s, x, y + i * gap, i + 1);
    s.addText(head, tb({ x: x + 0.45, y: y + i * gap - 0.02, w: w - 0.45, h: 0.35, fontSize: 15, bold: true, color: X.ink }));
    s.addText(body, tb({ x: x + 0.45, y: y + i * gap + 0.36, w: w - 0.45, h: gap - 0.45, fontSize: 12.5, color: X.body }));
  });
  const screen = (kicker, title, key, items, notes, gap) => {
    const s = slide(kicker, title);
    shot(s, key, { x: 0.6, y: 1.7, w: 8.65, h: 5.15 });
    points(s, items, 9.55, 1.75, 3.2, gap || (items.length > 3 ? 1.25 : 1.6));
    if (notes) s.addNotes(notes);
    return s;
  };
  const note = (s, text, y = 6.62) => s.addText(text, tb({ x: 0.6, y, w: 12.1, h: 0.3, fontSize: 10.5, italic: true, color: X.muted }));
  // Big number with a label under it; the deck's only large type.
  const kpi = (s, x, y, w, value, label, color = X.ink, size = 34) => {
    line(s, x, y, w, 0, X.ink, 1.25);
    s.addText(value, tb({ x, y: y + 0.12, w, h: 0.75, fontSize: size, bold: true, color, fit: "shrink" }));
    s.addText(label, tb({ x, y: y + 0.9, w, h: 0.7, fontSize: 12.5, color: X.body }));
  };
  const table = (s, hdr, rows, o) => {
    const B = (c, pt) => [{ type: "none" }, { type: "none" }, { type: "solid", color: c, pt }, { type: "none" }];
    const data = [hdr.map((h, j) => ({ text: h, options: { bold: true, color: X.muted, fontSize: (o.fontSize || 12) - 1, align: o.align[j], border: B(X.ink, 1) } }))]
      .concat(rows.map((r) => r.map((c, j) => {
        const v = typeof c === "object" ? c : { text: String(c) };
        return { text: v.text, options: { align: o.align[j], color: v.color || (j === 0 ? X.ink : X.body), bold: !!v.bold || j === 0, border: B(X.rule, 0.5) } };
      })));
    s.addTable(data, { x: o.x, y: o.y, w: o.colW.reduce((a, b) => a + b, 0), colW: o.colW, fontSize: o.fontSize || 12, fontFace: FONT, rowH: o.rowH || 0.4, valign: "middle", margin: [0.04, 0.08, 0.04, 0.08] });
  };
  const divider = (n, title, sub) => {
    const s = add("Dark", SECTION);
    s.addText(String(n).padStart(2, "0"), tb({ x: 0.8, y: 2.2, w: 3, h: 0.8, fontSize: 40, bold: true, color: X.tealMid }));
    s.addText(title, tb({ x: 0.8, y: 3.0, w: 11.5, h: 1.0, fontSize: 40, bold: true, color: X.white }));
    s.addText(sub, tb({ x: 0.8, y: 4.05, w: 10.5, h: 1.0, fontSize: 18, color: X.navySoft }));
  };

  const L = N.lab, O = N.ocr, R = N.rows;
  const TOTAL = chf(`CHF ${N.e2e.total_chf}`);

  // ======================= Opening =======================
  SECTION = T("Sintesi", "Summary");
  {
    const s = add("Dark", SECTION);
    s.addText("FeeLens in " + T("pratica", "practice"), tb({ x: 0.8, y: 2.0, w: 11.5, h: 1.1, fontSize: 52, bold: true, color: X.white }));
    s.addText(T("Come funziona, sezione per sezione, e quanto ci si può fidare dei numeri", "How it works, section by section, and how far the numbers can be trusted"),
      tb({ x: 0.8, y: 3.15, w: 11.5, h: 0.8, fontSize: 24, color: X.white }));
    line(s, 0.8, 4.3, 1.2, 0, X.tealMid, 3);
    s.addText(T("Un'analisi completa su dati SINTETICI, schermate reali dell'app e accuratezza misurata di nuovo l'11 dicembre 2026.",
      "One complete analysis on SYNTHETIC data, real app screens, and accuracy re-measured on 11 December 2026."), tb({ x: 0.8, y: 4.5, w: 10.5, h: 0.7, fontSize: 15, color: X.navySoft }));
    s.addText(T("Lugano, dicembre 2026", "Lugano, December 2026"), tb({ x: 0.8, y: 6.5, w: 6, h: 0.4, fontSize: 13, color: X.navySoft }));
    s.addNotes(T("Tre parti: l'app su un caso completo, quanto è affidabile, cosa decidiamo adesso.", "Three parts: the app on one complete case, how reliable it is, what we decide now."));
  }

  {
    const s = slide(T("Sintesi", "Summary"), T("Un'analisi completa in 28 secondi, ogni cifra tracciata fino alla pagina", "A complete analysis in 28 seconds, every figure traced to its page"));
    kpi(s, 0.6, 1.85, 3.75, TOTAL, T(`costo annuo noto (${fmt(N.e2e.pct)}% del patrimonio), uguale al calcolo di controllo al centesimo`, `known annual cost (${N.e2e.pct}% of assets), equal to the control calculation to the cent`), X.teal);
    kpi(s, 4.75, 1.85, 3.75, `${N.e2e.upload_s} s`, T("per leggere 18 file: 2 estratti bancari (uno fotografato) e 16 KID", "to read 18 files: 2 bank statements (one photographed) and 16 KIDs"));
    kpi(s, 8.9, 1.85, 3.8, "0", T("errori senza avviso su documenti digitali, scansioni e foto normali", "errors without a warning on digital documents, scans and normal photos"));
    const rows = [
      [T("Pronto per", "Ready for"), T("un pilota supervisionato: una persona conferma ogni cifra, un senior approva il rapporto.", "a supervised pilot: a person confirms every figure, a senior approves the report."), X.ink],
      [T("Debole su", "Weak on"), T("fax e foto scure (una cifra su due va inserita a mano) e sui tariffari a fasce.", "fax-like copies and dark photos (one figure in two typed by hand) and tiered price lists."), X.ink],
      [T("Non provato", "Not proven"), T("su estratti reali di clienti svizzeri o italiani: è la prova che manca.", "on real statements of Swiss or Italian clients: that is the missing proof."), X.red],
    ];
    rows.forEach(([h, t, c], i) => {
      const y = 4.0 + i * 0.62;
      line(s, 0.6, y, 12.1, 0, X.faint, 0.75);
      s.addText(h, tb({ x: 0.6, y: y + 0.13, w: 2.0, h: 0.4, fontSize: 14, bold: true, color: c }));
      s.addText(t, tb({ x: 2.7, y: y + 0.13, w: 10, h: 0.4, fontSize: 14 }));
    });
    rect(s, 0.6, 6.0, 12.1, 0.72, { fill: X.ink });
    s.addText([
      { text: T("Decisione richiesta  ", "Decision asked  "), options: { bold: true, color: X.tealMid } },
      { text: T("avviare il pilota su 10 clienti reali, in locale (pagina 24)", "start the pilot on 10 real clients, run locally (page 24)"), options: { color: X.white } },
    ], tb({ x: 0.85, y: 6.0, w: 11.7, h: 0.72, fontSize: 16, valign: "middle" }));
  }

  {
    const s = slide(T("Il percorso", "The flow"), T("Dal primo contatto al rapporto firmato, in sette passi", "From first contact to the signed-off report, in seven steps"));
    const st = [
      [T("Clienti", "Clients"), T("pipeline e prossime azioni", "pipeline and next actions")],
      [T("Documenti", "Documents"), T("caricati insieme; dice cosa manca", "uploaded together; says what is missing")],
      [T("Lettura", "Reading"), T("8 passi, OCR sul vostro server", "8 steps, OCR on your server")],
      [T("Verifica", "Check"), T("ogni valore sulla sua riga", "every value on its line")],
      [T("Costi", "Costs"), T("totale, verdetto, traccia", "total, verdict, trace")],
      [T("Confronto", "Compare"), T("stesse posizioni, vostra tariffa", "same holdings, your tariff")],
      [T("Rapporto", "Report"), T("approvato da un senior", "approved by a senior")],
    ];
    const w = 1.73;
    line(s, 0.6 + 0.15, 2.15, 6 * w, 0, X.rule, 1.5);
    st.forEach(([h, t], i) => {
      const x = 0.6 + i * w;
      tag(s, x, 2.0, i + 1, 0.3, i === 4 ? X.teal : X.ink);
      s.addText(h, tb({ x, y: 2.5, w: w - 0.15, h: 0.4, fontSize: 16, bold: true, color: X.ink }));
      s.addText(t, tb({ x, y: 2.9, w: w - 0.2, h: 0.8, fontSize: 12.5 }));
    });
    s.addText(T("Tre regole valgono ovunque", "Three rules hold everywhere"), tb({ x: 0.6, y: 4.3, w: 6, h: 0.35, fontSize: 13, bold: true, color: X.muted }));
    [[T("Nessuna fonte, nessuna cifra verificata.", "No source, no verified figure."), T("Ogni numero porta pagina e riquadro, cella o link.", "Every number carries page and box, cell or link.")],
      [T("Mancante non vuol dire zero.", "Missing is never zero."), T("Un costo non trovato resta «non stimato», visibile.", "A cost not found stays \"not estimated\", visible.")],
      [T("Senza servizio comparabile, nessun risparmio.", "No comparable service, no saving claim."), T("Se la proposta costa di più, l'app lo dice.", "If the proposal costs more, the app says so.")]].forEach(([h, t], i) => {
      const x = 0.6 + i * 4.1;
      line(s, x, 4.8, 3.85, 0, X.ink, 1.25);
      s.addText(h, tb({ x, y: 4.95, w: 3.85, h: 0.6, fontSize: 15, bold: true, color: X.ink }));
      s.addText(t, tb({ x, y: 5.6, w: 3.85, h: 0.6, fontSize: 12.5 }));
    });
  }

  {
    const s = slide(T("Il caso di prova", "The test case"), T("Una famiglia sintetica con due banche, come arriverebbe davvero", "A synthetic family with two banks, as it would really arrive"));
    table(s, [T("Documento", "Document"), T("Come arriva", "How it arrives"), T("Lingua", "Language"), T("Patrimonio", "Assets"), T("Posizioni", "Holdings"), T("Commissioni stampate", "Fees printed")], [
      ["Banca Verbano (Synthetic), Ticino", T("foto da telefono dell'estratto cartaceo", "phone photo of the paper statement"), "IT", chf("CHF 1'683'582"), "15", chf("CHF 10'357.68")],
      ["Banca Lemano (Synthetic), Lugano", T("PDF digitale", "born-digital PDF"), "EN", chf("CHF 1'780'788"), "14", chf("CHF 17'379.41")],
      [T("16 KID di fondi ed ETF", "16 fund and ETF KIDs"), T("documenti pubblici reali degli emittenti", "issuers' real public documents"), "IT/DE/FR/EN", "–", "–", T("costi correnti e di transazione", "ongoing and transaction costs")],
    ], { x: 0.6, y: 1.8, colW: [3.0, 3.2, 1.2, 1.65, 1.0, 2.05], align: ["left", "left", "left", "right", "right", "right"], fontSize: 13, rowH: 0.5 });
    kpi(s, 0.6, 4.05, 2.8, "18", T("file in un solo caricamento", "files in one upload"));
    kpi(s, 3.7, 4.05, 2.8, `${N.e2e.values}`, T("valori letti, ognuno con pagina e riquadro", "values read, each with page and box"));
    kpi(s, 6.8, 4.05, 2.8, "31 / 31", T("posizioni trovate; patrimonio = totali stampati", "holdings found; assets = printed totals"));
    kpi(s, 9.9, 4.05, 2.8, TOTAL, T("costo annuo noto = calcolo di controllo", "known annual cost = control calculation"), X.teal);
    note(s, T("Ogni pagina degli estratti porta la scritta SYNTHETIC: famiglia, banche, importi e IBAN sono inventati. Il calcolo di controllo è il motore eseguito fuori dal browser più le cifre stampate verificate a mano.",
      "Every statement page carries the word SYNTHETIC: family, banks, amounts and IBANs are invented. The control calculation is the engine run outside the browser plus the printed figures checked by hand."), 6.3);
  }

  // ======================= The app =======================
  SECTION = T("L'app", "The app");
  divider(1, T("L'app, passo per passo", "The app, step by step"), T("Le schermate vengono dall'analisi completa della famiglia Bernasconi (SINTETICA).", "Every screen comes from the complete review of the Bernasconi family (SYNTHETIC)."));

  const K = (n, it, en) => T(`${n} · ${it}`, `${n} · ${en}`);
  screen(K(1, "Clienti", "Clients"), T("La pagina iniziale dice chi richiamare oggi e quanto patrimonio è in gioco", "The home page says who to call today and how much is at stake"), "board", [
    [T("Da fare oggi", "Due today"), T("Prossime azioni scadute o in scadenza, in cima.", "Overdue and upcoming next actions, on top.")],
    [T("Quattro numeri", "Four numbers"), T("Aperti, patrimonio in pipeline, acquisiti, tasso di successo. Le stime mancanti non contano zero.", "Open, assets in pipeline, won, win rate. Missing estimates do not count as zero.")],
    [T("Una scheda per contatto", "One card per contact"), T("Si trascina tra le fasi; il bollino apre l'analisi dei costi collegata.", "Drag between stages; the chip opens the linked cost review.")],
  ]);

  screen(K(2, "Documenti", "Documents"), T("Si carica tutto insieme; l'app dice cosa manca, banca per banca", "Upload everything at once; the app says what is missing, bank by bank"), "documents", [
    [T("Un solo caricamento", "One upload"), T("PDF digitali o scansionati, foto, Excel, anche dalla fotocamera.", "Digital or scanned PDFs, photos, Excel, also from the camera.")],
    [T("Tipo riconosciuto da solo", "Type recognised on its own"), T("Estratto, KID, tariffario; banca, data, valori letti, stato.", "Statement, KID, price list; bank, date, values read, status.")],
    [T("Cosa ci serve", "What we need"), T("Per banca: estratto, rendiconto costi, tariffario. Per prodotto: il KID.", "Per bank: statement, cost report, price list. Per product: the KID.")],
  ]);

  screen(K(3, "Lettura", "Reading"), T("Ogni file passa 8 passi; se i conti non tornano, si ferma e chiede una persona", "Each file goes through 8 steps; if the sums do not add up, it stops and asks a person"), "reading", [
    [T("Lettura del testo", "Text reading"), T("Foto e scansioni con OCR sul vostro server, nessun servizio esterno. Qui: foto, 2 pagine, 7,5 s.", "Photos and scans with OCR on your server, no outside service. Here: photo, 2 pages, 7.5 s.")],
    [T("Ricerca dei valori", "Finding values"), T("25 valori, ognuno con la sua posizione esatta nel file.", "25 values, each with its exact position in the file.")],
    [T("Verifica umana", "Human check"), T("0 di 25 confermati da una persona: il file resta «da verificare».", "0 of 25 confirmed by a person: the file stays \"needs checking\".")],
  ]);

  screen(K(4, "Verifica", "Check"), T("Ogni valore accanto alla riga da cui viene; prima quelli dubbi", "Every value next to the line it came from; doubtful ones first"), "review", [
    [T("La riga sulla pagina", "The line on the page"), T("Il riquadro mostra da dove viene il valore.", "The box shows where the value comes from.")],
    [T("Filtri", "Filters"), T("«Serve il tuo controllo» per primo.", "\"Needs you\" comes first.")],
    [T("Valore e motivo", "Value and reason"), T("Qui IVA 8,1%: etichetta e valore non concordano.", "Here VAT 8.1%: label and value disagree.")],
    [T("Accetta, correggi, respingi", "Accept, correct, reject"), T("Anche da tastiera; ogni decisione resta nel registro.", "Keyboard too; every decision stays in the log.")],
  ], null, 1.22);

  screen(K(5, "Costi", "Costs"), T(`Prima la risposta: ${TOTAL} l'anno, e 51 punti da verificare prima di usarla`, `The answer first: ${TOTAL} a year, and 51 points to check before using it`), "costs", [
    [T("Verdetto", "Verdict"), T("Pronto, da verificare o incompleto.", "Ready, needs checking or incomplete.")],
    [T("Costo annuo noto", "Known annual cost"), T(`${fmt(N.e2e.pct)}% di CHF 3,46 mio, 2 banche, 31 posizioni.`, `${N.e2e.pct}% of CHF 3.46 m, 2 banks, 31 holdings.`)],
    [T("Dove sta il costo", "Where the cost sits"), T("Metà addebitata sui conti, metà dentro i fondi. 4 costi nascosti «non stimati», mai zero.", "Half billed on the accounts, half inside funds. 4 hidden costs \"not estimated\", never zero.")],
    [T("Punti da verificare", "Points to check"), T("In ordine di importo: 21 subito, 30 da verificare.", "By amount: 21 now, 30 to check.")],
  ], null, 1.22);

  {
    const s = slide(K(5, "Costi", "Costs"), T("Un clic su un numero apre il calcolo, la pagina e le decisioni", "One click on a number opens the calculation, the page and the decisions"));
    const a = shot(s, "traceTotal", { x: 0.6, y: 1.7, w: 4.2, h: 4.85 }, true, 1);
    const b = shot(s, "traceLine", { x: a.x + a.w + 0.3, y: 1.7, w: 4.2, h: 4.85 }, true, 2);
    s.addText(T("Il totale", "The total"), tb({ x: a.x, y: a.y + a.h + 0.08, w: a.w, h: 0.3, fontSize: 11, color: X.muted }));
    s.addText(T("Una voce: Banca Verbano, IVA", "One line: Banca Verbano, VAT"), tb({ x: b.x, y: b.y + b.h + 0.08, w: b.w, h: 0.3, fontSize: 11, color: X.muted }));
    points(s, [
      [T("45 voci, ognuna con stato", "45 lines, each with a status"), T("Rilevato sui conti, contrattuale o stimato da un KID.", "Observed on the accounts, contractual or estimated from a KID.")],
      [T("Il ritaglio della pagina", "The page crop"), T("La riga esatta, anche sulla foto: «IVA 8,1% 541,56».", "The exact line, on the photo too: \"VAT 8.1% 541.56\".")],
      [T("Storico dei controlli", "Check history"), T("Chi l'ha letta, quali controlli ha passato, dove è usata.", "Who read it, which checks it passed, where it is used.")],
    ], 9.55, 1.75, 3.2, 1.6);
  }

  screen(K(6, "Confronto", "Compare"), T("Stesse posizioni, vostra tariffa: qui la proposta costa CHF 649 in più, e l'app lo dice", "Same holdings, your tariff: the app shows the proposal costs CHF 649 more"), "compare", [
    [T("Differenza annua", "Annual difference"), T("Solo sui costi comparabili. Mai mostrata come risparmio se non lo è.", "On comparable costs only. Never shown as a saving when it is not.")],
    [T("Livello per livello", "Layer by layer"), T("Gestione, custodia, negoziazione, fondi, imposte: dove si guadagna e dove si perde.", "Management, custody, trading, funds, taxes: where it saves and where it costs more.")],
    [T("Perché è un limite", "Why it is a bound"), T("Bolli e IVA trattati uguali sui due lati, in parole semplici.", "Stamp duty and VAT treated alike on both sides, in plain words.")],
  ], T("La tariffa nel confronto è una tariffa di prova, non quella di Safe Capital.", "The tariff in the comparison is a test tariff, not Safe Capital's."));

  screen(K(7, "Rapporto", "Report"), T("Il rapporto resta una bozza finché un senior non lo approva", "The report stays a draft until a senior approves it"), "report", [
    [T("Tre cifre per il cliente", "Three figures for the client"), T("Oggi, con la proposta, differenza annua.", "Today, with the proposal, annual difference.")],
    [T("Pronto da inviare?", "Ready to send?"), T("Cosa manca ancora: qui 254 valori da verificare e l'approvazione.", "What is still open: here 254 values to check and the approval.")],
    [T("Quattro occhi", "Four eyes"), T("Approva solo un senior, non chi ha caricato o corretto. Mai margine interno o numeri di conto nel PDF.", "Only a senior approves, not whoever uploaded or corrected. Never internal margin or account numbers in the PDF.")],
  ]);

  screen(T("Per tutta la società", "For the whole firm"), T("Una pagina decide quanto è rigoroso FeeLens prima di dire «pronto»", "One page sets how strict FeeLens is before it says \"ready\""), "settings", [
    [T("Regola di verifica", "Review rule"), T("Rigorosa (consigliata per il pilota), bilanciata, leggera.", "Strict (advised for the pilot), balanced, light.")],
    [T("Soglia in CHF", "CHF threshold"), T("Ogni cifra sopra la soglia va confermata.", "Every figure above it needs a person.")],
    [T("Possibili altre commissioni", "Possible further fees"), T("Mostrate come intervallo accanto al totale, mai dentro.", "Shown as a range next to the total, never inside it.")],
    [T("Quattro occhi", "Four eyes"), T("Chi ha caricato o corretto non approva.", "Whoever uploaded or corrected cannot approve.")],
  ], T("Ogni modifica finisce nel registro attività. Team e accessi, registro e telefono: in appendice.", "Every change goes to the activity log. Team & access, log and phone: in the appendix."), 1.22);

  {
    const s = slide(T("Cosa ha mostrato il run", "What the run showed"), T("Le cifre tornano al centesimo; quattro cose da correggere prima del pilota", "The figures match to the cent; four things to fix before the pilot"));
    const ok = [
      [TOTAL, T("totale nel browser = calcolo di controllo", "browser total = control calculation")],
      [chf("CHF 27'737.09"), T("commissioni addebitate = somma di quelle stampate", "fees billed = sum of those printed")],
      [chf("CHF 3'464'369.62"), T("patrimonio = totali stampati; 31 posizioni su 31", "assets = printed totals; 31 of 31 holdings")],
      [`${N.e2e.upload_s} s`, T("per 18 file su un computer a 4 core (obiettivo 60 s)", "for 18 files on a 4-core machine (target 60 s)")],
    ];
    const fix = [
      [T("Lettore OCR", "OCR reader"), T("RapidOCR manca nell'installazione standard e in Docker: senza, la foto perde una posizione e i conti non tornano.", "RapidOCR is missing from the standard install and Docker: without it the photo loses a holding and the totals do not reconcile.")],
      [T("Cifra a zero", "Figure at zero"), T(`In ${O.zero} pagine ufficiali un costo stampato diventa 0. Viola «mancante non è zero».`, `On ${O.zero} official pages a printed cost becomes 0. Breaks "missing is never zero".`)],
      [T("Pannello evidenza", "Evidence panel"), T("Mostra «reported for None - None» per le commissioni degli estratti.", "Shows \"reported for None - None\" for statement fees.")],
      [T("Traduzione", "Translation"), T("Un avviso OCR resta in inglese nell'interfaccia italiana.", "One OCR warning stays in English in the Italian UI.")],
    ];
    s.addText(T("Funziona", "Works"), tb({ x: 0.6, y: 1.75, w: 5.6, h: 0.4, fontSize: 16, bold: true, color: X.teal }));
    s.addText(T("Da correggere", "To fix"), tb({ x: 6.9, y: 1.75, w: 5.8, h: 0.4, fontSize: 16, bold: true, color: X.red }));
    ok.forEach(([v, t], i) => {
      const y = 2.25 + i * 1.07;
      line(s, 0.6, y, 5.7, 0, X.rule);
      s.addText(v, tb({ x: 0.6, y: y + 0.12, w: 5.7, h: 0.45, fontSize: 20, bold: true, color: X.ink }));
      s.addText(t, tb({ x: 0.6, y: y + 0.58, w: 5.7, h: 0.4, fontSize: 12.5 }));
    });
    fix.forEach(([h, t], i) => {
      const y = 2.25 + i * 1.07;
      line(s, 6.9, y, 5.8, 0, X.rule);
      s.addText(h, tb({ x: 6.9, y: y + 0.12, w: 5.8, h: 0.35, fontSize: 15, bold: true, color: X.ink }));
      s.addText(t, tb({ x: 6.9, y: y + 0.48, w: 5.8, h: 0.55, fontSize: 12.5 }));
    });
  }

  // ======================= Accuracy =======================
  SECTION = T("Accuratezza", "Accuracy");
  divider(2, T("Quanto ci si può fidare dei numeri", "How far the numbers can be trusted"), T("Cosa abbiamo misurato, su quanti documenti, contro quale verità di riferimento, e cosa non è ancora misurato.", "What we measured, on how many documents, against which reference truth, and what is not measured yet."));

  {
    const s = slide(T("Come misuriamo", "How we measure"), T("Ogni valore letto finisce in uno di tre esiti; il terzo è quello che conta", "Every value read ends in one of three outcomes; the third is the one that matters"));
    s.addText(T("Valore nel golden set (verità di riferimento) confrontato con il valore dell'app, cifra per cifra, senza tolleranza: 0,81% contro 0,80% è un errore.",
      "Value in the gold set (reference truth) compared with the app's value, digit for digit, no tolerance: 0.81% against 0.80% is an error."), tb({ x: 0.6, y: 1.7, w: 12.1, h: 0.5, fontSize: 14 }));
    const out = [
      [T("Giusto", "Right"), T("Stesso valore della verità.", "Same value as the truth."), X.teal],
      [T("Mancato", "Missed"), T("L'app non lo trova. Si vede: l'analista sa che manca e lo inserisce.", "The app does not find it. It shows: the analyst knows it is missing and types it in."), X.ink],
      [T("Sbagliato senza avviso", "Wrong, no warning"), T("Un numero sbagliato presentato come buono. È l'errore pericoloso: per questo l'obiettivo è sotto l'1%.", "A wrong number presented as good. The dangerous error: hence the target below 1%."), X.red],
    ];
    out.forEach(([h, t, c], i) => {
      const x = 0.6 + i * 4.1;
      rect(s, x, 2.45, 3.85, 1.75, { line: i === 2 ? X.red : X.rule, lw: i === 2 ? 1.5 : 0.75 });
      s.addText(h, tb({ x: x + 0.25, y: 2.65, w: 3.4, h: 0.4, fontSize: 18, bold: true, color: c }));
      s.addText(t, tb({ x: x + 0.25, y: 3.1, w: 3.4, h: 1.0, fontSize: 13 }));
    });
    const defs = [
      [T("Recall", "Recall"), T("valori giusti ÷ valori nel golden set: quanti ne trova.", "right values ÷ values in the gold set: how many it finds.")],
      [T("Errore sicuro", "Confident error"), T("sbagliati senza avviso ÷ valori mostrati come buoni.", "wrong without warning ÷ values shown as good.")],
      [T("Limite al 95%", "95% bound"), T("con pochi documenti un 100% può essere fortuna: il limite dice quanto peggio può essere il valore vero (Clopper-Pearson).", "with few documents a 100% can be luck: the bound says how much worse the true value could be (Clopper-Pearson).")],
      [T("Supera, non provato", "Pass, not proven"), T("il risultato rispetta l'obiettivo ma i documenti sono troppo pochi; per dire «meno dell'1% di errori» servono 299 valori senza errori.", "the result meets the target but there are too few documents; \"under 1% wrong\" needs 299 values without an error.")],
    ];
    defs.forEach(([h, t], i) => {
      const y = 4.55 + i * 0.52;
      line(s, 0.6, y, 12.1, 0, X.faint);
      s.addText(h, tb({ x: 0.6, y: y + 0.1, w: 2.6, h: 0.4, fontSize: 13.5, bold: true, color: X.ink }));
      s.addText(t, tb({ x: 3.3, y: y + 0.1, w: 9.4, h: 0.4, fontSize: 13.5 }));
    });
  }

  {
    const s = slide(T("Su cosa abbiamo testato", "What we tested on"), T(`${N.corpus.files} documenti pubblici reali e ${N.real.n} estratti sintetici in 7 condizioni`, `${N.corpus.files} real public documents and ${N.real.n} synthetic statements in 7 conditions`));
    table(s, [T("Banco di prova", "Test set"), T("Cosa contiene", "What it holds"), T("Documenti", "Documents"), T("Valori di riferimento", "Reference values"), T("Da dove viene la verità", "Where the truth comes from")], [
      ["KID gold", T("KID PRIIPs pubblici la cui tabella dei costi torna da sola", "Public PRIIPs KIDs whose cost table closes by itself"), { text: `${N.kid.n}`, bold: true }, `${2 * N.kid.n} ${T("tassi", "rates")}`, T("aritmetica del KID: tasso × 10'000 = importo, somme = totale", "the KID's own arithmetic: rate × 10,000 = amount, sums = total")],
      [T("Pagine ufficiali", "Official pages"), T("tariffari, KID, estratti di banche svizzere ed europee", "price lists, KIDs, statements of Swiss and European banks"), { text: `${O.docs}`, bold: true }, `${O.cnt_n} ${T("commissioni", "fees")}`, T("ogni commissione trascritta e controllata a mano", "every fee transcribed and checked by hand")],
      [T("Estratti realistici", "Realistic statements"), T("SINTETICI, 6 layout (CH, IT, UK, USA), ISIN e KID reali", "SYNTHETIC, 6 layouts (CH, IT, UK, US), real ISINs and KIDs"), { text: `${N.real.n} × 7`, bold: true }, `${N.real.hold_n} ${T("posizioni", "holdings")} + ${N.real.fee_n} ${T("commissioni", "fees")}`, T("generati: verità nota per costruzione", "generated: truth known by construction")],
      [T("Estratti pubblici", "Public statements"), T("esempi pubblicati da Fidelity, AJ Bell, Edward Jones, UOB", "samples published by Fidelity, AJ Bell, Edward Jones, UOB"), { text: "4", bold: true }, T("34 posizioni + 4 patrimoni", "34 holdings + 4 totals"), T("trascritti a mano", "transcribed by hand")],
      [T("Clienti demo", "Demo prospects"), T("P-1042 e P-2077, pacchetti SINTETICI completi", "P-1042 and P-2077, complete SYNTHETIC packs"), { text: "15", bold: true }, `${N.syn.n1 + N.syn.n2} ${T("valori", "values")}`, T("generati; usati anche per sviluppare", "generated; also used while developing")],
      [T("Corpus pubblico", "Public corpus"), T("tariffari CH e IT, KID, rendiconti", "CH and IT price lists, KIDs, cost reports"), { text: `${N.corpus.files}`, bold: true }, T("tipo di documento", "document type"), T("classificazione nel manifest", "classification in the manifest")],
    ], { x: 0.6, y: 1.8, colW: [2.0, 4.1, 1.25, 2.35, 2.4], align: ["left", "left", "right", "right", "left"], fontSize: 12.5, rowH: 0.56 });
    note(s, T("Nessun banco di prova contiene estratti reali di clienti. Il corpus pubblico si scarica con data/specimens/tools/fetch.py (388 di 399 file ancora disponibili).",
      "No test set holds real client statements. The public corpus is downloaded with data/specimens/tools/fetch.py (388 of 399 files still available)."), 6.2);
  }

  {
    const s = slide(T("Risultati · documenti digitali", "Results · digital documents"), T("Digitale: 100% trovato, 0 errori; sopra gli obiettivi, non ancora provato", "Digital documents: 100% found, 0 errors; above target, not yet proven"));
    // Range plot: where the true value can lie (95% lower bound to measured) against the target.
    const lo = 90, hi = 100, X0 = 5.3, W = 6.4, xs = (v) => X0 + ((v - lo) / (hi - lo)) * W;
    const rows = R.digital.filter((r) => r.value === "100%" && r.n > 1);
    const y0 = 2.35, rh = 0.62;
    [90, 92, 94, 96, 98, 100].forEach((v) => {
      line(s, xs(v), y0 - 0.15, 0, rows.length * rh + 0.05, X.faint);
      s.addText(fmt(v) + "%", tb({ x: xs(v) - 0.4, y: y0 + rows.length * rh - 0.05, w: 0.8, h: 0.3, fontSize: 11, color: X.muted, align: "center" }));
    });
    s.addText(T("dove può stare il valore vero (95%)", "where the true value can lie (95%)"), tb({ x: X0, y: 1.75, w: 4, h: 0.3, fontSize: 11, color: X.muted }));
    rows.forEach((r, i) => {
      const y = y0 + i * rh;
      const b = parseFloat(r.bound.replace(/[^\d.]/g, "")), t = parseFloat(r.target.replace(/[^\d.]/g, ""));
      s.addText(T(r.it, r.en), tb({ x: 0.6, y: y - 0.02, w: 4.0, h: 0.3, fontSize: 13, bold: true, color: X.ink }));
      s.addText(`n = ${r.n}`, tb({ x: 4.6, y: y - 0.02, w: 0.65, h: 0.3, fontSize: 12, color: X.muted }));
      rect(s, xs(b), y + 0.02, xs(100) - xs(b), 0.2, { fill: X.tealMid });
      s.addShape(pres.shapes.OVAL, { x: xs(100) - 0.1, y: y + 0.02, w: 0.2, h: 0.2, fill: { color: X.teal }, line: { color: X.white, width: 1 } });
      line(s, xs(t), y - 0.06, 0, 0.36, X.ink, 2);
      s.addText(T("non provato", "not proven"), tb({ x: 11.95, y: y - 0.02, w: 1.0, h: 0.3, fontSize: 11.5, color: X.muted }));
    });
    // Legend
    const ly = 6.35;
    s.addShape(pres.shapes.OVAL, { x: 0.6, y: ly + 0.04, w: 0.18, h: 0.18, fill: { color: X.teal }, line: { type: "none" } });
    s.addText(T("misurato", "measured"), tb({ x: 0.85, y: ly, w: 1.2, h: 0.28, fontSize: 11.5, color: X.muted }));
    rect(s, 2.0, ly + 0.05, 0.4, 0.16, { fill: X.tealMid });
    s.addText(T("limite inferiore al 95%", "95% lower bound"), tb({ x: 2.5, y: ly, w: 2.2, h: 0.28, fontSize: 11.5, color: X.muted }));
    line(s, 4.8, ly, 0, 0.26, X.ink, 2);
    s.addText(T("obiettivo", "target"), tb({ x: 4.92, y: ly, w: 1.2, h: 0.28, fontSize: 11.5, color: X.muted }));
    const kw = R.digital.find((r) => r.value === "0");
    s.addText([
      { text: T("Errori sicuri sui KID: ", "Confident errors on KIDs: "), options: { bold: true, color: X.ink } },
      { text: T(`0 su ${kw.n} (limite ${fmt(kw.bound)}, obiettivo ${fmt(kw.target)}). Totale nel browser = motore e verifica a mano: 1 su 1.`, `0 of ${kw.n} (bound ${kw.bound}, target ${kw.target}). Browser total = engine and hand check: 1 of 1.`) },
    ], tb({ x: 6.4, y: ly - 0.02, w: 6.4, h: 0.5, fontSize: 11.5 }));
  }

  {
    const s = slide(T("Risultati · foto e scansioni", "Results · photos and scans"), T("Scansioni e foto normali come il digitale; su fax e foto scure serve una persona", "Scans and photos match digital; fax-like copies and dark photos need a person"));
    const C = R.conditions;
    const num = (v) => parseFloat(v);
    s.addChart(pres.charts.BAR, [
      { name: T("Posizioni", "Holdings"), labels: C.map((c) => T(c.it, c.en)), values: C.map((c) => num(c.hold)) },
      { name: T("Commissioni", "Fees"), labels: C.map((c) => T(c.it, c.en)), values: C.map((c) => num(c.fees)) },
    ], {
      x: 0.5, y: 1.7, w: 8.9, h: 4.9, barDir: "col", barGrouping: "clustered", barGapWidthPct: 60,
      chartColors: [X.ink, X.tealMid], showLegend: true, legendPos: "t", legendFontSize: 12, legendFontFace: FONT, legendColor: X.body,
      showValue: true, dataLabelFontSize: 10, dataLabelColor: X.body, dataLabelFontFace: FONT, dataLabelFormatCode: '0"%"', dataLabelPosition: "outEnd",
      valAxisMinVal: 0, valAxisMaxVal: 110, valAxisHidden: true, valGridLine: { style: "none" },
      catAxisLabelFontSize: 11, catAxisLabelFontFace: FONT, catAxisLabelColor: X.body, catAxisLineShow: true, catAxisLineColor: X.rule,
    });
    const side = [
      ["0", T("errori senza avviso in tutte e 7 le condizioni", "errors without a warning in all 7 conditions"), X.teal],
      ["46%", T("commissioni trovate su copie tipo fax: il resto va inserito a mano", "fees found on fax-like copies: the rest is typed by hand"), X.red],
      ["70%", T("tassi dei KID su foto scure (dal 53% del 3 dicembre)", "KID rates on dark photos (up from 53% on 3 December)"), X.ink],
    ];
    side.forEach(([v, t, c], i) => kpi(s, 9.8, 1.8 + i * 1.6, 2.9, v, t, c, 30));
    note(s, T(`${N.real.n} estratti SINTETICI per condizione: ${N.real.hold_n} posizioni e ${N.real.fee_n} commissioni ciascuna. Lettore RapidOCR. Misurato l'11 dicembre 2026; KID su foto: 3 dicembre.`,
      `${N.real.n} SYNTHETIC statements per condition: ${N.real.hold_n} holdings and ${N.real.fee_n} fees each. RapidOCR reader. Measured 11 December 2026; KIDs on photos: 3 December.`));
  }

  {
    const s = slide(T("Risultati · lettore OCR", "Results · OCR reader"), T("Senza RapidOCR foto e scansioni crollano: va nell'installazione standard", "Without RapidOCR, photos and scans collapse: it belongs in the standard install"));
    const C = R.conditions.filter((c) => c.tess !== "100% / 100%");
    s.addChart(pres.charts.BAR, [
      { name: "RapidOCR", labels: C.map((c) => T(c.it, c.en)), values: C.map((c) => parseFloat(c.hold)) },
      { name: T("Solo Tesseract (installazione standard e Docker oggi)", "Tesseract only (standard install and Docker today)"), labels: C.map((c) => T(c.it, c.en)), values: C.map((c) => parseFloat(c.tess)) },
    ], {
      x: 0.5, y: 1.7, w: 8.9, h: 4.9, barDir: "bar", barGrouping: "clustered", barGapWidthPct: 50,
      chartColors: [X.teal, X.rule], showLegend: true, legendPos: "t", legendFontSize: 12, legendFontFace: FONT, legendColor: X.body,
      showValue: true, dataLabelFontSize: 10.5, dataLabelColor: X.body, dataLabelFontFace: FONT, dataLabelFormatCode: '0"%"', dataLabelPosition: "outEnd",
      valAxisMinVal: 0, valAxisMaxVal: 115, valAxisHidden: true, valGridLine: { style: "none" }, catAxisOrientation: "maxMin",
      catAxisLabelFontSize: 12, catAxisLabelFontFace: FONT, catAxisLabelColor: X.body, catAxisLineShow: false,
    });
    s.addText(T("Posizioni trovate per condizione", "Holdings found per condition"), tb({ x: 0.6, y: 1.55, w: 6, h: 0.3, fontSize: 11, color: X.muted }));
    kpi(s, 9.8, 1.8, 2.9, T("12% invece di 78%", "12% instead of 78%"), T("posizioni su foto scure con il solo Tesseract", "holdings on dark photos with Tesseract only"), X.red, 24);
    kpi(s, 9.8, 3.45, 2.9, "0%", T("su foto di lato: senza RapidOCR la pagina non si raddrizza", "on sideways photos: without RapidOCR the page is not turned upright"), X.red, 24);
    s.addText(T("Il run completo usava RapidOCR. Correzione: aggiungere il lettore all'immagine Docker e verificare che stia nei 512 MB del server.",
      "The complete run used RapidOCR. Fix: add the reader to the Docker image and check it fits the server's 512 MB."), tb({ x: 9.8, y: 5.15, w: 2.9, h: 1.4, fontSize: 12.5, color: X.ink, bold: true }));
  }

  {
    const s = slide(T("Risultati · pagine ufficiali e tariffari", "Results · official pages and price lists"), T(`Pagine ufficiali: l'analista ne vede il ${fmt(L.found)}%, da solo il sistema ne conta il ${pct(O.cnt_k, O.cnt_n)}`, `Official pages: the analyst sees ${L.found}% of fees; alone, the system counts ${pct(O.cnt_k, O.cnt_n)}`));
    const bars = [
      [T("Mostrata all'analista", "Shown to the analyst"), T("tra le cifre che l'app mostra su quella pagina", "among the figures the app shows on that page"), parseFloat(L.found), `${L.pages} ${T("pagine", "pages")}`, X.teal],
      [T("Proposta come commissione", "Offered as a fee"), T("valore ed etichetta giusti, da confermare", "right value and label, to confirm"), (100 * O.cand_k) / O.cand_n, `${O.docs} ${T("documenti", "documents")}`, X.tealMid],
      [T("Contata da sola nel totale", "Counted in the total alone"), T("senza nessuna persona", "with no person at all"), (100 * O.cnt_k) / O.cnt_n, `${O.cnt_n} ${T("commissioni", "fees")}`, X.ink],
    ];
    const bx = 4.6, bw = 6.0;
    bars.forEach(([h, t, v, n, c], i) => {
      const y = 1.95 + i * 1.12;
      s.addText(h, tb({ x: 0.6, y, w: 3.9, h: 0.35, fontSize: 15, bold: true, color: X.ink }));
      s.addText(t, tb({ x: 0.6, y: y + 0.36, w: 3.9, h: 0.5, fontSize: 12, color: X.muted }));
      rect(s, bx, y + 0.05, bw, 0.5, { fill: X.panel });
      rect(s, bx, y + 0.05, Math.max(0.04, (bw * v) / 100), 0.5, { fill: c });
      s.addText(fmt(v.toFixed(v > 50 && Number.isInteger(v) ? 0 : 1)) + "%", tb({ x: bx + bw + 0.15, y: y + 0.02, w: 1.0, h: 0.55, fontSize: 22, bold: true, color: X.ink, valign: "middle" }));
      s.addText(n, tb({ x: bx + bw + 0.15, y: y + 0.55, w: 1.6, h: 0.3, fontSize: 11, color: X.muted }));
    });
    line(s, 0.6, 5.35, 12.1, 0, X.rule);
    s.addText([
      { text: T("Perché tre numeri. ", "Why three numbers. "), options: { bold: true, color: X.ink } },
      { text: T(`Stesse pagine, regole diverse: una cifra di un tariffario vale per il cliente solo se l'analista la sceglie. Errori: ${fmt(L.wrong)}% tra quelle segnate «verificate» dal banco di prova; ${O.wr_k} su ${O.wr_n} sul percorso automatico (tabelle a fasce, KID assicurativi).`,
        `Same pages, different rules: a price-list figure applies to the client only if the analyst picks it. Errors: ${L.wrong}% of those marked "verified" on the lab bench; ${O.wr_k} of ${O.wr_n} on the automatic path (tiered tables, insurance KIDs).`) },
    ], tb({ x: 0.6, y: 5.5, w: 12.1, h: 0.8, fontSize: 13 }));
    note(s, T("Nessun calo: il 14 novembre «mostrata» era 87% e «segnata verificata ma sbagliata» 7,3%. Il 2 dicembre mancavano 7 documenti non scaricati, oggi ci sono tutti.",
      "No drop: on 14 November \"shown\" was 87% and \"marked verified but wrong\" 7.3%. On 2 December 7 documents had not been downloaded; today all are there."));
  }

  {
    const s = slide(T("Golden set", "Gold set"), T("La verità di riferimento c'è, ma non è ancora firmata e non include clienti reali", "The reference truth exists, but it is not signed off yet and holds no real clients"));
    table(s, [T("Golden set", "Gold set"), T("Come è stato costruito", "How it was built"), T("Chi l'ha controllato", "Who checked it"), T("Quanto prova", "How much it proves")], [
      [`KID gold (${N.kid.n_full})`, T("preparato da Claude; tenuto solo se l'aritmetica del KID torna", "drafted by Claude; kept only if the KID's arithmetic closes"), { text: T("controllo a campione del 10% pronto, 0 risposte", "10% spot check ready, 0 answers"), color: X.red }, T("forte: verità che si controlla da sola", "strong: truth that checks itself")],
      [`${T("Pagine ufficiali", "Official pages")} (${O.cnt_n})`, T(`commissioni trascritte a mano su ${O.docs} documenti pubblici`, `fees transcribed by hand on ${O.docs} public documents`), T("revisione a mano (novembre)", "hand review (November)"), T("media: usato anche per sviluppare", "medium: also used while developing")],
      [T("Estratti realistici", "Realistic statements"), T("generati con verità nota; ISIN e KID reali", "generated with known truth; real ISINs and KIDs"), T("per costruzione", "by construction"), T("media: layout inventati", "medium: invented layouts")],
      [T("Estratti pubblici (4)", "Public statements (4)"), T("trascritti a mano", "transcribed by hand"), T("revisione a mano", "hand review"), T("debole: pochi, nessuna banca CH o IT", "weak: few, no CH or IT bank")],
      [T("Estratti reali di clienti", "Real client statements"), "–", "–", { text: T("assenti: è la prova che manca", "none: the missing proof"), color: X.red, bold: true }],
    ], { x: 0.6, y: 1.8, colW: [2.6, 4.0, 3.0, 2.5], align: ["left", "left", "left", "left"], fontSize: 12.5, rowH: 0.56 });
    s.addText([
      { text: T("Risposta breve. ", "Short answer. "), options: { bold: true, color: X.ink } },
      { text: T("Ogni misura si rifà con un comando e i risultati sono salvati con data. Il quadro complessivo (scorecard) dice ancora «NON supera»: nessun obiettivo è provato con abbastanza documenti.",
        "Every measurement reruns with one command and results are saved with a date. The overall scorecard still says \"FAIL\": no target is proven with enough documents.") },
    ], tb({ x: 0.6, y: 5.45, w: 12.1, h: 0.9, fontSize: 14 }));
  }

  // ======================= Decisions =======================
  SECTION = T("Prossimi passi", "Next steps");
  {
    const s = slide(T("Prossimi passi", "Next steps"), T("Dal misurato al provato: tre decisioni, quattro passi", "From measured to proven: three decisions, four steps"));
    s.addText(T("Decisioni richieste", "Decisions asked"), tb({ x: 0.6, y: 1.75, w: 5.6, h: 0.4, fontSize: 16, bold: true, color: X.teal }));
    const dec = [
      [T("Avviare il pilota", "Start the pilot"), T("10 clienti reali di Safe Capital, regola «rigorosa», quattro occhi. Dove gira: un computer di Safe Capital o un server svizzero.", "10 real Safe Capital clients, \"strict\" rule, four eyes. Where it runs: a Safe Capital computer or a Swiss server.")],
      [T("Firmare il golden set", "Sign off the gold set"), T("18 KID scelti a caso (10%), su una pagina già pronta: circa 30 minuti.", "18 randomly picked KIDs (10%), on a page already prepared: about 30 minutes.")],
      [T("Approvare la correzione OCR", "Approve the OCR fix"), T("RapidOCR nell'immagine standard, da verificare nei 512 MB del server.", "RapidOCR in the standard image, to be checked within the server's 512 MB.")],
    ];
    dec.forEach(([h, t], i) => {
      const y = 2.25 + i * 1.4;
      rect(s, 0.6, y, 5.8, 1.25, { line: X.teal, lw: 1.25 });
      tag(s, 0.8, y + 0.2, i + 1);
      s.addText(h, tb({ x: 1.25, y: y + 0.18, w: 5.0, h: 0.35, fontSize: 15, bold: true, color: X.ink }));
      s.addText(t, tb({ x: 1.25, y: y + 0.55, w: 5.0, h: 0.65, fontSize: 12.5 }));
    });
    s.addText(T("Poi, in ordine", "Then, in order"), tb({ x: 6.9, y: 1.75, w: 5.8, h: 0.4, fontSize: 16, bold: true, color: X.ink }));
    const steps = [
      [T("Correggere i quattro difetti", "Fix the four defects"), T("OCR, cifra a zero, pannello evidenza, traduzione.", "OCR, figure at zero, evidence panel, translation.")],
      [T("Pilota con verifica a mano", "Pilot with hand checks"), T("Ogni cifra confermata da una persona; si misura recall ed errori sui documenti veri.", "Every figure confirmed by a person; recall and errors measured on the real documents.")],
      [T("Golden set più grande", "A larger gold set"), T("Almeno 300 valori senza errori per dire «meno dell'1% di errori».", "At least 300 values without an error to say \"under 1% wrong\".")],
      [T("Prova cronometrata", "Timed trial"), T("Stessa analisi a mano e con FeeLens: ore risparmiate per cliente.", "Same review by hand and with FeeLens: hours saved per client.")],
    ];
    steps.forEach(([h, t], i) => {
      const y = 2.25 + i * 1.05;
      line(s, 6.9, y, 5.8, 0, X.rule);
      s.addText(String(i + 1), tb({ x: 6.9, y: y + 0.1, w: 0.4, h: 0.4, fontSize: 18, bold: true, color: X.muted }));
      s.addText(h, tb({ x: 7.35, y: y + 0.12, w: 5.35, h: 0.35, fontSize: 14.5, bold: true, color: X.ink }));
      s.addText(t, tb({ x: 7.35, y: y + 0.47, w: 5.35, h: 0.5, fontSize: 12.5 }));
    });
    rect(s, 0.6, 6.42, 12.1, 0.5, { fill: X.panel });
    s.addText(T("Fino ad allora: FeeLens prepara e cita, una persona decide. Ogni rapporto resta una bozza finché un senior non lo approva.",
      "Until then: FeeLens prepares and cites, a person decides. Every report stays a draft until a senior approves it."), tb({ x: 0.8, y: 6.42, w: 11.7, h: 0.5, fontSize: 13, bold: true, color: X.ink, valign: "middle" }));
  }

  // ======================= Appendix =======================
  SECTION = T("Appendice", "Appendix");
  {
    const s = slide(T("Appendice · per tutta la società", "Appendix · for the whole firm"), T("Team e accessi, registro attività, telefono", "Team & access, activity log, phone"));
    const b = shot(s, "activity", { x: 0.6, y: 1.7, w: 7.0, h: 4.4 }, false);
    shot(s, "phoneCosts", { x: 8.0, y: 1.7, w: 2.1, h: 4.55 }, false);
    shot(s, "phoneCrm", { x: 10.4, y: 1.7, w: 2.1, h: 4.55 }, false);
    s.addText(T("Registro attività: chi ha aperto, caricato o modificato cosa, con l'impronta del file; le voci non si cancellano. Team e accessi: persone con nome e ruolo (analista, senior, relationship manager, admin), accesso in due passaggi.",
      "Activity log: who opened, uploaded or changed what, with the file fingerprint; entries cannot be deleted. Team & access: named people with a role (analyst, senior, relationship manager, admin), two-step sign-in."), tb({ x: b.x, y: b.y + b.h + 0.15, w: b.w, h: 0.8, fontSize: 12.5 }));
    s.addText(T("Stesse cifre sul telefono.", "Same figures on a phone."), tb({ x: 8.0, y: 6.4, w: 4.5, h: 0.4, fontSize: 12.5 }));
  }

  {
    const s = slide(T("Appendice · tutti i risultati", "Appendix · all results"), T("Risultati per compito, con limite al 95% e obiettivo", "Results per task, with 95% bound and target"));
    table(s, [T("Compito", "Task"), "n", T("Oggi", "Today"), T("Limite 95%", "95% bound"), T("Obiettivo", "Target"), T("Esito", "Verdict")],
      R.digital.map((r) => [T(r.it, r.en), r.n, { text: fmt(r.value), bold: true }, fmt(r.bound), fmt(r.target), { text: T("supera, non provato", "pass, not proven"), color: X.muted }]),
      { x: 0.6, y: 1.75, colW: [5.2, 0.8, 1.3, 1.6, 1.4, 1.8], align: ["left", "right", "right", "right", "right", "left"], fontSize: 12, rowH: 0.38 });
  }

  {
    const s = slide(T("Appendice · foto e scansioni", "Appendix · photos and scans"), T("Risultati per condizione del documento", "Results per document condition"));
    table(s, [T("Condizione", "Condition"), T("Posizioni", "Holdings"), T("Commissioni", "Fees"), T("Sbagliati senza avviso", "Wrong, no warning"), T("Solo Tesseract", "Tesseract only"), T("KID: corrente / transazione", "KID: ongoing / transaction")],
      R.conditions.map((c) => [T(c.it, c.en), c.hold, c.fees, c.wrong, c.tess, c.kid]),
      { x: 0.6, y: 1.75, colW: [3.6, 1.5, 1.5, 2.2, 1.6, 2.2], align: ["left", "right", "right", "right", "right", "right"], fontSize: 12.5, rowH: 0.48 });
    note(s, T("Estratti: 11 dicembre 2026, RapidOCR salvo «Solo Tesseract». KID su foto e scansioni: 3 dicembre 2026.", "Statements: 11 December 2026, RapidOCR except \"Tesseract only\". KIDs on photos and scans: 3 December 2026."), 6.0);
  }

  {
    const s = slide(T("Appendice · come rifare ogni misura", "Appendix · how to rerun each measurement"), T("Un comando per ogni numero di questa presentazione", "One command for every number in this deck"));
    table(s, [T("Misura", "Measure"), T("Comando (cartella backend/)", "Command (backend/ folder)"), T("Durata", "Time")], [
      ["KID gold", "uv run python -m pce.evaluation.kid_gold [--variant scan|photo|…]", T("~5 min; 30-45 min per variante", "~5 min; 30-45 min per variant")],
      [T("Pagine ufficiali, clienti demo", "Official pages, demo prospects"), "uv run python -m pce.evaluation --corpus synthetic-p1042,synthetic-p2077,ocrbench", "~16 min"],
      [T("Estratti realistici", "Realistic statements"), "uv sync --extra rapidocr && uv run python -m pce.evaluation.realistic --n 18", "~35 min"],
      [T("Banco di prova (mostrata)", "Lab bench (shown)"), "python data/specimens/strategies/run.py --only \"production extract() after SC-5.8\"", "~10 min"],
      [T("Run completo nel browser", "Complete browser run"), "pce.evaluation.realistic.pack ../var/fullrun + playwright walkthrough.spec.ts", "~3 min"],
      [T("Scorecard con limiti al 95%", "Scorecard with 95% bounds"), "uv run python -m pce.evaluation.scorecard --refresh", "< 1 s"],
    ], { x: 0.6, y: 1.8, colW: [3.0, 7.3, 1.8], align: ["left", "left", "left"], fontSize: 11.5, rowH: 0.48 });
    note(s, T("Definizioni, obiettivi e soglie: docs/research/GOLD_SET.md. Conteggi: data/evaluation/scorecard.json.", "Definitions, targets and thresholds: docs/research/GOLD_SET.md. Counts: data/evaluation/scorecard.json."), 5.2);
  }

  await pres.writeFile({ fileName: OUT });
  console.log("wrote", OUT);
})();
