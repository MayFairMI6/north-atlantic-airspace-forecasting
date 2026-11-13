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
  const s = content("The decision", "Which six of twelve observed positions should the forecaster keep to predict the next 30 seconds?",
    "Source: saved JFK results, test window 145. ADS-B at low altitude and speed; observations 5 s apart (−55 to 0 s); forecast +5 to +30 s. The selector can inspect the whole prefix, so the budget counts retained inputs, not acquisition or encoding cost.");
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
  card(s, cx, 3.0, cw, 1.45, { fill: "DDF1F1" });
  head(s, "The comparison we test", cx + 0.22, 3.1, cw - 0.4, TEAL);
  txt(s, "At the same budget of six, does change-selected history give lower point error (average and final displacement error, ADE and FDE) than recent history? Two-point constant velocity (CV) is the baseline.", cx + 0.22, 3.48, cw - 0.45, 0.95, { fontSize: 14 });
  card(s, cx, 4.6, cw, 1.0);
  head(s, "Why it might matter", cx + 0.22, 4.68, cw - 0.4, NAVY);
  txt(s, "An earlier turn or speed change may hold information the six most recent positions miss.", cx + 0.22, 5.04, cw - 0.45, 0.55, { fontSize: 14 });
  card(s, cx, 5.75, cw, 1.1);
  head(s, "What “budget” means", cx + 0.22, 5.82, cw - 0.4, NAVY);
  txt(s, "Positions retained for the forecaster. The latest two are always kept: they define CV.", cx + 0.22, 6.17, cw - 0.45, 0.65, { fontSize: 14 });
}

// =====================================================================
// 3. FlowATC anchor and contribution
// =====================================================================
{
  const s = content("Building on prior work", "We build on FlowATC and ask which observations to keep when the budget is fixed",
    "Source: FlowATC, arXiv:2609.16528, §§5 and 6.4. Its metrics are not comparable with ours: different region, horizon and model.");
  const w = 5.95, y = 1.8, h = 3.0;
  card(s, 0.6, y, w, h); card(s, 0.6 + w + 0.2, y, w, h, { fill: "DDF1F1" });
  head(s, "What the FlowATC paper does", 0.9, y + 0.2, w - 0.6, SLATE);
  bullets(s, ["Conditional flow matching with a block-causal Transformer", "Generates trajectories from irregular ADS-B position reports (Bay Area terminal airspace)", "Also tests coarser sampling and shorter prefixes"], 0.9, y + 0.68, w - 0.6, h - 0.8, { size: 14.5 });
  head(s, "What we do with it", 0.6 + w + 0.5, y + 0.2, w - 0.6, TEAL);
  bullets(s, ["Use the same flow-matching objective in a much smaller residual neural network (an MLP, 22,156 parameters)", "Forecast 30 seconds ahead on the airport surface", "Ask which observations to keep at an equal budget"], 0.6 + w + 0.5, y + 0.68, w - 0.6, h - 0.8, { size: 14.5 });
  const y2 = 5.05, h2 = 1.4;
  card(s, 0.6, y2, w, h2, { fill: WHITE, line: RULE }); card(s, 0.6 + w + 0.2, y2, w, h2, { fill: WHITE, line: RULE });
  stat(s, 0.9, y2 + 0.12, 1.6, "+4.9%", "", CORAL, { bigSize: 34 });
  txt(s, "minADE@20 with stride-two sampling (separately retrained model)", 2.65, y2 + 0.2, w - 2.2, 1.3, { fontSize: 14 });
  stat(s, 0.6 + w + 0.5, y2 + 0.12, 1.6, "≈ flat", "", CORAL, { bigSize: 30 });
  txt(s, "minFDE@5 down to 21 of 43 prefix points (earlier tokens replaced by the first retained point)", 0.6 + w + 2.4, y2 + 0.2, w - 2.2, 1.3, { fontSize: 14 });
}

// =====================================================================
// 4. Three policies
// =====================================================================
{
  const s = content("Three ways to choose", "Same twelve observations, same budget of six: three ways to choose",
    "Dots: JFK window 145. Change score = change in displacement between successive 5 s steps, from the observed prefix only. The filters that picked which windows to include looked at the whole window, future included, so results describe that filtered set.");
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
  bullets(s, ["Latest two always kept", "A separate model for each method: 22,156 parameters, 1,500 updates, seed 17", "Selector sees the observed prefix only"], 9.2, 3.55, 3.4, 2.0, { size: 13.5, gap: 5 });
  // cohort tiles
  const tiles = [["Train · April 9", "371 windows", "65 aircraft"], ["Validation", "277 windows", "68 aircraft"], ["Test", "667 windows", "82 aircraft"]];
  txt(s, "JFK data: one hour for each split", 0.6, 5.62, 6, 0.3, { fontSize: 13, bold: true, color: NAVY });
  tiles.forEach((t, i) => {
    const x = 0.6 + i * 4.1; card(s, x, 5.98, 3.9, 0.85, { fill: WHITE, line: RULE });
    txt(s, t[0], x + 0.2, 6.05, 2.0, 0.28, { fontSize: 12, bold: true, color: SLATE });
    txt(s, t[1], x + 0.2, 6.35, 1.9, 0.4, { fontSize: 18, bold: true, fontFace: HEAD, color: TEAL });
    txt(s, t[2], x + 2.1, 6.4, 1.7, 0.3, { fontSize: 13 });
  });
}

