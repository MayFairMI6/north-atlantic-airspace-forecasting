// Builds the editable Slot A deck (v3). Numbers come from deck_numbers_v3.json (make_figures_v3.py),
// which re-reads the saved result files; text-only numbers were checked against the reports (see README.md).
// Usage: PPTX_SKILL=<pptx skill dir> node build_deck_v3.js <outdir> <out.pptx>
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const SKILL = process.env.PPTX_SKILL;
const { applyTheme } = require(path.join(SKILL, "scripts/apply_theme.js"));
const DIR = process.argv[2] || __dirname;
const OUTFILE = process.argv[3] || path.join(DIR, "FlowATC_Selective_History_Slot_A.pptx");
const N = JSON.parse(fs.readFileSync(path.join(DIR, "deck_numbers_v3.json"), "utf8"));
const TERMINAL_HISTORY = JSON.parse(fs.readFileSync(path.resolve(__dirname, "../../forecast_pilot/jfk_terminal_history_v1/results.json"), "utf8"));
const img = (f) => path.join(DIR, f);

// ---------- theme ----------
const NAVY = "0A1F33", INK = "14263A", TEAL = "0E8A8A", VIOLET = "6E56B8", AMBER = "E39B16", CORAL = "D4482F",
  SLATE = "4A5B6C", MIST = "EEF2F6", RULE = "D5DDE5", PALE = "C9D3DC", WHITE = "FFFFFF", SKY = "8FB3C9";
const HEAD = "Georgia", BODY = "Arial";
const THEME = { name: "Flight Path", headFontFace: HEAD, bodyFontFace: BODY,
  colors: { dk1: INK, lt1: WHITE, dk2: NAVY, lt2: MIST, accent1: TEAL, accent2: VIOLET, accent3: AMBER, accent4: CORAL, accent5: SLATE, accent6: SKY, hlink: TEAL, folHlink: VIOLET } };

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.theme = { headFontFace: HEAD, bodyFontFace: BODY };
pres.title = "Selective Observation History for Probabilistic Aircraft Trajectory Forecasting";
pres.author = "";
pres.subject = "Slot A research presentation, November 13";

pres.defineSlideMaster({ title: "TITLE", background: { color: NAVY }, objects: [] });
pres.defineSlideMaster({ title: "DARK", background: { color: NAVY }, objects: [],
  slideNumber: { x: 12.2, y: 7.02, w: 0.6, h: 0.3, fontFace: BODY, fontSize: 11, color: PALE, align: "right" } });
pres.defineSlideMaster({ title: "CONTENT", background: { color: WHITE },
  objects: [],
  slideNumber: { x: 12.2, y: 7.02, w: 0.6, h: 0.3, fontFace: BODY, fontSize: 11, color: SLATE, align: "right" } });

let section = "Main talk";
pres.addSection({ title: "Main talk" });
function newSlide(master) { return pres.addSlide({ masterName: master, sectionTitle: section }); }

// ---------- helpers ----------
const fmt = (v, d = 2) => Number(v).toFixed(d).replace("-", "−");
function kicker(s, text, dark) {
  s.addText(text.toUpperCase(), { x: 0.6, y: 0.34, w: 9, h: 0.3, fontFace: BODY, fontSize: 12, bold: true, color: dark ? "5CC8C8" : TEAL, charSpacing: 2, margin: 0, isTextBox: true, objectName: "Section label" });
}
function title(s, text, dark, size) {
  s.addText(text, { x: 0.6, y: 0.66, w: 12.1, h: 1.0, fontFace: HEAD, fontSize: size || 28, bold: true, color: dark ? WHITE : NAVY, valign: "top", margin: 0, isTextBox: true, objectName: "Title" });
}
let FOOT_SIZE = 12;
function footer(s, text) {
  s.addText(text, { x: 0.6, y: 6.92, w: 11.4, h: 0.5, fontFace: BODY, fontSize: FOOT_SIZE, color: SLATE, valign: "top", margin: 0, isTextBox: true, objectName: "Source and caveat" });
}
function content(k, t, foot, size) { const s = newSlide("CONTENT"); kicker(s, k); title(s, t, false, size); if (foot) footer(s, foot); return s; }
function card(s, x, y, w, h, o = {}) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: o.fill || MIST }, line: { color: o.line || o.fill || MIST, width: 0.75 }, objectName: o.name || "Card" });
}
const NB = (t) => (typeof t === "string" ? t.replace(/(\d) (m|s|px)(?![A-Za-z])/g, "$1\u00A0$2") : t);
function txt(s, text, x, y, w, h, o = {}) {
  text = typeof text === "string" ? NB(text) : (Array.isArray(text) ? text.map((r) => (r && typeof r.text === "string" ? Object.assign({}, r, { text: NB(r.text) }) : r)) : text);
  s.addText(text, Object.assign({ x, y, w, h, fontFace: BODY, fontSize: 14, color: INK, valign: "top", margin: 0, isTextBox: true }, o));
}
function head(s, text, x, y, w, color) { txt(s, text, x, y, w, 0.34, { fontSize: 15, bold: true, color: color || NAVY }); }
function bullets(s, items, x, y, w, h, o = {}) {
  const runs = items.map((it, i) => {
    const base = { bullet: { indent: 14 }, breakLine: i < items.length - 1, paraSpaceAfter: o.gap === undefined ? 5 : o.gap };
    if (typeof it === "string") return { text: it, options: base };
    return { text: it.text, options: Object.assign(base, it.options || {}) };
  });
  txt(s, runs, x, y, w, h, { fontSize: o.size || 14, color: o.color || INK });
}
function stat(s, x, y, w, big, label, color, o = {}) {
  txt(s, big, x, y, w, 0.7, { fontFace: HEAD, fontSize: o.bigSize || 36, bold: true, color: color || TEAL });
  txt(s, label, x, y + (o.gap || 0.68), w, o.h || 0.9, { fontSize: o.size || 13, color: o.lcolor || INK });
}
function dot(s, cx, cy, d, o = {}) {
  s.addShape(pres.shapes.OVAL, { x: cx - d / 2, y: cy - d / 2, w: d, h: d, fill: o.fill ? { color: o.fill } : { color: WHITE, transparency: 100 }, line: { color: o.line || o.fill || INK, width: o.lw || 1.75 }, objectName: o.name || "Observation" });
}
function table(s, rows, x, y, w, colW, o = {}) {
  const fs = o.size || 12;
  const out = rows.map((r, ri) => r.map((c, ci) => {
    const cell = typeof c === "object" && c !== null && c.text !== undefined ? c : { text: String(c) };
    const base = { fontFace: BODY, fontSize: fs, color: INK, align: ci === 0 ? "left" : (o.align || "right"), valign: "middle",
      fill: { color: ri === 0 ? NAVY : (o.hl && o.hl.includes(ri) ? "DDF1F1" : (ri % 2 ? WHITE : MIST)) },
      border: [{ type: "none" }, { type: "none" }, { type: "solid", color: RULE, pt: 0.75 }, { type: "none" }], margin: [0.04, 0.09, 0.04, 0.09] };
    if (ri === 0) { base.color = WHITE; base.bold = true; }
    if (ri > 0 && ci === 0 && o.boldFirst !== false) base.bold = true;
    return { text: cell.text, options: Object.assign(base, cell.options || {}) };
  }));
  s.addTable(out, { x, y, w, colW, rowH: o.rowH || 0.36, autoPage: false, objectName: o.name || "Table" });
}
const chartBase = (o) => Object.assign({ catAxisLabelFontFace: BODY, valAxisLabelFontFace: BODY, dataLabelFontFace: BODY, legendFontFace: BODY, titleFontFace: BODY,
  catAxisLabelColor: INK, valAxisLabelColor: SLATE, dataLabelColor: INK, valGridLine: { color: RULE, size: 0.75 }, catGridLine: { style: "none" },
  catAxisLabelFontSize: 12, valAxisLabelFontSize: 11, dataLabelFontSize: 12, legendFontSize: 12, titleFontSize: 14, titleColor: NAVY, showTitle: true }, o);

// time-axis dots for observed positions
function obsStrip(s, x0, y, step, d, states, o = {}) {
  // states: array of 12 of "keep" | "drop" | "base"; returns nothing
  states.forEach((st, i) => {
    const cx = x0 + i * step;
    if (st === "base") dot(s, cx, y, d, { fill: NAVY, line: NAVY });
    else if (st === "keep") dot(s, cx, y, d, { fill: o.color || TEAL, line: o.color || TEAL });
    else dot(s, cx, y, d, { fill: WHITE, line: PALE });
  });
}

// =====================================================================
// 1. Title (title only)
// =====================================================================
{
  const s = newSlide("TITLE");
  s.addText("Selective Observation History for Probabilistic Aircraft Trajectory Forecasting",
    { x: 0.9, y: 1.9, w: 9.6, h: 2.9, fontFace: HEAD, fontSize: 42, bold: true, color: WHITE, valign: "top", margin: 0, isTextBox: true, objectName: "Title" });
  const y = 6.1, step = 0.56, x0 = 0.95;
  for (let i = 0; i < 12; i++) dot(s, x0 + i * step, y, 0.3, { fill: i >= 10 ? WHITE : "5CC8C8", line: i >= 10 ? WHITE : "5CC8C8" });
  for (let i = 0; i < 6; i++) dot(s, x0 + (12.6 + i) * step, y, 0.3, { line: "F2866F", lw: 2.25 });
}

// =====================================================================
// 2. The decision
// =====================================================================
{
  const s = content("The decision", "Which six of twelve observed positions should we keep to forecast the next 30 seconds?",
    "ADS-B at JFK, low altitude and speed; observations 5 s apart, forecast +5 to +30 s. ADE and FDE: mean and final displacement error. The budget counts retained inputs, not acquisition cost. Actual report times or a wider fixed pair would be separate follow-ups.");
  s.addImage({ path: img("fig_question_track.png"), x: 0.6, y: 1.8, w: 5.7, h: 5.7 * N.aspect["fig_question_track.png"], altText: "A JFK airport-surface track: twelve observed positions, the latest two highlighted, and six realized future positions." });
  const x0 = 6.8, step = 0.325, y = 2.3, d = 0.22;
  txt(s, "Observed: 12 positions, one every 5 s", x0 - 0.1, 1.78, 3.9, 0.3, { fontSize: 13, bold: true, color: NAVY });
  txt(s, "Forecast: 6", x0 + 12.6 * step, 1.78, 1.9, 0.3, { fontSize: 13, bold: true, color: CORAL });
  for (let i = 0; i < 12; i++) dot(s, x0 + i * step, y, d, i >= 10 ? { fill: NAVY } : { fill: WHITE, line: TEAL, lw: 2 });
  for (let i = 0; i < 6; i++) dot(s, x0 + (12.6 + i) * step, y, d, { line: CORAL, lw: 2 });
  txt(s, "Keep 4 of these 10", x0 - 0.1, y + 0.2, 2.5, 0.25, { fontSize: 11, color: TEAL, bold: true });
  txt(s, "latest two", x0 + 8.9 * step, y + 0.2, 1.5, 0.25, { fontSize: 11, color: NAVY, bold: true });
  txt(s, "+5 … +30 s", x0 + 12.4 * step, y + 0.2, 1.8, 0.25, { fontSize: 11, color: CORAL, bold: true });
  const cx = 6.7, cw = 6.03;
  card(s, cx, 3.1, cw, 1.7, { fill: "DDF1F1" });
  head(s, "The comparison we test", cx + 0.22, 3.22, cw - 0.4, TEAL);
  txt(s, "At the same budget of six, does change-selected history beat recent history? Baseline: two-point constant velocity (CV).", cx + 0.22, 3.65, cw - 0.45, 1.1, { fontSize: 15 });
  card(s, cx, 4.95, cw, 1.55);
  head(s, "Why six of twelve", cx + 0.22, 5.03, cw - 0.4, NAVY);
  txt(s, "A fixed comparison budget, not an optimal number. The latest two define the shared constant-velocity reference; the other four test whether reaching farther back helps.", cx + 0.22, 5.4, cw - 0.45, 1.05, { fontSize: 13.5 });
}

// =====================================================================
// 3. FlowATC anchor and contribution
// =====================================================================
{
  const s = content("Building on prior work", "We build on FlowATC and ask which observations to keep at a fixed budget",
    "arXiv:2609.16528, §6.4 and Table 6 (Flow Large, 20 samples, one RTX 4000 Ada). Timings are the paper’s; we have not measured latency for our selectors. Its metrics are not comparable with ours.");
  const w = 5.95, y = 1.8, h = 2.5;
  card(s, 0.6, y, w, h); card(s, 0.6 + w + 0.2, y, w, h, { fill: "DDF1F1" });
  head(s, "What the paper does", 0.9, y + 0.2, w - 0.6, SLATE);
  bullets(s, ["Conditional flow matching, block-causal Transformer", "Irregular ADS-B reports, Bay Area airspace", "Tests coarser sampling and shorter prefixes"], 0.9, y + 0.68, w - 0.6, h - 0.8, { size: 16, gap: 6 });
  head(s, "What we do with it", 0.6 + w + 0.5, y + 0.2, w - 0.6, TEAL);
  bullets(s, ["Same flow-matching objective, small residual network", "30 seconds ahead: surface and terminal aircraft", "Which observations to keep at an equal budget?"], 0.6 + w + 0.5, y + 0.68, w - 0.6, h - 0.8, { size: 16, gap: 6 });
  const lw = 5.95, ly = 4.45, lh = 1.6;
  card(s, 0.6, ly, lw, lh, { fill: WHITE, line: RULE }); card(s, 0.6 + lw + 0.2, ly, lw, lh, { fill: WHITE, line: RULE });
  head(s, "Coarser sampling", 0.8, ly + 0.08, lw - 0.4, SLATE);
  txt(s, "Retrained on every second point: fewer observed and future positions. Inference fell from 157 to 84 ms per request; best-of-20 average error rose 4.9%.", 0.8, ly + 0.45, lw - 0.4, lh - 0.5, { fontSize: 13 });
  head(s, "Shorter history", 0.8 + lw + 0.2, ly + 0.08, lw - 0.4, SLATE);
  txt(s, "Same model, older slots filled with repeated values. Best-of-5 endpoint error stayed roughly flat down to 21 of 43 real observations. Input still 43 slots, so no speedup.", 0.8 + lw + 0.2, ly + 0.45, lw - 0.4, lh - 0.5, { fontSize: 13 });
  card(s, 0.6, 6.15, 2 * lw + 0.2, 0.7, { fill: "DDF1F1", line: "DDF1F1" });
  txt(s, "We keep six inputs for every policy and test which six improve accuracy.", 0.8, 6.15, 2 * lw - 0.3, 0.7, { fontSize: 15, bold: true, color: NAVY, valign: "middle" });
}

// =====================================================================
// 4. Three policies
// =====================================================================
{
  const s = content("Three ways to choose", "Same twelve observations, same budget of six: three ways to choose",
    "Dots: JFK window 145. Splits are by source day; one track can give several windows. Test windows were filtered using the whole window, future included.");
  const kept = N.w145.kept; const x0 = 2.9, step = 0.5, d = 0.3;
  const rows = [["Recent", "Latest six", kept.recent, TEAL], ["Spaced", "Four spread out + latest two", kept.uniform, VIOLET], ["Change-selected", "Four largest displacement changes + latest two", kept.event, AMBER]];
  rows.forEach((r, ri) => {
    const y = 2.15 + ri * 0.98;
    txt(s, r[0], 0.6, y - 0.2, 2.1, 0.32, { fontSize: 16, bold: true, color: r[3] });
    txt(s, r[1], 0.6, y + 0.1, 2.15, 0.7, { fontSize: 11, color: SLATE });
    const st = Array.from({ length: 12 }, (_, i) => (i >= 10 ? "base" : (r[2].includes(i) ? "keep" : "drop")));
    obsStrip(s, x0 + 0.1, y, step, d, st, { color: r[3] });
  });
  [0, 5, 10, 11].forEach((i) => txt(s, i === 11 ? "0 s" : `${-55 + 5 * i} s`, x0 + 0.1 + i * step - 0.3, 4.98, 0.6, 0.25, { fontSize: 10.5, color: SLATE, align: "center" }));
  txt(s, "Time before cutoff", x0 + 0.1, 5.2, 2.5, 0.25, { fontSize: 10.5, color: SLATE });
  // legend
  dot(s, 9.0, 2.0, 0.2, { fill: NAVY }); txt(s, "Latest two (always kept)", 9.2, 1.89, 2.6, 0.25, { fontSize: 11 });
  dot(s, 9.0, 2.33, 0.2, { fill: SLATE }); txt(s, "Other four (colour = method)", 9.2, 2.22, 2.6, 0.25, { fontSize: 11 });
  dot(s, 9.0, 2.66, 0.2, { fill: WHITE, line: PALE }); txt(s, "Dropped", 9.2, 2.55, 2.6, 0.25, { fontSize: 11 });
  // held fixed
  card(s, 9.0, 3.05, 3.73, 2.55);
  head(s, "Kept the same", 9.2, 3.15, 3.3, NAVY);
  bullets(s, ["Latest two always kept", "One model per method: same size, steps, seed", "Motion score: displacement into vs out of each candidate, from its immediate neighbours in time on the same track, computed before choosing six"], 9.2, 3.55, 3.4, 2.0, { size: 12.5, gap: 4 });
  // cohort tiles
  const tiles = [["Train · April 9", "371 windows", "from 65 recorded aircraft tracks"], ["Validation", "277 windows", "from 68 recorded aircraft tracks"], ["Test", "667 windows", "from 82 recorded aircraft tracks"]];
  txt(s, "JFK data: one hour for each split", 0.6, 5.62, 6, 0.3, { fontSize: 13, bold: true, color: NAVY });
  tiles.forEach((t, i) => {
    const x = 0.6 + i * 4.1; card(s, x, 5.98, 3.9, 0.85, { fill: WHITE, line: RULE });
    txt(s, t[0], x + 0.2, 6.05, 2.0, 0.28, { fontSize: 12, bold: true, color: SLATE });
    txt(s, t[1], x + 0.2, 6.35, 1.9, 0.4, { fontSize: 18, bold: true, fontFace: HEAD, color: TEAL });
    txt(s, t[2], x + 2.05, 6.28, 1.75, 0.5, { fontSize: 11.5, valign: "middle" });
  });
}

// =====================================================================
// 5. Recipe
// =====================================================================
{
  const s = content("How one forecast is made", "A flow-matching model learns the correction to a constant-velocity path",
    "Network input: 12 noisy residual values + 18 history values + flow time = 31. ADE: mean of the six time-specific position errors; FDE: the +30 s error.");
  const steps = [
    ["1", "Reference", "CV path from the latest two positions", "eq1.png"],
    ["2", "Target", "Correction ÷ 100 m (dimensionless)", "eq2.png"],
    ["3", "Train", "Blend noise z and target; predict the velocity", "eq3.png"],
    ["4", "Sample", "20 noise draws, 20 Euler steps each: one six-point path per draw", "eq4.png"],
    ["5", "Forecast", "Rescale to metres, add CV, average the 20 positions at each time", "eq5.png"],
  ];
  const w = 2.3, gap = 0.15;
  steps.forEach((st, i) => {
    const x = 0.6 + i * (w + gap); card(s, x, 1.8, w, 2.45);
    s.addShape(pres.shapes.OVAL, { x: x + 0.2, y: 1.97, w: 0.42, h: 0.42, fill: { color: TEAL }, line: { color: TEAL, width: 0.5 }, objectName: "Step number" });
    txt(s, st[0], x + 0.2, 1.97, 0.42, 0.42, { fontSize: 15, bold: true, color: WHITE, align: "center", valign: "middle" });
    txt(s, st[1], x + 0.72, 2.02, w - 0.85, 0.35, { fontSize: 16, bold: true, color: NAVY, valign: "middle" });
    txt(s, st[2], x + 0.2, 2.55, w - 0.38, 0.7, { fontSize: 13.5 });
    const ew = N.eq_w[st[3]] * 0.6;
    s.addImage({ path: img(st[3]), x: x + 0.12, y: 3.3, w: ew, h: ew * N.aspect[st[3]], altText: "Equation for step " + st[0] });
  });
  const y = 4.45, h = 1.65, w3 = 3.95;
  const boxes = [
    ["Why a CV residual", "The network learns only the departure from straight-line motion."],
    ["Why a small MLP", "371 training windows fit a 22,156-parameter network; FlowATC trains on over a million."],
    ["Two different clocks", "Flow time 0→1 runs noise to residual; forecast time +5…+30 s is physical."],
  ];
  boxes.forEach((b, i) => {
    const x = 0.6 + i * (w3 + 0.18); card(s, x, y, w3, h, { fill: i === 2 ? "DDF1F1" : MIST });
    head(s, b[0], x + 0.25, y + 0.18, w3 - 0.5, i === 2 ? TEAL : NAVY); txt(s, b[1], x + 0.25, y + 0.62, w3 - 0.5, h - 0.75, { fontSize: 14.5 });
  });
  card(s, 0.6, 6.25, 12.13, 0.6, { fill: "DDF1F1", line: "DDF1F1" });
  txt(s, [{ text: "Order: ", options: { bold: true, color: TEAL } }, { text: "choose six past inputs (slides 4, 8) → the model turns those six positions and timestamps into 20 future paths (this slide) → combine the paths into one forecast (slide 13)." }], 0.8, 6.25, 11.8, 0.6, { fontSize: 12.5, valign: "middle" });
}

