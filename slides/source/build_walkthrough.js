// Builds "FeeLens in pratica / FeeLens in practice": every screen of the app on a complete SYNTHETIC run, then
// the accuracy report (what was tested, on how many documents, gold data, results with 95% bounds, limits).
// One source, two languages:
//   DECK_LANG=it node build_walkthrough.js   -> ../FeeLens_InPratica_IT.pptx
//   DECK_LANG=en node build_walkthrough.js   -> ../FeeLens_InPractice_EN.pptx
// Screenshots: img/walkthrough/<lang>/, main 023a115 on 2026-12-11, taken by frontend/tests/e2e/walkthrough.spec.ts
// (local) on the SC-16.3 pack (pce.evaluation.realistic.pack): two SYNTHETIC banks + 16 public KIDs, 18 files.
// Accuracy numbers: re-run on main 023a115 on 2026-12-11 (see N below and docs/research/GOLD_SET.md for definitions).
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const lu = require("react-icons/lu");
const N = require("./walkthrough_numbers.json");

const LANG = (process.env.DECK_LANG || "it").toLowerCase() === "en" ? "en" : "it";
const T = (it, en) => (LANG === "it" ? it : en);
const OUT = path.resolve(__dirname, "..", LANG === "it" ? "FeeLens_InPratica_IT.pptx" : "FeeLens_InPractice_EN.pptx");
const SHOT = (n) => path.join(__dirname, "img", "walkthrough", LANG, n + ".jpg");
const pct = (k, n, d = 1) => (n ? ((100 * k) / n).toFixed(d) : "–") + "%";
const fmt = (x) => (LANG === "it" ? String(x).replace(".", ",") : String(x));
const P = (k, n, d = 1) => fmt(pct(k, n, d));

const X = {
  text: "14202E", navy: "0F2A4A", teal: "0F766E", tealSoft: "E3F2F0", amber: "B45309", amberSoft: "FDF3E2",
  red: "B42318", redSoft: "FDECEA", green: "1E7A46", greenSoft: "E7F4EC", muted: "5B6676", bg: "F7F6F2",
  border: "DEDAD1", white: "FFFFFF", infoSoft: "E6ECF4", paleNavy: "9FB3C8",
};

