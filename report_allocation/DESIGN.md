# Extra position reports: allocation task and autonomy ladder (design note, work in progress)

## Research question
When only a few extra position reports can be requested over the North Atlantic, does giving an AI agent more
freedom over **who** to ask, and **when**, flag more developing near-conflicts in time, with fewer false flags,
than a simple rule that asks about the most uncertain pairs?

- **Q1, who (recorded traffic, done):** one decision, 4 reports, six levels of autonomy, two boundaries.
- **Q2, when (Bluebird, proposed):** a shared budget over an hour, with the option to wait.

Aim: find the least autonomy that is worth its cost, and the conditions under which more would be.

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
The first full run was stopped at about 250 of 800 snapshots ($0.82 at most). Its prompts did not say that pairs
already inside the threshold are left out of scoring, and 32 to 49% of picks went to aircraft whose only close
pairs were such pairs. Its scores were never computed. The prompts now state the scoring rule, the procedure
skips those pairs, and the fixed rule (and the shortlist built from it) ranks only pairs still outside the
threshold. The `closest_approach` row in `results/baselines_v1/` is the earlier rule without that exclusion.
`results/agents_v2/` is the corrected run.

Fixed before the corrected run: budget 4, 50 NM, 20% cutoff, 400 snapshots per site, `gpt-6-luna` at low effort.
Main comparison: each agent level minus the borderline-risk rule (a free rule, applied to the same pairs), caught
and false flags, per site. Secondary: minus the fixed rule; other cutoffs; catches with 2 and 5 minutes of
warning; Brier score; agreement with the procedure computed in code.

Limits on what this can show: encounters are stacked across days and did not happen; the 400 snapshots reuse
flights (121 distinct conflicting pairs from 29 days at Gander, 231 from 74 days at Santa Maria); in 60% of
Gander and 46% of Santa Maria snapshots no extra report can change any flag; half the conflicts begin within
about 5 minutes (Gander) or 4 minutes (Santa Maria) of the decision.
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

## Q1 result (`results/agents_v2/`, 2026-12-26)
800 snapshots, 0 failed requests, $2.42. No level clearly beats the free borderline-risk rule at either site on
caught conflicts or false flags; every interval includes zero. Against the weaker closest-approach rule,
partial guidance has fewer false flags at both sites (Gander-Shanwick -31 [-70, -3], Santa Maria-Shanwick
-34 [-69, -6]) with no clear change in catches. The free agent used 3.7 times the calls of a one-call level
without a clear gain. There is no clear evidence that the best level differs between sites. Intervals are not
adjusted for multiple comparisons.

## Bluebird check (`results/bluebird_check_v1/`, no model calls)
`bluebird_airspace.py` flies about 24 aircraft on one clock; `bluebird_check.py` compares them with recorded
flights. One turn scale per site was set from odd recorded days (1.1, 1.3) and checked on even days with a new seed.
Constant-velocity error, median km, simulated vs recorded even days: Gander-Shanwick sparse 11.8 vs 11.6, extra
4.6 vs 5.8; Santa Maria-Shanwick sparse 8.7 vs 9.8, extra 2.2 vs 2.7. The match is close for the sparse state;
errors after an extra report are about 20% too small.
With one decision per scenario, 40 scenarios gave 29 near-conflicts, and the hindsight-best choice caught no more
than the rules at either site (it only removed false flags). A one-decision Bluebird run would repeat Q1, so
agents should not be run on it.

## Q2 protocol (proposed, not run)
One simulated hour, about 24 aircraft, a decision every 5 minutes, 8 extra reports for the hour; unused reports can
be kept. Scenario seeds are independent, so the scenario is the unit for intervals.
Policies: borderline rule spent evenly; borderline rule that waits until a pair is uncertain enough; partial
guidance; full procedure; free agent; hindsight-best schedule (exact or a stated bound).
Main outcome: near-conflicts first flagged at least 5 minutes before loss of separation. Secondary: false flags,
reports used, calls and cost.
Gate before any model call: over 100 scenarios per site, the hindsight schedule must beat the better rule on the
main outcome with an interval above zero. If it does not, timing has no room to matter and Q2 ends there.

What each outcome would show:
- agents beat the waiting rule: freedom over timing is worth paying for in this simulated setting;
- agents match it: a simple rule is enough for both who and when;
- agents do worse: freedom over timing has a cost, with the logs showing whether they spend early or hoard.

Bluebird evidence is about simulated traffic with turns and speeds drawn from recorded flights. It cannot show
how often conflicts occur in real oceanic traffic, or how controllers would act.