// =====================================================================
// 6. One saved case
// =====================================================================
{
  const w = N.w145;
  const s = content("One saved forecast · JFK window 145", "Tracing one window from retained positions to its score",
    "JFK window 145, recent-history model. Metres; ADE over +5…+30 s, FDE at +30 s, from the mean of 20 samples.");
  s.addImage({ path: img("fig_w145.png"), x: 0.6, y: 1.7, w: 6.15, h: 6.15 * N.aspect["fig_w145.png"], altText: "Window 145: observed and retained positions, constant-velocity path, 20 sampled forecasts with their mean, and the realized future." });
  const x = 7.1, wd = 5.63;
  head(s, "Error of the mean forecast (m)", x, 1.75, wd, NAVY);
  table(s, [["", "ADE", "FDE (+30 s)"], [{ text: "Constant velocity" }, { text: fmt(w.ADE_cv, 1), options: { bold: true } }, fmt(w.FDE_cv, 1)], [{ text: "Mean of 20 samples" }, { text: fmt(w.ADE_mean, 1), options: { bold: true } }, fmt(w.FDE_mean, 1)]], x, 2.15, wd, [2.6, 1.4, 1.63], { size: 14, rowH: 0.45 });
  card(s, x, 3.75, wd, 1.2, { fill: WHITE, line: RULE });
  txt(s, `Best-of-20 picks a sample using the realized future (ADE ${fmt(w.best_of_20_ADE, 1)} m): coverage, not a forecast.`, x + 0.2, 3.9, wd - 0.4, 0.95, { fontSize: 14 });
  card(s, x, 5.2, wd, 1.55, { fill: "FBE9E5", line: "FBE9E5" });
  head(s, "This window flatters the model", x + 0.25, 5.33, wd - 0.5, CORAL);
  txt(s, `Flow beats CV here (${fmt(w.ADE_mean, 1)} vs ${fmt(w.ADE_cv, 1)} m ADE); across all 667 test windows CV leads.`, x + 0.25, 5.73, wd - 0.5, 0.95, { fontSize: 14 });
}

// =====================================================================
// 7. JFK result
// =====================================================================
{
  const J = N.jfk;
  const s = content("Main result · preliminary pilot · JFK, metres", "Two-point constant velocity beat every learned model at JFK",
    "Preliminary pilot: 667 test windows (82 recorded aircraft tracks, one hour), one model seed (17), mean of 20 samples.");
  const labels = ["Constant velocity", "Recent", "Spaced", "Change-selected"];
  const cols = [SLATE, TEAL, VIOLET, AMBER];
  const mk = (idx, name, max) => ({ data: [{ name, labels, values: [J.cv[idx], J.recent[idx], J.uniform[idx], J.event[idx]] }],
    opts: chartBase({ barDir: "col", chartColors: cols, showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "outEnd", dataLabelFontSize: 15, dataLabelFontBold: true, showLegend: false,
      valAxisMinVal: 0, valAxisMaxVal: max, valAxisMajorUnit: max / 5, valAxisLabelFormatCode: "0", barGapWidthPct: 55, catAxisLabelFontSize: 13, title: name, showValAxisTitle: false }) });
  const a = mk(0, "ADE (m): mean error, +5 to +30 s", 30), f = mk(1, "FDE (m): error at +30 s", 60);
  s.addChart(pres.charts.BAR, a.data, Object.assign({ x: 0.6, y: 1.75, w: 6.0, h: 3.85 }, a.opts));
  s.addChart(pres.charts.BAR, f.data, Object.assign({ x: 6.75, y: 1.75, w: 6.0, h: 3.85 }, f.opts));
  const dif = (v) => "+" + fmt(v - J.cv[0]);
  const tiles = [["Recent − CV", dif(J.recent[0]) + " m ADE", TEAL], ["Spaced − CV", dif(J.uniform[0]) + " m ADE", VIOLET], ["Change-selected − CV", dif(J.event[0]) + " m ADE", AMBER]];
  tiles.forEach((t, i) => {
    const x = 0.6 + i * 4.1; card(s, x, 5.8, 3.9, 1.0, { fill: MIST });
    txt(s, t[0], x + 0.25, 5.9, 3.4, 0.3, { fontSize: 12.5, bold: true, color: SLATE });
    txt(s, t[1], x + 0.25, 6.22, 3.4, 0.5, { fontSize: 22, bold: true, fontFace: HEAD, color: t[2] });
  });
}

// =====================================================================
// 8. Two history-selection policies from one motion score (both this project's)
// =====================================================================
const RH = JSON.parse(fs.readFileSync(path.join(DIR, "random_history_numbers_v3.json"), "utf8"));
{
  const P = RH.policies;
  const s = content("Step 1: choose the six inputs · both policies are this project’s", "Same twelve positions, same motion score, two ways to keep four older ones",
    "Positions 0–9 are the older candidates; 10 and 11 are always kept. Scores and draw: window 145, one seeded example. Post-hoc follow-up on the original split.");
  const ew = 5.7;
  s.addImage({ path: img("eqs_rule.png"), x: 0.6, y: 1.75, w: ew, h: ew * RH.aspect["eqs_rule.png"], altText: "Weight w i equals 1 plus s i over s bar when s bar is positive, and 1 when s bar is zero. Key k i equals E i divided by w i, with E i independent exponential draws of mean one." });
  txt(s, [{ text: "s", options: { italic: true, bold: true } }, { text: "i", options: { subscript: true, bold: true } }, { text: ": size of the change between the step into position i and the step out of it.  " }, { text: "s-bar", options: { italic: true, bold: true } }, { text: ": average of the ten older scores." }], 0.6, 3.15, ew, 0.6, { fontSize: 12.5 });
  card(s, 0.6, 3.85, ew, 1.15, { fill: "FBF1DC", line: "FBF1DC" });
  head(s, "Deterministic change selection", 0.8, 3.9, ew - 0.4, "9A6700");
  txt(s, "Keep the four older positions with the highest scores. Same window, same subset every time.", 0.8, 4.28, ew - 0.4, 0.7, { fontSize: 13 });
  card(s, 0.6, 5.1, ew, 1.7, { fill: "E3EDF5", line: "E3EDF5" });
  head(s, "Motion-weighted random selection", 0.8, 5.15, ew - 0.4, "3F6F9A");
  txt(s, "Keep the four smallest keys. A larger weight tends to give a smaller key, so a better chance of being kept; lower-scoring positions can still be picked. A seed makes the draw reproducible.", 0.8, 5.53, ew - 0.4, 1.25, { fontSize: 13 });
  const fw = 6.1, fh = fw * RH.aspect["fig_selector_pair.png"];
  s.addImage({ path: img("fig_selector_pair.png"), x: 6.6, y: 1.75, w: fw, h: fh, altText: "Window 145 motion scores for the ten older positions, and below them the four older positions kept by deterministic change selection and by one seeded random draw, which keeps a different subset." });
  txt(s, "Real window-145 scores. Blue: kept by at least one policy. The random draw keeps a different subset.", 6.6, 1.75 + fh + 0.02, fw, 0.4, { fontSize: 11, color: SLATE });
  card(s, 6.6, 1.75 + fh + 0.5, fw, 6.8 - (1.75 + fh + 0.5), { fill: "DDF1F1" });
  txt(s, [{ text: "Result: ", options: { bold: true, color: TEAL } }, { text: `both randomized policies trailed recent history (surface ${fmt(P.random.ade)} vs ${fmt(P.recent.ade)} m; 3D terminal too). Order: the draw picks the six inputs, the model then generates 20 paths that share that history, and slide 13’s exponential weights combine them.` }], 6.8, 1.75 + fh + 0.5, fw - 0.4, 6.8 - (1.75 + fh + 0.5), { fontSize: 12.5, valign: "middle" });
}

// =====================================================================
// 9. Matched architecture benchmark (terminal, later cohort)
// =====================================================================
const BQ = JSON.parse(fs.readFileSync(path.join(DIR, "benchmark_qwen_numbers_v3.json"), "utf8"));
{
  const c = BQ.bench.cells; const pd = BQ.bench.paired["later:dep"].transformer_residual_minus_compact_residual;
  const s = content("Surface to terminal · matched architecture benchmark", "A compact residual flow model beat a FlowATC-style Transformer on terminal departures",
    "Mean 3D displacement error over six forecast times, later JFK cohort; three seeds averaged. The Transformer is our independent implementation from the paper’s description. Full tables: A16, A17.");
  const cats = ["Arrivals (77 flights)", "Departures (85 flights)"];
  const ser = [["Two-point constant velocity", "constant_velocity"], ["Compact residual flow model", "compact_residual"], ["Block-causal Transformer, residual", "transformer_residual"]];
  s.addChart(pres.charts.BAR, ser.map(([nm, a]) => ({ name: nm, labels: cats, values: [Number(c[`later:arr:${a}`][0].toFixed(2)), Number(c[`later:dep:${a}`][0].toFixed(2))] })),
    chartBase({ x: 0.5, y: 1.8, w: 6.9, h: 4.3, barDir: "col", barGrouping: "clustered", chartColors: [SLATE, TEAL, "B0568A"], showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "outEnd", dataLabelFontSize: 12, dataLabelFontBold: true,
      showLegend: true, legendPos: "b", showTitle: false, valAxisMinVal: 0, valAxisMaxVal: 600, valAxisMajorUnit: 150, valAxisLabelFormatCode: "0", catAxisLabelFontSize: 13, barGapWidthPct: 50 }));
  head(s, "Held fixed", 7.7, 1.75, 5.0, NAVY);
  bullets(s, ["Six recent positions with timestamps; 30 s 3D targets", "Same flights: 211 training, 125 validation", "1,500 updates, three training seeds", "20 generated paths; equal-weight mean"], 7.7, 2.12, 5.03, 1.75, { size: 13, gap: 4 });
  card(s, 7.7, 3.95, 5.03, 1.1, { fill: "DDF1F1" });
  txt(s, [{ text: "Departures: ", options: { bold: true, color: TEAL } }, { text: `compact model ${fmt(pd[0])} m lower (95% interval ${fmt(pd[1][0])} to ${fmt(pd[1][1])} m). Arrivals: interval spans zero.` }], 7.9, 3.95, 4.65, 1.1, { fontSize: 13, valign: "middle" });
  card(s, 7.7, 5.15, 5.03, 0.95, { fill: "FBF1DC", line: "FBF1DC" });
  txt(s, "Different sizes (24,466 vs 34,275 parameters); previously inspected flights, one airport. Not the published FlowATC result.", 7.9, 5.15, 4.65, 0.95, { fontSize: 12, valign: "middle" });
  card(s, 0.6, 6.2, 12.13, 0.65, { fill: MIST });
  txt(s, [{ text: "Baseline: ", options: { bold: true, color: NAVY } }, { text: "on the surface constant velocity had lower error (slide 7); here both learned models beat it on arrivals and departures." }], 0.8, 6.2, 11.7, 0.65, { fontSize: 13, valign: "middle" });
}

// ---------- terminal-departure numbers (make_terminal_numbers_v3.py asserts them against the saved results) ----------
const TN = JSON.parse(fs.readFileSync(path.join(DIR, "deck_numbers_terminal_v3.json"), "utf8"));
const pc = (x, d = 2) => fmt(x * 100, d);                                   // fraction -> percent
const sgp = (x, d = 2) => (x >= 0 ? "+" : "") + fmt(x * 100, d);           // fraction -> signed percentage points
const sgm = (v, d = 2) => (v >= 0 ? "+" : "") + fmt(v, d);                  // metres, signed
const cip = (c, d = 2) => `${sgp(c[0], d)} to ${sgp(c[1], d)}`;             // interval of a fraction difference, in points
const fk = (v) => Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const HDR = { gap: "Coverage gap, pp", gap_all: "All-horizon gap, pp", widest: "Widest interval, %", flags: "Draws flagged, %", energy: "Joint energy, m" };
const VAL = { gap: (b) => pc(b.gap), gap_all: (b) => pc(b.gap_all), widest: (b) => pc(b.widest), flags: (b) => pc(b.flags), energy: (b) => fmt(b.energy) };
function recTable(s, x, y, w, items, o = {}) {
  const cols = o.cols || ["gap", "widest", "flags", "energy"];
  const hdr = Object.assign({}, HDR, o.hdr || {});
  const rows = [["Forecast", ...cols.map((c) => hdr[c])]];
  items.forEach(([lab, b]) => rows.push([lab, ...cols.map((c) => VAL[c](b))]));
  const first = o.first || 2.1; const rest = (w - first) / cols.length;
  table(s, rows, x, y, w, [first, ...cols.map(() => rest)], { size: o.size || 11, rowH: o.rowH || 0.36, hl: o.hl });
}

// =====================================================================
// 10. Terminal departures: why a correction (motivation)
// =====================================================================
{
  const Sm = TN.smooth.fresh.m; const Ca = TN.calib.m;
  const s = content("A separate experiment · airborne terminal departures · JFK", "Smoothing the draws removed flags but narrowed the uncertainty",
    "Flags: speed, vertical rate, acceleration or cutoff jump. Coverage gap: mean absolute gap from target across three coordinates, three interval levels and forecast times from 10 to 25 seconds.");
  txt(s, "New cohort, new question: airborne terminal departures, same frozen flow model. We study its 20 draws per flight, not the mean path.", 0.6, 1.74, 12.1, 0.55, { fontSize: 14, color: INK });
  head(s, "Draws flagged by the screen (%) · 85 later departures", 0.6, 2.45, 6.0, TEAL);
  s.addChart(pres.charts.BAR, [{ name: "Draws flagged (%)", labels: ["Raw flow", "Mean-preserving smoothing"], values: [Number(pc(Sm.raw.draw_flags, 1)), Number(pc(Sm.mean_preserving.draw_flags, 1))] }],
    chartBase({ x: 0.5, y: 2.8, w: 6.0, h: 2.5, barDir: "col", chartColors: [SLATE, TEAL], showValue: true, dataLabelFormatCode: "0.0", dataLabelPosition: "outEnd", dataLabelFontSize: 16, dataLabelFontBold: true,
      showLegend: false, showTitle: false, valAxisMinVal: 0, valAxisMaxVal: 125, valAxisMajorUnit: 25, valAxisLabelFormatCode: "0", catAxisLabelFontSize: 13, barGapWidthPct: 60 }));
  head(s, "Coverage gap (pp) · 104 separate departures", 6.9, 2.45, 5.9, CORAL);
  s.addChart(pres.charts.BAR, [{ name: "Coverage gap (pp)", labels: ["Raw flow", "Mean-preserving smoothing"], values: [Number(pc(Ca.raw.gap)), Number(pc(Ca.smoothed.gap))] }],
    chartBase({ x: 6.8, y: 2.8, w: 5.95, h: 2.5, barDir: "col", chartColors: [SLATE, CORAL], showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "outEnd", dataLabelFontSize: 16, dataLabelFontBold: true,
      showLegend: false, showTitle: false, valAxisMinVal: 0, valAxisMaxVal: 40, valAxisMajorUnit: 10, valAxisLabelFormatCode: "0", catAxisLabelFontSize: 13, barGapWidthPct: 60 }));
  card(s, 0.6, 5.5, 12.13, 1.2, { fill: "FBF1DC", line: "FBF1DC" });
  txt(s, [{ text: "Two cohorts, two questions. ", options: { bold: true, color: "9A6700" } },
    { text: "Smoothing narrows the ensemble. Next: add spread back without moving the mean path or any +30 s endpoint, and test on departures never used to set it." }], 0.85, 5.6, 11.65, 1.05, { fontSize: 16, valign: "middle" });
}

// =====================================================================
// 11. The correction: one annotated equation
// =====================================================================
{
  const s = content("The correction · this project’s postprocessing", "Each smoothed draw gets a rank-scaled sine arch added",
    "Illustration: synthetic draws. Average five times within each path, then rank the twenty paths. Future labels only choose A, on validation dates.");
  const chip = (x, w, t, col) => { s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.74, w, h: 0.5, rectRadius: 0.06, fill: { color: col }, line: { color: col, width: 0.5 }, objectName: "Pipeline step" }); txt(s, t, x, 1.74, w, 0.5, { fontSize: 12.5, bold: true, color: WHITE, align: "center", valign: "middle" }); };
  chip(0.6, 4.0, "Project forecaster: 20 raw draws", NAVY); txt(s, "→", 4.6, 1.74, 0.4, 0.5, { fontSize: 20, bold: true, color: SLATE, align: "center", valign: "middle" });
  chip(5.0, 3.6, "Smoother: keeps mean, +30 s", SLATE); txt(s, "→", 8.6, 1.74, 0.4, 0.5, { fontSize: 20, bold: true, color: SLATE, align: "center", valign: "middle" });
  chip(9.0, 3.73, "This project: the correction", TEAL);
  const ew = 7.9;
  s.addImage({ path: img("eqc_main.png"), x: 0.6, y: 2.5, w: ew, h: ew * TN.aspect["eqc_main.png"], altText: "x corrected for draw j and coordinate a at time t equals x smoothed plus A sub a times z sub j,a times sine of pi t over 30." });
  s.addImage({ path: img("eqc_z.png"), x: 9.1, y: 2.45, w: 2.5, h: 2.5 * TN.aspect["eqc_z.png"], altText: "z sub j,a equals the inverse normal cumulative distribution of (r sub j,a plus 0.5) over 20." });
  txt(s, "where", 8.55, 2.65, 0.55, 0.3, { fontSize: 13, color: SLATE });
  txt(s, [{ text: "x smooth", options: { bold: true, color: TEAL } }, { text: ": smoothed draw    " }, { text: "A", options: { bold: true, color: TEAL } }, { text: ": amplitude (m), fitted on validation dates    " }, { text: "z", options: { bold: true, color: TEAL } }, { text: ": normal score of the rank of the path’s five-time average (5–25 s) among 20 paths    " }, { text: "sin", options: { bold: true, color: TEAL } }, { text: ": 0 at cutoff and +30 s" }], 0.6, 3.5, 12.1, 0.6, { fontSize: 12.5 });
  const iw = 7.5;
  s.addImage({ path: img("fig_correction_schematic.png"), x: 0.6, y: 4.4, w: iw, h: iw * TN.aspect["fig_correction_schematic.png"], altText: "Illustration with synthetic draws: raw draws are jagged, smoothed draws collapse near the cutoff, and adding a sine-shaped displacement ranked by the raw draws restores a smooth spread that vanishes at the cutoff and at +30 seconds." });
  const cards = [["Mean fixed", "Offsets sum to zero across paths at every time.", "DDF1F1"], ["Endpoints fixed", "Sine is 0 at cutoff and +30 s: each path keeps both.", "DDF1F1"], ["Spread returns inside", "Even at +5 s. Held-out dates decide if it helps.", "FBF1DC"]];
  cards.forEach((c, i) => { const y = 4.4 + i * 0.8; card(s, 8.3, y, 4.43, 0.74, { fill: c[2], line: c[2] }); txt(s, c[0], 8.45, y + 0.05, 4.1, 0.28, { fontSize: 14, bold: true, color: i === 2 ? "9A6700" : TEAL }); txt(s, c[1], 8.45, y + 0.36, 4.15, 0.36, { fontSize: 12.5 }); });
}