// =====================================================================
// 5. Recipe
// =====================================================================
{
  const s = content("How one forecast is made", "A flow-matching model learns the correction to a constant-velocity path",
    "Positions in metres. Network v_θ input = 12 noisy residual values + 18 history values h (six positions × x, y, time) + flow time = 31.");
  const steps = [
    ["1", "Reference", "CV path from the latest two positions", "eq1.png"],
    ["2", "Target", "Scaled residual, in metres", "eq2.png"],
    ["3", "Train", "Blend noise z and target; predict the velocity", "eq3.png"],
    ["4", "Sample", "20 noise draws, 20 Euler steps", "eq4.png"],
    ["5", "Forecast", "Rescale, add CV, average the 20 paths", "eq5.png"],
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
  const y = 4.5, h = 2.25, w3 = 3.95;
  const boxes = [
    ["Why a CV residual", "A simple motion reference: the network learns only how the future departs from straight-line motion."],
    ["Why a small MLP", "371 training windows suit a 22,156-parameter network. FlowATC’s Transformer trains on over a million windows."],
    ["Two different clocks", "Flow time t (0→1) runs from noise to residual inside the generator. Forecast time (+5 … +30 s) is physical."],
  ];
  boxes.forEach((b, i) => {
    const x = 0.6 + i * (w3 + 0.18); card(s, x, y, w3, h, { fill: i === 2 ? "DDF1F1" : MIST });
    head(s, b[0], x + 0.25, y + 0.18, w3 - 0.5, i === 2 ? TEAL : NAVY); txt(s, b[1], x + 0.25, y + 0.62, w3 - 0.5, h - 0.75, { fontSize: 14.5 });
  });
}

// =====================================================================
// 6. One saved case
// =====================================================================
{
  const w = N.w145;
  const s = content("One saved forecast · JFK window 145", "Tracing one window from retained positions to its score",
    "Source: saved JFK results, recent-history model, window 145. Metres. ADE = mean Euclidean error over +5…+30 s; FDE = error at +30 s; both from the mean of 20 samples.");
  s.addImage({ path: img("fig_w145.png"), x: 0.6, y: 1.7, w: 6.15, h: 6.15 * N.aspect["fig_w145.png"], altText: "Window 145: observed and retained positions, constant-velocity path, 20 sampled forecasts with their mean, and the realized future." });
  const x = 7.1, wd = 5.63;
  head(s, "Error of the mean forecast (m)", x, 1.75, wd, NAVY);
  table(s, [["", "ADE", "FDE (+30 s)"], [{ text: "Constant velocity" }, { text: fmt(w.ADE_cv, 1), options: { bold: true } }, fmt(w.FDE_cv, 1)], [{ text: "Mean of 20 samples" }, { text: fmt(w.ADE_mean, 1), options: { bold: true } }, fmt(w.FDE_mean, 1)]], x, 2.15, wd, [2.6, 1.4, 1.63], { size: 14, rowH: 0.45 });
  card(s, x, 3.75, wd, 1.2, { fill: WHITE, line: RULE });
  txt(s, `Best-of-20 uses the realized future to pick a sample (ADE ${fmt(w.best_of_20_ADE, 1)} m): a coverage measure, not a forecast.`, x + 0.2, 3.9, wd - 0.4, 0.95, { fontSize: 14 });
  card(s, x, 5.2, wd, 1.55, { fill: "FBE9E5", line: "FBE9E5" });
  head(s, "This window flatters the model", x + 0.25, 5.33, wd - 0.5, CORAL);
  txt(s, `Here the flow mean beats CV (${fmt(w.ADE_mean, 1)} vs ${fmt(w.ADE_cv, 1)} m ADE). Across all 667 test windows CV leads (next slide).`, x + 0.25, 5.73, wd - 0.5, 0.95, { fontSize: 14 });
}

// =====================================================================
// 7. JFK result
// =====================================================================
{
  const J = N.jfk;
  const s = content("Main result · preliminary pilot · JFK, metres", "Two-point constant velocity beat every learned model at JFK",
    "Source: saved JFK results, recomputed from saved samples. Preliminary pilot: 667 test windows (82 aircraft, one hour), one model seed (17), mean of 20 samples. The next slide adds a post-hoc seed check.");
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
// 8. Seed check
// =====================================================================
{
  const S = N.seeds;
  const s = content("Post-hoc seed and sample-count check · JFK, metres", "Recent came out best in all ten reruns; the order beneath it was less stable",
    "Source: post-hoc seed re-run (CPU, seeds 1–10, same splits and settings; the frozen primary result is unchanged). Each fit draws 200 samples; the first 20 reproduce the original protocol.");
  s.addImage({ path: img("fig_seeds.png"), x: 0.6, y: 1.65, w: 8.55, h: 8.55 * N.aspect["fig_seeds.png"], altText: "Ten reruns: JFK test ADE for three methods with 200 samples per fit, constant velocity at 22.18 m, and the order of the three methods per run at 20 and 200 samples." });
  stat(s, 9.5, 1.7, 3.2, "10 / 10", "reruns where recent was the best learned model, at both sample counts", TEAL, { bigSize: 34, h: 0.8 });
  stat(s, 9.5, 3.15, 3.2, "8 / 10", "seeds kept the full recent < spaced < change order with 200 samples (7 / 10 with 20)", VIOLET, { bigSize: 34, h: 0.9 });
  stat(s, 9.5, 4.65, 3.2, "0 / 30", "learned fits beat constant velocity (22.18 m), at either sample count", CORAL, { bigSize: 34, h: 0.8 });
  card(s, 0.6, 6.2, 8.55, 0.65, { fill: MIST });
  txt(s, `More samples refine the mean forecast; the weights are unchanged. Recent ADE (mean of 10 seeds): ${fmt(S.ADE20.recent[0])} m (20 samples), ${fmt(S.ADE200.recent[0])} m (200).`, 0.8, 6.27, 8.15, 0.55, { fontSize: 12.5 });
}

// =====================================================================
// 9. Geometric median (post-hoc)
// =====================================================================
{
  const M = N.median.recent; const W = N.median_w145;
  const s = content("Post-hoc check · same samples, different point forecast · JFK, metres", "Summarizing the same samples with a median did not close the gap to CV",
    "Source: saved JFK samples: 667 windows, 20 trajectories each, one test hour, one fitted seed. The median uses generated positions only; scoring uses the observed future. Interval: paired 95%, resampling the 82 tracks.");
  head(s, "One window, +30 s", 0.6, 1.75, 5.7, NAVY);
  s.addImage({ path: img("fig_median_window.png"), x: 0.6, y: 2.1, w: 5.7, h: 5.7 * N.aspect["fig_median_window.png"], altText: "Window 145 at +30 s: twenty generated positions with their mean, geometric median, the constant-velocity point and the observed position." });
  txt(s, `Here the median lands closer (${fmt(W.err_median, 0)} vs ${fmt(W.err_mean, 0)} m), but not on average.`, 0.6, 6.4, 5.7, 0.45, { fontSize: 13.5, color: SLATE });
  card(s, 6.7, 1.75, 6.03, 1.6, { fill: MIST });
  head(s, "Two ways to summarize 20 samples", 6.9, 1.83, 5.6, NAVY);
  [["eqmean.png", "least squared distance to the samples", 2.28], ["eqmedian.png", "least Euclidean distance, the distance ADE uses", 2.78]].forEach(([f, t, y]) => {
    const ew = N.eq_w[f] * 0.62; s.addImage({ path: img(f), x: 6.9, y, w: ew, h: ew * N.aspect[f], altText: "Objective" });
    txt(s, t, 9.2, y + 0.02, 3.45, 0.45, { fontSize: 12.5 });
  });
  head(s, "Recent-history ADE (m)", 6.7, 3.5, 6.0, NAVY);
  s.addChart(pres.charts.BAR, [{ name: "ADE (m)", labels: ["Constant velocity", "Sample mean", "Geometric median"], values: [M.cv[0], M.mean[0], M.median[0]] }],
    chartBase({ x: 6.6, y: 3.8, w: 6.2, h: 2.1, barDir: "bar", chartColors: [SLATE, TEAL, VIOLET], showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "outEnd", dataLabelFontSize: 14, dataLabelFontBold: true,
      showLegend: false, showTitle: false, valAxisMinVal: 0, valAxisMaxVal: 32, valAxisMajorUnit: 8, valAxisLabelFormatCode: "0", catAxisOrientation: "maxMin", barGapWidthPct: 40, catAxisLabelFontSize: 12.5 }));
  card(s, 6.7, 5.95, 6.03, 0.88, { fill: "FBF1DC", line: "FBF1DC" });
  txt(s, `Median minus mean: +${fmt(M.diff)} m ADE (paired 95% interval +${fmt(M.ci[0])} to +${fmt(M.ci[1])} m). It fit its own samples better but the observed track worse.`, 6.9, 6.02, 5.65, 0.75, { fontSize: 13 });
}

// =====================================================================
// 9. Three airports
// =====================================================================
{
  const A = N.airports3; const arms = A.arms;
  const s = content("Fresh dates at three airports · ADE, metres", "More recent positions helped; the best method at a budget of six depended on the airport",
    "Source: three-airport history study. 4,840 windows, nine previously unused dates (DFW 2,524; Miami 1,269; Seattle–Tacoma 1,047); three seeds averaged; equal airport weights; same-capacity models (22,156 parameters). CV also leads on FDE.");
  head(s, "Budget: recent positions retained", 0.6, 1.75, 5.8, NAVY);
  s.addChart(pres.charts.LINE, [
    { name: "Flow matching, equal-airport mean", labels: [`2 positions: ${fmt(A.equal.recent_2[0])} m`, `4 positions: ${fmt(A.equal.recent_4[0])} m`, `6 positions: ${fmt(A.equal.recent_6[0])} m`], values: [A.equal.recent_2[0], A.equal.recent_4[0], A.equal.recent_6[0]] },
    { name: `Two-point CV (${fmt(A.equal.cv[0])} m)`, labels: [`2 positions: ${fmt(A.equal.recent_2[0])} m`, `4 positions: ${fmt(A.equal.recent_4[0])} m`, `6 positions: ${fmt(A.equal.recent_6[0])} m`], values: [A.equal.cv[0], A.equal.cv[0], A.equal.cv[0]] }],
    chartBase({ x: 0.5, y: 2.1, w: 5.9, h: 3.55, chartColors: [TEAL, SLATE], lineSize: 3, lineDataSymbol: "circle", lineDataSymbolSize: 11, showValue: false,
      valAxisMinVal: 28, valAxisMaxVal: 46, valAxisMajorUnit: 6, valAxisLabelFormatCode: "0", showLegend: true, legendPos: "b", showTitle: false, catAxisLabelFontSize: 13 }));
  card(s, 0.6, 5.8, 5.8, 1.0, { fill: "DDF1F1" });
  txt(s, "Six vs two recent positions: 1.46 m lower ADE (paired 95% interval 1.06–1.83 m lower). Six-recent still trails CV by 7.37 m.", 0.8, 5.9, 5.4, 0.85, { fontSize: 13.5 });

  head(s, "At a budget of six: error versus recent (m)", 6.9, 1.75, 5.8, NAVY);
  const cats = ["Dallas/Fort Worth", "Miami", "Seattle–Tacoma"]; const ks = ["KDFW", "KMIA", "KSEA"];
  const dl = (key) => ks.map((k) => Number((arms[k][key][0] - arms[k].recent_6[0]).toFixed(2)));
  s.addChart(pres.charts.BAR, [{ name: "Spaced − recent", labels: cats, values: dl("spaced_6") }, { name: "Change-selected − recent", labels: cats, values: dl("change_6") }],
    chartBase({ x: 6.8, y: 2.1, w: 5.95, h: 3.55, barDir: "col", barGrouping: "clustered", chartColors: [VIOLET, AMBER], showValue: false,
      valAxisMinVal: -1, valAxisMaxVal: 1, valAxisMajorUnit: 0.5, valAxisLabelFormatCode: "0.0;−0.0", showLegend: true, legendPos: "b", showTitle: false, catAxisLabelFontSize: 13, catAxisLabelPos: "low", barGapWidthPct: 60 }));
  const gap = ks.map((k) => arms[k].recent_6[0] - arms[k].cv[0]);
  card(s, 6.9, 5.8, 5.83, 1.0, { fill: MIST });
  txt(s, [{ text: "Below zero = lower error than recent. ", options: { bold: true } }, { text: `Best: spaced at Dallas/Fort Worth, change-selected at Miami, recent at Seattle. The gaps between methods are small; CV error is far lower than recent at every airport.` }], 7.1, 5.88, 5.45, 0.9, { fontSize: 12.5 });
}

// =====================================================================
// 11. JFK terminal 3D (fresh-date replication)
// =====================================================================
{
  const Hy = N.hybrid; const F = Hy.metrics;
  const s = content("From the surface to the terminal area · JFK, 3D, metres", "In the terminal area, the best altitude forecast depended on flight phase",
    "Source: saved JFK terminal results. ADE = mean error over +5 to +30 s; the +30 s figure is the endpoint error. Phase comes from each flight’s origin or destination. One airport, one archive; both phases still beat all-axis CV in 3D ADE.");
  txt(s, "Same residual flow model, now forecasting east, north and altitude (FlowATC also works in 3D).", 0.6, 1.75, 4.1, 0.85, { fontSize: 13.5 });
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
// 11. Heathrow video (aggregate and one failure case)
// =====================================================================
{
  const Hh = N.heathrow;
  const s = content("Heathrow video · camera-relative pixels", "At Heathrow, four retained video frames did not help, and one swapped frame shows why it can go wrong",
    "Source: saved Heathrow results and audit. Pixels in a 640×360 frame, horizon ≈3 s; not comparable with metres. Footage: Simon Boddy, “RAF C-17 being marshalled at Heathrow”, CC BY-SA 2.0. Camera motion and weak labels are plausible causes. FDE and case details: A12, A13.", 26);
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

// =====================================================================
// 13. Actual timestamps
// =====================================================================
{
  const T = N.actual_time_table; const C = N.actual_time_calls;
  const s = content("Heathrow and Schiphol surface ADS-B · metres", "Real report times cut flow dispatches by 74%, yet timestamp-aware CV stayed best",
    "Source: Heathrow–Schiphol timing study. 766 windows (Heathrow 204, Schiphol 562), eight dates, equal-airport means, frozen thresholds. Dispatches = how often flow would run (reconstructed; latency not measured). ADS-B metres, separate from the Heathrow video.");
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

// =====================================================================
// 14. Close
// =====================================================================
{
  const s = newSlide("DARK"); kicker(s, "Answering the question", true);
  title(s, "Recent history led the learned comparisons; constant velocity stayed the strongest ADS-B reference", true, 28);
  const w = 3.88, gx = 0.23;
  const a = [
    ["At JFK", "Recent led every learned comparison (10/10 seeds). No learned fit beat CV (22.18 m ADE), and a median summary did not change that. In 3D, the best altitude method depended on flight phase."],
    ["Across three airports", "More recent positions helped (1.46 m lower ADE, six vs two); the best method at a budget of six varied. CV led all three (33.19 m)."],
    ["Beyond position tracks", "Heathrow video (pixels): track-only flow beat CV and every frame-selection method. Heathrow–Schiphol ADS-B: actual-time CV led (32.22 m)."],
  ];
  a.forEach((c, i) => {
    const x = 0.6 + i * (w + gx);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.9, w, h: 1.75, rectRadius: 0.08, fill: { color: "132F4A" }, line: { color: "1F4466", width: 0.75 }, objectName: "Finding" });
    txt(s, c[0], x + 0.25, 2.03, w - 0.5, 0.35, { fontSize: 15, bold: true, color: "5CC8C8" });
    txt(s, c[1], x + 0.25, 2.47, w - 0.5, 1.15, { fontSize: 13, color: WHITE });
  });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y: 3.82, w: 3 * w + 2 * gx, h: 0.72, rectRadius: 0.08, fill: { color: "132F4A" }, line: { color: "1F4466", width: 0.75 }, objectName: "Contributions" });
  txt(s, [{ text: "What this adds: ", options: { bold: true, color: "F2B65C" } }, { text: "a test of which observations to keep at an equal budget, using FlowATC’s flow-matching objective in a compact residual MLP, with matched controls and a seed check, plus separate timing and video follow-ups.", options: { color: WHITE } }], 0.85, 3.9, 3 * w + 2 * gx - 0.5, 0.58, { fontSize: 13, valign: "middle" });
  txt(s, "What I would test next", 0.6, 4.68, 6, 0.35, { fontSize: 16, bold: true, color: "F2B65C" });
  const nx = [
    ["Timestamp-aware forecaster", "Give the learned model actual report intervals at a fixed budget; compare with actual-time CV on fresh tracks. Archive retrieval (Liu et al.) comes later."],
    ["Visual extension", "Independently reviewed tracks from unseen recordings, before any claim that retained frames help."],
    ["Weather, then turbulence", "Wind and gusts made no measurable difference (+0.019 m ADE; only 19 gust windows). Turbulence needs a measured airborne eddy dissipation rate (EDR) target."],
  ];
  nx.forEach((c, i) => {
    const x = 0.6 + i * (w + gx);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 5.08, w, h: 1.65, rectRadius: 0.08, fill: { color: NAVY }, line: { color: "3A6285", width: 1 }, objectName: "Next test" });
    txt(s, c[0], x + 0.25, 5.2, w - 0.5, 0.3, { fontSize: 14, bold: true, color: WHITE });
    txt(s, c[1], x + 0.25, 5.55, w - 0.5, 1.15, { fontSize: 13, color: "D6E2EC" });
  });
}

