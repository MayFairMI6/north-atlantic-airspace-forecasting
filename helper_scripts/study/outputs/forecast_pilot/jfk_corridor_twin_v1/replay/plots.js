// SUBSTANTIVE: The renderers project the exported east/north coordinates without
// distorting distance and show forecasts at the cutoff and outcomes as time elapses.
const ink = "#253749";
const muted = "#50616b";
const grid = "#dfe6e3";
const paper = "#fbfcf8";
const teal = "#117b74";
const rust = "#a84d1b";
const trackColors = [teal, rust];
const metresPerFoot = 0.3048;

function surface(canvas) {
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!width || !height) return null;

  const ratio = window.devicePixelRatio || 1;
  const pixelsWide = Math.round(width * ratio);
  const pixelsHigh = Math.round(height * ratio);
  if (canvas.width !== pixelsWide) canvas.width = pixelsWide;
  if (canvas.height !== pixelsHigh) canvas.height = pixelsHigh;
  const ctx = canvas.getContext("2d");
  ctx.setTransform(pixelsWide / width, 0, 0, pixelsHigh / height, 0, 0);
  ctx.fillStyle = paper;
  ctx.fillRect(0, 0, width, height);
  return { ctx, width, height };
}

function label(ctx, value, x, y, options = {}) {
  const { color = muted, align = "left", size = 11, weight = 500 } = options;
  ctx.fillStyle = color;
  ctx.font = `${weight} ${size}px system-ui, sans-serif`;
  ctx.textAlign = align;
  ctx.textBaseline = "middle";
  ctx.fillText(value, x, y);
}