// =====================================================================
// 12. Terminal departures: three European airports
// =====================================================================
{
  const M = TN.modes;
  const s = content("Terminal departures · three European airports", "The correction narrowed the coverage gap and cut flags at all three airports, with no Frankfurt fitting",
    "One frozen JFK checkpoint; EUROCONTROL archive; six source dates per block. Gap: marginal coverage gap, +10 to +25 s.");
  txt(s, "Heathrow, Schiphol: amplitudes fitted on four local dates, tested on six unused dates. Frankfurt: frozen Schiphol amplitudes, no fitting.", 0.6, 1.72, 12.1, 0.7, { fontSize: 13, color: INK });
  const cats = [`Heathrow (${M.EGLL.n})`, `Schiphol (${M.EHAM.n})`, `Frankfurt 1 (${TN.fra1.n})`, `Frankfurt 2 (${TN.fra2.n})`];
  const rawB = [M.EGLL.m.raw, M.EHAM.m.raw, TN.fra1.m.raw, TN.fra2.m.raw];
  const corB = [M.EGLL.m.mode_half_benefit, M.EHAM.m.mode_half_benefit, TN.fra1.m.schiphol_frozen, TN.fra2.m.schiphol_frozen];
  const mk = (key) => [{ name: "Raw flow", labels: cats, values: rawB.map((b) => Number((b[key] * 100).toFixed(2))) }, { name: "Corrected", labels: cats, values: corB.map((b) => Number((b[key] * 100).toFixed(2))) }];
  const common = { barDir: "col", barGrouping: "clustered", chartColors: [SLATE, TEAL], showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "outEnd", dataLabelFontSize: 11, dataLabelFontBold: true,
    showLegend: true, legendPos: "b", showTitle: false, valAxisLabelFormatCode: "0", catAxisLabelFontSize: 11.5, barGapWidthPct: 45 };
  head(s, "Primary coverage gap (percentage points, lower is better)", 0.6, 2.5, 6.0, NAVY);
  s.addChart(pres.charts.BAR, mk("gap"), chartBase(Object.assign({ x: 0.5, y: 2.8, w: 6.2, h: 2.5, valAxisMinVal: 0, valAxisMaxVal: 40, valAxisMajorUnit: 10 }, common)));
  head(s, "Draws flagged by the diagnostic screen (%)", 6.9, 2.5, 5.8, NAVY);
  s.addChart(pres.charts.BAR, mk("flags"), chartBase(Object.assign({ x: 6.8, y: 2.8, w: 6.0, h: 2.5, valAxisMinVal: 0, valAxisMaxVal: 125, valAxisMajorUnit: 25 }, common)));
  const F2 = TN.fra2;
  card(s, 0.6, 5.5, 7.55, 1.25, { fill: "DDF1F1" });
  txt(s, [{ text: "Later Frankfurt block, 135 departures: ", options: { bold: true, color: TEAL } },
    { text: `six later dates, no shared flights. Both gains held on every date and every leave-one-out check; ${pc(F2.retained.schiphol_frozen, 1)}% of smoothing’s flag cut kept, vs ${pc(TN.fra1.retained.schiphol_frozen, 1)}% earlier.` }], 0.8, 5.6, 7.2, 1.1, { fontSize: 13.5 });
  card(s, 8.3, 5.5, 4.43, 1.25);
  txt(s, [{ text: "Frozen Heathrow setting: ", options: { bold: true, color: NAVY } },
    { text: "flags fell on both blocks; coverage effect uncertain, all-horizon gap worse." }], 8.5, 5.6, 4.1, 1.1, { fontSize: 13 });
}

// =====================================================================
// 12. Reading the 20 paths: exponential-distance weighted mean
// =====================================================================
const DN = JSON.parse(fs.readFileSync(path.join(DIR, "density_numbers_v3.json"), "utf8"));
{
  const F = DN.flight; const c = DN.cells; const pa = DN.paired["fresh:arr"].exponential_weighted_mean_minus_sample_mean;
  const s = content("Reading the 20 paths · exponential-distance weighted mean", "Weighting paths by neighbour support gave a modest arrival gain, not a gain across phases",
    `Follow-up on previously inspected flights; same history, model and 20 paths for every method. Illustrative flight: the original-cohort departure where this weighting changed average error most (${fmt(F.change, 1)} m); the largest change the other way is +${fmt(F.opposite_example.change, 1)} m. Full table: A7.`);
  const fw = 5.9, fh = fw * DN.aspect["fig_density_flight.png"];
  s.addImage({ path: img("fig_density_flight.png"), x: 0.6, y: 1.85, w: fw, h: fh, altText: "Horizontal projection of one departure: 20 generated paths in grey, the equal-weight mean, the exponential-distance weighted mean, and the observed future, which curves east of both means." });
  txt(s, "Horizontal projection of 3D paths: the two means differ horizontally; altitude error is the same.", 0.6, 1.85 + fh + 0.03, fw, 0.45, { fontSize: 11, color: SLATE });
  const x = 6.85, w = 5.88, ew = 5.2;
  s.addImage({ path: img("eqd_main.png"), x: x, y: 1.75, w: ew, h: ew * DN.aspect["eqd_main.png"], altText: "s i is the sum over the other paths of exp of minus d i j over 2 h; w i is s i over the sum of all s; the forecast at time t is the sum of w i times p i of t." });
  txt(s, "Applied after generation, with no observed future. d: RMS 3D distance between two paths over all six forecast times, including +30 s. h: median distance in the ensemble, so no fitted coefficient. Each path’s similarities to the other 19 are summed and normalized: one weight per path, reused at every forecast time.", x, 3.7, w, 1.0, { fontSize: 11.5 });
  const cw = 2.84;
  card(s, x, 4.75, cw, 1.3, { fill: "DDF1F1" });
  txt(s, `${fmt(c["fresh:arr:sample_mean"][0])} → ${fmt(c["fresh:arr:exponential_weighted_mean"][0])} m`, x + 0.15, 4.8, cw - 0.3, 0.45, { fontFace: HEAD, bold: true, fontSize: 19, color: TEAL, valign: "middle" });
  txt(s, `77 later arrivals; ${fmt(-pa[1][1])} to ${fmt(-pa[1][0])} m lower (95%)`, x + 0.15, 5.27, cw - 0.3, 0.75, { fontSize: 11.5 });
  card(s, x + cw + 0.2, 4.75, cw, 1.3, { fill: MIST });
  txt(s, `${fmt(c["fresh:dep:sample_mean"][0])} → ${fmt(c["fresh:dep:exponential_weighted_mean"][0])} m`, x + cw + 0.35, 4.8, cw - 0.3, 0.45, { fontFace: HEAD, bold: true, fontSize: 19, color: SLATE, valign: "middle" });
  txt(s, "85 later departures; interval spans zero", x + cw + 0.35, 5.27, cw - 0.3, 0.75, { fontSize: 11.5 });
  card(s, 0.6, 6.15, 12.13, 0.7, { fill: "FBF1DC", line: "FBF1DC" });
  txt(s, [{ text: "Two different exponentials. ", options: { bold: true, color: "9A6700" } }, { text: "Slide 8’s exponential keys choose which past observations to keep; here exponential distance decay weights the future paths already generated." }], 0.8, 6.15, 11.8, 0.7, { fontSize: 12.5, valign: "middle" });
}

// =====================================================================
// 12. Close
// =====================================================================
{
  const F2 = TN.fra2.m;
  const s = newSlide("DARK"); kicker(s, "Answering the question", true);
  title(s, "Constant velocity stayed strongest on the surface; smooth spread improved terminal-departure draws", true, 28);
  const w = 3.88, gx = 0.23;
  const a = [
    ["On the airport surface", "Recent led the learned methods (10/10 seeds), but none beat constant velocity (22.18 m ADE)."],
    ["In the terminal area", "Smooth spread narrowed the coverage gap and cut flags at Heathrow, Schiphol and, unfitted, two Frankfurt blocks."],
    ["How far this goes", `Later Frankfurt: widest interval ${pc(F2.schiphol_frozen.widest)}% against a 90.48% target; ${pc(F2.schiphol_frozen.flags)}% of draws still flagged.`],
  ];
  a.forEach((c, i) => {
    const x = 0.6 + i * (w + gx);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.9, w, h: 2.05, rectRadius: 0.08, fill: { color: "132F4A" }, line: { color: "1F4466", width: 0.75 }, objectName: "Finding" });
    txt(s, c[0], x + 0.25, 2.03, w - 0.5, 0.35, { fontSize: 15, bold: true, color: "5CC8C8" });
    txt(s, c[1], x + 0.25, 2.47, w - 0.5, 1.45, { fontSize: 16, color: WHITE });
  });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y: 4.12, w: 3 * w + 2 * gx, h: 0.95, rectRadius: 0.08, fill: { color: "132F4A" }, line: { color: "1F4466", width: 0.75 }, objectName: "Contributions" });
  txt(s, [{ text: "What this adds: ", options: { bold: true, color: "F2B65C" } }, { text: "an equal-budget test of which observations to keep (FlowATC objective, compact MLP) and a rank-based correction. Mean path and +30 s draws are unchanged by construction.", options: { color: WHITE } }], 0.85, 4.17, 3 * w + 2 * gx - 0.5, 0.85, { fontSize: 14.5, valign: "middle" });
  txt(s, "What I would test next", 0.6, 5.2, 6, 0.35, { fontSize: 16, bold: true, color: "F2B65C" });
  const nx = [
    ["Timestamp-aware forecaster", "Actual report intervals at a fixed budget."],
    ["New archive, retrained model", "Both Frankfurt blocks share one archive and checkpoint."],
    ["Joint path calibration", "Coverage here is marginal; test whole paths."],
  ];
  nx.forEach((c, i) => {
    const x = 0.6 + i * (w + gx);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 5.6, w, h: 1.3, rectRadius: 0.08, fill: { color: NAVY }, line: { color: "3A6285", width: 1 }, objectName: "Next test" });
    txt(s, c[0], x + 0.25, 5.68, w - 0.5, 0.3, { fontSize: 14, bold: true, color: WHITE });
    txt(s, c[1], x + 0.25, 6.02, w - 0.5, 0.85, { fontSize: 14, color: "D6E2EC" });
  });
}

// =====================================================================
// Appendix
// =====================================================================
section = "Appendix"; FOOT_SIZE = 11;
pres.addSection({ title: "Appendix" });
{
  const s = newSlide("DARK");
  txt(s, "Appendix", 0.9, 0.9, 8, 0.9, { fontFace: HEAD, fontSize: 44, bold: true, color: WHITE });
  const items = ["A1  JFK full metrics and error by horizon", "A2  Seed and sample-count detail", "A3  Random history selection (follow-up)", "A4  Selector in full: score and pseudocode", "A5  Why the smallest keys work; terminal follow-up", "A6  Density from the draws: method", "A7  Density: later and original flights", "A8  Geometric median, all methods", "A9  Baseline checks", "A10  Kinematic checks", "A11  Three U.S. airports: summary", "A12  Three-airport history ablation (U.S. surface)", "A13  Direct regression", "A14  Transfer, adaptation and motion rule", "A15  JFK terminal 3D: summary", "A16  Architecture benchmark: later and original flights", "A17  Architecture benchmark: altitude, seeds, best-of-20", "A18  JFK terminal: six-of-twelve history", "A19  JFK terminal 3D: dates and horizons", "A20  JFK terminal 3D: rule and exploratory model", "A21  Altitude-history ablation", "A22  Smoothing: mean paths versus draws, hard cap", "A23  Smoothing: 104-departure calibration check", "A24  First blend correction at JFK (91 departures)", "A25  Blend correction: frozen JFK transfer to Europe", "A26  Blend correction: local fit at Heathrow and Schiphol", "A27  Smooth-spread correction in full", "A28  Amplitude selection and Frankfurt transfer", "A29  Smooth spread: Heathrow and Schiphol", "A30  Smooth spread: Frankfurt, two blocks", "A31  Metric definitions and robustness", "A32  Heathrow video pilot (summary)", "A33  Heathrow video, all models", "A34  Heathrow case: heathrow_006 in detail", "A35  Actual-time study (summary)", "A36  Actual-time study, all methods", "A37  Weather alignment", "A38  Turbulence coverage and literature", "A39  Related work: Grid-Coded RAG", "A40  Earlier untimed video-QA diagnostic (four clips)", "A41  Fresh Gemini comparison: three new recordings", "A42  Cited frames: Düsseldorf and Copenhagen", "A43  Cited frames: Berlin and the strict score", "A44  Qwen frame retention: evidence, answers, citations", "A45  Scope and caveats", "A46  References and credits"];
  const col = (arr, x) => txt(s, arr.map((t, i) => ({ text: t, options: { breakLine: i < arr.length - 1, paraSpaceAfter: 2 } })), x, 1.9, 6.0, 5.4, { fontSize: 11.5, color: "D6E2EC" });
  col(items.slice(0, 23), 0.9); col(items.slice(23), 6.9);
}

// A1
{
  const J = N.jfk;
  const s = content("A1 · JFK primary run", "Full JFK metrics and error by forecast time",
    "Metres. Best-of-20 uses the realized future to pick a sample, so it is not a forecast. Energy score is marginal and does not establish calibration.");
  const r = (nm, k) => [nm, fmt(J[k][0]), fmt(J[k][1]), ...(k === "cv" ? ["—", "—", "—"] : [fmt(J.best_of_20[k][0]), fmt(J.best_of_20[k][1]), fmt(J.energy[k])])];
  table(s, [["Forecast", "ADE", "FDE", "Best-of-20 ADE", "Best-of-20 FDE", "Energy score"], r("Two-point constant velocity", "cv"), r("Recent", "recent"), r("Spaced", "uniform"), r("Change-selected", "event")], 0.6, 1.8, 6.7, [2.1, 0.8, 0.8, 1.0, 1.0, 1.0], { size: 11.5, rowH: 0.5 });
  bullets(s, [
    "667 test windows; 22,156 parameters; 1,500 updates; seed 17; NVIDIA TITAN RTX; best validation checkpoint at step 1,500 for every method",
    "Test windows come from the original cohort; validation flow-matching loss selected checkpoints (it is not validation ADE)",
  ], 0.6, 4.7, 6.7, 2.1, { size: 14, gap: 8 });
  const H = N.jfk_horizon; const labs = ["+5 s", "+10 s", "+15 s", "+20 s", "+25 s", "+30 s"];
  s.addChart(pres.charts.LINE, [{ name: "Constant velocity", labels: labs, values: H.cv }, { name: "Recent", labels: labs, values: H.recent }, { name: "Spaced", labels: labs, values: H.uniform }, { name: "Change-selected", labels: labs, values: H.event }],
    chartBase({ x: 7.5, y: 1.7, w: 5.3, h: 5.0, chartColors: [SLATE, TEAL, VIOLET, AMBER], lineSize: 2.5, lineDataSymbol: "circle", lineDataSymbolSize: 7, showLegend: true, legendPos: "b", showTitle: true, title: "Error of the mean forecast by forecast time (m)", titleFontSize: 13,
      valAxisMinVal: 0, valAxisMaxVal: 60, valAxisMajorUnit: 10, valAxisLabelFormatCode: "0" }));
}

// A2
{
  const S = N.seeds;
  const s = content("A2 · Post-hoc seed check", "Seed and sample-count detail",
    "CPU rerun: seed 17 here is not a bit-for-bit replay of the CUDA run. ± is the standard deviation across seeds. 0 of 30 learned fits beat constant velocity.");
  const pm = (v) => `${fmt(v[0])} ± ${fmt(v[1])}`;
  table(s, [["Method, 1,500 updates, 10 seeds", "ADE, 20 samples (m)", "ADE, 200 samples (m)", "FDE, 200 samples (m)"],
    ["Recent", pm(S.ADE20.recent), pm(S.ADE200.recent), fmt(S.FDE200.recent)], ["Spaced", pm(S.ADE20.uniform), pm(S.ADE200.uniform), fmt(S.FDE200.uniform)],
    ["Change-selected", pm(S.ADE20.event), pm(S.ADE200.event), fmt(S.FDE200.event)], ["Constant velocity", "22.18", "22.18", "44.06"]], 0.6, 1.8, 12.1, [3.7, 2.8, 2.8, 2.8], { size: 13, rowH: 0.48 });
  bullets(s, [
    "Recent was the best learned method in 10 of 10 seeds at both sample counts.",
    "Full order recent < spaced < change: 8 of 10 seeds with 200 samples, 7 of 10 with 20. Seeds 1 and 5 break it at both counts; seed 9 also at 20 samples.",
  ], 0.6, 4.4, 12.1, 2.4, { size: 14, gap: 8 });
}

// A3 · probabilistic history selection (follow-up on the original JFK split)
{
  const P = RH.policies;
  const s = content("A3 · Follow-up on the original JFK split · history selection", "Random history selection did not change the order: recent still led and constant velocity stayed lower",
    "Post-hoc follow-up on the inspected split (667 test windows), kept apart from slide 7’s single run (rule and pseudocode: A4). Ten matched seeds; eight history draws per randomized fit; each forecast uses one history and the mean of 20 trajectories. Metres.");
  const SKYB = "8FB3C9", STEEL = "3F6F9A";
  const L = [["Constant velocity", RH.cv[0], RH.cv[1], SLATE], ["Recent", P.recent.ade, P.recent.fde, TEAL], ["Spaced", P.uniform.ade, P.uniform.fde, VIOLET], ["Change-selected", P.event.ade, P.event.fde, AMBER], ["Uniform random", P.random.ade, P.random.fde, SKYB], ["Motion-weighted random", P.motion_random.ade, P.motion_random.fde, STEEL]];
  head(s, "What was randomized", 0.6, 1.75, 4.1, NAVY);
  const x0 = 0.75, st = 0.3;
  for (let i = 0; i < 12; i++) { if (i >= 10) dot(s, x0 + i * st, 2.4, 0.2, { fill: NAVY }); else if ([1, 4, 6, 8].includes(i)) dot(s, x0 + i * st, 2.4, 0.2, { fill: STEEL, line: STEEL }); else dot(s, x0 + i * st, 2.4, 0.2, { fill: WHITE, line: PALE }); }
  txt(s, "4 of 10 drawn at random", 0.6, 2.58, 2.8, 0.25, { fontSize: 10.5, color: STEEL, bold: true });
  txt(s, "latest two, fixed", 3.45, 2.58, 1.3, 0.25, { fontSize: 10.5, color: NAVY, bold: true });
  bullets(s, ["Uniform: four distinct earlier positions, equal weights", "Motion-weighted: weight 1 + the position’s change in displacement ÷ the average change", "The fixed latest two give every method the same recent motion and the same constant-velocity path"], 0.6, 3.05, 4.1, 2.6, { size: 13, gap: 7 });
  txt(s, "Change in displacement: how much the step between successive positions changes.", 0.6, 5.0, 4.1, 0.6, { fontSize: 11.5, color: SLATE });
  const cat = L.map((l) => l[0]);
  const mk = (idx, title, max, hidden) => s.addChart(pres.charts.BAR, [{ name: title, labels: cat, values: L.map((l) => l[idx]) }],
    chartBase({ x: hidden ? 9.7 : 4.9, y: 2.1, w: hidden ? 3.1 : 4.8, h: 3.55, barDir: "bar", chartColors: L.map((l) => l[3]), showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "outEnd", dataLabelFontSize: 12, dataLabelFontBold: true, showLegend: false, showTitle: false,
      valAxisMinVal: 0, valAxisMaxVal: max, valAxisMajorUnit: max / 3, valAxisLabelFormatCode: "0", catAxisOrientation: "maxMin", barGapWidthPct: 40, catAxisLabelFontSize: 11.5, catAxisHidden: !!hidden }));
  head(s, "Average displacement error (m)", 4.9, 1.75, 4.7, NAVY); mk(1, "ADE (m)", 36, false);
  head(s, "Final displacement error (m)", 9.7, 1.75, 3.1, NAVY); mk(2, "FDE (m)", 72, true);
  const sds = ["recent", "uniform", "event", "random", "motion_random"].map((k) => P[k].ade_sd);
  card(s, 0.6, 5.85, 12.13, 0.95, { fill: "DDF1F1" });
  txt(s, [{ text: `Recent led all ${RH.recent_best_seeds} matched seeds. `, options: { bold: true, color: TEAL } },
    { text: `Both random policies landed at ${fmt(P.random.ade)} m, between recent and spaced; motion weighting showed no measurable advantage on this split. Averaging predictions over eight histories gave ${fmt(P.random.avg_histories_ade)} m, still above recent. Across-seed SD ${fmt(Math.min(...sds))} to ${fmt(Math.max(...sds))} m.` }], 0.85, 5.9, 11.65, 0.85, { fontSize: 13, valign: "middle" });
}

// A4 · the selector in full
{
  const s = content("A4 · Selector in full · score and pseudocode", "The selector in full: define the score, then draw four older positions",
    "Implemented in the project’s history_sampler (surface) and reused for the 3D terminal runs. A seeded generator makes every draw repeatable.");
  const ew = 5.2;
  s.addImage({ path: img("eqs_score.png"), x: 0.6, y: 1.75, w: ew, h: ew * RH.aspect["eqs_score.png"], altText: "s i is the length of the change between the displacement into position i and out of it, for i from 1 to 9; s 0 is zero; s bar is the average of the ten scores." });
  bullets(s, ["Positions 0–11 in time order, oldest first. Positions 10 and 11 are reserved; 0–9 are the candidates.", "Metres. Surface: east and north. Terminal: east, north and altitude.", "Position 0 has no step into it, so its score is set to zero."], 0.6, 3.55, ew, 2.0, { size: 12.5, gap: 6 });
  card(s, 0.6, 5.5, ew, 1.3, { fill: "DDF1F1" });
  txt(s, [{ text: "Deterministic safeguards: ", options: { bold: true, color: TEAL } }, { text: "a budget of four picks, latest two fixed, chronological order, and only observations from before the cutoff." }], 0.8, 5.5, ew - 0.4, 1.3, { fontSize: 12.5, valign: "middle" });
  card(s, 6.1, 1.75, 6.63, 5.05, { fill: MIST });
  const NB = " ";
  const code = ["INPUT: 12 observed positions in chronological order,", NB.repeat(7) + "selection policy, seeded random generator", "",
    "Reserve positions 10 and 11.", "Compute the change in displacement for candidates 0 through 9.", "Set the oldest candidate’s score to zero.", "Compute the average score across the ten candidates.", "",
    "For each candidate:", NB.repeat(4) + "If using uniform sampling or the average score is zero:", NB.repeat(8) + "Set its weight to one.", NB.repeat(4) + "Otherwise:", NB.repeat(8) + "Set its weight to one plus its score divided by the average.",
    NB.repeat(4) + "Draw an independent exponential value with mean one.", NB.repeat(4) + "Divide that value by the candidate’s weight to obtain its key.", "",
    "Take the four candidates with the smallest keys.", "Combine them with positions 10 and 11.", "Return the six distinct positions in chronological order."];
  txt(s, code.map((t, i) => ({ text: t, options: { breakLine: i < code.length - 1 } })), 6.3, 1.9, 6.3, 4.8, { fontFace: "Courier New", fontSize: 10.5, color: INK });
}

