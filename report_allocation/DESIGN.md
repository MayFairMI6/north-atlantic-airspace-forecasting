# Extra position reports: allocation task and autonomy ladder (design note, work in progress)

## Question
Oceanic aircraft that rely on ADS-C report their position every few minutes. A controller can ask chosen
aircraft for an extra report (a demand contract, or a shorter periodic interval). With a budget of B extra
reports per traffic snapshot, which aircraft should get them so that the most near-conflicts are flagged in
time? How much freedom should an agent get in that choice, and does the best level change when the
forecaster moves from Gander-Shanwick to Santa Maria-Shanwick?

## Data, as checked in the repository
- Both sites use OpenSky's public satellite ADS-C archive (basic position reports): Gander-Shanwick 2023
  held-out windows (455), Santa Maria-Shanwick Jan to Apr 2025 (1,286). Report gaps: about 7.5 min typical and
  14 min for the slowest tenth (Gander cadence audit); about 9.6 and 19 min at Santa Maria.
- OpenSky hears only part of ADS-C traffic, so these gaps may be wider than what controllers see (unverified).
- Equipped aircraft in Gander and Shanwick have had space-based ADS-B surveillance since March 2019, so the
  extra-report budget is framed for aircraft that rely on ADS-C.
- Real traffic in the saved windows is too thin to score conflicts: a median of one aircraft in view at a time,
  five at most, and no same-level pair inside 23 NM.

## Sources on how extra reports work
- ICAO GOLD material (presentation "ADS-C and CPDLC: data link in practice"): the ATS unit sets the periodic
  reporting interval and can replace it with a new request; a demand contract returns one report on request.
- ICAO-hosted Australian flight-tracking evaluation (Aug 2015): the controller can change the tracking period at
  any time and request a single report; ADS-C use "can potentially increase data communications costs,
  including satcom costs".
- Not verified: the NAT-specific periodic interval in NAT Doc 007 (the file could not be fetched here) and any
  per-report price. Do not state a price in the paper without a source.

## What is built (NumPy only, no model calls)
- `windows.py`: loads the recorded windows into one flat frame per site.
- `forecasts.py`: two reporting states from real reports only. Sparse = the newest recorded report is withheld;
  extra = that report is available. Two forecasters share one interface: flow matching (main) and two-report
  constant velocity with Gander calibration error rates (NumPy stand-in).
- `flow.py`: the repository's flow recipe, fitted once per state on the Gander development windows (sparse reads
  two reports, extra reads three). Saved draws are in `results/flow_draws/` with error and coverage diagnostics.
- `snapshots.py`: stacked snapshots, one window per UTC day within one hour of the same time of day (keeps the
  day's flow direction). Encounters are constructed; motion, report timing and forecast errors are real.
- `conflicts.py`: near-conflict = same level (within 1,000 ft) and horizontal distance below 50 NM before the
  earlier next report (a distance proxy, not the full NAT rule set). Pairs already inside the threshold are
  excluded. A pair is flagged when at least 20% of draw pairs come within the threshold.
- `features.py`: sparse-state tables (report age, estimated position, speed, track, level, predicted closest
  approach, closure rate, forecast conflict share). Rules and agent prompts read only these.
- `policies.py`: rules (closest approach, oldest report, forecast risk, borderline risk), random, and the exact
  hindsight-best allocation (enumeration over aircraft whose report can change a flag).
- `run_baselines.py`: runs both sites for budgets 1, 2, 4, 8.

## Forecaster change (2026-12-23)
The earlier plan fed the three-report model a four-report prefix for the sparse state. Re-reading the archive
showed that only 89 of 455 Gander-Shanwick held-out windows, 85 of 273 development and 10 of 73 calibration
windows have a contiguous earlier report (739 of 1,286 at Santa Maria); the previous report is usually from
another flight. The sparse state therefore has its own fit of the same recipe on two reports, and no window
is dropped.

## Baselines
Full runs (400 snapshots per site, flow and stand-in, 50 and 23 NM) with day-resampled intervals are in
`results/baselines_v1/`. `results/trial_60/` is the earlier smoke test with the stand-in forecaster.

## Agent levels
`agents.py` (prompts and tools), `llm.py` (cumulative spending cap, resumable ledger), `run_agents.py`
(dry run and scoring), `test_allocation.py` (offline). Levels see only sparse-state tables. The self-chosen
level's choice reuses the chosen level's identical requests, so those calls are paid once. The full
procedure was written after the 60-snapshot trial had been seen, so it is not blind to that result.
A 5-snapshot-per-site live check (88 calls, 2026-12-26) showed the free agent spending its turns rebuilding the
pair table one aircraft at a time and hitting the turn limit. Before the full run it was given the same tables
as levels 3 and 4, so levels differ in autonomy and not in information. The change followed from the tool logs;
the check's scores (11 near-conflicts) had been printed but were not used. No other prompt was changed.
`next_report_in_min` is the recorded time to the next report; it is shown to every policy as if the periodic
reporting schedule were known to the controller.

## Autonomy ladder (estimated calls, budget 4, 400 snapshots x 2 sites)
1. Fixed rule: closest approach. 0 calls.
2. Shortlist: agent picks 4 from the rule's top 8. 800 calls.
3. Partial guidance: agent gets the pair table and decides how to combine it. 800 calls.
4. Full procedure: step-by-step scoring instructions. 800 calls.
5. Free agent with tools (forecast draws, pair queries): about 3 to 5 calls per snapshot, 2,400 to 4,000.
6. Self-chosen level per snapshot: 1 to 2 calls per snapshot, 800 to 1,600.
Run `python -m report_allocation.run_agents --study STUDY --snapshots N` for the current estimate
(no key, no network).