function stroke(ctx, points, color, width = 1, dash = [], dashOffset = 0) {
  if (points.length < 2) return;
  ctx.beginPath();
  points.forEach(([x, y], index) => {
    if (index === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.lineWidth = width;
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.strokeStyle = color;
  ctx.setLineDash(dash);
  ctx.lineDashOffset = dashOffset;
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.lineDashOffset = 0;
}

function dot(ctx, [x, y], radius, fill, outline = fill) {
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, 2 * Math.PI);
  ctx.fillStyle = fill;
  ctx.fill();
  ctx.strokeStyle = outline;
  ctx.lineWidth = 1.4;
  ctx.stroke();
}

function diamond(ctx, [x, y], radius, color) {
  const vertices = [[x, y - radius], [x + radius, y], [x, y + radius], [x - radius, y]];
  ctx.beginPath();
  vertices.forEach(([vx, vy], index) => {
    if (index === 0) ctx.moveTo(vx, vy);
    else ctx.lineTo(vx, vy);
  });
  ctx.closePath();
  ctx.fillStyle = paper;
  ctx.fill();
  ctx.lineWidth = 1.5;
  ctx.strokeStyle = color;
  ctx.stroke();
}

function plane(ctx, [x, y], [nearX, nearY], color) {
  // The unrotated glyph points up. Screen north points up as well.
  const angle = Math.atan2(y - nearY, x - nearX) + Math.PI / 2;
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(angle);
  ctx.beginPath();
  ctx.moveTo(0, -9);
  ctx.lineTo(2, -3);
  ctx.lineTo(8, 3);
  ctx.lineTo(8, 5);
  ctx.lineTo(2, 2);
  ctx.lineTo(1.5, 6);
  ctx.lineTo(3, 8);
  ctx.lineTo(-3, 8);
  ctx.lineTo(-1.5, 6);
  ctx.lineTo(-2, 2);
  ctx.lineTo(-8, 5);
  ctx.lineTo(-8, 3);
  ctx.lineTo(-2, -3);
  ctx.closePath();
  ctx.fillStyle = color;
  ctx.fill();
  ctx.lineWidth = 1.4;
  ctx.strokeStyle = paper;
  ctx.stroke();
  ctx.restore();
}

function through(times, values, time) {
  if (time <= times[0]) return [values[0]];
  const nextIndex = times.findIndex((sampleTime) => sampleTime > time);
  if (nextIndex < 0) return values;
  const previousIndex = nextIndex - 1;
  const elapsed = (time - times[previousIndex]) / (times[nextIndex] - times[previousIndex]);
  const result = values.slice(0, nextIndex);
  if (elapsed > 0) {
    result.push(values[previousIndex].map((value, axis) =>
      value + elapsed * (values[nextIndex][axis] - value)
    ));
  }
  return result;
}

function timePoints(times, points) {
  return points.map((point, index) => [times[index], point]);
}

function track(history, forecast, truth, model) {
  const cutoff = history.at(-1);
  const nextTimes = [0, ...model.horizonsSeconds];
  const visibleHistory = through(model.historySeconds, history, Math.min(0, model.time));
  const visibleOutcome = model.showOutcome && model.time > 0
    ? through(nextTimes, [cutoff, ...truth], model.time)
    : [];
  const prediction = [cutoff, ...forecast];
  const position = model.time > 0
    ? visibleOutcome.length ? visibleOutcome : through(nextTimes, prediction, model.time)
    : visibleHistory;
  return { cutoff, visibleHistory, visibleOutcome, prediction, position };
}

function pointsByAircraft(caseData) {
  return caseData.aircraft.map((_, index) => ({
    history: caseData.history_m.map((sample) => sample[index]),
    forecast: caseData.constant_velocity_m.map((sample) => sample[index]),
    truth: caseData.truth_m.map((sample) => sample[index]),
  }));
}

function extent(values) {
  return [Math.min(...values), Math.max(...values)];
}

function stepFor(span, count) {
  const target = span / count;
  const power = 10 ** Math.floor(Math.log10(target || 1));
  return [1, 2, 2.5, 5, 10].find((multiple) => power * multiple >= target) * power;
}

function multiples(low, high, unit) {
  const values = [];
  for (let index = Math.ceil(low / unit); index <= Math.floor(high / unit); index += 1) {
    values.push(index * unit);
  }
  return values;
}

function lineOfPosition(ctx, points, project, color, historyWidth) {
  stroke(ctx, points.visibleHistory.map(project), color, historyWidth);
}

function lineOfPrediction(ctx, points, project, color, predictionWidth, dashOffset) {
  stroke(ctx, points.prediction.map(project), color, predictionWidth, [1, 5], dashOffset);
}

function lineOfOutcome(ctx, points, project) {
  if (points.visibleOutcome.length < 2) return;
  const visible = points.visibleOutcome.map(project);
  stroke(ctx, visible, paper, 4.5);
  stroke(ctx, visible, ink, 2, [5, 3]);
}

function mapFrame(ctx, width, height, bounds, unit) {
  const left = 38;
  const top = 29;
  const right = width - 18;
  const bottom = height - 34;
  const scale = Math.min((right - left) / (bounds[1] - bounds[0]),
    (bottom - top) / (bounds[3] - bounds[2]));
  const xCenter = (bounds[0] + bounds[1]) / 2;
  const yCenter = (bounds[2] + bounds[3]) / 2;
  const centerX = (left + right) / 2;
  const centerY = (top + bottom) / 2;
  const project = ([x, y]) => [centerX + (x - xCenter) * scale, centerY - (y - yCenter) * scale];
  const [lowX, highX] = [xCenter + (left - centerX) / scale, xCenter + (right - centerX) / scale];
  const [lowY, highY] = [yCenter + (centerY - bottom) / scale, yCenter + (centerY - top) / scale];

  ctx.fillStyle = "#f4f7f4";
  ctx.fillRect(left, top, right - left, bottom - top);
  for (const east of multiples(lowX, highX, unit)) {
    const [x] = project([east, 0]);
    stroke(ctx, [[x, top], [x, bottom]], east === 0 ? "#a8b9b7" : grid);
    label(ctx, String(east / 1000), x, bottom + 12, { align: "center" });
  }
  for (const north of multiples(lowY, highY, unit)) {
    const [, y] = project([0, north]);
    stroke(ctx, [[left, y], [right, y]], north === 0 ? "#a8b9b7" : grid);
    label(ctx, String(north / 1000), left - 6, y, { align: "right" });
  }
  ctx.strokeStyle = "#bdc9c5";
  ctx.lineWidth = 1;
  ctx.strokeRect(left, top, right - left, bottom - top);
  label(ctx, "North (km)", left, 15, { weight: 600 });
  label(ctx, "East (km)", right, height - 6, { align: "right", weight: 600 });

  const arrowX = right - 15;
  const arrowY = top + 22;
  label(ctx, "N", arrowX, arrowY - 9, { align: "center", color: ink, weight: 700 });
  stroke(ctx, [[arrowX, arrowY + 17], [arrowX, arrowY], [arrowX - 4, arrowY + 5]], ink, 1.4);
  stroke(ctx, [[arrowX, arrowY], [arrowX + 4, arrowY + 5]], ink, 1.4);
  return { project, left, top, right, bottom };
}

function inset(ctx, frame, boundary, encounterBounds, compact) {
  const width = compact ? 74 : 112;
  const height = compact ? 98 : 145;
  const x = frame.right - width - 10;
  const y = frame.bottom - height - 10;
  ctx.fillStyle = paper;
  ctx.fillRect(x, y, width, height);
  ctx.strokeStyle = "#aebeba";
  ctx.strokeRect(x, y, width, height);
  label(ctx, "Full I-sector", x + 8, y + 12, { weight: 650, size: 10 });

  const [minX, maxX] = extent(boundary.map((point) => point[0]));
  const [minY, maxY] = extent(boundary.map((point) => point[1]));
  const scale = Math.min((width - 16) / (maxX - minX), (height - 31) / (maxY - minY));
  const middleX = x + width / 2;
  const middleY = y + (height + 13) / 2;
  const project = ([east, north]) => [
    middleX + (east - (minX + maxX) / 2) * scale,
    middleY - (north - (minY + maxY) / 2) * scale,
  ];
  ctx.beginPath();
  boundary.map(project).forEach(([px, py], index) => {
    if (index === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  });
  ctx.closePath();
  ctx.fillStyle = "#e9efeb";
  ctx.fill();
  ctx.strokeStyle = "#849894";
  ctx.lineWidth = 1.2;
  ctx.stroke();

  const [left, top] = project([encounterBounds[0], encounterBounds[3]]);
  const [right, bottom] = project([encounterBounds[1], encounterBounds[2]]);
  ctx.fillStyle = "#b3d4ce";
  ctx.fillRect(left, top, right - left, bottom - top);
  ctx.strokeStyle = teal;
  ctx.strokeRect(left, top, right - left, bottom - top);
}

function drawBluebirdMap(ctx, width, height, model) {
  const { caseData } = model;
  const aircraft = pointsByAircraft(caseData);
  const history = aircraft.flatMap((flight) => flight.history);
  const [minX, maxX] = extent(history.map((point) => point[0]));
  const [minY, maxY] = extent(history.map((point) => point[1]));
  const bounds = [minX - 6000, maxX + 6000, minY - 2300, maxY + 2300];
  const frame = mapFrame(ctx, width, height, bounds, 5000);
  const { project } = frame;
  const tracks = aircraft.map(({ history, forecast, truth }) => track(history, forecast, truth, model));
  label(ctx, "Encounter detail", frame.right, 15, { align: "right", color: ink, weight: 650 });

  tracks.forEach((points, index) => {
    lineOfPosition(ctx, points, project, trackColors[index], 2.8);
    // Alternate the dot spacing so two aircraft can share the same ground track.
    if (model.time >= 0) lineOfPrediction(ctx, points, project, trackColors[index], 2.2, index * 3);
    if (model.time >= 0) dot(ctx, project(points.cutoff), 4, paper, trackColors[index]);
  });

  tracks.forEach((points) => lineOfOutcome(ctx, points, project));
  tracks.forEach((points, index) => {
    const trail = points.position;
    const current = project(trail.at(-1));
    const prior = project(trail.at(-2) ?? aircraft[index].history[1]);
    const headingReference = trail.length > 1
      ? prior : [2 * current[0] - prior[0], 2 * current[1] - prior[1]];
    plane(ctx, current, headingReference, trackColors[index]);
  });

  tracks.forEach((points, index) => {
    const [x, y] = project(points.position.at(-1));
    label(ctx, caseData.aircraft[index], x + (index === 0 ? 13 : -13), y, {
      align: index === 0 ? "left" : "right",
      color: trackColors[index],
      weight: 700,
      size: 12,
    });
  });
  inset(ctx, frame, caseData.sector.boundary_xy_m, bounds, width < 405);
}

function jfkBounds(caseData, cellWidth, corridorGeometry) {
  // Use the full ensemble envelope from all policies so policy and outcome toggles
  // preserve the same scale. The observed outcome is excluded from that envelope.
  const policies = Object.values(caseData.forecasts);
  const positions = [...caseData.history_m, ...caseData.constant_velocity_m,
    ...policies.flatMap((policy) => policy.paths_m.flat()), ...corridorGeometry.flatMap(row => row.points)];
  const cells = policies.flatMap((policy) => policy.occupancy.flat());
  const x = positions.map((point) => point[0]);
  const y = positions.map((point) => point[1]);
  cells.forEach(([east, north]) => {
    x.push((east - 0.5) * cellWidth, (east + 0.5) * cellWidth);
    y.push((north - 0.5) * cellWidth, (north + 0.5) * cellWidth);
  });
  const [minX, maxX] = extent(x);
  const [minY, maxY] = extent(y);
  return [minX - 400, maxX + 400, minY - 400, maxY + 400];
}

function drawJfkMap(ctx, width, height, model) {
  const { caseData, cellWidth, drawCount } = model;
  const policy = caseData.forecasts[model.policy];
  const frame = mapFrame(ctx, width, height, jfkBounds(caseData, cellWidth, model.corridorGeometry ?? []), 2000);
  const { project } = frame;
  const points = track(caseData.history_m, caseData.constant_velocity_m, caseData.truth_m, model);
  const keep = new Set(policy.kept_indices);

  for (const row of model.corridorGeometry ?? []) {
    const selected = row.id === model.corridor;
    const geometry = row.points.map(project);
    stroke(ctx, geometry, selected ? 'rgba(17, 123, 116, .22)' : 'rgba(108, 126, 140, .16)', selected ? 7 : 4);
    stroke(ctx, geometry, selected ? '#25867e' : '#718493', selected ? 1.65 : 1, [5, 4]);
  }

  if (model.time >= 0) {
    policy.paths_m.forEach((path) => {
      const deterministic = policy.paths_m.length === 1;
      stroke(ctx, [points.cutoff, ...path].map(project),
        deterministic ? teal : "rgba(17, 123, 116, 0.25)", deterministic ? 2 : 1);
    });

    // Grid counts belong to a sampled horizon. At intermediate times show the
    // nearest available horizon and choose the later sample at a midpoint.
    const selected = Math.max(1, Math.round(model.time / 5)) - 1;
    const index = Math.min(selected, policy.occupancy.length - 1);
    for (const [east, north, count] of policy.occupancy[index]) {
      const [left, top] = project([(east - 0.5) * cellWidth, (north + 0.5) * cellWidth]);
      const [right, bottom] = project([(east + 0.5) * cellWidth, (north - 0.5) * cellWidth]);
      const share = count / drawCount;
      ctx.fillStyle = `rgba(17, 123, 116, ${0.2 + 0.78 * share})`;
      ctx.strokeStyle = `rgba(17, 123, 116, ${0.45 + 0.5 * share})`;
      ctx.lineWidth = 0.65;
      ctx.fillRect(left, top, right - left, bottom - top);
      ctx.strokeRect(left, top, right - left, bottom - top);
    }
    lineOfPrediction(ctx, points, project, rust, 2);
  }

  lineOfPosition(ctx, points, project, ink, 1.8);
  caseData.history_m.forEach((point, index) => {
    if (model.historySeconds[index] <= model.time) {
      dot(ctx, project(point), keep.has(index) ? 3.2 : 1.9, keep.has(index) ? teal : paper,
        keep.has(index) ? teal : "#75898b");
    }
  });
  if (model.time >= 0) {
    const cutoff = project(points.cutoff);
    diamond(ctx, cutoff, 4, ink);
    label(ctx, "Cutoff", cutoff[0] + 8, cutoff[1] - 9, { color: ink, weight: 650 });
  }
  lineOfOutcome(ctx, points, project);
  if (points.visibleOutcome.length) dot(ctx, project(points.visibleOutcome.at(-1)), 3.1, ink, paper);
  if (model.time < 0) dot(ctx, project(points.position.at(-1)), 4, ink, paper);
}

export function drawMap(canvas, model) {
  const view = surface(canvas);
  if (!view) return;
  const { ctx, width, height } = view;
  if (model.mode === "bluebird") drawBluebirdMap(ctx, width, height, model);
  else drawJfkMap(ctx, width, height, model);
}

const signedTime = (time) => time > 0 ? `+${time}` : String(time).replace("-", "−");

function chartFrame(ctx, width, height, model, xOptions = {}) {
  const initial = model.historySeconds[0];
  const end = model.horizonsSeconds.at(-1);
  const left = xOptions.left ?? 53;
  const right = width - (xOptions.right ?? 24);
  const top = 25;
  const bottom = height - 28;
  const x = (time) => left + (time - initial) * (right - left) / (end - initial);
  const timeTicks = width < 335 ? [-55, -30, 0, 15, 30] : [-55, -40, -20, 0, 10, 20, 30];

  ctx.fillStyle = "#f1f5f2";
  ctx.fillRect(x(0), top, right - x(0), bottom - top);
  for (const tick of timeTicks) {
    stroke(ctx, [[x(tick), top], [x(tick), bottom]], tick === 0 ? "#99aba8" : grid,
      1, tick === 0 ? [3, 3] : []);
    label(ctx, signedTime(tick), x(tick), bottom + 12, { align: "center", size: 10 });
  }
  stroke(ctx, [[left, bottom], [right, bottom]], "#a8b7b4");

  return {
    left, right, top, bottom, x,
    cursor() {
      const cursorX = x(model.time);
      stroke(ctx, [[cursorX, top], [cursorX, bottom]], ink, 1.25);
      ctx.fillStyle = ink;
      ctx.beginPath();
      ctx.moveTo(cursorX - 4, top - 5);
      ctx.lineTo(cursorX + 4, top - 5);
      ctx.lineTo(cursorX, top + 1);
      ctx.closePath();
      ctx.fill();
    },
  };
}

function chartY(ctx, frame, low, high, unit, right = false, guides = true) {
  const { left, top, bottom } = frame;
  const y = (value) => bottom - (value - low) * (bottom - top) / (high - low);
  for (const tick of multiples(low, high, unit)) {
    if (guides) stroke(ctx, [[left, y(tick)], [frame.right, y(tick)]], grid);
    label(ctx, String(Number(tick.toFixed(3))).replace("-", "−"), right ? frame.right + 6 : left - 7,
      y(tick), { align: right ? "left" : "right", size: 10, color: right ? rust : muted });
  }
  return y;
}

function plotSeries(ctx, frame, y, series, color, width, style = []) {
  stroke(ctx, series.map(([time, value]) => [frame.x(time), y(value[0])]), color, width, style);
}

function toAltitude(points, divisor = 1) {
  return points.map((point) => [point[2] / divisor]);
}

export function drawAltitude(canvas, model) {
  const view = surface(canvas);
  if (!view) return;
  const { ctx, width, height } = view;
  const { caseData, historySeconds, horizonsSeconds, mode, policy, time } = model;
  const bluebird = mode === "bluebird";
  const tracks = bluebird ? pointsByAircraft(caseData) : [{
    history: caseData.history_m,
    forecast: caseData.constant_velocity_m,
    truth: caseData.truth_m,
  }];
  const altitudeUnit = bluebird ? metresPerFoot : 1;
  const data = tracks.map(({ history, forecast, truth }) =>
    track(toAltitude(history, altitudeUnit), toAltitude(forecast, altitudeUnit),
      toAltitude(truth, altitudeUnit), model));
  const allEnsemble = bluebird ? [] : Object.values(caseData.forecasts).flatMap(({ paths_m }) => paths_m);
  const z = tracks.flatMap(({ history, forecast }) => [...history, ...forecast])
    .map((point) => point[2] / altitudeUnit);
  z.push(...allEnsemble.flat().map((point) => point[2]));
  const [low, high] = extent(z);
  const padding = Math.max(bluebird ? 300 : 30, 0.15 * (high - low));
  const unit = stepFor(high - low + 2 * padding, 5);
  const frame = chartFrame(ctx, width, height, model);
  const y = chartY(ctx, frame, Math.floor((low - padding) / unit) * unit,
    Math.ceil((high + padding) / unit) * unit, unit);
  label(ctx, bluebird ? "Pressure altitude (ft)" : "Altitude from cutoff (m)", frame.left, 10, { weight: 650 });
  label(ctx, "Time (s)", frame.right, height - 5, { align: "right", size: 10 });
  const nextTimes = [0, ...horizonsSeconds];

  if (!bluebird && time >= 0) {
    caseData.forecasts[policy].paths_m.forEach((path) =>
      plotSeries(ctx, frame, y, timePoints(nextTimes, [data[0].cutoff, ...toAltitude(path)]),
        "rgba(17, 123, 116, 0.20)", 1));
  }
  data.forEach((points, index) => {
    const observedTimes = historySeconds.slice(0, points.visibleHistory.length - 1);
    observedTimes.push(Math.min(time, 0));
    const color = bluebird ? trackColors[index] : ink;
    plotSeries(ctx, frame, y, timePoints(observedTimes, points.visibleHistory), color, bluebird && index === 0 ? 3.4 : 2);
    if (time >= 0) {
      plotSeries(ctx, frame, y, timePoints(nextTimes, points.prediction),
        bluebird ? color : rust, bluebird && index === 0 ? 3 : 2, [1, 4]);
    }
    if (points.visibleOutcome.length) {
      const elapsedTimes = nextTimes.slice(0, points.visibleOutcome.length - 1);
      elapsedTimes.push(time);
      const elapsed = timePoints(elapsedTimes, points.visibleOutcome);
      plotSeries(ctx, frame, y, elapsed, paper, 4);
      plotSeries(ctx, frame, y, elapsed, ink, 1.7, [4, 3]);
    }
  });
  frame.cursor();
}

function separation(sample) {
  const [first, second] = sample;
  return [Math.hypot(first[0] - second[0], first[1] - second[1]) / 1000,
    Math.abs(first[2] - second[2]) / metresPerFoot];
}

export function drawSeparation(canvas, model) {
  const view = surface(canvas);
  if (!view || model.mode !== "bluebird") return;
  const { ctx, width, height } = view;
  const { caseData, historySeconds, horizonsSeconds, time, showOutcome } = model;
  const previous = caseData.history_m.map(separation);
  const predicted = [previous.at(-1), ...caseData.constant_velocity_m.map(separation)];
  const outcome = [previous.at(-1), ...caseData.horizontal_separation_m.map((value, index) => [
    value / 1000, caseData.vertical_separation_m[index] / metresPerFoot,
  ])];

  const past = through(historySeconds, previous, Math.min(time, 0));
  const futureTimes = [0, ...horizonsSeconds];
  const elapsed = showOutcome && time > 0 ? through(futureTimes, outcome, time) : [];
  const pastTimes = historySeconds.slice(0, past.length - 1);
  pastTimes.push(Math.min(time, 0));
  const elapsedTimes = futureTimes.slice(0, elapsed.length - 1);
  if (elapsed.length) elapsedTimes.push(time);

  const frame = chartFrame(ctx, width, height, model, { left: 39, right: 49 });
  const candidates = [...previous, ...predicted];
  const hStep = stepFor(Math.max(1, ...candidates.map(([h]) => h)), 4);
  const vStep = stepFor(Math.max(2500, ...candidates.map(([, v]) => v)), 4);
  const hTop = Math.ceil(Math.max(hStep, ...candidates.map(([h]) => h)) / hStep) * hStep;
  const vTop = Math.ceil(Math.max(vStep, 2500, ...candidates.map(([, v]) => v)) / vStep) * vStep;
  const horizontalY = chartY(ctx, frame, 0, hTop, hStep);
  const verticalY = chartY(ctx, frame, 0, vTop, vStep, true, false);
  label(ctx, "Horizontal (km)", frame.left, 10, { color: teal, weight: 650, size: 10 });
  label(ctx, "Vertical (ft)", frame.right, 10, { align: "right", color: rust, weight: 650, size: 10 });
  label(ctx, "Time (s)", frame.right, height - 5, { align: "right", size: 10 });

  [horizontalY, verticalY].forEach((y, index) => {
    const values = (rows) => rows.map((row) => [row[index]]);
    const color = trackColors[index];
    plotSeries(ctx, frame, y, timePoints(pastTimes, values(past)), color, 2);
    if (time >= 0) {
      plotSeries(ctx, frame, y, timePoints(futureTimes, values(predicted)), color, 2.1, [1, 4]);
    }
    if (elapsed.length > 0) {
      const points = timePoints(elapsedTimes, values(elapsed));
      plotSeries(ctx, frame, y, points, paper, 4);
      plotSeries(ctx, frame, y, points, color, 2, [5, 3]);
    }
    const current = elapsed.at(-1) ?? (time > 0
      ? through(futureTimes, predicted, time).at(-1) : past.at(-1));
    dot(ctx, [frame.x(time), y(current[index])], 3.2, paper, color);
  });
  frame.cursor();
}