// A5 · why the smallest keys work, and the terminal follow-up
{
  const T3 = RH.terminal; const c = T3.cells; const pr = T3.paired; const sg = (v) => (v >= 0 ? "+" : "") + fmt(v);
  const s = content("A5 · Why the smallest keys work · terminal follow-up", "Four smallest keys are four weighted picks without replacement",
    "Terminal follow-up: later 3D flights, one training seed, one sampled history per flight for each randomized policy; the four observations are sampled once per forecast. One airport.");
  const steps = [["Each key is a timer", "E divided by w is a waiting time with rate w: heavier candidates tend to ring sooner."], ["The first to ring wins in proportion to weight", "Candidate i rings first with probability equal to its weight divided by the total weight."],
    ["Memoryless", "After a ring, the remaining timers keep the same rates, so the next winner is again chosen in proportion to weight among those left."], ["Four smallest keys", "Four weighted picks, each candidate at most once, because each has one key."]];
  steps.forEach((st, i) => { const y = 1.75 + i * 1.07; card(s, 0.6, y, 5.9, 0.98);
    s.addShape(pres.shapes.OVAL, { x: 0.75, y: y + 0.12, w: 0.38, h: 0.38, fill: { color: "3F6F9A" }, line: { color: "3F6F9A", width: 0.5 }, objectName: "Step number" });
    txt(s, String(i + 1), 0.75, y + 0.12, 0.38, 0.38, { fontSize: 13, bold: true, color: WHITE, align: "center", valign: "middle" });
    txt(s, st[0], 1.25, y + 0.07, 5.1, 0.3, { fontSize: 13, bold: true, color: NAVY }); txt(s, st[1], 1.25, y + 0.38, 5.15, 0.6, { fontSize: 11.5 }); });
  txt(s, `Checked by simulation (${RH.sampler_checks.draws.toLocaleString("en-US")} draws): first-pick frequencies within ${fmt(RH.sampler_checks.first_pick_max_dev, 3)} of the theory, ordered pairs within ${fmt(RH.sampler_checks.ordered_pair_max_dev, 3)}.`, 0.6, 6.05, 5.9, 0.75, { fontSize: 11.5, color: SLATE });
  head(s, `Terminal follow-up · later flights · 3D (ADE / FDE, m)`, 6.85, 1.72, 5.9, NAVY);
  const cell = (k) => `${fmt(c[k][0])} / ${fmt(c[k][1])}`;
  table(s, [["Policy", `Arrivals (${T3.n.arr})`, `Departures (${T3.n.dep})`], ["Recent", cell("arr:recent"), cell("dep:recent")], ["Uniform random", cell("arr:random"), cell("dep:random")], ["Motion-weighted random", cell("arr:motion_random"), cell("dep:motion_random")]],
    6.85, 2.1, 5.88, [2.3, 1.79, 1.79], { size: 11, rowH: 0.45, hl: [1] });
  bullets(s, [`Recent had the lowest mean error for both arrivals and departures.`,
    `Motion weighting raised arrival error versus uniform by ${fmt(pr.arr[0])} m (paired 95% interval ${fmt(pr.arr[1][0])} to ${fmt(pr.arr[1][1])} m higher). Departures: ${sg(pr.dep[0])} m (${sg(pr.dep[1][0])} to ${sg(pr.dep[1][1])}), inconclusive.`,
    "The four observations are sampled once per forecast; the 20 trajectory draws share that history."], 6.85, 4.2, 5.88, 2.6, { size: 12.5, gap: 6 });
}

// A8 (geometric median detail)
// A6 · density method
{
  const s = content("A6 · Density from the draws · method", "Estimated support from nearby draws: how each path is scored and used",
    "Implemented in density_support (score_jfk_single_trajectory.py). h is the median pairwise distance in that flight’s ensemble; if it is zero, only exact matches count.");
  s.addImage({ path: img("eqd_support.png"), x: 0.6, y: 1.75, w: 6.3, h: 6.3 * DN.aspect["eqd_support.png"], altText: "d i j is the root-mean-square 3D distance between paths over six forecast times; h is the median distance. The exponential score sums exp of minus d over 2h; the Gaussian comparator sums exp of minus d squared over 2 h squared." });
  s.addImage({ path: img("eqd_mean.png"), x: 0.6, y: 4.65, w: 5.6, h: 5.6 * DN.aspect["eqd_mean.png"], altText: "The selected draw is the path with the largest score; the weighted mean uses weights equal to each path's score over the total, one weight per path across all six times." });
  bullets(s, ["p_i(t): generated path i at the six forecast times, in 3D, metres.", "The two kernels give the same similarity at d = h. Beyond h the exponential gives distant paths more influence. No coefficient is fitted on test flights.",
    "Selected draw: the actual draw with the largest score. Weighted mean: one weight per draw at all six times.", "Geometric median: per time, minimizes summed straight-line distance (A8). Equal-weight mean stays the reference."], 7.2, 1.75, 5.53, 3.5, { size: 12.5, gap: 6 });
  card(s, 7.2, 5.3, 5.53, 1.5, { fill: "DDF1F1" });
  txt(s, [{ text: "Different from FlowATC’s figure. ", options: { bold: true, color: TEAL } }, { text: "It shows density at the endpoint and scores best-of-sample against the observed future; ours uses all six times, before the future is known." }], 7.4, 5.3, 5.13, 1.5, { fontSize: 12, valign: "middle" });
}

// A7 · density results
{
  const c = DN.cells; const p = DN.paired;
  const s = content("A7 · Density from the draws · later and original flights", "Weighting helps describe the ensemble; the gain is modest and not consistent across phases",
    "Inference-only: same checkpoint, 20 draws and two-point constant-velocity reference; previously inspected flights. Each cell: average 3D error over the forecast / error at +30 s, metres.");
  const cols = [["original:arr", "Original arrivals (58)"], ["original:dep", "Original departures (61)"], ["fresh:arr", "Later arrivals (77)"], ["fresh:dep", "Later departures (85)"]];
  const rows = [["Forecast", ...cols.map((x) => x[1])]];
  [["Two-point constant velocity", "constant_velocity"], ["Equal-weight mean", "sample_mean"], ["Gaussian density-weighted mean", "density_weighted_mean"], ["Exponential-distance weighted mean", "exponential_weighted_mean"], ["Geometric median", "geometric_median"], ["Density-selected draw", "density_selected"]]
    .forEach(([nm, m]) => rows.push([nm, ...cols.map(([k]) => `${fk(c[`${k}:${m}`][0])} / ${fk(c[`${k}:${m}`][1])}`)]));
  table(s, rows, 0.6, 1.8, 12.13, [3.5, 2.1, 2.2, 2.1, 2.23], { size: 11.5, rowH: 0.42, hl: [2, 4] });
  const sa = p["fresh:arr"].density_selected_minus_sample_mean, sd = p["fresh:dep"].density_selected_minus_sample_mean;
  const ea = p["fresh:arr"].exponential_weighted_mean_minus_sample_mean, ed = p["fresh:dep"].exponential_weighted_mean_minus_sample_mean;
  bullets(s, [`Exponential-distance weighting: later arrivals ${fmt(ea[0])} m (${fmt(-ea[1][1])} to ${fmt(-ea[1][0])} m lower), later departures +${fmt(ed[0])} m (${fmt(ed[1][0])} to +${fmt(ed[1][1])}, spans zero). Original arrivals and every direct comparison with Gaussian weighting also span zero.`,
    "Gaussian density-weighted mean and geometric median: slightly better on arrivals, slightly worse on departures; every paired interval against the equal-weight mean spans zero.",
    `Density-selected draw raised average error in all four comparisons (later arrivals +${fmt(sa[0])} m, ${fmt(sa[1][0])} to ${fmt(sa[1][1])}; departures +${fmt(sd[0])} m, ${fmt(sd[1][0])} to ${fmt(sd[1][1])}).`], 0.6, 4.85, 12.13, 1.4, { size: 11.5, gap: 4 });
  card(s, 0.6, 6.25, 12.13, 0.6, { fill: "DDF1F1" });
  txt(s, "A modest arrival gain on these flights, with no gain established across phases. The equal-weight mean stays the reference.", 0.8, 6.25, 11.7, 0.6, { fontSize: 13, bold: true, color: NAVY, valign: "middle" });
}

{
  const G = N.median;
  const s = content("A8 · Geometric median", "Mean versus geometric median on the saved JFK samples",
    "Saved JFK samples: 667 windows, 20 each, one test hour, one fitted seed. Metres. Intervals: paired, 10,000 resamples of the 82 tracks.");
  const rows = [["Forecast", "Sample-mean ADE / FDE", "Geometric-median ADE / FDE", "Median − mean ADE (95% interval)", "Windows with lower ADE (of 667)", "Distance to own samples"]];
  [["Recent", "recent"], ["Spaced", "spaced"], ["Change-selected", "change_selected"]].forEach(([nm, k]) => rows.push([nm, `${fmt(G[k].mean[0])} / ${fmt(G[k].mean[1])}`, `${fmt(G[k].median[0])} / ${fmt(G[k].median[1])}`, `+${fmt(G[k].diff)} (+${fmt(G[k].ci[0])}, +${fmt(G[k].ci[1])})`, String(G[k].lower), `−${fmt(G[k].within)} m`]));
  rows.push(["Two-point CV", `${fmt(G.recent.cv[0])} / ${fmt(G.recent.cv[1])}`, "", "", "", ""]);
  table(s, rows, 0.6, 1.8, 12.13, [2.3, 2.1, 2.3, 2.5, 1.6, 1.33], { size: 12, rowH: 0.5 });
  const H = G.recent.by_horizon;
  bullets(s, [
    `The median is computed separately at each forecast time with modified Weiszfeld updates, using generated positions only; each median is certified to within 0.00001 m of the optimum.`,
    `For recent history the median-minus-mean gap grows with horizon: ${H.map((v) => "+" + fmt(v)).join(", ")} m at +5 to +30 s.`,
  ], 0.6, 4.75, 12.13, 2.1, { size: 14, gap: 8 });
}


// A9 (moved from the main talk) Baseline checks
// =====================================================================
{
  const s = content("A9 · Baseline checks · ADE, metres", "Letting velocity vary, or skipping the sampling, still does not beat two-point CV",
    "Left: JFK original 667 windows; deterministic fits use the same six retained positions, with the acceleration penalty chosen on the validation day.");
  const A = N.jfk;
  head(s, "JFK · 667 windows · six retained positions", 0.6, 1.75, 6.0, NAVY);
  const L = ["Two-point CV", "Constant-acceleration fit", "Flow matching, recent", "Straight-line fit"];
  s.addChart(pres.charts.BAR, [{ name: "ADE (m)", labels: L, values: [22.184, 23.270, A.recent[0], 26.467] }],
    chartBase({ x: 0.5, y: 2.1, w: 6.1, h: 3.2, barDir: "bar", chartColors: [SLATE, VIOLET, TEAL, PALE], showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "outEnd", dataLabelFontSize: 14, dataLabelFontBold: true,
      showLegend: false, showTitle: false, valAxisMinVal: 0, valAxisMaxVal: 32, valAxisMajorUnit: 8, valAxisLabelFormatCode: "0", catAxisOrientation: "maxMin", barGapWidthPct: 45, catAxisLabelFontSize: 13 }));
  const D = N.direct.equal;
  head(s, "Three airports · 4,840 windows · six recent positions", 6.9, 1.75, 6.0, NAVY);
  s.addChart(pres.charts.BAR, [{ name: "ADE (m)", labels: ["Two-point CV", "Direct residual regression", "Flow matching"], values: [D.cv[0], D.direct[0], D.flow_matching[0]] }],
    chartBase({ x: 6.8, y: 2.1, w: 5.95, h: 3.2, barDir: "bar", chartColors: [SLATE, VIOLET, TEAL], showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "outEnd", dataLabelFontSize: 14, dataLabelFontBold: true,
      showLegend: false, showTitle: false, valAxisMinVal: 0, valAxisMaxVal: 48, valAxisMajorUnit: 12, valAxisLabelFormatCode: "0", catAxisOrientation: "maxMin", barGapWidthPct: 45, catAxisLabelFontSize: 13 }));
  card(s, 0.6, 5.5, 6.0, 1.3, { fill: MIST });
  txt(s, "Constant acceleration lets velocity vary. A constant-jerk check on fresh JFK dates is on A10.", 0.8, 5.6, 5.6, 1.15, { fontSize: 13 });
  card(s, 6.9, 5.5, 5.83, 1.3, { fill: MIST });
  txt(s, "Direct regression: same network, inputs and CV reference, one pass instead of sampling. It beat flow matching by 2.49 m and trailed CV by 4.88 m.", 7.1, 5.6, 5.4, 1.15, { fontSize: 13 });
}


// A8
{
  const s = content("A10 · Kinematic baselines", "Straight-line, constant-acceleration and constant-jerk checks",
    "Source: variable_velocity_v1 (JFK original 667 windows; ridge penalty chosen on validation) and variable_acceleration_prefix_v1 (fresh JFK: 2,115 windows, four scored days, one UTC hour per date; April 29 supplies 56% of windows).");
  head(s, "Original 667 windows: ADE (m)", 0.6, 1.75, 6, NAVY);
  table(s, [["Retained history", "Straight-line fit", "Constant acceleration"], ["Recent", "26.47", "23.27"], ["Spaced", "33.40", "30.47"], ["Change-selected", "30.61", "26.47"], ["Two-point CV (reference)", "22.18", "22.18"]], 0.6, 2.15, 5.9, [2.5, 1.7, 1.7], { size: 12.5, rowH: 0.44 });
  txt(s, "Recent acceleration FDE 47.53 m versus 44.06 m for two-point CV.", 0.6, 4.45, 5.9, 0.5, { fontSize: 12.5, color: SLATE });
  head(s, "Fresh JFK dates: pooled ADE / FDE (m)", 6.9, 1.75, 6, NAVY);
  table(s, [["Forecast", "Past points", "ADE", "FDE"], ["Two-point CV", "2", "29.83", "60.63"], ["Straight-line fit", "6", "33.28", "65.81"], ["Constant acceleration", "6", "31.61", "65.23"], ["Constant jerk", "6", "31.11", "63.68"]], 6.9, 2.15, 5.83, [2.5, 1.2, 1.0, 1.1], { size: 12.5, rowH: 0.44 });
  txt(s, "Constant jerk lowered ADE by 0.49 m versus constant acceleration and was 1.29 m above CV. In the 562 high-change windows it cut ADE by 1.04 m and FDE by 3.28 m versus acceleration, and still trailed CV.", 6.9, 4.45, 5.83, 1.1, { fontSize: 12.5 });
  card(s, 0.6, 5.65, 12.13, 1.15, { fill: MIST });
  txt(s, "Constant acceleration lets velocity vary; constant jerk lets acceleration vary. In the saved all-airport deterministic comparisons CV led both point metrics at every site: all ten Amelia airports (11,169 windows, 48 airport-days) and the saved 14-airport cohorts (21,016 windows, 67 airport-days).", 0.8, 5.75, 11.7, 1.0, { fontSize: 13 });
}


// A9
// =====================================================================
// 9. Three airports
// =====================================================================
{
  const A = N.airports3; const arms = A.arms;
  const s = content("A11 · Surface · three U.S. airports · summary", "More recent positions helped; the best method at a budget of six depended on the airport",
    "4,840 windows, nine unused dates (Dallas/Fort Worth, Miami, Seattle–Tacoma); three seeds; equal airport weights. Airport-holdout design after Amelia-TF. CV also leads on FDE.");
  head(s, "Budget: recent positions retained", 0.6, 1.75, 5.8, NAVY);
  s.addChart(pres.charts.LINE, [
    { name: "Flow matching, equal-airport mean", labels: [`2 positions: ${fmt(A.equal.recent_2[0])} m`, `4 positions: ${fmt(A.equal.recent_4[0])} m`, `6 positions: ${fmt(A.equal.recent_6[0])} m`], values: [A.equal.recent_2[0], A.equal.recent_4[0], A.equal.recent_6[0]] },
    { name: `Two-point CV (${fmt(A.equal.cv[0])} m)`, labels: [`2 positions: ${fmt(A.equal.recent_2[0])} m`, `4 positions: ${fmt(A.equal.recent_4[0])} m`, `6 positions: ${fmt(A.equal.recent_6[0])} m`], values: [A.equal.cv[0], A.equal.cv[0], A.equal.cv[0]] }],
    chartBase({ x: 0.5, y: 2.1, w: 5.9, h: 3.55, chartColors: [TEAL, SLATE], lineSize: 3, lineDataSymbol: "circle", lineDataSymbolSize: 11, showValue: false,
      valAxisMinVal: 28, valAxisMaxVal: 46, valAxisMajorUnit: 6, valAxisLabelFormatCode: "0", showLegend: true, legendPos: "b", showTitle: false, catAxisLabelFontSize: 13 }));
  card(s, 0.6, 5.8, 5.8, 1.0, { fill: "DDF1F1" });
  txt(s, "Six vs two positions: 1.46 m lower ADE (95% interval 1.06–1.83). Six still trails CV by 7.37 m.", 0.8, 5.9, 5.4, 0.85, { fontSize: 13.5 });

  head(s, "At a budget of six: error versus recent (m)", 6.9, 1.75, 5.8, NAVY);
  const cats = ["Dallas/Fort Worth", "Miami", "Seattle–Tacoma"]; const ks = ["KDFW", "KMIA", "KSEA"];
  const dl = (key) => ks.map((k) => Number((arms[k][key][0] - arms[k].recent_6[0]).toFixed(2)));
  s.addChart(pres.charts.BAR, [{ name: "Spaced − recent", labels: cats, values: dl("spaced_6") }, { name: "Change-selected − recent", labels: cats, values: dl("change_6") }],
    chartBase({ x: 6.8, y: 2.1, w: 5.95, h: 3.55, barDir: "col", barGrouping: "clustered", chartColors: [VIOLET, AMBER], showValue: false,
      valAxisMinVal: -1, valAxisMaxVal: 1, valAxisMajorUnit: 0.5, valAxisLabelFormatCode: "0.0;−0.0", showLegend: true, legendPos: "b", showTitle: false, catAxisLabelFontSize: 13, catAxisLabelPos: "low", barGapWidthPct: 60 }));
  const gap = ks.map((k) => arms[k].recent_6[0] - arms[k].cv[0]);
  card(s, 6.9, 5.8, 5.83, 1.0, { fill: MIST });
  txt(s, [{ text: "Below zero = lower error than recent. ", options: { bold: true } }, { text: `Differences between methods are small; CV is far lower at every airport.` }], 7.1, 5.88, 5.45, 0.9, { fontSize: 12.5 });
}




{
  const A = N.airports3; const n = A.n;
  const s = content("A12 · History ablation, fresh dates", "Three U.S. airport history ablation: all arms, ADE / FDE in metres",
    "Source: amelia_history_ablation_v1 (evaluation/results.json). Three-seed averages; equal-airport column weights airports equally.");
  const f = (k, key) => `${fmt(A.arms[k][key][0])} / ${fmt(A.arms[k][key][1])}`; const e = (key) => `${fmt(A.equal[key][0])} / ${fmt(A.equal[key][1])}`;
  const rows = [["Forecast", `Dallas/Fort Worth (${n.KDFW.toLocaleString("en-US")})`, `Miami (${n.KMIA.toLocaleString("en-US")})`, `Seattle–Tacoma (${n.KSEA.toLocaleString("en-US")})`, "Equal-airport mean"]];
  [["Two-point CV", "cv"], ["Recent, six positions", "recent_6"], ["Spaced, six positions", "spaced_6"], ["Change-selected, six positions", "change_6"], ["Recent, four positions", "recent_4"], ["Recent, two positions", "recent_2"]].forEach(([nm, key]) => rows.push([nm, f("KDFW", key), f("KMIA", key), f("KSEA", key), e(key)]));
  table(s, rows, 0.6, 1.8, 12.13, [3.3, 2.3, 2.1, 2.3, 2.13], { size: 12.5, rowH: 0.46, hl: [1] });
  bullets(s, [
    "Six vs two recent positions: 1.46 m lower ADE (paired 95% interval 1.06–1.83 m lower); each increase in budget helped at every airport on both metrics.",
    "Fixed six: spaced minus recent ADE +0.10 m (−0.22 to +0.43 m); change-selected minus recent +0.30 m (+0.05 to +0.55 m). Spaced had 0.25 m lower equal-airport FDE; its interval spans zero.",
  ], 0.6, 5.25, 12.13, 1.6, { size: 14, gap: 8 });
}