// =====================================================================
// Appendix
// =====================================================================
section = "Appendix"; FOOT_SIZE = 11;
pres.addSection({ title: "Appendix" });
{
  const s = newSlide("DARK");
  txt(s, "Appendix", 0.9, 1.6, 8, 0.9, { fontFace: HEAD, fontSize: 44, bold: true, color: WHITE });
  const items = ["A1  JFK full metrics and error by horizon", "A2  Seed and sample-count detail", "A3  Geometric median, all methods", "A4  JFK terminal 3D: all methods", "A5  JFK terminal 3D: dates and horizons", "A6  JFK terminal 3D: rule and exploratory model", "A7  Baseline checks (moved from the main talk)", "A8  Kinematic checks", "A9  Three-airport history ablation", "A10  Direct regression",
    "A11  Transfer, adaptation and motion rule", "A12  Heathrow video, all models", "A13  Heathrow case: heathrow_006 in detail", "A14  Actual-time study, all methods", "A15  Weather alignment", "A16  Turbulence coverage and literature", "A17  Related work: Grid-Coded RAG", "A18  Untimed video-QA diagnostic (separate from forecasting)", "A19  Scope and caveats", "A20  References and credits"];
  const col = (arr, x) => txt(s, arr.map((t, i) => ({ text: t, options: { breakLine: i < arr.length - 1, paraSpaceAfter: 6 } })), x, 2.55, 5.9, 4.4, { fontSize: 14.5, color: "D6E2EC" });
  col(items.slice(0, 10), 0.9); col(items.slice(10), 6.9);
}

