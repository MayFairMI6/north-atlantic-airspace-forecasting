import { drawMap, drawAltitude, drawSeparation } from './plots.js';

const byId = id => document.getElementById(id);
const setText = (id, value) => { byId(id).textContent = value; };
const formatSeconds = value => value > 0 ? `+${value} s` : `${value} s`;
const percent = fraction => `${Math.round(100 * fraction)}%`;
const feet = metres => Math.round(metres / 0.3048).toLocaleString('en-US');
const scenarioLabels = {
  overflier: 'Same-level crossing',
  climber: 'Vertically separated crossing',
};
const MIN_TIME = -55;
const MAX_TIME = 30;
const PLAYBACK_RATE = 6;

let dataset;
const state = {
  mode: 'bluebird', corridor: 'archive', caseIndex: 0, policy: 'recent', time: 0, showOutcome: false,
};
let loop = null;
let previousFrame;

const legacyPolicies = [
  ['recent', 'Recent'], ['spaced', 'Evenly spaced'],
  ['change_selected', 'Change-selected'], ['cv_residual', 'Constant velocity + residuals'],
];
const twinLabels = {
  track_only: 'Track-only flow', corridor_conditioned: 'Corridor-conditioned flow',
  cv: 'Constant velocity', corridor_baseline: 'Along-corridor baseline',
};
const isTwin = () => state.mode === 'jfk' && state.corridor !== 'archive';
const currentCorridor = () => dataset.twin?.corridors.find(row => row.id === state.corridor);

function selectMode(mode) {
  state.mode = mode;
  const bluebird = mode === 'bluebird';
  const corridors = dataset.twin?.corridors ?? [];
  byId('bluebird-mode').setAttribute('aria-pressed', String(bluebird));
  byId('jfk-mode').setAttribute('aria-pressed', String(!bluebird));
  const hasTwin = !bluebird && corridors.length > 0;
  byId('corridor-label').hidden = !hasTwin;
  byId('corridor-select').hidden = !hasTwin;
  byId('corridor-select').replaceChildren(
    ...corridors.map(row => new Option(row.label, row.id)), new Option('Archived JFK comparison', 'archive'));
  state.corridor = hasTwin ? corridors[0].id : 'archive';
  byId('corridor-select').value = state.corridor;
  configureView();
}

function activeCases() {
  if (state.mode === 'bluebird') return dataset.bluebird;
  return isTwin() ? currentCorridor().cases : dataset.jfk;
}

function configureView() {
  pause();
  state.caseIndex = 0;
  resetCase();
  const bluebird = state.mode === 'bluebird';
  const twin = isTwin();
  for (const id of ['policy-select', 'policy-label', 'occupancy-panel', 'velocity-legend']) {
    byId(id).hidden = bluebird;
  }
  byId('separation-panel').hidden = !bluebird;
  byId('corridor-legend').hidden = !twin;
  setText('case-label', bluebird ? 'Encounter' : 'Recorded flight');
  setText('policy-label', twin ? 'Forecast' : 'History selection');
  setText('map-title', bluebird ? 'Simulated I-sector' : twin ? 'JFK approach corridors' : 'JFK occupancy map');
  setText('altitude-title', bluebird ? 'Pressure altitude' : 'Altitude change from cutoff');
  setText('forecast-legend', bluebird ? 'Constant-velocity forecast' : 'Selected forecast');
  setText('coverage-kind', twin ? 'Forecast coverage' : 'Occupancy');
  setText('source-note', bluebird
    ? 'Bluebird simulation · five-second states · movement between states is interpolated'
    : twin ? 'EUROCONTROL / OpenSky recorded arrivals · local historical replay'
      : 'EUROCONTROL / OpenSky tracks · previously inspected JFK cohorts');
  const cases = activeCases();
  byId('case-select').replaceChildren(...cases.map((item, index) => new Option(
    bluebird ? scenarioLabels[item.scenario] : twin ? item.label
      : `${item.cohort === 'original' ? 'Original' : 'Later'} ${item.phase}`,
    String(index),
  )));
  const options = twin ? Object.keys(cases[0].forecasts).map(key => [key, twinLabels[key]])
    : legacyPolicies;
  byId('policy-select').replaceChildren(...options.map(([key, label]) => new Option(label, key)));
  state.policy = options[0][0];
  render();
}