// A10
{
  const D = N.direct;
  const s = content("A13 · Direct regression", "Matched direct residual regression versus flow matching",
    "Source: amelia_direct_residual_v1.");
  const rows = [["Airport", "Windows", "Two-point CV", "Direct regression", "Flow matching, six recent"]];
  [["Dallas/Fort Worth", "KDFW"], ["Miami", "KMIA"], ["Seattle–Tacoma", "KSEA"]].forEach(([nm, k]) => rows.push([nm, N.airports3.n[k].toLocaleString("en-US"), ...["cv", "direct", "flow_matching"].map((a) => `${fmt(D.airports[k][a][0])} / ${fmt(D.airports[k][a][1])}`)]));
  rows.push(["Equal-airport mean", "4,840", ...["cv", "direct", "flow_matching"].map((a) => `${fmt(D.equal[a][0])} / ${fmt(D.equal[a][1])}`)]);
  table(s, rows, 0.6, 1.8, 12.13, [3.0, 1.4, 2.5, 2.6, 2.63], { size: 13, rowH: 0.5, hl: [4] });
  bullets(s, [
    "Direct regression lowered ADE by 2.49 m versus flow matching (interval 1.37 to 3.47 m) and exceeded CV by 4.88 m.",
    "At the same checkpoint steps as flow matching, direct regression scored 38.57 / 81.97 m.",
  ], 0.6, 4.6, 12.13, 2.2, { size: 14, gap: 8 });
}


// A12
{
  const s = content("A14 · Transfer, adaptation and motion rule", "Whole-airport transfer, local adaptation and a motion-based routing rule",
    "Sources: amelia_zero_shot_v1, amelia_target_adaptation_v1, amelia_target_only_v1, amelia_motion_gate_v1 and _replication_v1.");
  head(s, "Transfer and adaptation (4,358 windows)", 0.6, 1.75, 6, NAVY);
  table(s, [["Forecast", "ADE / FDE (m)"], ["Two-point CV", "36.30 / 77.11"], ["Zero-shot flow matching", "43.72 / 95.35"], ["Adapted, 8 labelled windows", "44.11 / 94.69"], ["Adapted, 32 windows", "40.18 / 85.64"], ["Adapted, 64 windows", "40.20 / 85.40"],
    ["Adapted, one labelled day", "39.39 / 84.15"], ["Target-only from scratch, one day", "50.00 / 86.72"]], 0.6, 2.15, 6.0, [3.7, 2.3], { size: 12, rowH: 0.4, hl: [1] });
  head(s, "Motion rule (flow only when manoeuvring)", 6.95, 1.75, 5.8, NAVY);
  table(s, [["ADE (m)", "Original 4,358", "Replication 9,257"], ["Two-point CV", "36.30", "33.491"], ["Always adapted flow", "39.39", "36.436"], ["Motion rule", "36.09", "33.266"]], 6.95, 2.15, 5.78, [2.5, 1.6, 1.68], { size: 12, rowH: 0.4 });
  bullets(s, [
    "Rule: flow if observed acceleration ≥ 0.40 m/s² or heading change ≥ 20° (both speeds ≥ 2 m/s); thresholds chosen on validation only.",
    "Replication: 22 new days, same airports; paired ADE interval vs CV −0.525 to −0.005 m; Miami worsened. Original: 696 of 4,358 windows routed to flow; interval includes zero.",
  ], 6.95, 3.95, 5.78, 2.8, { size: 12, gap: 4 });
  txt(s, "Pretraining lowered ADE at every label budget; CV led at every airport and horizon.", 0.6, 5.5, 6.0, 0.6, { fontSize: 12.5, color: SLATE });
}


// =====================================================================
// 11. JFK terminal 3D (fresh-date replication)
// =====================================================================
{
  const Hy = N.hybrid; const F = Hy.metrics;
  const s = content("A15 · JFK terminal 3D · summary", "In the terminal area, the best altitude forecast depended on flight phase",
    "Source: saved JFK terminal results. ADE = mean error over +5 to +30 s; the +30 s figure is the endpoint error.");
  txt(s, "Same residual flow model, now forecasting east, north and altitude.", 0.6, 1.75, 4.1, 0.85, { fontSize: 13.5 });
  const chip = (x, y, w, t, col, fc) => { s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: 0.4, rectRadius: 0.06, fill: { color: col }, line: { color: col, width: 0.5 }, objectName: "Chip" }); txt(s, t, x, y, w, 0.4, { fontSize: 12, bold: true, color: fc || WHITE, align: "center", valign: "middle" }); };
  txt(s, "Full flow", 0.6, 2.75, 1.2, 0.3, { fontSize: 12.5, bold: true, color: NAVY });
  chip(1.75, 2.7, 0.9, "East", TEAL); chip(2.7, 2.7, 0.9, "North", TEAL); chip(3.65, 2.7, 1.0, "Altitude", TEAL);
  txt(s, "Hybrid", 0.6, 3.3, 1.2, 0.3, { fontSize: 12.5, bold: true, color: CORAL });
  chip(1.75, 3.25, 0.9, "East", TEAL); chip(2.7, 3.25, 0.9, "North", TEAL); chip(3.65, 3.25, 1.0, "Altitude", SLATE);
  txt(s, "Same east–north flow forecast; altitude from a six-observation constant-rate fit.", 1.75, 3.72, 2.95, 0.5, { fontSize: 10.5, color: SLATE });
  card(s, 0.6, 4.3, 4.1, 1.2, { fill: "DDF1F1" });
  txt(s, "Rule chosen on the original validation flights, before the fresh test: arrivals use the constant-rate altitude, departures keep flow altitude. It needs the flight phase to be known.", 0.78, 4.38, 3.75, 1.05, { fontSize: 12 });
  card(s, 0.6, 5.6, 4.1, 1.2, { fill: MIST });
  txt(s, `Fresh test: ${Hy.n.fresh.arr} arrivals, ${Hy.n.fresh.dep} departures, four unused JFK dates, flow checkpoint frozen, flight IDs disjoint. Exploratory extra: a dedicated horizontal model (backup).`, 0.78, 5.68, 3.75, 1.05, { fontSize: 12 });
  head(s, "Vertical ADE (m)", 4.95, 1.75, 3.8, NAVY);
  const cats = ["Arrivals", "Departures"];
  s.addChart(pres.charts.BAR, [{ name: "Full flow", labels: cats, values: [F.fresh_arr.full_flow.vertical[0], F.fresh_dep.full_flow.vertical[0]] }, { name: "Hybrid", labels: cats, values: [F.fresh_arr.hybrid.vertical[0], F.fresh_dep.hybrid.vertical[0]] }],
    chartBase({ x: 4.85, y: 2.05, w: 3.95, h: 3.25, barDir: "col", barGrouping: "clustered", chartColors: [NAVY, CORAL], showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "outEnd", dataLabelFontSize: 13, dataLabelFontBold: true,
      showLegend: true, legendPos: "b", showTitle: false, valAxisMinVal: 0, valAxisMaxVal: 50, valAxisMajorUnit: 10, valAxisLabelFormatCode: "0", catAxisLabelFontSize: 13, barGapWidthPct: 50 }));
  head(s, "3D ADE change: hybrid − full flow (m)", 8.95, 1.75, 3.8, NAVY);
  s.addChart(pres.charts.BAR, [{ name: "Hybrid minus full flow", labels: cats, values: [Hy.paired.arr.hyb_vs_flow.three_d[0], Hy.paired.dep.hyb_vs_flow.three_d[0]].map((v) => Number(v.toFixed(2))) }],
    chartBase({ x: 8.85, y: 2.05, w: 3.9, h: 3.25, barDir: "col", chartColors: [TEAL, CORAL], showValue: true, dataLabelFormatCode: "+0.00;−0.00", dataLabelPosition: "outEnd", dataLabelFontSize: 14, dataLabelFontBold: true,
      showLegend: false, showTitle: false, valAxisMinVal: -4, valAxisMaxVal: 8, valAxisMajorUnit: 4, valAxisLabelFormatCode: "0;−0", catAxisLabelFontSize: 13, catAxisLabelPos: "low", barGapWidthPct: 60 }));
  card(s, 4.95, 5.45, 3.8, 1.35, { fill: "DDF1F1" });
  txt(s, [{ text: "Arrivals: ", options: { bold: true, color: TEAL } }, { text: `3D ADE ${fmt(F.fresh_arr.full_flow.three_d[0])} → ${fmt(F.fresh_arr.hybrid.three_d[0])} m, better on all four dates.` }], 5.12, 5.55, 3.5, 1.2, { fontSize: 13 });
  card(s, 8.95, 5.45, 3.78, 1.35, { fill: "FBE9E5", line: "FBE9E5" });
  txt(s, [{ text: "Departures: ", options: { bold: true, color: CORAL } }, { text: `3D ADE ${fmt(F.fresh_dep.full_flow.three_d[0])} → ${fmt(F.fresh_dep.hybrid.three_d[0])} m, worse on all four dates; ${fmt(Hy.by_horizon.dep["30"])} m worse at +30 s.` }], 9.12, 5.55, 3.45, 1.2, { fontSize: 13 });
}


// =====================================================================
// A18 · matched six-of-twelve terminal history
// A16 · architecture benchmark table
{
  const c = BQ.bench.cells; const p = BQ.bench.paired;
  const s = content("A16 · Architecture benchmark · original and later flights", "Architecture and target: every learned model beat constant velocity; departures favoured the compact residual model",
    "Mean 3D error over six forecast times / error at +30 s, metres; three seeds averaged; paired flight bootstrap. 24,466 vs 34,275 parameters; previously inspected flights; one airport.");
  const cols = [["original:arr", "Original arrivals (58)"], ["original:dep", "Original departures (61)"], ["later:arr", "Later arrivals (77)"], ["later:dep", "Later departures (85)"]];
  const rows = [["Forecast", ...cols.map((x) => x[1])]];
  [["Two-point constant velocity", "constant_velocity"], ["Compact, residual", "compact_residual"], ["Compact, direct", "compact_direct"], ["Block-causal Transformer, residual", "transformer_residual"], ["Block-causal Transformer, direct", "transformer_direct"]]
    .forEach(([nm, a]) => rows.push([nm, ...cols.map(([k]) => `${fk(c[`${k}:${a}`][0])} / ${fk(c[`${k}:${a}`][1])}`)]));
  table(s, rows, 0.6, 1.8, 12.13, [3.7, 2.1, 2.2, 2.0, 2.13], { size: 12, rowH: 0.46, hl: [2, 4] });
  const m = (k) => p[k].transformer_residual_minus_compact_residual;
  bullets(s, [`Later departures: compact residual ${fmt(m("later:dep")[0])} m lower than the residual Transformer (95% interval ${fmt(m("later:dep")[1][0])} to ${fmt(m("later:dep")[1][1])}); original departures ${fmt(m("original:dep")[0])} m lower (${fmt(m("original:dep")[1][0])} to ${fmt(m("original:dep")[1][1])}).`,
    `Later arrivals: residual Transformer ${fmt(-m("later:arr")[0])} m lower, interval ${fmt(-m("later:arr")[1][0])} lower to ${fmt(m("later:arr")[1][1])} higher, spans zero. Both direct-target contrasts on the later cohort also span zero.`,
    "Every learned-minus-constant-velocity interval excludes zero."], 0.6, 4.7, 12.13, 2.0, { size: 13, gap: 7 });
}

// A17 · altitude, seeds, best-of-20
{
  const v = BQ.bench.vert; const e = BQ.bench.ens; const sd = BQ.bench.sd;
  const s = content("A17 · Architecture benchmark · altitude, seeds and best-of-twenty", "The ranking depends on the metric: altitude, seed spread and best-of-twenty can favour other models",
    "Later flights; metres. Vertical: mean absolute altitude error. Energy score compares all 20 draws with the observed path (lower is better). Best-of-twenty uses the observed future, so it is a diagnostic, not a forecast.");
  const names = [["Compact, residual", "compact_residual"], ["Compact, direct", "compact_direct"], ["Transformer, residual", "transformer_residual"], ["Transformer, direct", "transformer_direct"]];
  head(s, "Altitude error (m)", 0.6, 1.72, 4.6, NAVY);
  table(s, [["Forecast", "Arrivals", "Departures"], ["Constant velocity", fmt(v["later:arr:constant_velocity"]), fmt(v["later:dep:constant_velocity"])], ...names.map(([nm, a]) => [nm, fmt(v[`later:arr:${a}`]), fmt(v[`later:dep:${a}`])])], 0.6, 2.08, 4.6, [2.2, 1.2, 1.2], { size: 11.5, rowH: 0.42 });
  head(s, "Best-of-twenty mean / endpoint / energy score", 5.5, 1.72, 7.2, NAVY);
  const f1 = (a) => a.map((x) => fmt(x)).join(" / ");
  table(s, [["Learned model", "Later arrivals", "Later departures"], ...names.map(([nm, a]) => [nm, f1(e["later:arr"][a]), f1(e["later:dep"][a])])], 5.5, 2.08, 7.23, [2.1, 2.55, 2.58], { size: 11, rowH: 0.42 });
  bullets(s, [`Seed spread, later departures (SD of 3D mean error across three seeds): compact residual ${fmt(sd["later:dep:compact_residual"])} m, Transformer residual ${fmt(sd["later:dep:transformer_residual"])} m.`,
    "Best-of-twenty picks the draw closest to the observed future; the best mean-error path and the best endpoint can be different draws.",
    "On later departures the compact residual model had the lowest mean error, best-of-twenty mean error and energy score."], 0.6, 4.7, 12.13, 2.0, { size: 12.5, gap: 6 });
}


{
  const s = content("A18 · JFK terminal history selection", "Recent history led in three-dimensional average error",
    "Same terminal flights as A15. One training seed. All learned methods keep six of twelve positions. Mean errors cover +5 to +30 seconds. Metres.");
  const meths = [["Constant velocity", "cv"], ["Recent", "recent"], ["Spaced", "spaced"], ["Change-selected", "change_selected"], ["Uniform random", "random"], ["Motion-weighted", "motion_random"]];
  const grp = (lab) => [{ text: lab, options: { bold: true, fill: { color: "DDF1F1" } } }, ...Array(4).fill(0).map(() => ({ text: "", options: { fill: { color: "DDF1F1" } } }))];
  const build = (c) => {
    const rows = [["Method", "Horizontal mean", "Vertical mean", "3D mean", "3D at 30 s"]];
    [["arrival_proxy", "Arrivals"], ["departure_proxy", "Departures"]].forEach(([k, nm]) => {
      const phase = TERMINAL_HISTORY.cohorts[c].aggregate[k];
      rows.push(grp(`${nm} (${phase.n_windows})`));
      meths.forEach(([lab, key]) => { const m = phase.errors_m[key]; rows.push([lab, fmt(m.horizontal.ade), fmt(m.vertical.ade), fmt(m.three_d.ade), fmt(m.three_d.fde)]); });
    });
    return rows;
  };
  head(s, "Original test (May 29 – June 2)", 0.6, 1.37, 6, NAVY); head(s, "Fresh test (June 4–10, four source dates)", 6.85, 1.37, 6, NAVY);
  table(s, build("original"), 0.6, 1.72, 5.95, [1.95, 0.95, 0.9, 1.0, 1.15], { size: 10.5, rowH: 0.31 });
  table(s, build("fresh"), 6.8, 1.72, 5.93, [1.95, 0.95, 0.9, 1.0, 1.13], { size: 10.5, rowH: 0.31 });
  txt(s, "Later flights: motion weighting raised arrival mean error by 18.6 m versus uniform selection. Recent led on mean error; spaced had the lowest arrival error at 30 seconds.", 0.6, 6.59, 12.13, 0.32, { fontSize: 11.5 });
}


// A10 (JFK terminal 3D: per date and horizon)
{
  const Hy = N.hybrid; const P = Hy.paired;
  const s = content("A19 · JFK terminal 3D", "Fresh dates and horizons: where the hybrid helps and where it hurts",
    "Source: saved JFK terminal results. Metres. Intervals: paired flight bootstrap, 95%.");
  const dates = Object.keys(Hy.by_date.arr);
  head(s, "3D ADE, hybrid minus full flow (m), by source date", 0.6, 1.75, 6.4, NAVY);
  s.addChart(pres.charts.BAR, [{ name: "Arrivals", labels: dates.map((d) => d.slice(5)), values: dates.map((d) => Number(Hy.by_date.arr[d].hyb_minus_flow.toFixed(2))) }, { name: "Departures", labels: dates.map((d) => d.slice(5)), values: dates.map((d) => Number(Hy.by_date.dep[d].hyb_minus_flow.toFixed(2))) }],
    chartBase({ x: 0.5, y: 2.05, w: 6.5, h: 3.9, barDir: "col", barGrouping: "clustered", chartColors: [TEAL, CORAL], showValue: true, dataLabelFormatCode: "+0.00;−0.00", dataLabelPosition: "outEnd", dataLabelFontSize: 12, dataLabelFontBold: true,
      showLegend: true, legendPos: "b", showTitle: false, valAxisMinVal: -6, valAxisMaxVal: 15, valAxisMajorUnit: 3, valAxisLabelFormatCode: "0;−0", catAxisLabelFontSize: 13, catAxisLabelPos: "low", barGapWidthPct: 50 }));
  const sg = (v) => (v >= 0 ? "+" : "") + fmt(v);
  head(s, "Hybrid minus full flow, fresh test", 7.3, 1.75, 5.4, NAVY);
  table(s, [["", "Arrivals", "Departures"],
    ["Vertical ADE", `${sg(P.arr.hyb_vs_flow.vertical[0])} (${sg(P.arr.hyb_vs_flow.vertical[1][0])}, ${sg(P.arr.hyb_vs_flow.vertical[1][1])})`, `${sg(P.dep.hyb_vs_flow.vertical[0])} (${sg(P.dep.hyb_vs_flow.vertical[1][0])}, ${sg(P.dep.hyb_vs_flow.vertical[1][1])})`],
    ["3D ADE", `${sg(P.arr.hyb_vs_flow.three_d[0])} (${sg(P.arr.hyb_vs_flow.three_d[1][0])}, ${sg(P.arr.hyb_vs_flow.three_d[1][1])})`, `${sg(P.dep.hyb_vs_flow.three_d[0])} (${sg(P.dep.hyb_vs_flow.three_d[1][0])}, ${sg(P.dep.hyb_vs_flow.three_d[1][1])})`],
    ["3D error at +5 s", sg(Hy.by_horizon.arr["5"]), sg(Hy.by_horizon.dep["5"])], ["3D error at +15 s", sg(Hy.by_horizon.arr["15"]), sg(Hy.by_horizon.dep["15"])], ["3D error at +30 s", sg(Hy.by_horizon.arr["30"]), sg(Hy.by_horizon.dep["30"])]],
    7.3, 2.15, 5.43, [1.7, 1.86, 1.87], { size: 11.5, rowH: 0.48 });
  txt(s, "The departure penalty is effectively zero at +5 s and grows with horizon; the arrival gain holds at all three horizons shown.", 7.3, 5.2, 5.43, 0.9, { fontSize: 12.5 });
}


// A12 (JFK terminal 3D: rule and exploratory dedicated model)
{
  const Hy = N.hybrid; const V = Hy.validation; const F = Hy.metrics; const P = Hy.paired;
  const s = content("A20 · JFK terminal 3D", "The validation-selected rule and the exploratory dedicated horizontal model",
    "Source: saved JFK terminal results. Metres.");
  head(s, "Original validation, vertical ADE (m)", 0.6, 1.75, 6, NAVY);
  table(s, [["Phase", "Two-point CV", "Smoothed CV", "Full flow", "Selected"], ["Arrivals", fmt(V.arrival_proxy.cv), fmt(V.arrival_proxy.cv_z_fit), fmt(V.arrival_proxy.full_flow), "Smoothed CV"], ["Departures", fmt(V.departure_proxy.cv), fmt(V.departure_proxy.cv_z_fit), fmt(V.departure_proxy.full_flow), "Flow"]],
    0.6, 2.15, 6.0, [1.3, 1.2, 1.2, 1.1, 1.2], { size: 12, rowH: 0.45 });
  bullets(s, [
    `Selected before the fresh test; it needs the flight phase at inference (here from the origin or destination and a pre-cutoff motion screen).`,
    `Fresh 3D ADE under the rule: ${fmt(F.fresh_arr.hybrid.three_d[0])} m for arrivals and ${fmt(F.fresh_dep.full_flow.three_d[0])} m for departures.`,
  ], 0.6, 3.75, 6.0, 3.0, { size: 14, gap: 8 });
  card(s, 6.95, 1.75, 5.78, 3.9, { fill: "FBF1DC", line: "FBF1DC" });
  head(s, "Exploratory, not part of the fresh replication", 7.2, 1.88, 5.3, "9A6700");
  bullets(s, [
    `A dedicated model with 12 horizontal outputs, same 1,500 steps and original validation split, with smoothed-CV altitude.`,
    `Fresh arrivals: 3D ADE ${fmt(F.fresh_arr.dedicated_horizontal_hybrid.three_d[0])} m versus ${fmt(F.fresh_arr.hybrid.three_d[0])} m for the fixed hybrid (${fmt(-P.arr.ded_vs_hyb.three_d[0])} m lower; 95% interval ${fmt(-P.arr.ded_vs_hyb.three_d[1][1])}–${fmt(-P.arr.ded_vs_hyb.three_d[1][0])} m), better on three of four dates.`,
  ], 7.2, 2.35, 5.3, 4.3, { size: 14, gap: 8 });
}