// A1
{
  const J = N.jfk;
  const s = content("A1 · JFK primary run", "Full JFK metrics and error by forecast time",
    "Source: run_584141/results.json and saved samples. Metres. Best-of-20 chooses the closest sample using the realized future, so it is not a deployable forecast and not a fair comparison with CV. Energy score is a marginal 2-D score averaged over six times; it does not establish calibration.");
  const r = (nm, k) => [nm, fmt(J[k][0]), fmt(J[k][1]), ...(k === "cv" ? ["—", "—", "—"] : [fmt(J.best_of_20[k][0]), fmt(J.best_of_20[k][1]), fmt(J.energy[k])])];
  table(s, [["Forecast", "ADE", "FDE", "Best-of-20 ADE", "Best-of-20 FDE", "Energy score"], r("Two-point constant velocity", "cv"), r("Recent", "recent"), r("Spaced", "uniform"), r("Change-selected", "event")], 0.6, 1.8, 6.7, [2.1, 0.8, 0.8, 1.0, 1.0, 1.0], { size: 11.5, rowH: 0.5 });
  bullets(s, ["667 test windows; 22,156 parameters; 1,500 updates; seed 17; NVIDIA TITAN RTX; best validation checkpoint at step 1,500 for every method", "Test windows come from the original cohort; validation flow-matching loss selected checkpoints (it is not validation ADE)", "20 samples × 20 Euler steps per window"], 0.6, 4.7, 6.7, 2.1, { size: 12.5 });
  const H = N.jfk_horizon; const labs = ["+5 s", "+10 s", "+15 s", "+20 s", "+25 s", "+30 s"];
  s.addChart(pres.charts.LINE, [{ name: "Constant velocity", labels: labs, values: H.cv }, { name: "Recent", labels: labs, values: H.recent }, { name: "Spaced", labels: labs, values: H.uniform }, { name: "Change-selected", labels: labs, values: H.event }],
    chartBase({ x: 7.5, y: 1.7, w: 5.3, h: 5.0, chartColors: [SLATE, TEAL, VIOLET, AMBER], lineSize: 2.5, lineDataSymbol: "circle", lineDataSymbolSize: 7, showLegend: true, legendPos: "b", showTitle: true, title: "Error of the mean forecast by forecast time (m)", titleFontSize: 13,
      valAxisMinVal: 0, valAxisMaxVal: 60, valAxisMajorUnit: 10, valAxisLabelFormatCode: "0" }));
}

// A2
{
  const S = N.seeds;
  const s = content("A2 · Post-hoc seed check", "Seed and sample-count detail",
    "Source: outputs/nov13/posthoc_seed_sweep. ± is the standard deviation across seeds. CPU random streams differ from the CUDA run, so seed 17 here is not a bit-for-bit replay. 5,000-step partial run: four complete seeds, recent 23.40 ± 0.44 m with 200 samples.");
  const pm = (v) => `${fmt(v[0])} ± ${fmt(v[1])}`;
  table(s, [["Method, 1,500 updates, 10 seeds", "ADE, 20 samples (m)", "ADE, 200 samples (m)", "FDE, 200 samples (m)"],
    ["Recent", pm(S.ADE20.recent), pm(S.ADE200.recent), fmt(S.FDE200.recent)], ["Spaced", pm(S.ADE20.uniform), pm(S.ADE200.uniform), fmt(S.FDE200.uniform)],
    ["Change-selected", pm(S.ADE20.event), pm(S.ADE200.event), fmt(S.FDE200.event)], ["Constant velocity", "22.18", "22.18", "44.06"]], 0.6, 1.8, 12.1, [3.7, 2.8, 2.8, 2.8], { size: 13, rowH: 0.48 });
  bullets(s, ["Recent was the best learned method in 10 of 10 seeds at both sample counts.", "Full order recent < spaced < change: 8 of 10 seeds with 200 samples, 7 of 10 with 20. Seeds 1 and 5 break it at both counts; seed 9 also at 20 samples.",
    "Spaced minus recent ADE (200 samples) ranged from 0.09 to 2.14 m across seeds.", "No learned fit beat constant velocity: 0 of 30 at 20 samples, 0 of 30 at 200 samples.",
    "More samples change the estimate of the mean forecast; they do not change the fitted weights. Longer training (5,000 updates, partial) did not improve recent."], 0.6, 4.4, 12.1, 2.4, { size: 13.5 });
}

// A3 (geometric median detail)
{
  const G = N.median;
  const s = content("A3 · Geometric median", "Mean versus geometric median on the saved JFK samples",
    "Source: saved JFK samples (667 windows, 20 trajectories each, one test hour, one fitted seed). Metres. Intervals are paired 95% percentile intervals from 10,000 resamples of the 82 recorded tracks within that hour.");
  const rows = [["Forecast", "Sample-mean ADE / FDE", "Geometric-median ADE / FDE", "Median − mean ADE (95% interval)", "Windows with lower ADE (of 667)", "Distance to own samples"]];
  [["Recent", "recent"], ["Spaced", "spaced"], ["Change-selected", "change_selected"]].forEach(([nm, k]) => rows.push([nm, `${fmt(G[k].mean[0])} / ${fmt(G[k].mean[1])}`, `${fmt(G[k].median[0])} / ${fmt(G[k].median[1])}`, `+${fmt(G[k].diff)} (+${fmt(G[k].ci[0])}, +${fmt(G[k].ci[1])})`, String(G[k].lower), `−${fmt(G[k].within)} m`]));
  rows.push(["Two-point CV", `${fmt(G.recent.cv[0])} / ${fmt(G.recent.cv[1])}`, "", "", "", ""]);
  table(s, rows, 0.6, 1.8, 12.13, [2.3, 2.1, 2.3, 2.5, 1.6, 1.33], { size: 12, rowH: 0.5 });
  const H = G.recent.by_horizon;
  bullets(s, [`The median is computed separately at each forecast time with modified Weiszfeld updates, using generated positions only; each median is certified to within 0.00001 m of the optimum.`,
    `For recent history the median-minus-mean gap grows with horizon: ${H.map((v) => "+" + fmt(v)).join(", ")} m at +5 to +30 s.`,
    "The median reduced distance to its own samples (second-last column) while raising error against the observed track. Some windows improved; the average did not.",
    "A per-horizon median has no cross-horizon coherence constraint. Calibration and the cause of the remaining gap to CV are open questions."], 0.6, 4.75, 12.13, 2.1, { size: 12.5, gap: 4 });
}