async function icon(name, color, size = 256) {
  const Cmp = lu[name] || lu.LuCircle;
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Cmp, { color: "#" + color, size: String(size), strokeWidth: 1.75 }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}
function imgSize(file) {
  const b = fs.readFileSync(file);
  let i = 2;
  while (i < b.length) {
    const m = b[i + 1], len = b.readUInt16BE(i + 2);
    if (m >= 0xc0 && m <= 0xc3) return { h: b.readUInt16BE(i + 5), w: b.readUInt16BE(i + 7) };
    i += 2 + len;
  }
  throw new Error("no size " + file);
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5 in
  pres.title = T("FeeLens in pratica · come funziona e quanto è affidabile", "FeeLens in practice · how it works and how far to trust it");
  pres.author = "FeeLens"; pres.company = "FeeLens";
  pres.theme = { headFontFace: "Calibri", bodyFontFace: "Calibri" };

  pres.defineSlideMaster({ title: "Dark", background: { color: X.navy }, objects: [] });
  pres.defineSlideMaster({
    title: "Content", background: { color: X.white },
    objects: [
      { text: { text: T("FeeLens in pratica · dati cliente SINTETICI, KID e documenti pubblici reali · app su main, 11 dicembre 2026", "FeeLens in practice · SYNTHETIC client data, real public KIDs and documents · app on main, 11 December 2026"), options: { x: 0.5, y: 7.08, w: 10.5, h: 0.25, fontSize: 9, color: X.muted, margin: 0 } } },
    ],
    slideNumber: { x: 12.3, y: 7.08, w: 0.55, h: 0.25, fontSize: 9, color: X.muted, align: "right" },
  });

  const sections = new Set();
  const addSlide = pres.addSlide.bind(pres);
  pres.addSlide = (o) => {
    if (o && o.sectionTitle && !sections.has(o.sectionTitle)) { pres.addSection({ title: o.sectionTitle }); sections.add(o.sectionTitle); }
    return addSlide(o);
  };
  const tb = (o) => Object.assign({ margin: 0, fontSize: 14, color: X.text, valign: "top", fontFace: "Calibri" }, o);
  const content = (kicker, title, section) => {
    const s = pres.addSlide({ masterName: "Content", sectionTitle: section });
    s.addText(kicker.toUpperCase(), tb({ x: 0.5, y: 0.32, w: 11, h: 0.25, fontSize: 11, bold: true, color: X.teal, charSpacing: 2 }));
    s.addText(title, tb({ x: 0.5, y: 0.58, w: 12.3, h: 0.7, fontSize: 26, bold: true, color: X.navy }));
    return s;
  };
  const RULE = { [X.tealSoft]: X.teal, [X.amberSoft]: X.amber, [X.redSoft]: X.red, [X.greenSoft]: X.green, [X.infoSoft]: X.navy };
  const card = (s, x, y, w, h, fill, line) => {
    s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: X.white }, line: { color: line || X.border, width: 0.75 } });
    const rule = RULE[fill];
    if (rule) s.addShape(pres.shapes.RECTANGLE, { x, y, w, h: 0.06, fill: { color: rule }, line: { color: rule, width: 0 } });
  };
  const badge = (s, x, y, n, d = 0.34, fill = X.amber) => {
    s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: X.white, width: 1.5 } });
    s.addText(String(n), tb({ x, y, w: d, h: d, fontSize: 13, bold: true, color: X.white, align: "center", valign: "middle" }));
  };
  const iconTile = async (s, x, y, d, name, bg, fg) => {
    s.addShape(pres.shapes.RECTANGLE, { x, y, w: d, h: d, fill: { color: bg }, line: { color: bg } });
    const p = d * 0.22;
    s.addImage({ data: await icon(name, fg), x: x + p, y: y + p, w: d - 2 * p, h: d - 2 * p });
  };
  const shot = (s, name, box) => {
    const f = SHOT(name);
    const { w, h } = imgSize(f);
    const r = Math.min(box.w / w, box.h / h);
    const rr = { x: box.x + (box.w - w * r) / 2, y: box.y, w: w * r, h: h * r };
    s.addImage({ path: f, ...rr, altText: name });
    s.addShape(pres.shapes.RECTANGLE, { ...rr, fill: { type: "none" }, line: { color: X.border, width: 0.75 } });
    return rr;
  };
  // Callout badges at CSS pixel positions of a 1440 px wide screenshot.
  const marks = (s, rr, pts, cssW = 1440) => pts.forEach(([n, cx, cy]) => {
    const k = rr.w / cssW;
    badge(s, rr.x + cx * k - 0.17, rr.y + cy * k - 0.17, n);
  });
  // Right column: "What it is" paragraph, then numbered "how it works" steps.
  const explain = (s, what, items, x = 9.15, y = 1.45, w = 3.7) => {
    s.addText(T("COS'È", "WHAT IT IS"), tb({ x, y, w, h: 0.25, fontSize: 10.5, bold: true, color: X.teal, charSpacing: 1.5 }));
    const wl = Math.ceil(what.length / Math.floor(w * 12.5));
    s.addText(what, tb({ x, y: y + 0.28, w, h: 0.24 * wl + 0.1, fontSize: 12.5, color: X.text }));
    let yy = y + 0.45 + 0.24 * wl;
    s.addText(T("COME FUNZIONA", "HOW IT WORKS"), tb({ x, y: yy, w, h: 0.25, fontSize: 10.5, bold: true, color: X.teal, charSpacing: 1.5 }));
    yy += 0.35;
    const perLine = Math.floor((w - 0.45) * 13.5);
    for (const [n, head, why] of items) {
      badge(s, x, yy, n, 0.3);
      s.addText(head, tb({ x: x + 0.42, y: yy - 0.01, w: w - 0.42, h: 0.3, fontSize: 12.5, bold: true, color: X.navy }));
      const lines = Math.ceil(why.length / perLine);
      s.addText(why, tb({ x: x + 0.42, y: yy + 0.3, w: w - 0.42, h: 0.2 * lines + 0.08, fontSize: 11, color: X.muted }));
      yy += 0.42 + 0.2 * lines + 0.12;
    }
  };
  const screen = (kicker, title, name, pts, what, items, notes) => {
    const s = content(kicker, title, T("Le sezioni dell'app", "The app, section by section"));
    const rr = shot(s, name, { x: 0.5, y: 1.45, w: 8.4, h: 5.3 });
    if (pts) marks(s, rr, pts);
    explain(s, what, items);
    if (notes) s.addNotes(notes);
    return s;
  };
  const src = (s, text) => s.addText(text, tb({ x: 0.5, y: 6.8, w: 8.4, h: 0.25, fontSize: 9.5, italic: true, color: X.muted }));
  const table = (s, hdr, rows, opt) => {
    const data = [hdr.map((h, j) => ({ text: h, options: { bold: true, color: X.navy, align: opt.align[j], border: [{ type: "none" }, { type: "none" }, { type: "solid", color: X.navy, pt: 1 }, { type: "none" }] } }))]
      .concat(rows.map((r) => r.map((c, j) => {
        const o = typeof c === "object" ? c : { text: c };
        return { text: o.text, options: { align: opt.align[j], color: o.color || (j === 0 ? X.navy : X.text), bold: !!o.bold,
          border: [{ type: "none" }, { type: "none" }, { type: "solid", color: X.border, pt: 0.5 }, { type: "none" }] } };
      })));
    s.addTable(data, { x: opt.x, y: opt.y, w: opt.colW.reduce((a, b) => a + b, 0), colW: opt.colW, fontSize: opt.fontSize || 12, fontFace: "Calibri", rowH: opt.rowH || 0.36, valign: "middle", margin: [0.03, 0.08, 0.03, 0.08] });
  };
  const verdictCell = (v) => {
    const m = {
      pass: [T("supera", "pass"), X.green], proven: [T("supera", "pass"), X.green],
      notproven: [T("supera, non provato", "pass, not proven"), X.amber], fail: [T("NON supera", "FAIL"), X.red],
      tracked: [T("solo monitorato", "tracked only"), X.muted],
    }[v];
    return { text: m[0], color: m[1], bold: true };
  };

  // ======================= Intro =======================
  {
    const s = pres.addSlide({ masterName: "Dark", sectionTitle: T("Introduzione", "Introduction") });
    s.addText("FeeLens in " + T("pratica", "practice"), tb({ x: 0.8, y: 1.5, w: 11.5, h: 1.1, fontSize: 54, bold: true, color: X.white }));
    s.addText(T("Come funziona, sezione per sezione, e quanto ci si può fidare dei numeri.",
      "How it works, section by section, and how far the numbers can be trusted."), tb({ x: 0.8, y: 2.75, w: 11.5, h: 1, fontSize: 26, color: X.white }));
    s.addText(T("Un'analisi completa su dati SINTETICI, schermate reali dell'app, e il rapporto di accuratezza misurato di nuovo l'11 dicembre 2026.",
      "One complete analysis on SYNTHETIC data, real app screens, and the accuracy report re-measured on 11 December 2026."),
      tb({ x: 0.8, y: 4.0, w: 11, h: 0.8, fontSize: 16, color: X.paleNavy }));
    s.addText(T("Lugano, dicembre 2026", "Lugano, December 2026"), tb({ x: 0.8, y: 6.4, w: 6, h: 0.4, fontSize: 14, color: X.paleNavy }));
    s.addNotes(T("Due parti: 1) il giro completo dell'app su un caso realistico ma sintetico; 2) il rapporto di accuratezza: cosa abbiamo misurato, su quanti documenti, con che dati di riferimento, e cosa non è ancora misurato.",
      "Two parts: 1) a full tour of the app on a realistic but synthetic case; 2) the accuracy report: what was measured, on how many documents, against which reference data, and what is not measured yet."));
  }

  {
    const s = content(T("In breve", "In short"), T("Quattro cose da sapere", "Four things to know"), T("Introduzione", "Introduction"));
    const items = [
      ["LuFileSearch", T("Cosa fa", "What it does"), T("Legge estratti, rendiconti, tariffari e KID di qualsiasi banca, anche foto e scansioni. Calcola il costo annuo completo, cita la fonte di ogni cifra e lo confronta con la vostra proposta.", "Reads statements, cost reports, price lists and KIDs from any bank, photos and scans too. Works out the all-in annual cost, cites the source of every figure and compares it with your proposal.")],
      ["LuPlay", T("Il run di oggi", "Today's run"), T(`18 file (2 banche sintetiche, 16 KID reali) letti in ${N.e2e.upload_s} secondi. Costo annuo noto CHF ${N.e2e.total_chf} (${fmt(N.e2e.pct)}%), identico al calcolo di controllo. Commissioni addebitate uguali al centesimo.`, `18 files (2 synthetic banks, 16 real KIDs) read in ${N.e2e.upload_s} seconds. Known annual cost CHF ${N.e2e.total_chf} (${N.e2e.pct}%), equal to the control calculation. Billed fees exact to the cent.`)],
      ["LuTarget", T("Accuratezza", "Accuracy"), T("Molto buona su documenti digitali e foto normali (KID: 100% dei tassi giusti, 0 errori). Debole su fax e foto scure, e sui tariffari: lì decide una persona.", "Very good on digital documents and normal photos (KIDs: 100% of rates right, 0 wrong). Weak on fax-like scans, dark photos and price lists: a person decides there.")],
      ["LuShieldAlert", T("Stato", "Status"), T("Pronto per un pilota supervisionato con verifica a quattro occhi. Non ancora provato su estratti reali di clienti svizzeri o italiani.", "Ready for a supervised pilot with four-eyes review. Not yet proven on real Swiss or Italian client statements.")],
    ];
    for (let i = 0; i < 4; i++) {
      const x = 0.5 + (i % 2) * 6.2, y = 1.5 + Math.floor(i / 2) * 2.7;
      card(s, x, y, 6.0, 2.5, i === 3 ? X.amberSoft : X.tealSoft);
      await iconTile(s, x + 0.3, y + 0.3, 0.7, items[i][0], i === 3 ? X.amberSoft : X.tealSoft, i === 3 ? X.amber : X.teal);
      s.addText(items[i][1], tb({ x: x + 1.2, y: y + 0.35, w: 4.6, h: 0.5, fontSize: 18, bold: true, color: X.navy }));
      s.addText(items[i][2], tb({ x: x + 1.2, y: y + 0.9, w: 4.6, h: 1.5, fontSize: 13 }));
    }
  }

  {
    const s = content(T("Il percorso", "The flow"), T("Dal primo contatto al rapporto per il cliente, in sette sezioni", "From first contact to the client report, in seven sections"), T("Introduzione", "Introduction"));
    const st = [
      ["LuUsers", T("Clienti", "Clients"), T("Pipeline, prossime azioni, funnel", "Pipeline, next actions, funnel")],
      ["LuUpload", T("Documenti", "Documents"), T("Upload, cosa manca per banca", "Upload, what is missing per bank")],
      ["LuScanText", T("Lettura", "Reading"), T("8 passi, OCR in locale", "8 steps, local OCR")],
      ["LuSearchCheck", T("Verifica", "Check"), T("Ogni valore sulla sua pagina", "Every value on its page")],
      ["LuCalculator", T("Costi", "Costs"), T("Totale, verdetto, traccia", "Total, verdict, trace")],
      ["LuScale", T("Confronto", "Compare"), T("Stesse posizioni, vostra tariffa", "Same holdings, your tariff")],
      ["LuFileCheck", T("Rapporto", "Report"), T("Approvato da un senior, PDF IT/EN", "Senior-approved, PDF IT/EN")],
    ];
    const w = 1.66;
    for (let i = 0; i < st.length; i++) {
      const x = 0.5 + i * (w + 0.12);
      card(s, x, 1.6, w, 2.6, X.tealSoft);
      await iconTile(s, x + 0.2, 1.85, 0.6, st[i][0], X.tealSoft, X.teal);
      badge(s, x + w - 0.5, 1.85, i + 1, 0.32, X.navy);
      s.addText(st[i][1], tb({ x: x + 0.2, y: 2.6, w: w - 0.3, h: 0.4, fontSize: 15, bold: true, color: X.navy }));
      s.addText(st[i][2], tb({ x: x + 0.2, y: 3.05, w: w - 0.3, h: 1.0, fontSize: 11.5 }));
    }
    card(s, 0.5, 4.5, 6.05, 1.45, X.infoSoft);
    s.addText(T("Per tutta la società", "For the whole firm"), tb({ x: 0.75, y: 4.65, w: 5.6, h: 0.35, fontSize: 15, bold: true, color: X.navy }));
    s.addText(T("Impostazioni (regola di verifica, quattro occhi), Team e accessi (ruoli), Registro attività (chi ha fatto cosa), Biblioteca.",
      "Settings (review rule, four eyes), Team & access (roles), Activity log (who did what), Library."), tb({ x: 0.75, y: 5.05, w: 5.6, h: 0.8, fontSize: 12.5 }));
    const rules = [
      [T("Nessuna fonte, nessuna cifra verificata.", "No source, no verified figure."), X.navy],
      [T("Mancante non vuol dire zero.", "Missing is never zero."), X.red],
      [T("Nessun servizio comparabile, nessun risparmio dichiarato.", "No comparable service, no savings claim."), X.teal],
    ];
    rules.forEach(([t, c], i) => {
      card(s, 6.8, 4.5 + i * 0.5, 6.05, 0.45, X.white);
      s.addText(t, tb({ x: 7.0, y: 4.5 + i * 0.5, w: 5.7, h: 0.45, fontSize: 13.5, bold: true, color: c, valign: "middle" }));
    });
    s.addText(T("Le tre regole del prodotto", "The three product rules"), tb({ x: 6.8, y: 6.05, w: 6, h: 0.3, fontSize: 11, color: X.muted }));
  }

  {
    const s = content(T("Il caso di prova", "The test case"), T("Una famiglia sintetica con due banche, come arriverebbe davvero", "A synthetic family with two banks, as it would really arrive"), T("Introduzione", "Introduction"));
    table(s, [T("Documento", "Document"), T("Come arriva", "How it arrives"), T("Lingua", "Language"), T("Patrimonio", "Assets"), T("Posizioni", "Holdings"), T("Commissioni stampate", "Fees printed")], [
      [T("Banca Verbano (Synthetic), Ticino", "Banca Verbano (Synthetic), Ticino"), T("foto da telefono dell'estratto cartaceo", "phone photo of the paper statement"), "IT", "CHF 1'683'582", "15", "CHF 10'357.68"],
      [T("Banca Lemano (Synthetic), Lugano", "Banca Lemano (Synthetic), Lugano"), T("PDF digitale", "born-digital PDF"), "EN", "CHF 1'780'788", "14", "CHF 17'379.41"],
      [T("16 KID di fondi ed ETF", "16 fund and ETF KIDs"), T("documenti pubblici reali degli emittenti", "issuers' real public documents"), "IT/DE/FR/EN", "–", "–", T("costi correnti e di transazione", "ongoing and transaction costs")],
    ], { x: 0.5, y: 1.5, colW: [3.0, 3.1, 1.2, 1.7, 1.1, 2.25], align: ["left", "left", "left", "right", "right", "right"], fontSize: 12.5, rowH: 0.48 });
    const facts = [
      [`18 ${T("file", "files")}`, T("in un solo caricamento", "in one upload")],
      [`${N.e2e.upload_s} s`, T("dal caricamento alla fine della lettura", "from upload to reading done")],
      [`${N.e2e.values}`, T("valori letti, ognuno con pagina e riquadro", "values read, each with page and box")],
      [`CHF ${N.e2e.total_chf}`, T("costo annuo noto = calcolo di controllo", "known annual cost = control calculation")],
    ];
    facts.forEach(([n, l], i) => {
      const x = 0.5 + i * 3.1;
      card(s, x, 3.75, 2.95, 1.55, X.tealSoft);
      s.addText(n, tb({ x: x + 0.2, y: 3.95, w: 2.6, h: 0.6, fontSize: 28, bold: true, color: X.teal }));
      s.addText(l, tb({ x: x + 0.2, y: 4.6, w: 2.6, h: 0.6, fontSize: 12 }));
    });
    card(s, 0.5, 5.55, 12.35, 1.1, X.amberSoft);
    s.addText(T("Ogni pagina degli estratti porta la scritta SYNTHETIC: famiglia, banche, importi e IBAN sono inventati. I KID sono documenti pubblici, nessun dato di cliente è stato usato. Il calcolo di controllo è il motore di FeeLens eseguito fuori dal browser, più le commissioni stampate e i costi dei fondi verificati a mano.",
      "Every statement page carries the word SYNTHETIC: family, banks, amounts and IBANs are invented. The KIDs are public documents; no client data was used. The control calculation is the FeeLens engine run outside the browser, plus the printed fees and fund costs checked by hand."),
      tb({ x: 0.75, y: 5.65, w: 11.9, h: 0.95, fontSize: 12.5, valign: "middle" }));
  }

  // ======================= Screens =======================
  const SEC = (n, it, en) => T(`Sezione ${n} · ${it}`, `Section ${n} · ${en}`);
  screen(SEC(1, "Clienti", "Clients"), T("La pagina iniziale: ogni relazione e a che punto è", "The home page: every relationship and where it stands"), "01-crm-board",
    [[1, 336, 196], [2, 360, 516], [3, 912, 700], [4, 1326, 77]],
    T("Un CRM leggero per i potenziali clienti: dal primo contatto al mandato firmato, con le analisi dei costi collegate.", "A light CRM for prospects: from first contact to signed mandate, with the cost reviews linked."),
    [[1, T("Da fare oggi", "Due today"), T("Le prossime azioni scadute o in scadenza, in alto.", "Overdue and upcoming next actions, on top.")],
     [2, T("Quattro numeri", "Four numbers"), T("Aperti, patrimonio in pipeline (le stime mancanti non contano zero), acquisiti, tasso di successo.", "Open, assets in pipeline (missing estimates are not zero), won, win rate.")],
     [3, T("Una scheda per contatto", "One card per contact"), T("Si trascina tra le fasi. Il bollino verde apre l'analisi dei costi collegata.", "Drag it between stages. The green chip opens the linked cost review.")],
     [4, T("Nuovo contatto", "New contact"), T("Nome, patrimonio stimato, banche attuali, fonte.", "Name, estimated assets, current banks, source.")]]);

  {
    const s = content(SEC(1, "Clienti", "Clients"), T("Scheda del contatto e funnel di conversione", "Contact page and conversion funnel"), T("Le sezioni dell'app", "The app, section by section"));
    const a = shot(s, "02-crm-contact", { x: 0.5, y: 1.45, w: 6.05, h: 3.8 });
    const b = shot(s, "03-crm-funnel", { x: 6.8, y: 1.45, w: 6.05, h: 3.8 });
    s.addText(T("Scheda: fasi, analisi dei costi collegata con costo noto e risparmio, attività e prossima azione.", "Contact: stages, the linked cost review with known cost and saving, activity and next action."),
      tb({ x: a.x, y: a.y + a.h + 0.15, w: a.w, h: 0.6, fontSize: 12.5 }));
    s.addText(T("Funnel: quanti passano da una fase all'altra, dove si perdono, tempo medio di acquisizione. Filtri per periodo, responsabile, fonte.", "Funnel: how many move from stage to stage, where they drop out, median time to win. Filters by period, owner, source."),
      tb({ x: b.x, y: b.y + b.h + 0.15, w: b.w, h: 0.6, fontSize: 12.5 }));
    src(s, T("Contatti, aziende e importi del CRM demo sono SINTETICI.", "CRM demo contacts, companies and amounts are SYNTHETIC."));
  }

  screen(SEC(1, "Clienti", "Clients"), T("Tutte le analisi, con il costo e quanto sono affidabili", "All cost reviews, with their cost and how reliable they are"), "04-prospects",
    null,
    T("L'elenco delle analisi della società, con una panoramica in alto: costo tipico, affidabilità media, risparmio in pipeline.", "The firm's list of cost reviews, with an overview on top: typical cost, average confidence, saving in pipeline."),
    [[1, T("Una riga per cliente", "One row per client"), T("Patrimonio, costo annuo noto in CHF e in punti base, affidabilità dei dati, risparmio, stato del rapporto.", "Assets, known annual cost in CHF and basis points, data confidence, saving, report status.")],
     [2, T("Stato onesto", "Honest status"), T("«Da verificare» o «Incompleta» finché mancano verifiche o documenti.", "\"Needs checking\" or \"Incomplete\" while checks or documents are missing.")],
     [3, T("Nuovo potenziale cliente", "New prospect"), T("Un codice basta: nomi e IBAN non servono.", "A code is enough: names and IBANs are not needed.")]]);

  screen(SEC(2, "Documenti", "Documents"), T("Caricate tutto insieme: l'app dice cosa manca, banca per banca", "Upload everything at once: the app says what is missing, bank by bank"), "05-documents",
    null,
    T("Il punto d'ingresso dei documenti: PDF digitali o scansionati, foto, Excel, anche dalla fotocamera del telefono.", "Where documents come in: digital or scanned PDFs, photos, Excel, also from the phone camera."),
    [[1, T("Una riga per file", "One row per file"), T("Tipo riconosciuto da solo (estratto, KID, tariffario...), banca, data, valori letti, stato.", "Type recognised on its own (statement, KID, price list...), bank, date, values read, status.")],
     [2, T("«Cosa ci serve»", "\"What we need\""), T("Per ogni banca: estratto, rendiconto costi, estratto conto, tariffario. Per ogni prodotto: il KID.", "Per bank: statement, cost report, cash statement, price list. Per product: the KID.")],
     [3, T("Entità sbagliata", "Wrong entity"), T("Un tariffario di un'altra sede della banca non si applica e viene segnalato.", "A price list from another entity of the bank does not apply and is flagged.")],
     [4, T("Aggiungi a mano", "Add by hand"), T("Una cifra che manca si può inserire, con la sua fonte.", "A missing figure can be typed in, with its source.")]]);

  screen(SEC(3, "Lettura", "Reading"), T("Come è stato letto un documento, passo per passo", "How a document was read, step by step"), "06-reading-pipeline",
    [[1, 360, 367], [2, 360, 627], [3, 1344, 889]],
    T("Per ogni file, gli 8 passi della lettura con tempo e esito. Qui l'estratto fotografato con il telefono (2 pagine, 7.5 s).", "For each file, the 8 reading steps with time and outcome. Here the statement photographed with a phone (2 pages, 7.5 s)."),
    [[1, T("Lettura del testo", "Text reading"), T("Pagine digitali lette direttamente; foto e scansioni con OCR sul vostro server, senza servizi esterni.", "Digital pages read directly; photos and scans with OCR on your server, no outside service.")],
     [2, T("Ricerca dei valori", "Finding values"), T("25 valori, ognuno con la posizione esatta nel file. Cercati: posizioni e totale stampato.", "25 values, each with its exact position in the file. Searched: holdings and printed total.")],
     [3, T("Controlli incrociati", "Cross-checks"), T("Somma delle posizioni = totale stampato: superato. Se non torna, la lettura chiede una persona prima di usare le cifre.", "Sum of holdings = printed total: passed. If it does not add up, the reading asks for a person before the figures are used.")]]);

  screen(SEC(4, "Verifica valori", "Check values"), T("Ogni valore accanto alla riga da cui viene", "Every value next to the line it came from"), "07-review",
    [[1, 624, 474], [2, 1128, 200], [3, 1080, 324], [4, 1212, 629]],
    T("Dove l'analista conferma, corregge o scarta i valori letti. Prima quelli che hanno bisogno di una persona.", "Where the analyst confirms, corrects or rejects the values read. Those that need a person come first."),
    [[1, T("Il riquadro sulla pagina", "The box on the page"), T("Mostra la riga esatta del documento.", "Shows the exact line of the document.")],
     [2, T("Filtri", "Filters"), T("«Serve il tuo controllo», «Confermati dai controlli», «Verificato da una persona».", "\"Needs you\", \"Confirmed by checks\", \"Verified by a person\".")],
     [3, T("Valore e motivo", "Value and reason"), T("Qui: IVA 8.1%, etichetta e valore non concordano, decide l'analista.", "Here: VAT 8.1%, label and value disagree, the analyst decides.")],
     [4, T("Accetta, correggi, respingi", "Accept, correct, reject"), T("Anche da tastiera (a, e, r, j/k). Ogni decisione resta nel registro.", "Keyboard too (a, e, r, j/k). Every decision stays in the log.")]]);

  screen(SEC(5, "Costi", "Costs"), T("Prima la risposta: il costo annuo e se è pronto", "The answer first: the annual cost and whether it is ready"), "08-costs",
    [[1, 285, 205], [2, 285, 345], [3, 1158, 294], [4, 576, 524]],
    T("Il cuore dell'analisi: quanto costa oggi il portafoglio all'anno, diviso in addebitato e incluso nei prodotti.", "The heart of the review: what the portfolio costs per year today, split into billed and inside products."),
    [[1, T("Verdetto", "Verdict"), T("Pronto, da verificare o incompleto. Qui: 51 punti da verificare prima di usare le cifre.", "Ready, needs checking or incomplete. Here: 51 points to check before using the figures.")],
     [2, T("Costo annuo noto", "Known annual cost"), T(`CHF ${N.e2e.total_chf}, ${fmt(N.e2e.pct)}% di CHF 3.46 mio, 2 banche, 31 posizioni.`, `CHF ${N.e2e.total_chf}, ${N.e2e.pct}% of CHF 3.46 m, 2 banks, 31 holdings.`)],
     [3, T("Addebitato e nei prodotti", "Billed and in products"), T("CHF 27'737 sui conti, CHF 27'781 nei fondi. Costi nascosti a parte, «+ 4 non stimati», mai zero.", "CHF 27,737 on the accounts, CHF 27,781 in funds. Hidden costs apart, \"+ 4 not estimated\", never zero.")],
     [4, T("Quanto è verificato", "How much is verified"), T("254 valori da 18 documenti, 0 ancora verificati da una persona.", "254 values from 18 documents, 0 verified by a person yet.")]]);

  {
    const s = content(SEC(5, "Costi", "Costs"), T("Un clic su un numero: il calcolo, la pagina, le decisioni", "One click on a number: the calculation, the page, the decisions"), T("Le sezioni dell'app", "The app, section by section"));
    const a = shot(s, "09-trace-total", { x: 0.5, y: 1.45, w: 6.05, h: 3.8 });
    const b = shot(s, "10-trace-line-evidence", { x: 6.8, y: 1.45, w: 6.05, h: 3.8 });
    s.addText(T("Il totale si apre nelle 43 voci che lo compongono, ognuna con il suo stato (rilevato, contrattuale, stimato).", "The total opens into the 43 lines that make it up, each with its status (observed, contractual, estimated)."),
      tb({ x: a.x, y: a.y + a.h + 0.15, w: a.w, h: 0.6, fontSize: 12.5 }));
    s.addText(T("Una voce mostra il ritaglio della pagina (qui la foto dell'estratto, IVA 541.56), chi l'ha letta, quali controlli ha passato e dove è usata.", "A line shows the page crop (here the statement photo, VAT 541.56), who read it, which checks passed and where it is used."),
      tb({ x: b.x, y: b.y + b.h + 0.15, w: b.w, h: 0.6, fontSize: 12.5 }));
    card(s, 0.5, 6.05, 12.35, 0.6, X.tealSoft);
    s.addText(T("Le commissioni di gestione già dentro il costo corrente di un fondo contano una volta sola. Nessuna fonte, nessuna cifra verificata.",
      "A management fee already inside a fund's ongoing charge counts once. No source, no verified figure."), tb({ x: 0.75, y: 6.1, w: 11.9, h: 0.5, fontSize: 12.5, color: X.navy, valign: "middle" }));
  }

  {
    const s = content(SEC(5, "Costi", "Costs"), T("Affidabilità dei dati: quanto è sicura la cifra, non se il costo è alto", "Data confidence: how sure the figure is, not whether the cost is high"), T("Le sezioni dell'app", "The app, section by section"));
    shot(s, "11-scorecard", { x: 0.5, y: 1.45, w: 7.4, h: 4.6 });
    explain(s, T("Un punteggio da 0 a 100 fatto di quattro parti, ognuna con la sua barra, più l'elenco di cosa lo alzerebbe.", "A 0 to 100 score made of four parts, each with its bar, plus the list of what would raise it."),
      [[1, T("Categorie documentate", "Categories evidenced"), T("Qui 10 su 10: nessuna categoria di costo ignorata.", "Here 10 of 10: no cost category ignored.")],
       [2, T("Addebitato o contrattuale", "Charged or contractual"), T("50%: l'altra metà è stimata da un KID o da un listino.", "50%: the other half is estimated from a KID or a price list.")],
       [3, T("Verificato da una persona", "Checked by a person"), T("0%: nessuno ha ancora confermato i valori. Per questo è «Indicativa», 63 su 100.", "0%: nobody has confirmed the values yet. That is why it is \"Indicative\", 63 of 100.")],
       [4, T("Cosa la aumenterebbe", "What would raise it"), T("I punti da verificare che pesano di più, in ordine.", "The review points that weigh most, in order.")]], 8.3, 1.45, 4.55);
  }

  screen(SEC(6, "Confronto", "Compare"), T("Stesse posizioni, con la vostra tariffa: risparmio o costo in più, mai inventato", "Same holdings at your tariff: saving or extra cost, never invented"), "12-compare",
    [[1, 924, 244], [2, 1260, 244], [3, 1044, 362], [4, 600, 744]],
    T("Il costo di oggi accanto alla vostra proposta, livello per livello, con ogni voce della proposta e il suo calcolo.", "Today's cost next to your proposal, layer by layer, with every proposal line and its calculation."),
    [[1, T("Differenza annua", "Annual difference"), T("Solo sui costi comparabili. Qui la proposta costa CHF 649 in più e l'app lo dice: mai mostrato come risparmio. Tariffa di prova, non quella di Safe Capital.", "On comparable costs only. Here the proposal costs CHF 649 more and the app says so: never shown as a saving. Test tariff, not Safe Capital's.")],
     [2, T("Costo di trasferimento", "Switching cost"), T("E in quanti mesi si recupera.", "And how many months to earn it back.")],
     [3, T("Perché è un limite", "Why it is a bound"), T("Bolli e IVA trattati uguali sui due lati, in parole semplici.", "Stamp duty and VAT treated alike on both sides, in plain words.")],
     [4, T("Livello per livello", "Layer by layer"), T("Gestione, custodia, negoziazione, fondi, imposte: dove si guadagna e dove si perde.", "Management, custody, trading, funds, taxes: where it saves and where it costs more.")]]);

  screen(SEC(7, "Rapporto", "Report"), T("Il rapporto per il cliente, con l'approvazione di un senior", "The client report, with a senior's approval"), "14-report",
    [[1, 672, 401], [2, 1248, 318], [3, 1200, 498], [4, 1332, 148]],
    T("La sintesi che il cliente riceve: oggi, con Safe Capital, risparmio, livello per livello. Resta una bozza finché un senior non approva.", "The summary the client receives: today, with Safe Capital, saving, layer by layer. It stays a draft until a senior approves."),
    [[1, T("Tre cifre", "Three figures"), T("Costo comparabile oggi, con la proposta, differenza annua (qui la proposta costa di più).", "Comparable cost today, with the proposal, annual difference (here the proposal costs more).")],
     [2, T("Pronto da inviare?", "Ready to send?"), T("Cosa manca ancora: qui 254 valori da verificare e l'approvazione.", "What is still open: here 254 values to check and the approval.")],
     [3, T("Quattro occhi", "Four eyes"), T("Approva solo un senior, non chi ha caricato o corretto. Le cifre approvate sono congelate.", "Only a senior approves, not whoever uploaded or corrected. Approved figures are frozen.")],
     [4, T("PDF in italiano o inglese", "PDF in Italian or English"), T("Mai margine interno, note dell'analista o numeri di conto (verificato da test).", "Never internal margin, analyst notes or account numbers (checked by tests).")]]);

  screen(T("Per tutta la società", "For the whole firm"), T("Impostazioni: quanto è rigoroso FeeLens prima di dire «pronto»", "Settings: how strict FeeLens is before it says \"ready\""), "15-settings",
    [[1, 516, 144], [2, 624, 468], [3, 600, 566], [4, 576, 622]],
    T("Una pagina per la società: le regole valgono per tutte le analisi e ogni modifica è nel registro attività.", "One page for the firm: the rules apply to every review and every change is in the activity log."),
    [[1, T("Regola di verifica", "Review rule"), T("Rigorosa (una persona conferma ogni cifra, consigliata per il pilota), bilanciata, leggera.", "Strict (a person confirms every figure, advised for the pilot), balanced, light.")],
     [2, T("Soglia in CHF", "CHF threshold"), T("Ogni cifra sopra questo importo va confermata da una persona.", "Every figure above this amount needs a person.")],
     [3, T("Possibili altre commissioni", "Possible further fees"), T("Commissioni lette con alta affidabilità ma non verificate: mostrate come intervallo accanto al totale, mai dentro.", "Fees read with high confidence but unchecked: shown as a range next to the total, never inside it.")],
     [4, T("Quattro occhi", "Four eyes"), T("Chi ha caricato o corretto non può approvare quel rapporto.", "Whoever uploaded or corrected cannot approve that report.")]]);

  {
    const s = content(T("Per tutta la società", "For the whole firm"), T("Team e accessi, registro attività", "Team & access, activity log"), T("Le sezioni dell'app", "The app, section by section"));
    const a = shot(s, "16-admin", { x: 0.5, y: 1.45, w: 6.05, h: 3.8 });
    const b = shot(s, "17-activity", { x: 6.8, y: 1.45, w: 6.05, h: 3.8 });
    s.addText(T("Persone con nome e ruolo (analista, senior, relationship manager, admin), accesso in due passaggi. Un ruolo nuovo o una disattivazione chiude le sessioni aperte.", "Named people with a role (analyst, senior, relationship manager, admin), two-step sign-in. A new role or a deactivation ends open sessions."),
      tb({ x: a.x, y: a.y + a.h + 0.15, w: a.w, h: 0.8, fontSize: 12.5 }));
    s.addText(T("Chi ha aperto, caricato, scaricato o modificato cosa, con l'impronta del file. Le voci non si cancellano e un controllo di integrità lo verifica.", "Who opened, uploaded, downloaded or changed what, with the file fingerprint. Entries cannot be deleted and an integrity check proves it."),
      tb({ x: b.x, y: b.y + b.h + 0.15, w: b.w, h: 0.8, fontSize: 12.5 }));
    src(s, T("«Economia interna» (margine di Safe Capital) è visibile solo a senior e relationship manager: non è mostrata qui.", "\"Internal economics\" (Safe Capital's margin) is visible to seniors and relationship managers only: not shown here."));
  }

  {
    const s = content(T("Ovunque", "Anywhere"), T("Sul telefono: stesse cifre, stessa traccia", "On a phone: same figures, same trace"), T("Le sezioni dell'app", "The app, section by section"));
    shot(s, "20-phone-costs", { x: 0.9, y: 1.45, w: 2.6, h: 5.3 });
    shot(s, "21-phone-crm", { x: 3.9, y: 1.45, w: 2.6, h: 5.3 });
    explain(s, T("L'app si adatta a telefono e tablet. Un estratto si può fotografare dalla fotocamera e caricare subito.", "The app adapts to phone and tablet. A statement can be photographed with the camera and uploaded straight away."),
      [[1, T("Costi", "Costs"), T("Verdetto e costo annuo in alto, dettagli sotto.", "Verdict and annual cost on top, details below.")],
       [2, T("Clienti", "Clients"), T("Da fare oggi e le fasi, scorrendo.", "Due today and the stages, scrolling.")],
       [3, T("Menu in basso", "Bottom menu"), T("Clienti, analisi, scansione, biblioteca.", "Clients, reviews, scan, library.")]], 7.2, 1.6, 5.6);
  }

  {
    const s = content(T("Cosa ha mostrato il run", "What the run showed"), T("Cosa funziona e cosa abbiamo notato, senza abbellire", "What works and what we noticed, unvarnished"), T("Le sezioni dell'app", "The app, section by section"));
    const good = [
      T(`Totale del browser = calcolo di controllo: CHF ${N.e2e.total_chf}, al centesimo.`, `Browser total = control calculation: CHF ${N.e2e.total_chf}, to the cent.`),
      T("Commissioni addebitate CHF 27'737.09 = somma di quelle stampate; patrimonio CHF 3'464'369.62 = totali stampati; 31 posizioni su 31.", "Billed fees CHF 27,737.09 = sum of those printed; assets CHF 3,464,369.62 = printed totals; 31 holdings of 31."),
      T(`18 file in ${N.e2e.upload_s} s su un computer a 4 core (obiettivo: 60 s).`, `18 files in ${N.e2e.upload_s} s on a 4-core machine (target: 60 s).`),
      T("Ogni cifra si apre fino al ritaglio della pagina, anche sulla foto.", "Every figure opens down to the page crop, on the photo too."),
    ];
    const watch = [
      T("Configurazione: senza il lettore RapidOCR (oggi assente nell'installazione predefinita e nell'immagine Docker) la foto si legge male: una posizione persa e la riconciliazione non torna.", "Setup: without the RapidOCR reader (missing today from the default install and the Docker image) the photo reads badly: one holding lost and the reconciliation fails."),
      T("51 punti da verificare, 21 «subito»: soprattutto valori letti dalla foto su cui il secondo lettore non concorda.", "51 points to check, 21 \"now\": mostly values read from the photo where the second reader disagrees."),
      T("Due difetti di interfaccia: «reported for None - None» nel pannello evidenza; una frase OCR in inglese nella UI italiana.", "Two interface defects: \"reported for None - None\" in the evidence panel; one OCR sentence in English in the Italian UI."),
      T("Il confronto usa una tariffa di prova: «la proposta costa CHF 649 in più» non dice nulla su Safe Capital.", "The comparison uses a test tariff: \"the proposal costs CHF 649 more\" says nothing about Safe Capital."),
    ];
    card(s, 0.5, 1.5, 6.05, 5.1, X.greenSoft);
    card(s, 6.8, 1.5, 6.05, 5.1, X.amberSoft);
    s.addText(T("Funziona", "Works"), tb({ x: 0.75, y: 1.7, w: 5.6, h: 0.4, fontSize: 18, bold: true, color: X.green }));
    s.addText(T("Da sapere", "Worth knowing"), tb({ x: 7.05, y: 1.7, w: 5.6, h: 0.4, fontSize: 18, bold: true, color: X.amber }));
    s.addText(good.map((t, j) => ({ text: t, options: { bullet: true, breakLine: j < good.length - 1, paraSpaceAfter: 8 } })), tb({ x: 0.75, y: 2.25, w: 5.6, h: 4.2, fontSize: 13.5 }));
    s.addText(watch.map((t, j) => ({ text: t, options: { bullet: true, breakLine: j < watch.length - 1, paraSpaceAfter: 8 } })), tb({ x: 7.05, y: 2.25, w: 5.6, h: 4.2, fontSize: 13.5 }));
  }

  // ======================= Accuracy =======================
  const A = T("Accuratezza", "Accuracy");
  {
    const s = content(T("Come misuriamo", "How we measure"), T("Le parole del rapporto, in chiaro", "The report's words, in plain language"), A);
    const g = [
      [T("Golden set (verità di riferimento)", "Gold set (ground truth)"), T("Il valore che il documento stampa davvero, scritto da una persona o preparato da un modello e controllato. Mai preso dall'app.", "The value the document really prints, written by a person or drafted by a model and checked. Never taken from the app.")],
      [T("Recall (quanti ne trova)", "Recall (how many it finds)"), T("Valori giusti trovati ÷ valori nel golden set. Un valore mancato si vede: l'analista sa che manca.", "Right values found ÷ values in the gold set. A missed value is visible: the analyst knows it is missing.")],
      [T("Errore «sicuro» (il più pericoloso)", "Confident error (the dangerous one)"), T("Un numero sbagliato presentato come buono, senza avviso. È la misura di precisione che conta di più.", "A wrong number shown as good, with no warning. It is the precision measure that matters most.")],
      [T("Limite al 95%", "95% bound"), T("Con pochi documenti un 100% può essere fortuna. Il limite dice quanto può essere peggio il valore vero (Clopper-Pearson).", "With few documents a 100% can be luck. The bound says how much worse the true value could be (Clopper-Pearson).")],
      [T("«Supera, non provato»", "\"Pass, not proven\""), T("Il risultato rispetta l'obiettivo ma i documenti sono troppo pochi per provarlo. Per dire «meno dell'1% di errori» servono 299 valori senza errori.", "The result meets the target but there are too few documents to prove it. Claiming \"under 1% wrong\" needs 299 values without an error.")],
      [T("Esatto, senza tolleranza", "Exact, no tolerance"), T("0.81% contro 0.80% è un errore. Tre esiti: giusto, mancato, sbagliato. Mancante non vale mai zero.", "0.81% against 0.80% is an error. Three outcomes: right, missed, wrong. Missing never counts as zero.")],
    ];
    g.forEach(([h, t], i) => {
      const x = 0.5 + (i % 3) * 4.15, y = 1.5 + Math.floor(i / 3) * 2.6;
      card(s, x, y, 3.95, 2.4, i === 2 ? X.redSoft : X.infoSoft);
      s.addText(h, tb({ x: x + 0.25, y: y + 0.25, w: 3.5, h: 0.6, fontSize: 15, bold: true, color: X.navy }));
      s.addText(t, tb({ x: x + 0.25, y: y + 0.9, w: 3.5, h: 1.4, fontSize: 12.5 }));
    });
  }

  {
    const s = content(T("Su cosa abbiamo testato", "What we tested on"), T(`${N.corpus.files} documenti pubblici reali e ${N.real.n} estratti sintetici in 6 condizioni`, `${N.corpus.files} real public documents and ${N.real.n} synthetic statements in 6 conditions`), A);
    table(s, [T("Banco di prova", "Test set"), T("Cosa contiene", "What it holds"), T("Documenti", "Documents"), T("Valori di riferimento", "Reference values"), T("Da dove viene la verità", "Where the truth comes from")], [
      [T("KID gold", "KID gold"), T("KID PRIIPs pubblici la cui tabella dei costi torna da sola", "Public PRIIPs KIDs whose cost table closes by itself"), `${N.kid.n}`, `${2 * N.kid.n} ${T("tassi", "rates")}`, T("aritmetica del KID (tasso × 10'000 = importo, somme = totale)", "KID's own arithmetic (rate × 10,000 = amount, sums = total)")],
      [T("Pagine ufficiali (ocrbench)", "Official pages (ocrbench)"), T("tariffari, KID, estratti di banche svizzere ed europee", "price lists, KIDs, statements of Swiss and European banks"), `${N.ocr.docs}`, `${N.ocr.cand_n} ${T("commissioni", "fees")}`, T("ogni commissione trascritta e controllata a mano", "every fee transcribed and checked by hand")],
      [T("Estratti realistici", "Realistic statements"), T("estratti SINTETICI in 6 layout (CH, IT, UK, USA), con ISIN e KID reali", "SYNTHETIC statements in 6 layouts (CH, IT, UK, US), with real ISINs and KIDs"), `${N.real.n} × 7`, `${N.real.hold_n} ${T("posizioni", "holdings")} + ${N.real.fee_n} ${T("commissioni", "fees")}`, T("generati: la verità è nota per costruzione", "generated: the truth is known by construction")],
      [T("Estratti pubblici reali", "Real public statements"), T("esempi pubblicati da Fidelity, AJ Bell, Edward Jones, UOB", "samples published by Fidelity, AJ Bell, Edward Jones, UOB"), "4", T("34 posizioni + 4 patrimoni", "34 holdings + 4 totals"), T("trascritti a mano", "transcribed by hand")],
      [T("Clienti demo P-1042, P-2077", "Demo prospects P-1042, P-2077"), T("pacchetti SINTETICI completi", "complete SYNTHETIC packs"), "15", `${N.syn.n1 + N.syn.n2} ${T("valori", "values")}`, T("generati; usati anche per sviluppare: solo regressione", "generated; also used to develop: regression only")],
      [T("Corpus pubblico", "Public corpus"), T("tariffari CH e IT, KID, contratti, rendiconti", "CH and IT price lists, KIDs, agreements, cost reports"), `${N.corpus.files}`, T("tipo di documento", "document type"), T("classificazione nel manifest", "classification in the manifest")],
      [T("Dati esterni (mai usati per tarare)", "Outside data (never used to tune)"), T("FinTabNet (tabelle), CORD (scontrini fotografati)", "FinTabNet (tables), CORD (receipt photos)"), "200", T("numeri e totali", "numbers and totals"), T("dataset accademici pubblici", "public academic datasets")],
    ], { x: 0.5, y: 1.5, colW: [2.35, 3.55, 1.25, 2.2, 3.0], align: ["left", "left", "right", "left", "left"], fontSize: 11.5, rowH: 0.58 });
    src(s, T(`Corpus: ${N.corpus.files} PDF scaricabili oggi su 399 nel manifest (gli altri: link dell'editore non più validi). Dati del cliente reali: nessuno.`, `Corpus: ${N.corpus.files} PDFs downloadable today out of 399 in the manifest (the rest: publisher links no longer valid). Real client data: none.`));
  }

  {
    const s = content(T("Risultati · documenti digitali", "Results · digital documents"), T("Su documenti nativi digitali gli errori sicuri sono zero", "On born-digital documents confident errors are zero"), A);
    const R = N.rows;
    const rows = R.digital.map((r) => [T(r.it, r.en), r.n, { text: fmt(r.value), bold: true }, fmt(r.bound), fmt(r.target), verdictCell(r.verdict)]);
    table(s, [T("Compito", "Task"), "n", T("Oggi", "Today"), T("Limite 95%", "95% bound"), T("Obiettivo", "Target"), T("Esito", "Verdict")], rows,
      { x: 0.5, y: 1.5, colW: [5.6, 0.9, 1.3, 1.5, 1.4, 1.65], align: ["left", "right", "right", "right", "right", "left"], fontSize: 12, rowH: 0.42 });
    s.addText(T("Misurato di nuovo l'11 dicembre 2026 su main. «Errori sicuri» = numero sbagliato senza avviso. I KID gold sono 88 di 89: un KID è stato aggiornato dall'emittente e la versione del golden set non è più scaricabile.",
      "Re-measured on main on 11 December 2026. \"Confident errors\" = wrong number with no warning. KID gold is 88 of 89: one KID was updated by its issuer and the gold version is no longer downloadable."),
      tb({ x: 0.5, y: 6.25, w: 12.35, h: 0.5, fontSize: 11, color: X.muted }));
  }

  {
    const s = content(T("Risultati · foto e scansioni", "Results · photos and scans"), T("Buono su scansioni e foto normali, debole su fax e foto scure", "Good on scans and normal photos, weak on fax and dark photos"), A);
    const rows = N.rows.conditions.map((r) => [T(r.it, r.en), { text: r.hold, bold: true }, { text: r.fees, bold: true }, { text: r.wrong, color: X.green, bold: true }, { text: r.tess, color: X.red }, r.kid]);
    table(s, [T("Condizione", "Condition"), T("Posizioni giuste", "Holdings right"), T("Commissioni giuste", "Fees right"), T("Sbagliati senza avviso", "Wrong with no warning"), T("Solo Tesseract: posizioni / commissioni", "Tesseract only: holdings / fees"), T("KID: corrente / transazione", "KID: ongoing / transaction")], rows,
      { x: 0.5, y: 1.5, colW: [2.95, 1.6, 1.75, 1.9, 2.3, 1.85], align: ["left", "right", "right", "right", "right", "right"], fontSize: 12, rowH: 0.43 });
    card(s, 0.5, 5.2, 12.35, 1.45, X.amberSoft);
    s.addText(T(`Estratti: ${N.real.n} estratti SINTETICI in 6 layout × ogni condizione, ${N.real.hold_n} posizioni e ${N.real.fee_n} commissioni per condizione, letti con RapidOCR. Colonna rossa: stessa prova con il solo Tesseract, cioè l'installazione predefinita e l'immagine Docker di oggi: il lettore RapidOCR va aggiunto prima del pilota. KID: gli stessi KID gold come copia degradata (misura del 3 dicembre). Quando la lettura non è sicura il valore resta vuoto e va a una persona: per questo gli errori senza avviso restano a zero anche dove il recall crolla.`,
      `Statements: ${N.real.n} SYNTHETIC statements in 6 layouts × each condition, ${N.real.hold_n} holdings and ${N.real.fee_n} fees per condition, read with RapidOCR. Red column: the same test with Tesseract only, which is today's default install and Docker image: the RapidOCR reader must be added before the pilot. KIDs: the same gold KIDs as a degraded copy (measured 3 December). When a reading is not sure the value stays empty and goes to a person: that is why errors with no warning stay at zero even where recall drops.`),
      tb({ x: 0.75, y: 5.3, w: 11.9, h: 1.3, fontSize: 11.5, valign: "middle" }));
    src(s, T(`Estratti: misura dell'11 dicembre 2026 su main.`, `Statements: measured on main on 11 December 2026.`));
  }

  {
    const s = content(T("Risultati · pagine ufficiali e tariffari", "Results · official pages and price lists"), T("Tre modi di contare sulle stesse pagine: nessun calo", "Three ways of counting on the same pages: no drop"), A);
    const L = N.lab;
    table(s, [T("Misura", "Measure"), T("Cosa conta come «trovato»", "What counts as \"found\""), T("13-14 nov", "13-14 Nov"), T("2 dic", "2 Dec"), T("11 dic (oggi)", "11 Dec (today)")], [
      [T("Mostrata all'analista (banco di prova)", "Shown to the analyst (lab bench)"), T("la commissione è tra le cifre che l'app mostra su quella pagina", "the fee is among the figures the app shows on that page"), T("82% (44 pag.) → 87% (63 pag.)", "82% (44 pp) → 87% (63 pp)"), "–", { text: `${fmt(L.found)}% (63 ${T("pag.", "pp")})`, bold: true }],
      [T("… di cui segnate «verificate» ma sbagliate", "… of which marked \"verified\" but wrong"), T("una persona deve ancora accettarle", "a person still has to accept them"), fmt("7.3%"), "–", { text: `${fmt(L.wrong)}%`, bold: true }],
      [T("Proposta come commissione da confermare (protocollo)", "Offered as a fee to confirm (protocol)"), T("valore ed etichetta giusti", "right value and right label"), "–", T("75,1% (47 doc.)", "75.1% (47 docs)"), { text: `${P(N.ocr.cand_k, N.ocr.cand_n)} (${N.ocr.docs} ${T("doc.", "docs")})`, bold: true }],
      [T("Contata da sola nel totale", "Counted in the total on its own"), T("senza nessuna persona", "with no person at all"), "~5%", fmt("4.6%"), { text: P(N.ocr.cnt_k, N.ocr.cnt_n), bold: true }],
      [T("… di cui con un altro valore", "… of which with another value"), T("errore sul percorso automatico", "error on the automatic path"), T("0 trovati", "0 found"), "15 / 49", { text: `${N.ocr.wr_k} / ${N.ocr.wr_n}`, bold: true, color: X.red }],
    ], { x: 0.5, y: 1.5, colW: [3.6, 3.65, 1.85, 1.35, 1.9], align: ["left", "left", "right", "right", "right"], fontSize: 12, rowH: 0.5 });
    card(s, 0.5, 4.75, 6.05, 1.9, X.tealSoft);
    s.addText(T("Perché 90% e 76% sono veri entrambi", "Why 90% and 76% are both true"), tb({ x: 0.75, y: 4.9, w: 5.6, h: 0.35, fontSize: 14, bold: true, color: X.teal }));
    s.addText(T(`Stesse pagine, regole diverse: la prima riga conta ogni cifra che l'analista vede, la terza solo quelle già riconosciute come commissione con l'etichetta giusta. Il golden set non è cambiato; il 2 dicembre mancavano 7 documenti non scaricati, oggi ci sono tutti e ${N.ocr.docs}.`, `Same pages, different rules: the first row counts every figure the analyst sees, the third only those already recognised as a fee with the right label. The gold set did not change; on 2 December 7 documents had not been downloaded, today all ${N.ocr.docs} are there.`),
      tb({ x: 0.75, y: 5.3, w: 5.6, h: 1.3, fontSize: 12 }));
    card(s, 6.8, 4.75, 6.05, 1.9, X.amberSoft);
    s.addText(T("Cosa vuol dire in pratica", "What it means in practice"), tb({ x: 7.05, y: 4.9, w: 5.6, h: 0.35, fontSize: 14, bold: true, color: X.amber }));
    s.addText([
      { text: T("Le cifre di un tariffario non contano da sole: l'analista sceglie quelle che valgono per il cliente.", "Price-list figures do not count on their own: the analyst picks those that apply to the client."), options: { bullet: true, breakLine: true } },
      { text: T(`Errori veri sul percorso automatico: tabelle a fasce, KID assicurativi; in ${N.ocr.zero} casi una cifra vale zero dove la pagina stampa un costo. Da correggere.`, `Real errors on the automatic path: tiered tables, insurance KIDs; in ${N.ocr.zero} cases a figure is zero where the page prints a cost. To be fixed.`), options: { bullet: true, breakLine: true } },
      { text: T("Tipo di documento riconosciuto: 86,6% (tariffari svizzeri 29 su 36, 3 dic).", "Document type recognised: 86.6% (Swiss price lists 29 of 36, 3 Dec)."), options: { bullet: true } },
    ], tb({ x: 7.05, y: 5.3, w: 5.6, h: 1.3, fontSize: 11.5 }));
  }


  {
    const s = content(T("Golden set", "Gold set"), T("Abbiamo una verità di riferimento? Sì, in parte, e non ancora firmata", "Do we have ground truth? Yes, partly, and not yet signed off"), A);
    table(s, [T("Golden set", "Gold set"), T("Come è stato costruito", "How it was built"), T("Chi l'ha controllato", "Who checked it"), T("Quanto vale come prova", "How much it proves")], [
      [`KID gold (${N.kid.n_full})`, T("preparato da Claude; tenuto solo se l'aritmetica del KID torna (tasso, importo e totale coerenti)", "drafted by Claude; kept only if the KID's arithmetic closes (rate, amount and total agree)"), { text: T("controllo a campione del 10% di Ale preparato, 0 risposte finora", "Ale's 10% spot check prepared, 0 answers so far"), color: X.amber, bold: true }, T("forte: costruito dopo i parser, verità auto-verificata", "strong: built after the parsers, self-checked truth")],
      [`ocrbench (${N.ocr.cnt_n})`, T(`commissioni trascritte e controllate a mano su ${N.ocr.docs} documenti pubblici`, `fees transcribed and checked by hand on ${N.ocr.docs} public documents`), T("revisione a mano (novembre)", "hand review (November)"), T("media: usato anche per sviluppare", "medium: also used while developing")],
      [T("Estratti realistici", "Realistic statements"), T("generati con verità nota; ISIN e KID reali", "generated with known truth; real ISINs and KIDs"), T("per costruzione", "by construction"), T("media: layout inventati, non di banche vere", "medium: invented layouts, not real banks'")],
      [T("Estratti pubblici (4)", "Public statements (4)"), T("trascritti a mano", "transcribed by hand"), T("revisione a mano", "hand review"), T("debole: pochi, e nessuna banca svizzera o italiana", "weak: few, and no Swiss or Italian bank")],
      [T("Estratti reali di clienti", "Real client statements"), "–", "–", { text: T("assenti: è la prova che manca", "none: the missing proof"), color: X.red, bold: true }],
    ], { x: 0.5, y: 1.5, colW: [2.4, 4.0, 3.0, 2.95], align: ["left", "left", "left", "left"], fontSize: 12, rowH: 0.62 });
    card(s, 0.5, 5.35, 12.35, 1.25, X.tealSoft);
    s.addText(T("Risposta breve: le misure sono riproducibili (un comando ciascuna, risultati salvati con data) e i numeri di oggi sono rimisurati. Ma il golden set non è ancora firmato da una persona, e nessun test usa estratti veri di banche svizzere o italiane.",
      "Short answer: the measurements are reproducible (one command each, results saved with a date) and today's numbers are re-measured. But the gold set is not yet signed off by a person, and no test uses real statements from Swiss or Italian banks."),
      tb({ x: 0.75, y: 5.45, w: 11.9, h: 1.05, fontSize: 13, color: X.navy, valign: "middle" }));
  }

  {
    const s = content(T("Siamo sicuri dei numeri?", "Are we sure of the numbers?"), T("Cosa è misurato, cosa no", "What is measured, what is not"), A);
    const cols = [
      [T("Misurato e solido", "Measured and solid"), X.greenSoft, X.green, [
        T("Tassi dei KID su PDF digitali: 100%, 0 errori.", "KID rates on digital PDFs: 100%, 0 errors."),
        T("Estratti digitali, scansioni d'ufficio, foto normali: 100% delle posizioni, 0 errori senza avviso.", "Digital statements, office scans, normal photos: 100% of holdings, 0 errors with no warning."),
        T("Calcolo dei costi: il browser dà esattamente il totale del motore e delle verifiche a mano.", "Cost arithmetic: the browser gives exactly the engine's and the hand check's total."),
      ]],
      [T("Misurato e debole", "Measured and weak"), X.amberSoft, X.amber, [
        T("Fax e foto scure: recall basso; qualche errore sicuro sui KID fotografati al buio.", "Fax-like copies and dark photos: low recall; a few confident errors on KIDs photographed in the dark."),
        T("Tariffari: il 90% delle commissioni è mostrato all'analista, ma solo il 76% già come commissione con l'etichetta giusta; errori sulle tabelle a fasce.", "Price lists: 90% of fees are shown to the analyst, but only 76% already as a fee with the right label; errors on tiered tables."),
        T("Senza RapidOCR (installazione predefinita e Docker di oggi) foto e scansioni crollano: foto scure 12% delle posizioni invece di 78%.", "Without RapidOCR (today's default install and Docker) photos and scans collapse: dark photos 12% of holdings instead of 78%."),
        T("Il quadro complessivo (scorecard) è «NON supera»: nessun obiettivo è ancora provato con abbastanza documenti.", "The overall scorecard is \"FAIL\": no target is proven yet with enough documents."),
      ]],
      [T("Non misurato", "Not measured"), X.redSoft, X.red, [
        T("Estratti veri di banche svizzere e italiane (UBS, BancaStato, Raiffeisen...).", "Real statements from Swiss and Italian banks (UBS, BancaStato, Raiffeisen...)."),
        T("Controllo a campione del golden set da parte di una persona.", "A person's spot check of the gold set."),
        T("Tempo risparmiato rispetto al lavoro manuale (serve una prova cronometrata).", "Time saved against manual work (needs a timed trial)."),
      ]],
    ];
    cols.forEach(([h, fill, c, items], i) => {
      const x = 0.5 + i * 4.15;
      card(s, x, 1.5, 3.95, 5.1, fill);
      s.addText(h, tb({ x: x + 0.25, y: 1.7, w: 3.5, h: 0.4, fontSize: 17, bold: true, color: c }));
      s.addText(items.map((t, j) => ({ text: t, options: { bullet: true, breakLine: j < items.length - 1, paraSpaceAfter: 10 } })), tb({ x: x + 0.25, y: 2.25, w: 3.5, h: 4.2, fontSize: 13 }));
    });
  }

  {
    const s = content(T("Prossimi passi", "Next steps"), T("Per passare da «misurato» a «provato»", "To move from \"measured\" to \"proven\""), A);
    const st = [
      ["LuClipboardCheck", T("Controllo a campione", "Spot check"), T("Ale verifica 18 KID scelti a caso (10%) sulla pagina già pronta: 30 minuti.", "Ale checks 18 randomly chosen KIDs (10%) on the page already prepared: 30 minutes.")],
      ["LuFileStack", T("Estratti reali in pilota", "Real statements in a pilot"), T("10 clienti di Safe Capital, sul vostro computer o su un server svizzero, con verifica a quattro occhi e regola «rigorosa».", "10 Safe Capital prospects, on your machine or a Swiss server, with four-eyes review and the \"strict\" rule.")],
      ["LuSigma", T("Golden set più grande", "A larger gold set"), T("Almeno 300 valori senza errori per poter dire «meno dell'1% di errori».", "At least 300 values without an error to be able to say \"under 1% wrong\".")],
      ["LuTimer", T("Prova cronometrata", "Timed trial"), T("Stessa analisi a mano e con FeeLens: ore risparmiate per cliente.", "Same review by hand and with FeeLens: hours saved per prospect.")],
    ];
    for (let i = 0; i < st.length; i++) {
      const x = 0.5 + i * 3.1;
      card(s, x, 1.6, 2.95, 3.6, X.tealSoft);
      await iconTile(s, x + 0.25, 1.85, 0.65, st[i][0], X.tealSoft, X.teal);
      badge(s, x + 2.3, 1.85, i + 1, 0.34, X.navy);
      s.addText(st[i][1], tb({ x: x + 0.25, y: 2.7, w: 2.5, h: 0.6, fontSize: 16, bold: true, color: X.navy }));
      s.addText(st[i][2], tb({ x: x + 0.25, y: 3.35, w: 2.5, h: 1.8, fontSize: 12.5 }));
    }
    card(s, 0.5, 5.5, 12.35, 1.0, X.white);
    s.addText(T("Fino ad allora: FeeLens prepara e cita, una persona decide. Ogni rapporto resta una bozza finché un senior non lo approva.",
      "Until then: FeeLens prepares and cites, a person decides. Every report stays a draft until a senior approves it."),
      tb({ x: 0.75, y: 5.55, w: 11.9, h: 0.9, fontSize: 15, bold: true, color: X.navy, valign: "middle" }));
  }

  // ======================= Appendix =======================
  {
    const s = content(T("Appendice", "Appendix"), T("Come rifare ogni misura", "How to redo every measurement"), T("Appendice", "Appendix"));
    table(s, [T("Misura", "Measurement"), T("Comando (cartella backend/)", "Command (backend/ folder)"), T("Durata", "Duration")], [
      [T("KID gold", "KID gold"), "uv run python -m pce.evaluation.kid_gold [--variant scan|photo|...]", T("~6 min; 30-45 min per variante", "~6 min; 30-45 min per variant")],
      [T("Pagine ufficiali, clienti demo", "Official pages, demo prospects"), "uv run python -m pce.evaluation --corpus synthetic-p1042,synthetic-p2077,ocrbench", "~5 min"],
      [T("Estratti realistici", "Realistic statements"), "uv run python -m pce.evaluation.realistic --n 18", N.real.minutes],
      [T("Run completo nel browser", "Full browser run"), "uv run python -m pce.evaluation.realistic.pack ../var/fullrun  +  playwright fullrun.spec.ts", "~2 min"],
      [T("Scorecard con limiti al 95%", "Scorecard with 95% bounds"), "uv run python -m pce.evaluation.scorecard --refresh", "< 1 s"],
    ], { x: 0.5, y: 1.5, colW: [3.0, 7.25, 2.1], align: ["left", "left", "left"], fontSize: 11.5, rowH: 0.5 });
    s.addText(T("Definizioni, obiettivi e soglie: docs/research/GOLD_SET.md. Ogni risultato è salvato con data in artifacts/ e i conteggi in data/evaluation/scorecard.json. I documenti pubblici si scaricano con data/specimens/tools/fetch.py.",
      "Definitions, targets and thresholds: docs/research/GOLD_SET.md. Every result is saved with a date in artifacts/ and the counts in data/evaluation/scorecard.json. Public documents are downloaded with data/specimens/tools/fetch.py."),
      tb({ x: 0.5, y: 4.85, w: 12.35, h: 0.8, fontSize: 12, color: X.muted }));
  }

  await pres.writeFile({ fileName: OUT });
  console.log("wrote", OUT);
})();