// =====================================================================
// A21 · altitude-history ablation (original 119 flights)
// =====================================================================
{
  const A = TN.altitude; const ar = A.arrival_proxy; const dp = A.departure_proxy;
  const s = content("A21 · JFK terminal 3D · altitude history", "Does the network need altitude history? An ablation on the original 119 flights",
    "Metres; ADE over +5 to +30 s. Original test flights only (58 arrivals, 61 departures), one training seed. Intervals: paired flight bootstrap, 95%.");
  const rows = [["Forecast", `Arrivals (${ar.n}): vertical ADE`, "Arrivals: 3D ADE", `Departures (${dp.n}): vertical ADE`, "Departures: 3D ADE"]];
  [["Two-point CV", "cv"], ["CV with smoothed altitude rate", "cv_z_fit"], ["Flow, last altitude only", "last_altitude_only"], ["Flow, altitude rate via CV only", "cv_altitude_only"], ["Flow, full altitude history", "full"]]
    .forEach(([nm, k]) => rows.push([nm, fmt(ar[k].vertical[0]), fmt(ar[k].three_d[0]), fmt(dp[k].vertical[0]), fmt(dp[k].three_d[0])]));
  table(s, rows, 0.6, 1.8, 12.13, [3.9, 2.0, 2.0, 2.2, 2.03], { size: 12, rowH: 0.46, hl: [5] });
  const gain = (v) => `${fmt(-v[0])} m (${fmt(-v[1][1])} to ${fmt(-v[1][0])} m)`;
  bullets(s, [
    `Arrivals: full altitude history lowers 3D ADE by ${gain(ar.full_vs_last.three_d)} versus last altitude only, and by ${gain(ar.full_vs_cvalt.three_d)} versus altitude rate via CV only. That second gap comes from the horizontal forecast: vertical ADE changes by ${sgm(ar.full_vs_cvalt.vertical[0])} m (${fmt(ar.full_vs_cvalt.vertical[1][0])} to ${sgm(ar.full_vs_cvalt.vertical[1][1])} m).`,
    `Departures: full history lowers 3D ADE by ${gain(dp.full_vs_last.three_d)} versus last altitude only. Once CV supplies the altitude rate the gain is ${gain(dp.full_vs_cvalt.three_d)}, which spans zero.`,
  ], 0.6, 4.75, 12.13, 2.1, { size: 14, gap: 8 });
}

// =====================================================================
// A22 · mean paths versus draws: flag audit and the hard cutoff cap
// =====================================================================
{
  const Sg = TN.smooth;
  const s = content("A22 · JFK terminal departures · smoothing", "Mean paths and individual draws answer different questions",
    "Source: JFK cutoff-smoothness study. Metres; 3D ADE over +5 to +30 s. Flags: speed, vertical rate, acceleration or cutoff jump (definitions on A31).");
  const mk = (c) => { const rows = [["Forecast", "Mean paths flagged, %", "Draws flagged, %", "Mean-path ADE", "Draw ADE"]];
    [["Raw flow", "raw"], ["Previous smoother", "prior"], ["Hard cutoff cap", "constrained"], ["Mean-preserving", "mean_preserving"]].forEach(([nm, k]) => { const m = Sg[c].m[k]; rows.push([nm, pc(m.point_flags, 1), pc(m.draw_flags, 1), fmt(m.ade), fmt(m.draw_ade)]); });
    return rows; };
  head(s, `Later departures (${Sg.fresh.n}, four June dates)`, 0.6, 1.75, 6.0, NAVY); head(s, `Original departures (${Sg.original.n})`, 6.85, 1.75, 6.0, NAVY);
  table(s, mk("fresh"), 0.6, 2.15, 5.95, [1.75, 1.1, 1.0, 1.05, 1.05], { size: 11, rowH: 0.42, hl: [4] }); table(s, mk("original"), 6.8, 2.15, 5.93, [1.75, 1.1, 1.0, 1.05, 1.03], { size: 11, rowH: 0.42, hl: [4] });
  const cf = Sg.fresh.cap_vs_raw_ade; const co = Sg.original.cap_vs_raw_ade; const mp = Sg.fresh.mp_vs_raw_draw_ade;
  bullets(s, [
    `Hard cutoff cap (validation chose strength ${fmt(Sg.selected.strength, 0)} and a ${fmt(Sg.selected.cap, 1)} m/s cap): mean-path ADE rose ${fmt(cf[0])} m on later departures (${sgm(cf[1][0])} to ${sgm(cf[1][1])} m) and ${fmt(co[0])} m on the original ones (${sgm(co[1][0])} to ${sgm(co[1][1])} m). It removes cutoff flags but fails the held-out ADE criterion.`,
    `Mean-preserving smoothing (strength ${fmt(Sg.selected.spread_strength, 0)}): mean paths, their flags and every +30 s position are unchanged. Later draw flags fell ${pc(Sg.fresh.m.raw.draw_flags, 1)}% → ${pc(Sg.fresh.m.mean_preserving.draw_flags, 1)}% and individual-draw ADE fell ${fmt(-mp[0])} m (${fmt(-mp[1][1])} to ${fmt(-mp[1][0])} m).`,
  ], 0.6, 4.55, 12.13, 2.3, { size: 14, gap: 8 });
}

// =====================================================================
// A23 · the first calibration check (104 departures)
// =====================================================================
{
  const C = TN.calib; const r = C.m.raw; const m = C.m.smoothed;
  const s = content("A23 · JFK terminal departures · calibration check", "On 104 new departures, the smoother made the intervals worse",
    "Source: JFK calibration audit. 104 scoreable departures from six unused June 2022 source dates, flight IDs disjoint from every earlier cohort.");
  const rows = [["Metric (+10 to +25 s unless stated)", "Raw flow", "Smoothing"],
    ["Primary coverage gap (pp)", pc(r.gap), pc(m.gap)], ["Coverage gap, all six horizons (pp)", pc(r.gap_all), pc(m.gap_all)], ["Widest interval coverage (target 90.48%)", pc(r.widest) + "%", pc(m.widest) + "%"],
    ["Mean width of that interval (m)", fmt(r.width), fmt(m.width)], ["Mean coordinate CRPS (m)", fmt(r.crps), fmt(m.crps)], ["Mean 3D energy score (m)", fmt(r.energy3d), fmt(m.energy3d)], ["Joint path energy ÷ √6 (m)", fmt(r.energy), fmt(m.energy)]];
  table(s, rows, 0.6, 1.8, 7.3, [4.1, 1.6, 1.6], { size: 12, rowH: 0.42 });
  card(s, 8.2, 1.8, 4.53, 2.6, { fill: "FBE9E5", line: "FBE9E5" });
  stat(s, 8.45, 1.9, 4.1, `${sgp(m.gap - r.gap)} pp`, `primary gap, smoothed minus raw. Source-date interval ${cip(C.date_ci)}; flight interval ${cip(C.flight_ci)}.`, CORAL, { bigSize: 36, size: 12.5, h: 1.6 });
  bullets(s, [
    `The gap worsened on all ${C.by_date_worse} new source dates. Only six dates were available, so the date interval is descriptive.`,
    "At +5 s every smoothed draw sits at one point, so smoothed interval widths are zero. All +30 s results are identical, and the mean path is preserved.",
  ], 0.6, 5.6, 12.13, 1.3, { size: 14, gap: 8 });
}

// =====================================================================
// A24 · first correction (blend family) at JFK, 91 departures
// =====================================================================
{
  const R = TN.recal91; const m = R.m; const c = R.ci;
  const s = content("A24 · JFK terminal departures · first correction", "The looser blend improved on raw flow; the stricter one kept flags but lost coverage",
    "Fitted on 65 validation departures; tested on 91 departures from six unused dates. Intervals: paired source-date bootstrap.");
  recTable(s, 0.6, 1.8, 8.2, [["Raw flow", m.raw], ["Smoothing alone", m.smoothed], ["Stricter: half of the flag reduction", m.half_benefit], ["Looser: at least 5 points fewer flags", m.five_point_benefit]], { first: 3.4, size: 12, rowH: 0.5, hl: [4] });
  bullets(s, [
    `Stricter setting: kept ${pc(R.retained.half_benefit, 1)}% of smoothing’s flag reduction, but its coverage gap stayed ${sgp(m.half_benefit.gap - m.raw.gap)} points above raw (interval ${cip(c.half_benefit.raw.coverage_gap_primary)}).`,
    `Looser setting: coverage gap ${sgp(m.five_point_benefit.gap - m.raw.gap)} points versus raw (${cip(c.five_point_benefit.raw.coverage_gap_primary)}) and flags ${sgp(m.five_point_benefit.flags - m.raw.flags)} points (${cip(c.five_point_benefit.raw.combined_draw_flag_rate)}); it kept ${pc(R.retained.five_point_benefit, 1)}% of smoothing’s flag reduction.`,
  ], 0.6, 4.6, 12.13, 2.3, { size: 14, gap: 8 });
  card(s, 9.05, 1.8, 3.68, 2.2, { fill: MIST });
  txt(s, "A blend of raw and smoothed draw deviations, with separate horizontal and vertical spread scales, full strength through +20 s, half at +25 s, and every +30 s position kept.", 9.25, 1.9, 3.3, 2.05, { fontSize: 12 });
}

// =====================================================================
// A25 · frozen JFK blend corrections on Heathrow and Schiphol
// =====================================================================
{
  const T_ = TN.transfer; const H = T_.EGLL; const S = T_.EHAM;
  const s = content("A25 · Earlier European blend corrections · frozen JFK transfer", "Frozen JFK settings lowered flags at Heathrow and Schiphol but not coverage error",
    "Source: JFK-to-Europe transfer study. 320 Heathrow and 130 Schiphol departures on the six June–July 2022 source dates used for the JFK correction test; no local fitting.");
  const items = (b) => [["Raw flow", b.m.raw], ["Smoothing alone", b.m.smoothed], ["Half-benefit setting", b.m.half_benefit], ["Five-point setting", b.m.five_point_benefit]];
  head(s, `Heathrow (${H.n})`, 0.6, 1.75, 6, NAVY); head(s, `Schiphol (${S.n})`, 6.85, 1.75, 6, NAVY);
  recTable(s, 0.6, 2.15, 5.95, items(H), { first: 2.1, size: 11, rowH: 0.42 }); recTable(s, 6.8, 2.15, 5.93, items(S), { first: 2.1, size: 11, rowH: 0.42 });
  bullets(s, [
    "Both settings improved coverage relative to smoothing alone, but neither matched raw marginal coverage at either airport.",
    `Both lowered flags relative to raw on all six source dates at each airport. The half-benefit setting kept ${pc(H.retained.half_benefit, 1)}% (Heathrow) and ${pc(S.retained.half_benefit, 1)}% (Schiphol) of smoothing’s flag reduction.`,
  ], 0.6, 4.65, 12.13, 2.2, { size: 14, gap: 8 });
}

// =====================================================================
// A26 · local fit of the same blend family
// =====================================================================
{
  const L = TN.local; const H = L.EGLL; const S = L.EHAM;
  const s = content("A26 · Earlier European blend corrections · local fit", "Fitting the blend locally still left larger coverage gaps than raw flow",
    "Fitted on four July dates, tested on six later dates (265 and 92 departures). Frozen JFK rows are the A25 settings.");
  const items = (b) => [["Raw flow", b.m.raw], ["Smoothing alone", b.m.smoothed], ["Frozen JFK half-benefit", b.m.jfk_half_benefit], ["Frozen JFK five-point", b.m.jfk_five_point_benefit], ["Local half-benefit", b.m.half_benefit], ["Local five-point", b.m.five_point_benefit]];
  head(s, `Heathrow (${H.n})`, 0.6, 1.75, 6, NAVY); head(s, `Schiphol (${S.n})`, 6.85, 1.75, 6, NAVY);
  recTable(s, 0.6, 2.15, 5.95, items(H), { first: 2.1, size: 10.5, rowH: 0.36 }); recTable(s, 6.8, 2.15, 5.93, items(S), { first: 2.1, size: 10.5, rowH: 0.36 });
  const dg = (b, k) => b.m[k].gap - b.m.raw.gap; const df = (b, k) => b.m[k].flags - b.m.raw.flags;
  bullets(s, [
    `Local half-benefit at Heathrow: flags ${sgp(df(H, "half_benefit"))} points (${pc(H.retained.half_benefit, 1)}% of smoothing’s reduction), coverage gap ${sgp(dg(H, "half_benefit"))} points (${cip(H.ci.half_benefit.raw.coverage_gap_primary)}). Local five-point at Schiphol: flags ${sgp(df(S, "five_point_benefit"))} points, short of the five-point target; gap ${sgp(dg(S, "five_point_benefit"))} points (${cip(S.ci.five_point_benefit.raw.coverage_gap_primary)}).`,
    "Both local corrections had a larger coverage gap than raw on each of the six dates at both airports.",
  ], 0.6, 4.95, 12.13, 1.95, { size: 14, gap: 8 });
}

// =====================================================================
// A27 · the correction in full
// =====================================================================
{
  const M = TN.math;
  const s = content("A27 · Smooth-spread correction in full", "Rank transform, shape, and why the mean and endpoints stay fixed",
    "Source: rank_scores, mode_shape and add_mode in run_jfk_recalibration_modes.py; smooth_spread in run_jfk_cutoff_smoothness.py.");
  head(s, "1 · Rank each raw draw, separately for east, north and altitude", 0.6, 1.72, 12.1, TEAL);
  s.addImage({ path: img("eqc_rank.png"), x: 0.6, y: 2.08, w: 11.4, h: 11.4 * TN.aspect["eqc_rank.png"], altText: "s sub j,a is the mean of the raw displacement at t equals 5, 10, 15, 20, 25; r sub j,a is the rank of s among the 20 draws, 0 to 19." });
  head(s, "2 · Turn the rank into a centred normal score", 0.6, 2.95, 6.5, TEAL);
  s.addImage({ path: img("eqc_z.png"), x: 0.6, y: 3.3, w: 2.2, h: 2.2 * TN.aspect["eqc_z.png"], altText: "z sub j,a equals the inverse normal distribution function of (r plus 0.5) over 20." });
  txt(s, `Ranks 0 to 19 map to scores from ${fmt(M.z_min)} to ${sgm(M.z_max)}, symmetric about zero, with root-mean-square ${fmt(M.z_rms, 3)}. A stable sort breaks ties, so each coordinate’s ranks form a permutation of 0 to 19.`, 3.3, 3.3, 9.4, 0.6, { fontSize: 12.5 });
  head(s, "3 · Add the shape (the sine arch selected in every reported experiment)", 0.6, 3.95, 12.1, TEAL);
  s.addImage({ path: img("eqc_main.png"), x: 0.6, y: 4.3, w: 6.2, h: 6.2 * TN.aspect["eqc_main.png"], altText: "x corrected equals x smoothed plus A sub a z sub j,a sine of pi t over 30." });
  txt(s, `A is a length in metres per coordinate. Shape at +5 to +30 s: ${M.shape.map((v) => fmt(v)).join(", ")}. An early-weighted shape was searched and never selected. No future label is needed at forecast time.`, 7.1, 4.25, 5.6, 0.85, { fontSize: 12 });
  head(s, "4 · Why the mean and every endpoint stay fixed", 0.6, 5.2, 12.1, TEAL);
  s.addImage({ path: img("eqc_sum.png"), x: 0.6, y: 5.55, w: 5.6, h: 5.6 * TN.aspect["eqc_sum.png"], altText: "The rank scores sum to zero, so the average corrected draw equals the average smoothed draw at every time." });
  txt(s, "The smoother already returns the raw mean path and the raw +30 s draws (checked in code to 1e-10). The score sum is zero, and sin(π·30/30) = 0, so the correction moves neither the mean nor any endpoint. Spread is added at +5 s, where the smoother collapses the draws.", 6.6, 5.5, 6.1, 1.3, { fontSize: 12 });
}

// =====================================================================
// A28 · choosing the amplitudes on validation, then freezing them
// =====================================================================
{
  const F = TN.fit;
  const s = content("A28 · Smooth-spread correction · selection and transfer", "Amplitudes were chosen on validation dates under a flag constraint, then frozen",
    "Source: Heathrow and Schiphol validation fits (jfk_recalibration_modes_v1) and the Frankfurt protocols. Validation uses four July 2022 source dates.");
  s.addImage({ path: img("eqc_sel.png"), x: 0.6, y: 1.75, w: 6.4, h: 6.4 * TN.aspect["eqc_sel.png"], altText: "A hat is the amplitude vector that minimizes the validation coverage gap subject to the validation flag rate being at most c." });
  bullets(s, [
    `Search: nine amplitudes (${F.amplitude_grid_m.join(", ")} m) for each of east, north and altitude, with a sine or an early-weighted shape: ${F.EGLL.settings.toLocaleString("en-US")} settings.`,
    "Constraint c: half of smoothing’s flag reduction (the midpoint of raw and smoothed validation flags), or raw minus five points. Ties go to lower joint path energy, then fewer flags.",
    "Validation labels are used only here. Test dates are never used to choose A.",
  ], 0.6, 2.55, 6.3, 2.5, { size: 12, gap: 5 });
  const e = F.EGLL; const h = F.EHAM; const fp = (v) => pc(v);
  table(s, [["Validation fit", "Heathrow (177)", "Schiphol (64)"],
    ["Raw: gap pp / flags %", `${fp(e.raw.coverage_gap_primary)} / ${fp(e.raw.combined_draw_flag_rate)}`, `${fp(h.raw.coverage_gap_primary)} / ${fp(h.raw.combined_draw_flag_rate)}`],
    ["Smoothing: gap / flags", `${fp(e.smoothed.coverage_gap_primary)} / ${fp(e.smoothed.combined_draw_flag_rate)}`, `${fp(h.smoothed.coverage_gap_primary)} / ${fp(h.smoothed.combined_draw_flag_rate)}`],
    ["Flag ceiling, half-benefit (%)", fp(e.ceilings.half_benefit), fp(h.ceilings.half_benefit)],
    ["Half-benefit A (E/N/Alt, m)", e.selected.half_benefit.amplitude_m.join(" / "), h.selected.half_benefit.amplitude_m.join(" / ")],
    ["Its gap / flags", `${fp(e.selected.half_benefit.coverage_gap_primary)} / ${fp(e.selected.half_benefit.combined_draw_flag_rate)}`, `${fp(h.selected.half_benefit.coverage_gap_primary)} / ${fp(h.selected.half_benefit.combined_draw_flag_rate)}`],
    ["Five-point A (E/N/Alt, m)", e.selected.five_point.amplitude_m.join(" / "), h.selected.five_point.amplitude_m.join(" / ") + " (same)"],
    ["Its gap / flags", `${fp(e.selected.five_point.coverage_gap_primary)} / ${fp(e.selected.five_point.combined_draw_flag_rate)}`, "same"]],
    7.2, 1.8, 5.53, [2.3, 1.62, 1.61], { size: 11, rowH: 0.42 });
  card(s, 0.6, 5.5, 12.13, 1.3, { fill: "DDF1F1" });
  txt(s, [{ text: "Frankfurt without retuning. ", options: { bold: true, color: TEAL } },
    { text: "Both half-benefit settings (Heathrow 25/300/25 m, Schiphol 150/150/25 m) were frozen from these fits and declared before scoring. The first Frankfurt block (122 departures) uses the same six source dates as the Heathrow and Schiphol tests but different flights. The later block (135 departures) uses six later dates, Aug 8 to 18, 2022, and shares no flight IDs with the first. Nothing at Frankfurt was fitted." }], 0.85, 5.58, 11.65, 1.2, { fontSize: 13 });
}