// =====================================================================
// A4 (JFK terminal 3D: all metrics)
{
  const Hy = N.hybrid; const F = Hy.metrics;
  const s = content("A4 · JFK terminal 3D", "JFK terminal 3D: all methods, original and fresh test",
    "Source: saved JFK terminal results (jfk_hybrid_v1). Metres. ADE = mean error over +5 to +30 s; FDE = error at +30 s. Horizontal error is identical for full flow and the hybrid. The fresh test has four previously unused source dates, the original flow checkpoint and disjoint flight IDs.");
  const meths = [["Two-point CV", "cv"], ["Smoothed-altitude CV", "cv_z_fit"], ["Full flow", "full_flow"], ["Fixed hybrid", "hybrid"]];
  const grp = (lab) => [{ text: lab, options: { bold: true, fill: { color: "DDF1F1" } } }, ...Array(4).fill(0).map(() => ({ text: "", options: { fill: { color: "DDF1F1" } } }))];
  const build = (c) => {
    const rows = [["Method", "Horizontal ADE", "Vertical ADE", "3D ADE", "3D FDE"]];
    [["arr", "Arrivals"], ["dep", "Departures"]].forEach(([k, nm]) => {
      rows.push(grp(`${nm} (${Hy.n[c][k]})`));
      meths.forEach(([lab, key]) => { const m = F[`${c}_${k}`][key]; rows.push([lab, fmt(m.horizontal[0]), fmt(m.vertical[0]), fmt(m.three_d[0]), fmt(m.three_d[1])]); });
    });
    return rows;
  };
  head(s, "Original test (May 29 – June 2)", 0.6, 1.75, 6, NAVY); head(s, "Fresh test (June 4–10, four source dates)", 6.85, 1.75, 6, NAVY);
  table(s, build("original"), 0.6, 2.15, 5.95, [1.95, 0.95, 0.9, 1.0, 1.15], { size: 10.5, rowH: 0.36 });
  table(s, build("fresh"), 6.8, 2.15, 5.93, [1.95, 0.95, 0.9, 1.0, 1.13], { size: 10.5, rowH: 0.36 });
  txt(s, "The fixed hybrid beats both CV controls in 3D ADE for both phases and cohorts; against full flow it helps arrivals and hurts departures on the fresh dates.", 0.6, 6.5, 12.13, 0.4, { fontSize: 12 });
}