function resetCase() {
  state.time = 0;
  state.showOutcome = false;
  byId('outcome').checked = false;
}

function showJfkSummary(model) {
  const { caseData, policy, time, drawCount, cellWidth } = model;
  const arm = caseData.forecasts[policy];
  const metrics = arm.cohort_metrics;
  setText('altitude-summary', 'Metres above or below the last observation.');
  setText('score-count', metrics.flights ? String(metrics.flights) : '—');
  const confirmation = dataset.jfk_confirmation?.[caseData.phase];
  const context = policy === 'recent' && confirmation && time >= 0
    ? ` On fresh JFK dates, the +30 s grid covered ${percent(confirmation.coverage_30s)} of ${confirmation.flights} ${caseData.phase} outcomes.`
    : '';
  setText('occupancy-note', isTwin()
    ? metrics.flights ? 'Coverage and area use the validation-fit 80% disk on the test cohort. The replay shows one training seed for learned forecasts.'
      : 'Feasibility replay. The cross-corridor test requires additional eligible flights.'
    : 'Coverage and area above use the previously inspected cohort and cells containing at least 80% of the draws. Cell shares are uncalibrated.' + context);
  if (time < 0) {
    setText('occupancy-time', 'forecast cutoff');
    setText('occupancy-status', 'Advance to the cutoff to view the forecast.');
    for (const id of ['cell-share', 'coverage', 'region-area']) setText(id, '—');
    setText('map-summary', 'Recorded history before the forecast cutoff.');
    return;
  }
  const index = Math.max(0, Math.min(model.horizonsSeconds.length - 1, Math.round(time / 5) - 1));
  const horizon = model.horizonsSeconds[index];
  const cells = arm.occupancy[index];
  const share = cells.length ? Math.max(...cells.map(cell => cell[2])) / drawCount : null;
  const score = metrics.horizons[String(horizon)];
  setText('occupancy-time', formatSeconds(horizon));
  setText('occupancy-status', share === null ? 'Deterministic point forecast'
    : `${cellWidth} m cells · share of ${drawCount} forecast paths`);
  setText('cell-share', share === null ? '—' : percent(share));
  setText('coverage', score ? percent(score.coverage) : '—');
  setText('region-area', score ? `${(score.area_m2 / 1_000_000).toFixed(2)} km²` : '—');
  setText('map-summary', share === null ? `Point forecast at ${formatSeconds(horizon)}.`
    : `At ${formatSeconds(horizon)}, ${cells.length} cells contain forecast paths. The highest cell share is ${percent(share)}.`);
}

function showBluebirdSummary(model) {
  const { caseData, time, showOutcome } = model;
  const isHistory = time <= 0;
  const useOutcome = showOutcome && !isHistory;
  const range = isHistory ? caseData.history_m : useOutcome ? caseData.truth_m : caseData.constant_velocity_m;
  // Resolve the same interpolated position as the moving aircraft markers.
  // Display each separation from that pair, in the shared projected frame.
  const frames = isHistory ? range : [caseData.history_m.at(-1), ...range];
  const position = Math.min(frames.length - 1, isHistory ? (time + 55) / 5 : time / 5);
  const lower = Math.floor(position);
  const next = Math.min(frames.length - 1, lower + 1);
  const fraction = position - lower;
  const [a, b] = frames[lower].map((point, aircraft) =>
    point.map((value, axis) => value + fraction * (frames[next][aircraft][axis] - value)));
  const horizontal = Math.hypot(a[0] - b[0], a[1] - b[1]);
  const vertical = Math.abs(a[2] - b[2]);
  const provenance = isHistory ? 'History' : useOutcome ? 'Simulated outcome' : 'Constant-velocity forecast';
  const summary = `${provenance} · ${(horizontal / 1000).toFixed(2)} km horizontal · ${feet(vertical)} ft vertical`;
  setText('altitude-summary', `AIR0 ${feet(a[2])} ft · AIR1 ${feet(b[2])} ft`);
  setText('separation-summary', summary);
  setText('map-summary', summary);
}