// =====================================================================
// A29 · smooth-spread comparisons at Heathrow and Schiphol
// =====================================================================
{
  const M = TN.modes; const H = M.EGLL; const S = M.EHAM;
  const s = content("A29 · Smooth-spread correction · Heathrow and Schiphol", "Full comparison on six unused dates: raw, smoothing, earlier corrections and smooth spread",
    "Source: smooth-spread study at Heathrow (307 departures) and Schiphol (98), six dates Jul 26 to Aug 6, 2022.");
  const items = (b) => [["Raw flow", b.m.raw], ["Smoothing alone", b.m.smoothed], ["Frozen JFK half-benefit", b.m.jfk_half_benefit], ["Frozen JFK five-point", b.m.jfk_five_point_benefit], ["Previous local half-benefit", b.m.half_benefit], ["Previous local five-point", b.m.five_point_benefit], ["Smooth spread, half-benefit", b.m.mode_half_benefit], ["Smooth spread, five-point", b.m.mode_five_point]];
  head(s, `Heathrow (${H.n})`, 0.6, 1.72, 6, NAVY); head(s, `Schiphol (${S.n}); both rules chose one setting`, 6.85, 1.72, 6, NAVY);
  recTable(s, 0.6, 2.08, 5.95, items(H), { first: 2.35, size: 10, rowH: 0.34, hl: [7] }); recTable(s, 6.8, 2.08, 5.93, items(S), { first: 2.35, size: 10, rowH: 0.34, hl: [7] });
  const ch = M.ci_vs_raw.EGLL; const cs = M.ci_vs_raw.EHAM;
  const dg = (b) => b.m.mode_half_benefit.gap - b.m.raw.gap; const df = (b) => b.m.mode_half_benefit.flags - b.m.raw.flags;
  bullets(s, [
    `Heathrow: gap ${sgp(dg(H))} points (${cip(ch.coverage_gap_primary)}), flags ${sgp(df(H))} points (${cip(ch.combined_draw_flag_rate)}); ${pc(H.retained.mode_half_benefit, 1)}% of smoothing’s flag reduction. Coverage improved on ${H.dates_gap_better} of 6 dates, flags on ${H.dates_flags_better} of 6.`,
    `Schiphol: gap ${sgp(dg(S))} points (${cip(cs.coverage_gap_primary)}), flags ${sgp(df(S))} points (${cip(cs.combined_draw_flag_rate)}), short of five points; ${pc(S.retained.mode_half_benefit, 1)}% of the reduction. Coverage improved on ${S.dates_gap_better} of 6 dates, flags on ${S.dates_flags_better} of 6.`,
  ], 0.6, 5.4, 12.13, 1.5, { size: 14, gap: 8 });
}

// =====================================================================
// A30 · Frankfurt, both blocks
// =====================================================================
{
  const F1 = TN.fra1; const F2 = TN.fra2;
  const s = content("A30 · Smooth-spread correction · Frankfurt", "Frankfurt, two blocks, both frozen settings, no Frankfurt fitting",
    "Source: Frankfurt and Frankfurt replication reports. Settings frozen from the Heathrow and Schiphol validation fits.");
  const items = (b) => [["Raw flow", b.m.raw], ["Smoothing alone", b.m.smoothed], ["Frozen Heathrow", b.m.heathrow_frozen], ["Frozen Schiphol", b.m.schiphol_frozen]];
  const o = { cols: ["gap", "gap_all", "widest", "flags", "energy"], hdr: { gap: "Gap, pp", gap_all: "All hor., pp", widest: "Widest, %", flags: "Flags, %", energy: "Energy, m" }, first: 1.6, size: 10.5, rowH: 0.4, hl: [4] };
  head(s, `First block · ${F1.n} departures · Jul 26 to Aug 6`, 0.6, 1.72, 6, NAVY); head(s, `Later block · ${F2.n} departures · Aug 8 to 18`, 6.85, 1.72, 6, NAVY);
  recTable(s, 0.6, 2.08, 5.95, items(F1), o); recTable(s, 6.8, 2.08, 5.93, items(F2), o);
  const d = (F, k, key) => F.m[k][key] - F.m.raw[key];
  const lr = F2.loo_range.schiphol_frozen;
  bullets(s, [
    `Later block, frozen Schiphol: gap ${sgp(d(F2, "schiphol_frozen", "gap"))} points (${cip(F2.ci.schiphol_frozen.raw.coverage_gap_primary)}), flags ${sgp(d(F2, "schiphol_frozen", "flags"))} points (${cip(F2.ci.schiphol_frozen.raw.combined_draw_flag_rate)}); better on all six dates. Dropping any one date, the gap fell ${fmt(-lr.gap[1] * 100)} to ${fmt(-lr.gap[0] * 100)} points and flags ${fmt(-lr.flags[1] * 100)} to ${fmt(-lr.flags[0] * 100)} points. It kept ${pc(F2.retained.schiphol_frozen, 1)}% of smoothing’s flag reduction.`,
    `Later block, frozen Heathrow: flags ${sgp(d(F2, "heathrow_frozen", "flags"))} points, but the primary gap changed ${sgp(d(F2, "heathrow_frozen", "gap"))} points (${cip(F2.ci.heathrow_frozen.raw.coverage_gap_primary)}), the all-horizon gap rose ${fmt(d(F2, "heathrow_frozen", "gap_all") * 100)} points, and the primary result changes sign when one date is dropped.`,
  ], 0.6, 4.75, 12.13, 2.15, { size: 14, gap: 8 });
}

// =====================================================================
// A31 · metric definitions and robustness
// =====================================================================
{
  const F2 = TN.fra2; const L = TN.limits;
  const s = content("A31 · Metric definitions and robustness", "What the gap, the flags and the intervals mean, and what they do not show",
    "Source: calibration, trajectory-violation and Frankfurt reports. The thresholds are diagnostic choices for this study, not operational limits.");
  bullets(s, [
    "Primary coverage gap: mean absolute difference between observed and target coverage of three central rank intervals of the 20 draws (5th–16th, 2nd–19th, 1st–20th; targets 52.38%, 80.95%, 90.48%), over east, north, altitude and +10, +15, +20, +25 s. Marginal: one coordinate and time at a time.",
    "+5 s and +30 s are reported separately because the postprocessors treat them differently: smoothing collapses +5 s, and every method keeps all +30 s draws. The all-horizon gap includes both.",
    "Combined flag rate: share of draws that break at least one threshold (speed, vertical rate, acceleration, cutoff velocity jump), averaged over flights.",
  ], 0.6, 1.75, 7.0, 5.1, { size: 14, gap: 8 });
  head(s, "Diagnostic thresholds", 7.9, 1.75, 4.8, NAVY);
  table(s, [["Check", "Limit"], ["Horizontal speed", `${fmt(L.horizontal_speed_mps, 0)} m/s`], ["Vertical rate", `${fmt(L.vertical_rate_mps, 0)} m/s`], ["Horizontal acceleration", `${fmt(L.horizontal_acceleration_mps2, 0)} m/s²`], ["Vertical acceleration", `${fmt(L.vertical_acceleration_mps2, 0)} m/s²`], ["Cutoff velocity jump", "25 m/s per axis group"]],
    7.9, 2.1, 4.83, [2.8, 2.03], { size: 11, rowH: 0.34 });
  head(s, "Later Frankfurt block: gap by date (pp)", 7.9, 4.3, 4.8, NAVY);
  const ds = Object.keys(F2.m.raw.by_date); const lab = ds.map((d) => d.slice(5).replace("-", "/"));
  s.addChart(pres.charts.BAR, [{ name: "Raw flow", labels: lab, values: ds.map((d) => Number((F2.m.raw.by_date[d].gap * 100).toFixed(2))) }, { name: "Frozen Schiphol", labels: lab, values: ds.map((d) => Number((F2.m.schiphol_frozen.by_date[d].gap * 100).toFixed(2))) }],
    chartBase({ x: 7.8, y: 4.6, w: 4.95, h: 2.25, barDir: "col", barGrouping: "clustered", chartColors: [SLATE, TEAL], showValue: false, showLegend: true, legendPos: "b", showTitle: false, valAxisMinVal: 0, valAxisMaxVal: 40, valAxisMajorUnit: 10, valAxisLabelFormatCode: "0", catAxisLabelFontSize: 10.5, legendFontSize: 10.5, barGapWidthPct: 40 }));
}

// =====================================================================
// 11. Heathrow video (aggregate and one failure case)
// =====================================================================
{
  const Hh = N.heathrow;
  const s = content("A32 · Heathrow video · camera-relative pixels", "At Heathrow, four retained video frames did not help, and one swapped frame shows why it can go wrong",
    "Source: saved Heathrow results and audit. Pixels in a 640×360 frame, horizon ≈3 s; not comparable with metres.", 26);
  head(s, "ADE (px), forecasts out to about 3 seconds", 0.6, 1.75, 5.8, NAVY);
  const order = [["Track-only", "track_only"], ["CV", "cv"], ["Recent", "recent_b4"], ["Feature change", "feature_change_b4"], ["Spaced", "spaced_b4"]];
  s.addChart(pres.charts.BAR, [{ name: "ADE (px)", labels: order.map((o) => o[0]), values: order.map((o) => Hh[o[1]][0]) }],
    chartBase({ x: 0.5, y: 2.05, w: 5.9, h: 3.1, barDir: "col", chartColors: [NAVY, SLATE, TEAL, AMBER, VIOLET], showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "outEnd", dataLabelFontSize: 14, dataLabelFontBold: true,
      showLegend: false, showTitle: false, valAxisMinVal: 0, valAxisMaxVal: 12, valAxisMajorUnit: 3, valAxisLabelFormatCode: "0", catAxisLabelFontSize: 11.5, barGapWidthPct: 45 }));
  txt(s, "Video models add 4 history frames and 2 current frames to the same two annotated positions.", 0.6, 5.2, 5.8, 0.5, { fontSize: 12, color: SLATE });
  card(s, 0.6, 5.75, 5.8, 1.1, { fill: "FBF1DC", line: "FBF1DC" });
  txt(s, "Read with care: one inspected C-17 clip, 14 overlapping windows, weak camera-relative labels. Dropping one window can flip recent versus feature change.", 0.8, 5.83, 5.4, 0.95, { fontSize: 12.5 });
  head(s, "heathrow_006: both visual forecasts drift right while the reference moves left", 6.7, 1.75, 6.03, NAVY);
  const times = ["9.009", "10.010", "11.011", "12.012", "13.013", "14.014", "15.015", "16.016"];
  const recentKeep = [2, 3, 4, 5], changeKeep = [1, 3, 4, 5];
  const x0 = 8.75, step = 0.5;
  txt(s, "Frame (s)", 6.7, 2.45, 1.9, 0.22, { fontSize: 10.5, color: SLATE });
  times.forEach((t, i) => txt(s, t, x0 + i * step - 0.25, 2.45, 0.5, 0.22, { fontSize: 9.5, color: SLATE, align: "center" }));
  [["Recent", recentKeep, TEAL, 2.85], ["Feature change", changeKeep, AMBER, 3.22]].forEach(([nm, keep, col, y]) => {
    txt(s, nm, 6.7, y - 0.12, 1.95, 0.26, { fontSize: 12, bold: true, color: col });
    times.forEach((t, i) => { if (i >= 6) dot(s, x0 + i * step, y, 0.22, { fill: NAVY }); else if (keep.includes(i)) dot(s, x0 + i * step, y, 0.22, { fill: col }); else dot(s, x0 + i * step, y, 0.22, { fill: WHITE, line: PALE }); });
  });
  s.addImage({ path: img("fig_heathrow006_traj.png"), x: 6.9, y: 3.45, w: 5.6, h: 5.6 * N.aspect["fig_heathrow006_traj.png"], altText: "heathrow_006: image-plane forecasts for the annotated reference, track-only flow, recent four frames and feature-change four frames." });
}


// A13
{
  const Hh = N.heathrow;
  const s = content("A33 · Heathrow video, all models", "Heathrow video: every model, in pixels",
    "Source: saved Heathrow results (run 584920); audit replay in FOUR_FRAME_AUDIT.md.");
  const rows = [["Condition", "History frames", "Current frames", "ADE (px)", "FDE (px)"]];
  [["Track-only flow", "track_only", 0, 0], ["Two-point constant velocity", "cv", 0, 0], ["Recent", "recent_b4", 4, 2], ["Feature change", "feature_change_b4", 4, 2], ["Spaced", "spaced_b4", 4, 2], ["Recent", "recent_b2", 2, 2], ["Spaced", "spaced_b2", 2, 2], ["Feature change", "feature_change_b2", 2, 2], ["Current-only flow", "current_only", 0, 2]]
    .forEach(([nm, k, h, c]) => rows.push([nm, String(h), String(c), fmt(Hh[k][0]), fmt(Hh[k][1])]));
  table(s, rows, 0.6, 1.8, 7.4, [3.0, 1.15, 1.15, 1.05, 1.05], { size: 12, rowH: 0.41 });
  bullets(s, [
    "Every model shares the same two annotated past positions.",
    "Recent four frames beats CV on FDE only; track-only beats all visual models on both metrics.",
  ], 8.3, 1.8, 4.43, 5.0, { size: 14, gap: 8 });
}


// A18 (Heathrow case detail)
{
  const c = N.heathrow_006;
  const s = content("A34 · Heathrow case", "heathrow_006 in detail: errors at each future step",
    "Source: saved Heathrow results and audit. Pixels (640×360 frame).");
  s.addImage({ path: img("fig_heathrow006.png"), x: 0.6, y: 1.8, w: 8.5, h: 8.5 * N.aspect["fig_heathrow006.png"], altText: "heathrow_006 trajectories and error at each future step." });
  table(s, [["Model", "Case ADE", "Case FDE"], ["Track-only", fmt(c.track_only), fmt(c.final_err.track)], ["Constant velocity", fmt(c.cv), fmt(c.final_err.cv)], ["Recent", fmt(c.recent_b4), fmt(c.final_err.recent)], ["Feature change", fmt(c.feature_change_b4), fmt(c.final_err.change)]], 9.4, 1.9, 3.33, [1.55, 0.89, 0.89], { size: 11.5, rowH: 0.4 });
  txt(s, `At +3 s the reference x is ${fmt(c.x_final.truth)} px; the recent and feature-change means are ${fmt(c.x_final.recent)} and ${fmt(c.x_final.change)} px: right, while the reference moves left.`, 9.4, 4.2, 3.33, 1.6, { fontSize: 12.5 });
}


// =====================================================================
// 13. Actual timestamps
// =====================================================================
{
  const T = N.actual_time_table; const C = N.actual_time_calls;
  const s = content("A35 · Heathrow and Schiphol surface ADS-B · summary", "Real report times cut flow dispatches by 74%, yet timestamp-aware CV stayed best",
    "Source: Heathrow–Schiphol timing study. 766 windows (Heathrow 204, Schiphol 562), eight dates, equal-airport means, frozen thresholds.");
  head(s, "Flow dispatches (of 766 windows)", 0.6, 1.75, 4.2, NAVY);
  s.addChart(pres.charts.BAR, [{ name: "Dispatches", labels: ["Always flow", "Fixed-spacing rule", "Actual-time rule"], values: [C.always_flow, C.fixed, C.actual] }],
    chartBase({ x: 0.5, y: 2.1, w: 4.3, h: 3.4, barDir: "col", chartColors: [AMBER, VIOLET, TEAL], showValue: true, dataLabelFormatCode: "0", dataLabelPosition: "outEnd", dataLabelFontSize: 16, dataLabelFontBold: true,
      showLegend: false, showTitle: false, valAxisMinVal: 0, valAxisMaxVal: 900, valAxisMajorUnit: 300, valAxisLabelFormatCode: "0", barGapWidthPct: 45, catAxisLabelFontSize: 12 }));
  head(s, "ADE, equal-airport mean (m)", 5.1, 1.75, 7.5, NAVY);
  const L = [["Actual-time CV", "actual_time_cv", SLATE], ["Actual-time rule", "actual_routing", TEAL], ["Nominal 5 s CV", "nominal_cv", PALE], ["Fixed-spacing rule", "fixed_routing", VIOLET]];
  s.addChart(pres.charts.BAR, [{ name: "ADE (m)", labels: L.map((l) => l[0]), values: L.map((l) => T[l[1]].ade) }],
    chartBase({ x: 5.0, y: 2.1, w: 7.75, h: 3.4, barDir: "bar", chartColors: L.map((l) => l[2]), showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "outEnd", dataLabelFontSize: 13, dataLabelFontBold: true,
      showLegend: false, showTitle: false, valAxisMinVal: 0, valAxisMaxVal: 60, valAxisMajorUnit: 15, valAxisLabelFormatCode: "0", catAxisOrientation: "maxMin", barGapWidthPct: 40, catAxisLabelFontSize: 12.5 }));
  const cw = 3.88;
  const cards = [
    ["Rule: 453 → 117 dispatches", "Error falls from 46.94 to 43.98 m ADE versus fixed spacing, a clear gain."],
    ["Actual-time CV leads: 32.22 m", "Adding the same CV fallback to the router (32.70 m) is within noise of CV alone."],
    ["Why the timestamps matter", "Fixed spacing read timing offsets as acceleration; actual intervals remove that artefact."],
  ];
  cards.forEach((c, i) => {
    const x = 0.6 + i * (cw + 0.23); card(s, x, 5.65, cw, 1.12, { fill: i === 1 ? "DDF1F1" : MIST });
    txt(s, c[0], x + 0.18, 5.71, cw - 0.3, 0.28, { fontSize: 12.5, bold: true, color: i === 1 ? TEAL : NAVY });
    txt(s, c[1], x + 0.18, 6.0, cw - 0.3, 0.75, { fontSize: 11.5 });
  });
}


// A14
{
  const T = N.actual_time_table; const P = N.actual_time_paired;
  const s = content("A36 · Actual report times", "Heathrow and Schiphol surface ADS-B: all methods",
    "Source: international_actual_time_fresh_v1 (fresh_results.json).");
  const calls = { nominal_cv: "0", always_flow: "766", fixed_routing: "453", actual_routing: "117", actual_routing_cv_fallback: "117", actual_time_cv: "0" };
  const rows = [["Method", "Heathrow ADE", "Schiphol ADE", "Equal-airport ADE", "Equal-airport +30 s", "Flow calls"]];
  [["Nominal five-second CV", "nominal_cv"], ["Always adapted flow", "always_flow"], ["Fixed-spacing routing", "fixed_routing"], ["Actual-time routing, original CV fallback", "actual_routing"], ["Actual-time routing, actual-time CV fallback", "actual_routing_cv_fallback"], ["Actual-time CV", "actual_time_cv"]]
    .forEach(([nm, k]) => rows.push([nm, fmt(T[k].EGLL), fmt(T[k].EHAM), fmt(T[k].ade), fmt(T[k].fde), calls[k]]));
  table(s, rows, 0.6, 1.8, 12.13, [4.6, 1.4, 1.4, 1.8, 1.8, 1.13], { size: 12, rowH: 0.44 });
  bullets(s, [
    `Actual-time minus fixed-spacing routing: ${fmt(P.actual_minus_fixed[0])} m ADE (interval ${fmt(P.actual_minus_fixed[1][0])} to ${fmt(P.actual_minus_fixed[1][1])} m); flow calls fell 74.2% (Heathrow 49 → 17, Schiphol 404 → 100).`,
    `Actual-time routing minus nominal CV: ${fmt(P.actual_minus_cv[0])} m (interval ${fmt(P.actual_minus_cv[1][0])} to +${fmt(P.actual_minus_cv[1][1])} m): uncertain.`,
  ], 0.6, 5.3, 12.13, 1.6, { size: 14, gap: 8 });
}


// A15
{
  const M = N.metar; const P = M.paired;
  const s = content("A37 · Weather alignment", "Station wind and gusts on the same 766 windows",
    "Source: international_metar_v1 (results.json).");
  const rows = [["Method", "ADE (m)", "+30 s (m)"]];
  [["Actual-time CV", "actual_cv"], ["Track-only flow", "track_flow"], ["Flow with wind and gusts", "wind_gust"], ["Flow with wind only", "wind_only"]].forEach(([nm, k]) => rows.push([nm, fmt(M.equal[k][0]), fmt(M.equal[k][1])]));
  table(s, rows, 0.6, 1.8, 6.6, [3.1, 1.8, 1.7], { size: 13, rowH: 0.48 });
  card(s, 7.5, 1.8, 5.23, 2.4, { fill: "DDF1F1" });
  stat(s, 7.75, 1.9, 4.8, `+${fmt(P.wind_gust_minus_track_flow[0], 3)} m`, `ADE, weather flow minus track-only flow. Paired 95% interval ${fmt(P.wind_gust_minus_track_flow[1][0], 3)} to +${fmt(P.wind_gust_minus_track_flow[1][1], 3)} m.`, TEAL, { bigSize: 34, size: 13, h: 1.2 });
  bullets(s, [
    `20-minute lag: +${fmt(P.lag20_minus_track_flow[0], 3)} m; excluding corrected reports: +${fmt(P.uncorrected_minus_track_flow[0], 3)} m; both intervals span zero.`,
    "Only 19 test windows matched a gust report (four Heathrow, 15 Schiphol, two dates); eight Schiphol support windows had gusts.",
  ], 0.6, 4.55, 12.13, 2.3, { size: 14, gap: 8 });
}