// A5 (JFK terminal 3D: per date and horizon)
{
  const Hy = N.hybrid; const P = Hy.paired;
  const s = content("A5 · JFK terminal 3D", "Fresh dates and horizons: where the hybrid helps and where it hurts",
    "Source: saved JFK terminal results. Metres. Intervals: paired flight bootstrap, 95%. Per-date results group by archive source date because some cutoff timestamps fall on the next UTC day. 3D ADE per horizon is the 3D error at that horizon.");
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

// A6 (JFK terminal 3D: rule and exploratory dedicated model)
{
  const Hy = N.hybrid; const V = Hy.validation; const F = Hy.metrics; const P = Hy.paired;
  const s = content("A6 · JFK terminal 3D", "The validation-selected rule and the exploratory dedicated horizontal model",
    "Source: saved JFK terminal results. Metres. The dedicated model was trained after the replication triggered it, uses one seed and a two-axis objective, and has 22,924 parameters against 24,466 in the joint model. One airport and one archive.");
  head(s, "Original validation, vertical ADE (m)", 0.6, 1.75, 6, NAVY);
  table(s, [["Phase", "Two-point CV", "Smoothed CV", "Full flow", "Selected"], ["Arrivals", fmt(V.arrival_proxy.cv), fmt(V.arrival_proxy.cv_z_fit), fmt(V.arrival_proxy.full_flow), "Smoothed CV"], ["Departures", fmt(V.departure_proxy.cv), fmt(V.departure_proxy.cv_z_fit), fmt(V.departure_proxy.full_flow), "Flow"]],
    0.6, 2.15, 6.0, [1.3, 1.2, 1.2, 1.1, 1.2], { size: 12, rowH: 0.45 });
  bullets(s, [`Selected before the fresh test; it needs the flight phase at inference (here from the origin or destination and a pre-cutoff motion screen).`,
    `Fresh 3D ADE under the rule: ${fmt(F.fresh_arr.hybrid.three_d[0])} m for arrivals and ${fmt(F.fresh_dep.full_flow.three_d[0])} m for departures.`,
    `Pooled fresh 3D ADE: ${fmt(Hy.pooled_fresh_3d.route)} m for the rule, ${fmt(Hy.pooled_fresh_3d.full_flow)} m for full flow, ${fmt(Hy.pooled_fresh_3d.hybrid)} m for the fixed hybrid.`], 0.6, 3.75, 6.0, 3.0, { size: 12.5, gap: 5 });
  card(s, 6.95, 1.75, 5.78, 3.9, { fill: "FBF1DC", line: "FBF1DC" });
  head(s, "Exploratory, not part of the fresh replication", 7.2, 1.88, 5.3, "9A6700");
  bullets(s, [`A dedicated model with 12 horizontal outputs, same 1,500 steps and original validation split, with smoothed-CV altitude.`,
    `Fresh arrivals: 3D ADE ${fmt(F.fresh_arr.dedicated_horizontal_hybrid.three_d[0])} m versus ${fmt(F.fresh_arr.hybrid.three_d[0])} m for the fixed hybrid (${fmt(-P.arr.ded_vs_hyb.three_d[0])} m lower; 95% interval ${fmt(-P.arr.ded_vs_hyb.three_d[1][1])}–${fmt(-P.arr.ded_vs_hyb.three_d[1][0])} m), better on three of four dates.`,
    `Fresh departures: ${fmt(F.fresh_dep.dedicated_horizontal_hybrid.three_d[0])} m versus ${fmt(F.fresh_dep.hybrid.three_d[0])} m, worse.`,
    "One seed and a slightly smaller model: a lead for the next test, not a result."], 7.2, 2.35, 5.3, 4.3, { size: 13, gap: 7 });
}

// A4 (moved from the main talk) Baseline checks
// =====================================================================
{
  const s = content("A7 · Baseline checks · ADE, metres", "Letting velocity vary, or skipping the sampling, still does not beat two-point CV",
    "Left: JFK original 667 windows; deterministic fits use the same six retained positions, with the acceleration penalty chosen on the validation day. Right: direct-regression comparison on the same 4,840 windows, three seeds averaged. Point error only.");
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
  txt(s, "Constant acceleration lets velocity vary. A constant-jerk check on fresh JFK dates is on A8.", 0.8, 5.6, 5.6, 1.15, { fontSize: 13 });
  card(s, 6.9, 5.5, 5.83, 1.3, { fill: MIST });
  txt(s, "Direct regression: same network, inputs and CV reference, one pass instead of sampling. It beat flow matching by 2.49 m and trailed CV by 4.88 m.", 7.1, 5.6, 5.4, 1.15, { fontSize: 13 });
}

// A3
{
  const s = content("A8 · Kinematic baselines", "Straight-line, constant-acceleration and constant-jerk checks",
    "Source: variable_velocity_v1 (JFK original 667 windows; ridge penalty chosen on validation) and variable_acceleration_prefix_v1 (fresh JFK: 2,115 windows, four scored days, one UTC hour per date; April 29 supplies 56% of windows). Metres.");
  head(s, "Original 667 windows: ADE (m)", 0.6, 1.75, 6, NAVY);
  table(s, [["Retained history", "Straight-line fit", "Constant acceleration"], ["Recent", "26.47", "23.27"], ["Spaced", "33.40", "30.47"], ["Change-selected", "30.61", "26.47"], ["Two-point CV (reference)", "22.18", "22.18"]], 0.6, 2.15, 5.9, [2.5, 1.7, 1.7], { size: 12.5, rowH: 0.44 });
  txt(s, "Recent acceleration FDE 47.53 m versus 44.06 m for two-point CV.", 0.6, 4.45, 5.9, 0.5, { fontSize: 12.5, color: SLATE });
  head(s, "Fresh JFK dates: pooled ADE / FDE (m)", 6.9, 1.75, 6, NAVY);
  table(s, [["Forecast", "Past points", "ADE", "FDE"], ["Two-point CV", "2", "29.83", "60.63"], ["Straight-line fit", "6", "33.28", "65.81"], ["Constant acceleration", "6", "31.61", "65.23"], ["Constant jerk", "6", "31.11", "63.68"]], 6.9, 2.15, 5.83, [2.5, 1.2, 1.0, 1.1], { size: 12.5, rowH: 0.44 });
  txt(s, "Constant jerk lowered ADE by 0.49 m versus constant acceleration and was 1.29 m above CV. In the 562 high-change windows it cut ADE by 1.04 m and FDE by 3.28 m versus acceleration, and still trailed CV.", 6.9, 4.45, 5.83, 1.1, { fontSize: 12.5 });
  card(s, 0.6, 5.65, 12.13, 1.15, { fill: MIST });
  txt(s, "Constant acceleration lets velocity vary; constant jerk lets acceleration vary. In the saved all-airport deterministic comparisons CV led both point metrics at every site: all ten Amelia airports (11,169 windows, 48 airport-days) and the saved 14-airport cohorts (21,016 windows, 67 airport-days).", 0.8, 5.75, 11.7, 1.0, { fontSize: 13 });
}

// A4
{
  const A = N.airports3; const n = A.n;
  const s = content("A9 · History ablation, fresh dates", "Three-airport history ablation: all arms, ADE / FDE in metres",
    "Source: amelia_history_ablation_v1 (evaluation/results.json). Three-seed averages; equal-airport column weights airports equally. Test dates: DFW Feb 15–17, 2024; Miami Nov 24–26, 2023; Seattle–Tacoma Aug 18–20, 2023. Training 9,973 and validation 3,263 windows from other airports.");
  const f = (k, key) => `${fmt(A.arms[k][key][0])} / ${fmt(A.arms[k][key][1])}`; const e = (key) => `${fmt(A.equal[key][0])} / ${fmt(A.equal[key][1])}`;
  const rows = [["Forecast", `Dallas/Fort Worth (${n.KDFW.toLocaleString("en-US")})`, `Miami (${n.KMIA.toLocaleString("en-US")})`, `Seattle–Tacoma (${n.KSEA.toLocaleString("en-US")})`, "Equal-airport mean"]];
  [["Two-point CV", "cv"], ["Recent, six positions", "recent_6"], ["Spaced, six positions", "spaced_6"], ["Change-selected, six positions", "change_6"], ["Recent, four positions", "recent_4"], ["Recent, two positions", "recent_2"]].forEach(([nm, key]) => rows.push([nm, f("KDFW", key), f("KMIA", key), f("KSEA", key), e(key)]));
  table(s, rows, 0.6, 1.8, 12.13, [3.3, 2.3, 2.1, 2.3, 2.13], { size: 12.5, rowH: 0.46, hl: [1] });
  bullets(s, ["Six vs two recent positions: 1.46 m lower ADE (paired 95% interval 1.06–1.83 m lower); each increase in budget helped at every airport on both metrics.",
    "Fixed six: spaced minus recent ADE +0.10 m (−0.22 to +0.43 m); change-selected minus recent +0.30 m (+0.05 to +0.55 m). Spaced had 0.25 m lower equal-airport FDE; its interval spans zero.",
    "Two- and four-position arms right-align observations in six slots with an absence marker; every model has 22,156 parameters. Intervals resample days and tracks with seeds fixed."], 0.6, 5.25, 12.13, 1.6, { size: 12.5, gap: 3 });
}

// A5
{
  const D = N.direct;
  const s = content("A10 · Direct regression", "Matched direct residual regression versus flow matching",
    "Source: amelia_direct_residual_v1. Same 4,840 windows, network layout (31→128→128→12), initialization, minibatches, 1,500 AdamW updates and CV reference. Direct regression zeroes the 12 flow-state channels and flow time. Point error only; sample quality is not evaluated.");
  const rows = [["Airport", "Windows", "Two-point CV", "Direct regression", "Flow matching, six recent"]];
  [["Dallas/Fort Worth", "KDFW"], ["Miami", "KMIA"], ["Seattle–Tacoma", "KSEA"]].forEach(([nm, k]) => rows.push([nm, N.airports3.n[k].toLocaleString("en-US"), ...["cv", "direct", "flow_matching"].map((a) => `${fmt(D.airports[k][a][0])} / ${fmt(D.airports[k][a][1])}`)]));
  rows.push(["Equal-airport mean", "4,840", ...["cv", "direct", "flow_matching"].map((a) => `${fmt(D.equal[a][0])} / ${fmt(D.equal[a][1])}`)]);
  table(s, rows, 0.6, 1.8, 12.13, [3.0, 1.4, 2.5, 2.6, 2.63], { size: 13, rowH: 0.5, hl: [4] });
  bullets(s, ["Direct regression lowered ADE by 2.49 m versus flow matching (interval 1.37 to 3.47 m) and exceeded CV by 4.88 m.", "At the same checkpoint steps as flow matching, direct regression scored 38.57 / 81.97 m.",
    "Checkpoints: direct models used validation residual MSE; flow models used validation flow loss; both checked every 100 steps."], 0.6, 4.6, 12.13, 2.2, { size: 13.5 });
}

// A6
{
  const s = content("A11 · Transfer, adaptation and motion rule", "Whole-airport transfer, local adaptation and a motion-based routing rule",
    "Sources: amelia_zero_shot_v1, amelia_target_adaptation_v1, amelia_target_only_v1, amelia_motion_gate_v1 and _replication_v1. ADE / FDE in metres; 4,358 windows at DFW, Miami and Seattle–Tacoma, equal-airport means. Prior test dates had been scored before the adaptation and rule studies, so these are follow-ups, not locked tests.");
  head(s, "Transfer and adaptation (4,358 windows)", 0.6, 1.75, 6, NAVY);
  table(s, [["Forecast", "ADE / FDE (m)"], ["Two-point CV", "36.30 / 77.11"], ["Zero-shot flow matching", "43.72 / 95.35"], ["Adapted, 8 labelled windows", "44.11 / 94.69"], ["Adapted, 32 windows", "40.18 / 85.64"], ["Adapted, 64 windows", "40.20 / 85.40"],
    ["Adapted, one labelled day", "39.39 / 84.15"], ["Target-only from scratch, one day", "50.00 / 86.72"]], 0.6, 2.15, 6.0, [3.7, 2.3], { size: 12, rowH: 0.4, hl: [1] });
  head(s, "Motion rule (flow only when manoeuvring)", 6.95, 1.75, 5.8, NAVY);
  table(s, [["ADE (m)", "Original 4,358", "Replication 9,257"], ["Two-point CV", "36.30", "33.491"], ["Always adapted flow", "39.39", "36.436"], ["Motion rule", "36.09", "33.266"]], 6.95, 2.15, 5.78, [2.5, 1.6, 1.68], { size: 12, rowH: 0.4 });
  bullets(s, ["Rule: flow if observed acceleration ≥ 0.40 m/s² or heading change ≥ 20° (both speeds ≥ 2 m/s); thresholds chosen on validation only.", "Replication: 22 new days, same airports; paired ADE interval vs CV −0.525 to −0.005 m; Miami worsened. Original: 696 of 4,358 windows routed to flow; interval includes zero."], 6.95, 3.95, 5.78, 2.8, { size: 12, gap: 4 });
  txt(s, "Pretraining lowered ADE at every label budget; CV led at every airport and horizon.", 0.6, 5.5, 6.0, 0.6, { fontSize: 12.5, color: SLATE });
}

// A7
{
  const Hh = N.heathrow;
  const s = content("A12 · Heathrow video, all models", "Heathrow video: every model, in pixels",
    "Source: saved Heathrow results (run 584920); audit replay in FOUR_FRAME_AUDIT.md. Training: Taipei and Dubai (20 windows); validation: Toronto (14); test: one Heathrow C-17 recording (14 overlapping windows). 61,350 parameters per model, 1,000 updates, one seed. Sources credited on A20.");
  const rows = [["Condition", "History frames", "Current frames", "ADE (px)", "FDE (px)"]];
  [["Track-only flow", "track_only", 0, 0], ["Two-point constant velocity", "cv", 0, 0], ["Recent", "recent_b4", 4, 2], ["Feature change", "feature_change_b4", 4, 2], ["Spaced", "spaced_b4", 4, 2], ["Recent", "recent_b2", 2, 2], ["Spaced", "spaced_b2", 2, 2], ["Feature change", "feature_change_b2", 2, 2], ["Current-only flow", "current_only", 0, 2]]
    .forEach(([nm, k, h, c]) => rows.push([nm, String(h), String(c), fmt(Hh[k][0]), fmt(Hh[k][1])]));
  table(s, rows, 0.6, 1.8, 7.4, [3.0, 1.15, 1.15, 1.05, 1.05], { size: 12, rowH: 0.41 });
  bullets(s, ["Every model shares the same two annotated past positions.", "Recent four frames beats CV on FDE only; track-only beats all visual models on both metrics.", `Recent minus feature-change ADE: ${fmt(N.heathrow_extra.recent_minus_change_mean, 3)} px; leaving out one window gives ${fmt(N.heathrow_extra.loo_min, 3)} to +${fmt(N.heathrow_extra.loo_max, 3)} px.`,
    "Frames are frozen ResNet18 features; selection is past-only. Labels come from reviewed Lucas–Kanade candidates with an assumed 8 px scale and no agreement study.", "Retained-frame count measures what reaches the forecaster, not video encoding cost."], 8.3, 1.8, 4.43, 5.0, { size: 12.5, gap: 5 });
}

// A10 (Heathrow case detail)
{
  const c = N.heathrow_006;
  const s = content("A13 · Heathrow case", "heathrow_006 in detail: errors at each future step",
    "Source: saved Heathrow results and audit. Pixels (640×360 frame). Footage: Simon Boddy, “RAF C-17 being marshalled at Heathrow”, CC BY-SA 2.0; the figure shows model outputs, not frames. One case cannot attribute the failure.");
  s.addImage({ path: img("fig_heathrow006.png"), x: 0.6, y: 1.8, w: 8.5, h: 8.5 * N.aspect["fig_heathrow006.png"], altText: "heathrow_006 trajectories and error at each future step." });
  table(s, [["Model", "Case ADE", "Case FDE"], ["Track-only", fmt(c.track_only), fmt(c.final_err.track)], ["Constant velocity", fmt(c.cv), fmt(c.final_err.cv)], ["Recent", fmt(c.recent_b4), fmt(c.final_err.recent)], ["Feature change", fmt(c.feature_change_b4), fmt(c.final_err.change)]], 9.4, 1.9, 3.33, [1.55, 0.89, 0.89], { size: 11.5, rowH: 0.4 });
  txt(s, `At +3 s the reference x is ${fmt(c.x_final.truth)} px; the recent and feature-change means are ${fmt(c.x_final.recent)} and ${fmt(c.x_final.change)} px: right, while the reference moves left.`, 9.4, 4.2, 3.33, 1.6, { fontSize: 12.5 });
}

// A8
{
  const T = N.actual_time_table; const P = N.actual_time_paired;
  const s = content("A14 · Actual report times", "Heathrow and Schiphol surface ADS-B: all methods",
    "Source: international_actual_time_fresh_v1 (fresh_results.json). Eight dates Oct 24–Nov 10, 2026; first 1 GiB of each adsb.lol archive per date; Heathrow 204 and Schiphol 562 windows; flow errors average three seeds; intervals resample dates, then aircraft (10,000 draws).");
  const calls = { nominal_cv: "0", always_flow: "766", fixed_routing: "453", actual_routing: "117", actual_routing_cv_fallback: "117", actual_time_cv: "0" };
  const rows = [["Method", "Heathrow ADE", "Schiphol ADE", "Equal-airport ADE", "Equal-airport +30 s", "Flow calls"]];
  [["Nominal five-second CV", "nominal_cv"], ["Always adapted flow", "always_flow"], ["Fixed-spacing routing", "fixed_routing"], ["Actual-time routing, original CV fallback", "actual_routing"], ["Actual-time routing, actual-time CV fallback", "actual_routing_cv_fallback"], ["Actual-time CV", "actual_time_cv"]]
    .forEach(([nm, k]) => rows.push([nm, fmt(T[k].EGLL), fmt(T[k].EHAM), fmt(T[k].ade), fmt(T[k].fde), calls[k]]));
  table(s, rows, 0.6, 1.8, 12.13, [4.6, 1.4, 1.4, 1.8, 1.8, 1.13], { size: 12, rowH: 0.44 });
  bullets(s, [`Actual-time minus fixed-spacing routing: ${fmt(P.actual_minus_fixed[0])} m ADE (interval ${fmt(P.actual_minus_fixed[1][0])} to ${fmt(P.actual_minus_fixed[1][1])} m); flow calls fell 74.2% (Heathrow 49 → 17, Schiphol 404 → 100).`,
    `Actual-time routing minus nominal CV: ${fmt(P.actual_minus_cv[0])} m (interval ${fmt(P.actual_minus_cv[1][0])} to +${fmt(P.actual_minus_cv[1][1])} m): uncertain.`,
    `Adding flow to the actual-time CV fallback: +${fmt(P.actual_with_elapsed_cv_fallback_minus_elapsed_cv[0])} m (interval ${fmt(P.actual_with_elapsed_cv_fallback_minus_elapsed_cv[1][0])} to +${fmt(P.actual_with_elapsed_cv_fallback_minus_elapsed_cv[1][1])} m).`,
    "Archive prefixes limit coverage to sampled aircraft and dates; serving latency and calibration were not measured."], 0.6, 5.3, 12.13, 1.6, { size: 12, gap: 3 });
}

// A9
{
  const M = N.metar; const P = M.paired;
  const s = content("A15 · Weather alignment", "Station wind and gusts on the same 766 windows",
    "Source: international_metar_v1 (results.json). IEM archive of METAR airport weather reports: 1,104 Heathrow and 1,098 Schiphol reports, Oct 19–Nov 10, 2026. Primary join: report observed ≥10 and ≤90 minutes before cutoff. Exploratory feature ablation, three seeds, 200 local updates, 20 samples.");
  const rows = [["Method", "ADE (m)", "+30 s (m)"]];
  [["Actual-time CV", "actual_cv"], ["Track-only flow", "track_flow"], ["Flow with wind and gusts", "wind_gust"], ["Flow with wind only", "wind_only"]].forEach(([nm, k]) => rows.push([nm, fmt(M.equal[k][0]), fmt(M.equal[k][1])]));
  table(s, rows, 0.6, 1.8, 6.6, [3.1, 1.8, 1.7], { size: 13, rowH: 0.48 });
  card(s, 7.5, 1.8, 5.23, 2.4, { fill: "DDF1F1" });
  stat(s, 7.75, 1.9, 4.8, `+${fmt(P.wind_gust_minus_track_flow[0], 3)} m`, `ADE, weather flow minus track-only flow. Paired 95% interval ${fmt(P.wind_gust_minus_track_flow[1][0], 3)} to +${fmt(P.wind_gust_minus_track_flow[1][1], 3)} m.`, TEAL, { bigSize: 34, size: 13, h: 1.2 });
  bullets(s, [`20-minute lag: +${fmt(P.lag20_minus_track_flow[0], 3)} m; excluding corrected reports: +${fmt(P.uncorrected_minus_track_flow[0], 3)} m; both intervals span zero.`, "Only 19 test windows matched a gust report (four Heathrow, 15 Schiphol, two dates); eight Schiphol support windows had gusts.",
    `Weather flow minus actual-time CV: +${fmt(P.wind_gust_minus_actual_cv[0])} m ADE (interval +${fmt(P.wind_gust_minus_actual_cv[1][0])} to +${fmt(P.wind_gust_minus_actual_cv[1][1])} m).`, "Archive keeps observation times and may replace reports with corrections; the checks test plausible delays, not original receipt times.",
    "Hodgkin et al. motivate meteorological conditioning (airborne trajectories, different setup)."], 0.6, 4.55, 12.13, 2.3, { size: 12.5, gap: 4 });
}

// A10
{
  const s = content("A16 · Turbulence coverage and literature", "A future turbulence study needs a measured airborne target",
    "Source: turbulence_feasibility_v1 (coverage.json). 72 hourly NOAA MADIS files, six UTC hours on each of 12 dates (Oct 18–Nov 10, 2026). Exceedance = peak eddy dissipation rate (EDR) ≥ 0.20 m^(2/3)/s (screening level); groups split at ≥30-minute gaps. QC flag was zero for all records, so zero failures is not a positive check.");
  table(s, [["Region", "Altitude band", "EDR records", "Exceedance groups", "Dates with groups"], ["Heathrow–Schiphol", "≥ 6,000 m", "6,246", "5", "3"], ["Heathrow–Schiphol", "≤ 3,000 m", "442", "10", "5"], ["Western Europe", "≥ 6,000 m", "19,496", "7", "4"], ["Western Europe", "≤ 3,000 m", "817", "10", "5"], ["Contiguous U.S.", "≥ 6,000 m", "310,713", "71", "12"], ["Contiguous U.S.", "≤ 3,000 m", "40,813", "271", "12"]],
    0.6, 1.8, 7.2, [2.2, 1.4, 1.3, 1.4, 0.9], { size: 11.5, rowH: 0.4, align: "right" });
  txt(s, "Issued NOAA GFS pressure-level forecast fields are retrievable (four GRIB2 messages at 300 hPa validated). Joining them to held-out airborne EDR is open work. Airport gusts and airborne turbulence are different measurements.", 0.6, 5.15, 7.2, 1.4, { fontSize: 12.5 });
  const x = 8.1, w = 4.63;
  [["Hodgkin, Pepper and Thomas (2026)", "Meteorological context for aircraft trajectory prediction through a physics-based performance model."], ["Lee and Chun (2025)", "Low-altitude turbulence prediction near major airports, evaluated against in-flight EDR."], ["Zhu et al. (2026)", "Cruise clear-air-turbulence forecasts linked to rerouting decisions."]].forEach((c, i) => {
    const y = 1.8 + i * 1.7; card(s, x, y, w, 1.55);
    txt(s, c[0], x + 0.2, y + 0.12, w - 0.4, 0.3, { fontSize: 13, bold: true, color: NAVY }); txt(s, c[1], x + 0.2, y + 0.5, w - 0.4, 1.0, { fontSize: 12 });
  });
}

// A11 (related work: Grid-Coded RAG)
{
  const s = content("A17 · Related work", "Selecting from the current track versus retrieving from a historical archive",
    "Source: Liu et al., Sensors 26(21):6821, Tables 3–5. 62 held-out flights, 0.25° grid, +1 to +5 min. Grid-hit percentages, not metres; not comparable with our errors.");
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
  bullets(s, ["Query a training-only archive at a fixed retrieval budget", "Compare archive-conditioned forecasting with the same track-only forecaster, a training-only transition prior and actual-time CV", "Same held-out surface windows; 30-second displacement error in metres", "In the paper, CV led Top-1 at +1 min and RAG-Hybrid tied global Markov; the authors did not establish an independent FAISS gain or a gain over global Markov"], 7.35, 4.2, 5.15, 2.6, { size: 12, gap: 3 });
}

// A11
{
  const s = content("A18 · Separate diagnostic, not forecasting", "Untimed video-QA diagnostic: substantive answers differ, strict citations do not",
    "Source: gemini_six_recordings/untimed_v1. Gemini 3.8 Flash; four recordings (Haneda, Frankfurt de-icing, JFK gate, Toronto takeoff), four answerable questions, two controls; assistant review blind to which method produced each answer. Haneda’s external licence is awaiting independent review: no footage is shown here.");
  table(s, [["Condition", "Correct in substance (of 4)", "Both frozen states available (of 4)", "Correct with strict two-state citations (of 4)", "Correct control abstentions (of 2)"], ["Recent history", "0", "0", "0", "2"], ["Feature-change history", "4", "1", "0", "2"]], 0.6, 1.9, 12.13, [2.8, 2.3, 2.5, 2.9, 1.63], { size: 12.5, rowH: 0.62, align: "center" });
  bullets(s, ["Feature-change history: 4/4 substantive answers versus 0/4 for recent history; strict two-state citations were 0/4 for both.", "Four historical frames plus the same two current frames for both; identical input token counts; selection happens before the question is seen.", "Small, previously inspected sample with assistant review; strict grounding was zero for both.", "Omitting Haneda leaves three substantive answers for selected history and zero for recent.", "Kept apart from the forecasting results: it concerns what a video model can answer from retained frames."], 0.6, 4.1, 12.13, 2.7, { size: 13.5 });
}

// A12
{
  const s = content("A19 · Scope and caveats", "What each result does and does not support",
    "One page of caveats gathered from the reports behind the main talk.");
  const rows = [["Study", "Population", "Main caveat"],
    ["JFK primary run", "667 windows, 82 aircraft, one hour", "One seed (17); one validation and test hour; cohort filters inspected the full window; windows within tracks are correlated"],
    ["Seed check", "Same JFK splits, 10 reruns", "Post-hoc CPU rerun; the frozen primary result stays primary"],
    ["Three airports", "4,840 windows, nine dates", "Previously inspected dates reused for follow-ups; three seeds; equal airport weights; point error only"],
    ["Heathrow video", "14 overlapping windows, one clip", "Weak camera-relative labels (assumed 8 px scale); pixels; one seed; ≈3 s horizon"],
    ["Actual-time study", "766 windows, eight dates", "Archive prefixes; call counts reconstructed; no latency or calibration measure"],
    ["Weather ablation", "Same 766 windows", "19 gust-matched windows; archive times may reflect corrections; exploratory"],
    ["JFK terminal 3D", "77 arrivals, 85 departures on four fresh dates", "One airport, one archive; phase assumed known; one seed per learned model; dedicated model exploratory"],
    ["Geometric median", "Same 667 JFK windows, 20 samples each", "Post-hoc; one fitted seed and one test hour; intervals resample the 82 tracks"],
    ["Turbulence scan", "72 MADIS files", "Coverage evidence only; no forecast target tested"],
    ["Grid-Coded RAG (Liu et al.)", "62 held-out flights, 0.25° grid, +1 to +5 min", "Published grid-hit results, not run here and not comparable with metres; the archive experiment is a proposal"]];
  table(s, rows, 0.6, 1.7, 12.13, [2.6, 3.6, 5.93], { size: 10.5, rowH: 0.4, align: "left" });
}

// A13
{
  const s = content("A20 · References and credits", "References and credits", "Data licences and attributions are as recorded in the source files. Private repository: github.com/MayFairMI6/aircraft-video-context-compaction.");
  bullets(s, [
    "FlowATC: Aircraft Trajectory Prediction via Flow Matching. arXiv:2609.16528, §§2, 5, 6.4. https://arxiv.org/abs/2609.16528",
    "Amelia-TF: airport holdout design, https://arxiv.org/html/2407.21185v4; Amelia-10 and Amelia42-Mini data on Hugging Face (AmeliaCMU).",
    "Liu et al. (2026), Sensors 26(21), 6821: Grid-Coded RAG with deterministic lookup, FAISS retrieval and Markov fusion (Tables 3–5). https://doi.org/10.3390/s26216821",
    "EUROCONTROL data challenge trajectory archive, JFK flights, May–June 2022 (https://ansperformance.eu/study/data-challenge/dc2024/data.html).",
    "Hodgkin, Pepper and Thomas (2026). Meteorological context for trajectory prediction. https://arxiv.org/abs/2601.03152",
    "Lee and Chun (2025). Low-altitude turbulence prediction. https://www.nature.com/articles/s41612-025-01260-0",
    "Zhu et al. (2026). Clear-air-turbulence forecasts and cruise routing. https://doi.org/10.1016/j.trc.2026.105791",
    "adsb.lol archive (Heathrow and Schiphol ADS-B); Iowa Environmental Mesonet METAR archive; NOAA MADIS aircraft reports; NOAA GFS.",
    "Heathrow footage: Simon Boddy, “RAF C-17 being marshalled at Heathrow”, CC BY-SA 2.0, Wikimedia Commons. Training and validation clips: small Jia (Taoyuan, CC BY 3.0), Klaus Hesse (Dubai, CC BY 3.0), LeoTor (Toronto, CC BY 4.0).",
    "Untimed video-QA recordings credited to Tokyo Big Bird, Olga Ernst, Benoît Prieur and LeoTor; see the QA report for licences.",
  ], 0.6, 1.8, 12.13, 5.0, { size: 13, gap: 7 });
}

(async () => {
  await pres.writeFile({ fileName: OUTFILE });
  await applyTheme(OUTFILE, THEME);
  console.log("wrote", OUTFILE);
})();