function render() {
  const bluebird = state.mode === 'bluebird';
  const caseData = activeCases()[state.caseIndex];
  const corridorGeometry = isTwin() ? dataset.twin.corridors.map(row => ({
    id: row.id,
    points: row.centerline_m.map(([east, north]) => [east - caseData.origin_xy_m[0], north - caseData.origin_xy_m[1]]),
  })) : [];
  const model = {
    ...state, caseData, corridorGeometry, historySeconds: dataset.history_seconds, horizonsSeconds: dataset.horizons_seconds,
    cellWidth: dataset.cell_width_m, drawCount: dataset.draw_count,
  };
  const second = Math.round(state.time);
  byId('time').value = second;
  byId('time').setAttribute('aria-valuetext', formatSeconds(second));
  setText('time-output', formatSeconds(second));
  byId('outcome-legend').hidden = !state.showOutcome || state.time <= 0;
  setText('map-detail', bluebird
    ? 'Simulated tracks · constant-velocity forecast'
    : isTwin() ? currentCorridor().provenance + ' · cutoff-centred metric grid'
      : 'Cutoff-centred ground grid · empirical ensemble shares');
  drawMap(byId('map'), model);
  drawAltitude(byId('altitude'), model);
  if (bluebird) {
    drawSeparation(byId('separation'), model);
    showBluebirdSummary(model);
  } else {
    showJfkSummary(model);
  }
}

function pause() {
  if (loop !== null) cancelAnimationFrame(loop);
  loop = null;
  previousFrame = undefined;
  setText('play-label', 'Play');
  byId('play').firstElementChild.textContent = '▶';
}

function advance(frame) {
  if (previousFrame !== undefined) {
    const elapsed = Math.min((frame - previousFrame) / 1000, 0.1);
    state.time = Math.min(MAX_TIME, state.time + elapsed * PLAYBACK_RATE);
  }
  previousFrame = frame;
  render();
  if (state.time === MAX_TIME) pause();
  else loop = requestAnimationFrame(advance);
}

function play() {
  if (loop !== null) {
    pause();
    return;
  }
  if (state.time === MAX_TIME) state.time = MIN_TIME;
  setText('play-label', 'Pause');
  byId('play').firstElementChild.textContent = 'Ⅱ';
  loop = requestAnimationFrame(advance);
}

async function start() {
  const embedded = byId('replay-data');
  if (embedded) {
    dataset = JSON.parse(embedded.textContent);
  } else {
    const response = await fetch('./data.json');
    if (!response.ok) throw new Error(`Replay data returned ${response.status}`);
    dataset = await response.json();
  }
  if (dataset.schema_version !== 1) throw new Error('Unsupported replay data format');
  byId('replay').hidden = false;
  byId('bluebird-mode').addEventListener('click', () => selectMode('bluebird'));
  byId('jfk-mode').addEventListener('click', () => selectMode('jfk'));
  byId('corridor-select').addEventListener('change', event => {
    state.corridor = event.target.value;
    configureView();
  });
  byId('case-select').addEventListener('change', event => {
    pause();
    state.caseIndex = Number(event.target.value);
    resetCase();
    render();
  });
  byId('policy-select').addEventListener('change', event => {
    state.policy = event.target.value;
    render();
  });
  byId('time').addEventListener('input', event => {
    pause();
    state.time = Number(event.target.value);
    render();
  });
  byId('cutoff').addEventListener('click', () => {
    pause();
    state.time = 0;
    render();
  });
  byId('outcome').addEventListener('change', event => {
    state.showOutcome = event.target.checked;
    render();
  });
  byId('play').addEventListener('click', play);
  new ResizeObserver(render).observe(byId('replay'));
  selectMode('bluebird');
}

start().catch(error => {
  console.error(error);
  byId('replay').hidden = true;
  byId('load-error').hidden = false;
  setText('load-error', 'The replay data could not be loaded. Open the self-contained replay file or serve this folder locally.');
});