// A18
{
  const s = content("A38 · Turbulence coverage and literature", "A future turbulence study needs a measured airborne target",
    "Source: turbulence_feasibility_v1 (coverage.json). 72 hourly NOAA MADIS files, six UTC hours on each of 12 dates (Oct 18–Nov 10, 2026).");
  table(s, [["Region", "Altitude band", "EDR records", "Exceedance groups", "Dates with groups"], ["Heathrow–Schiphol", "≥ 6,000 m", "6,246", "5", "3"], ["Heathrow–Schiphol", "≤ 3,000 m", "442", "10", "5"], ["Western Europe", "≥ 6,000 m", "19,496", "7", "4"], ["Western Europe", "≤ 3,000 m", "817", "10", "5"], ["Contiguous U.S.", "≥ 6,000 m", "310,713", "71", "12"], ["Contiguous U.S.", "≤ 3,000 m", "40,813", "271", "12"]],
    0.6, 1.8, 7.2, [2.2, 1.4, 1.3, 1.4, 0.9], { size: 11.5, rowH: 0.4, align: "right" });
  txt(s, "Issued NOAA GFS pressure-level forecast fields are retrievable (four GRIB2 messages at 300 hPa validated). Joining them to held-out airborne EDR is open work. Airport gusts and airborne turbulence are different measurements.", 0.6, 5.15, 7.2, 1.4, { fontSize: 12.5 });
  const x = 8.1, w = 4.63;
  [["Hodgkin, Pepper and Thomas (2026)", "Meteorological context for aircraft trajectory prediction through a physics-based performance model."], ["Lee and Chun (2025)", "Low-altitude turbulence prediction near major airports, evaluated against in-flight EDR."], ["Zhu et al. (2026)", "Cruise clear-air-turbulence forecasts linked to rerouting decisions."]].forEach((c, i) => {
    const y = 1.8 + i * 1.7; card(s, x, y, w, 1.55);
    txt(s, c[0], x + 0.2, y + 0.12, w - 0.4, 0.3, { fontSize: 13, bold: true, color: NAVY }); txt(s, c[1], x + 0.2, y + 0.5, w - 0.4, 1.0, { fontSize: 12 });
  });
}


// A19 (related work: Grid-Coded RAG)
{
  const s = content("A39 · Related work", "Selecting from the current track versus retrieving from a historical archive",
    "Source: Liu et al., Sensors 26(21):6821, Tables 3–5. 62 held-out flights, 0.25° grid, +1 to +5 min.");
  const w = 5.95;
  card(s, 0.6, 1.75, w, 1.75, { fill: "DDF1F1" });
  head(s, "Our work: select from the current track", 0.85, 1.85, w - 0.5, TEAL);
  txt(s, "12 observed positions → keep 6 (recent, spaced or change-selected) → forecaster. Tested here, in metres, at a fixed budget.", 0.85, 2.3, w - 0.5, 1.2, { fontSize: 15 });
  card(s, 0.6 + w + 0.2, 1.75, w, 1.75);
  head(s, "Liu et al.: retrieve from a historical archive", 0.85 + w + 0.2, 1.85, w - 0.5, NAVY);
  txt(s, "Current grid cell → deterministic graph lookup + FAISS retrieval → global Markov fusion → next grid cell. Published; not run here.", 0.85 + w + 0.2, 2.3, w - 0.5, 1.2, { fontSize: 15 });
  head(s, "Published grid-hit accuracy (%)", 0.6, 3.7, 6.0, NAVY);
  s.addChart(pres.charts.BAR, [{ name: "Top-1 at +1 min", labels: ["CV", "Hybrid RAG", "Global Markov"], values: [80.65, 70.97, 70.97] }],
    chartBase({ x: 0.5, y: 4.05, w: 3.45, h: 2.8, barDir: "col", chartColors: [SLATE, TEAL, VIOLET], showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "outEnd", dataLabelFontSize: 12, dataLabelFontBold: true,
      showLegend: false, showTitle: true, title: "Top-1 at +1 min", titleFontSize: 12, valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 25, valAxisLabelFormatCode: "0", barGapWidthPct: 45, catAxisLabelFontSize: 10.5 }));
  s.addChart(pres.charts.BAR, [{ name: "Top-5 at +5 min", labels: ["With lookup", "Without lookup"], values: [56.45, 37.10] }],
    chartBase({ x: 4.05, y: 4.05, w: 2.8, h: 2.8, barDir: "col", chartColors: [TEAL, PALE], showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "outEnd", dataLabelFontSize: 12, dataLabelFontBold: true,
      showLegend: false, showTitle: true, title: "Top-5 at +5 min", titleFontSize: 12, valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 25, valAxisLabelFormatCode: "0", barGapWidthPct: 45, catAxisLabelFontSize: 10.5 }));
  card(s, 7.1, 3.7, 5.63, 3.1, { fill: "FBF1DC", line: "FBF1DC" });
  head(s, "Proposed comparison (not run)", 7.35, 3.8, 5.1, "9A6700");
  bullets(s, [
    "Query a training-only archive at a fixed retrieval budget",
    "Compare archive-conditioned forecasting with the same track-only forecaster, a training-only transition prior and actual-time CV",
  ], 7.35, 4.2, 5.15, 2.6, { size: 14, gap: 8 });
}


// A19
{
  const s = content("A40 · Earlier diagnostic, not forecasting", "Untimed video-QA diagnostic: substantive answers differ, strict citations do not",
    "Four recordings, four questions, two controls; assistant review blind to method. Small, previously inspected sample. Haneda footage not shown (licence under review).");
  table(s, [["Condition", "Correct in substance (of 4)", "Both frozen states available (of 4)", "Correct with strict two-state citations (of 4)", "Correct control abstentions (of 2)"], ["Recent history", "0", "0", "0", "2"], ["Feature-change history", "4", "1", "0", "2"]], 0.6, 1.9, 12.13, [2.8, 2.3, 2.5, 2.9, 1.63], { size: 12.5, rowH: 0.62, align: "center" });
  bullets(s, [
    "Feature-change history: 4/4 substantive answers versus 0/4 for recent history; strict two-state citations were 0/4 for both.",
    "Four historical frames plus the same two current frames for both; identical input token counts; selection happens before the question is seen.",
  ], 0.6, 4.1, 12.13, 2.7, { size: 14, gap: 8 });
}


// =====================================================================
// A41 to A43 · fresh untimed Gemini comparison
// =====================================================================
const GN = JSON.parse(fs.readFileSync(path.join(DIR, "gemini_numbers_v3.json"), "utf8"));
{
  const S = GN.summary;
  const s = content("A41 · Visual frame selection and citation grounding · three new clips", "Strict grounding with four-frame history: recent 0/3, selected 2/3, reviewed 3/3",
    "Gemini 3.8 Flash, 18 calls. Three clips, assistant-reviewed, one cutoff per clip; no trajectory accuracy or streaming eviction measured. Motivated by StreamChat’s limited visual memory.");
  head(s, "Correct with citations to both states (of 3)", 0.6, 1.75, 4.6, NAVY);
  s.addChart(pres.charts.BAR, [{ name: "Strictly grounded (of 3)", labels: ["Recent", "Selected", "Reviewed"], values: [S.recent.strict_grounded, S.selected.strict_grounded, S.reviewed.strict_grounded] }],
    chartBase({ x: 0.5, y: 2.1, w: 4.6, h: 2.95, barDir: "col", chartColors: [TEAL, AMBER, NAVY], showValue: true, dataLabelFormatCode: "0", dataLabelPosition: "outEnd", dataLabelFontSize: 20, dataLabelFontBold: true,
      showLegend: false, showTitle: false, valAxisMinVal: 0, valAxisMaxVal: 3, valAxisMajorUnit: 1, valAxisLabelFormatCode: "0", catAxisLabelFontSize: 13, barGapWidthPct: 55 }));
  const f = (a, k) => `${S[a][k]}/3`;
  table(s, [["Four-frame history", "Both states available", "Substantively correct", "Correct, cites both states", "Correct abstentions"],
    ["Recent", f("recent", "both_states_available"), f("recent", "substantive"), f("recent", "strict_grounded"), f("recent", "abstentions")],
    ["Automatically selected", f("selected", "both_states_available"), f("selected", "substantive"), f("selected", "strict_grounded"), f("selected", "abstentions")],
    ["Reviewed evidence", f("reviewed", "both_states_available"), f("reviewed", "substantive"), f("reviewed", "strict_grounded"), f("reviewed", "abstentions")]],
    5.4, 1.85, 7.33, [2.1, 1.25, 1.3, 1.45, 1.23], { size: 12, rowH: 0.5, align: "center" });
  txt(s, "A correct description earned the strict score only when the answer cited a frame from each frozen evidence group: one from the earlier state and one from the later state.", 5.4, 4.15, 7.33, 0.75, { fontSize: 13.5, bold: true, color: NAVY });
  const cards = [["Same input, three histories", "Four historical frames plus the same two current frames, in time order, opaque IDs, no timestamps."],
    ["How the frames were chosen", "Recent: last four. Selected: four largest changes in grayscale gradient features, chosen before the question. Reviewed: assistant-supplied frames from both states, not deployable."],
    ["Controls", "One unobservable control per clip (tower wind report). All 18 responses valid; every arm abstained correctly, 3/3."]];
  cards.forEach((c, i) => { const x = 0.6 + i * 4.11; card(s, x, 5.1, 3.9, 1.75, { fill: i === 1 ? "DDF1F1" : MIST }); txt(s, c[0], x + 0.17, 5.16, 3.6, 0.28, { fontSize: 12.5, bold: true, color: i === 1 ? TEAL : NAVY }); txt(s, c[1], x + 0.17, 5.46, 3.6, 1.35, { fontSize: 12.5 }); });
}
{
  const wd = 5.5;
  const s = content("A42 · Cited frames · Düsseldorf and Copenhagen", "Where selected history cited both states: Düsseldorf and Copenhagen",
    "Frames: Quahadi, “Düsseldorf take off 073519”, CC BY-SA 3.0; Rose Abrams, “Taking off from CPH”, CC BY 4.0 (Wikimedia Commons), resized.");
  head(s, "Düsseldorf · runway and ground through the window", 0.6, 1.72, 6, NAVY); head(s, "Copenhagen · view under the wing", 6.85, 1.72, 6, NAVY);
  s.addImage({ path: img("fig_gemini_dus.png"), x: 0.6, y: 2.08, w: wd, h: wd * GN.aspect["fig_gemini_dus.png"], altText: "Düsseldorf: for each of three histories, the two cited frames. Recent history cited two later aerial frames; selected and reviewed histories each cited one near-ground frame and one aerial frame." });
  s.addImage({ path: img("fig_gemini_cph.png"), x: 6.85, y: 2.08, w: wd, h: wd * GN.aspect["fig_gemini_cph.png"], altText: "Copenhagen: for each of three histories, the two cited frames. Recent history cited a frame outside both groups and a later frame; selected and reviewed histories each cited one early and one later frame." });
  txt(s, "Teal border: cited frame in a frozen evidence group. Grey: the same state cited twice. Amber: outside both groups.", 0.6, 6.62, 12.1, 0.25, { fontSize: 11, color: SLATE });
}
{
  const wd = 5.5;
  const s = content("A43 · Cited frames · Berlin", "Berlin: a correct description is not the same as a strict citation pass",
    "Frames: NutzerAusBerlin, “Flughafen BER 20260623 Abflug Embraer 190 Helvetic Airways”, CC0 1.0 (Wikimedia Commons), resized. Evidence groups were frozen before frames were selected.");
  head(s, "Berlin Brandenburg · red-tailed aircraft, runway to climb", 0.6, 1.72, 6, NAVY);
  s.addImage({ path: img("fig_gemini_ber.png"), x: 0.6, y: 2.08, w: wd, h: wd * GN.aspect["fig_gemini_ber.png"], altText: "Berlin: for each of three histories, the two cited frames. Selected history cited a 22 second frame outside the frozen early group, behind a window pillar, and a later climbing frame." });
  const cards = [["Correct in substance, not strictly grounded", "Selected history described the change correctly but cited the 22 s frame, outside the frozen early group. Strict score stays 2/3.", CORAL, "FBE9E5"],
    ["Post-run observation, not scored", "Gear on the runway, nearly level fuselage, nose hidden by a window pillar. Accepting it would make selected 3/3; the frozen 2/3 is the result.", "9A6700", "FBF1DC"],
    ["Continuity check", "One-second sample screen: Berlin’s last three transitions flagged (the pan reveals bright sky and window structures); the aircraft stays traceable. No flags at Düsseldorf or Copenhagen. A sampled check.", NAVY, MIST]];
  cards.forEach((c, i) => { const y = 1.8 + i * 1.7; card(s, 6.5, y, 6.23, 1.6, { fill: c[3], line: c[3] }); txt(s, c[0], 6.7, y + 0.08, 5.85, 0.3, { fontSize: 13, bold: true, color: c[2] }); txt(s, c[1], 6.7, y + 0.42, 5.85, 1.15, { fontSize: 13 }); });
}


// A20
// A44 · Qwen frame-retention comparison (video appendix)
{
  const Q = BQ.qwen; const cv = Q.coverage;
  const s = content("A44 · Video question answering · frame retention with Qwen", "Revised frame retention made evidence available far more often; answers barely moved and citations stayed at zero",
    "Same 36 questions from two already inspected recordings; frames per question, dialogue, prompt and decoding fixed. Revised band chosen on training and validation. Post-hoc diagnostic; semantic scoring is assistant adjudication. Separate from the forecasting results.");
  head(s, "Annotated evidence visible (test questions)", 0.6, 1.72, 5.0, NAVY);
  s.addChart(pres.charts.BAR, [{ name: "Original selector", labels: ["Supported (30)", "Delayed or dialogue (18)"], values: [cv.supported.old[0], cv.delayed_or_dialogue.old[0]] }, { name: "Revised selector", labels: ["Supported (30)", "Delayed or dialogue (18)"], values: [cv.supported.new[0], cv.delayed_or_dialogue.new[0]] }],
    chartBase({ x: 0.5, y: 2.05, w: 5.0, h: 3.5, barDir: "col", barGrouping: "clustered", chartColors: [PALE, TEAL], showValue: true, dataLabelFormatCode: "0", dataLabelPosition: "outEnd", dataLabelFontSize: 14, dataLabelFontBold: true,
      showLegend: true, legendPos: "b", showTitle: false, valAxisMinVal: 0, valAxisMaxVal: 36, valAxisMajorUnit: 12, valAxisLabelFormatCode: "0", catAxisLabelFontSize: 11.5, barGapWidthPct: 50 }));
  const f = Q.frozen, t = Q.tuned;
  table(s, [["Metric", "Frozen, original", "Frozen, revised", "Tuned, original", "Tuned, revised"],
    ["Complete answers, all 36", "12/36", `${f.complete_all_revised}/36`, "11/36", `${t.complete_all_revised}/36`],
    ["Strictly correct citations, 30 supported", "0/30", `${f.citations_strict_revised}/30`, "0/30", `${t.citations_strict_revised}/30`],
    ["Correct structured abstention, 6 unobservable", "0/6", `${f.abstain_revised}/6`, "6/6", `${t.abstain_revised}/6`]],
    5.8, 2.05, 6.93, [2.45, 1.12, 1.12, 1.12, 1.12], { size: 11, rowH: 0.62, align: "center" });
  card(s, 5.8, 4.7, 6.93, 1.0, { fill: "DDF1F1" });
  txt(s, [{ text: "Evidence became available ", options: { bold: true, color: TEAL } }, { text: `(${cv.supported.old[0]}/30 to ${cv.supported.new[0]}/30; ${cv.delayed_or_dialogue.old[0]}/18 to ${cv.delayed_or_dialogue.new[0]}/18), but complete answers improved only slightly and strict citation accuracy stayed at zero.` }], 6.0, 4.7, 6.55, 1.0, { fontSize: 12.5, valign: "middle" });
  txt(s, "Complete evidence availability does not show that the reader can interpret or cite it. The original-selector answer counts are from the experiment report.", 0.6, 5.85, 12.13, 0.9, { fontSize: 12, color: SLATE });
}


{
  const s = content("A45 · Scope and caveats", "What each result does and does not support",
    "One page of caveats gathered from the reports behind the main talk.");
  const rows = [["Study", "Population", "Main caveat"],
    ["JFK primary run", "667 windows, 82 aircraft, one hour", "One seed (17); cohort filters saw the whole window"],
    ["Seed check", "Same splits, 10 reruns", "Post-hoc; the frozen primary result stays primary"],
    ["Three U.S. surface airports", "4,840 windows, nine dates", "Dates reused in follow-ups; point error only"],
    ["Heathrow video", "14 windows, one clip", "Weak pixel labels; one seed; about 3 s ahead"],
    ["Actual-time study", "766 windows, eight dates", "Archive prefixes; no latency measure"],
    ["Weather ablation", "Same 766 windows", "19 gust windows; exploratory"],
    ["JFK terminal 3D", "77 arrivals, 85 departures", "One airport; phase assumed known; dedicated model exploratory"],
    ["Geometric median", "Same 667 windows", "Post-hoc; one seed, one test hour"],
    ["Smoothing and calibration (JFK)", "85 / 104 / 91 departures", "Three cohorts; flags are diagnostics, not safety"],
    ["Smooth-spread correction", "307, 98, 122 and 135 departures", "One checkpoint and archive; marginal coverage only; amplitudes fitted on validation labels"],
    ["Fresh Gemini comparison", "3 new clips, 18 calls", "Assistant-reviewed; reviewed arm supplies both states; Berlin alternative frame is post hoc"],
    ["Turbulence scan", "72 MADIS files", "Coverage only; no forecast target"],
    ["Grid-Coded RAG (Liu et al.)", "62 flights, 0.25° grid", "Published grid hits; not run here; not metres"]];
  table(s, rows, 0.6, 1.7, 12.13, [3.2, 3.4, 5.53], { size: 11, rowH: 0.31, align: "left" });
}


// A21
{
  const s = content("A46 · References and credits", "References and credits", "Data licences and attributions are as recorded in the source files. Private repository: github.com/MayFairMI6/aircraft-video-context-compaction.");
  bullets(s, [
    "FlowATC: Aircraft Trajectory Prediction via Flow Matching. arXiv:2609.16528, §§2, 5, 6.4. https://arxiv.org/abs/2609.16528",
    "Supporting: Amelia-TF, airport-holdout design shown in A11 and A12 (https://arxiv.org/html/2407.21185v4); Amelia-10 and Amelia42-Mini data on Hugging Face (AmeliaCMU).",
    "Supporting: StreamChat (Xiong et al., ICLR 2025), streaming video memory and multi-round interaction; motivates keeping a limited visual history (A32, A41). https://arxiv.org/abs/2501.13468",
    "Liu et al. (2026), Sensors 26(21), 6821: Grid-Coded RAG with deterministic lookup, FAISS retrieval and Markov fusion (Tables 3–5). https://doi.org/10.3390/s26216821",
    "EUROCONTROL data challenge trajectory archive: JFK flights May–June 2022; Heathrow, Schiphol and Frankfurt departures June–August 2022 (https://ansperformance.eu/study/data-challenge/dc2024/data.html).",
    "Airport reference points: NATS AIP (Heathrow), LVNL eAIP (Schiphol), Frankfurt aerodrome chart (EDDF); see the protocol files of each European study.",
    "Hodgkin, Pepper and Thomas (2026). Meteorological context for trajectory prediction. https://arxiv.org/abs/2601.03152",
    "Lee and Chun (2025). Low-altitude turbulence prediction. https://www.nature.com/articles/s41612-025-01260-0",
    "Zhu et al. (2026). Clear-air-turbulence forecasts and cruise routing. https://doi.org/10.1016/j.trc.2026.105791",
    "adsb.lol archive (Heathrow and Schiphol ADS-B); Iowa Environmental Mesonet METAR archive; NOAA MADIS aircraft reports; NOAA GFS.",
    "Heathrow footage: Simon Boddy, “RAF C-17 being marshalled at Heathrow”, CC BY-SA 2.0, Wikimedia Commons. Training and validation clips: small Jia (Taoyuan, CC BY 3.0), Klaus Hesse (Dubai, CC BY 3.0), LeoTor (Toronto, CC BY 4.0).",
    "Untimed video-QA recordings credited to Tokyo Big Bird, Olga Ernst, Benoît Prieur and LeoTor; see the QA report for licences.",
    "Fresh Gemini clips (Wikimedia Commons): NutzerAusBerlin, “Flughafen BER 20260623 Abflug Embraer 190 Helvetic Airways”, CC0 1.0; Quahadi, “Düsseldorf take off 073519”, CC BY-SA 3.0; Rose Abrams, “Taking off from CPH”, CC BY 4.0. Frames resized.",
    "AI assistance: this deck, its figures and the project code were prepared with an AI coding assistant (Claude Code); the declaration in the report follows course §4.5.",
  ], 0.6, 1.8, 12.13, 5.0, { size: 12, gap: 4 });
}


(async () => {
  await pres.writeFile({ fileName: OUTFILE });
  await applyTheme(OUTFILE, THEME);
  console.log("wrote", OUTFILE);
})();

