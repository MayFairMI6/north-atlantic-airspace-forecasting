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
  extra = that report is available. Stand-in forecaster: two-report constant velocity plus Gander calibration
  error rates (73 windows), so uncertainty grows with report age.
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

## Trial (60 snapshots per site, results/trial_60/REPORT.md)
Extra reports mostly cut false flags rather than add caught conflicts at 50 NM. Santa Maria shows more room:
every aircraft extra catches 69/69 vs 63/69 with none. The borderline-risk rule comes closest to the hindsight
best. Treat as a smoke test only: 60 snapshots, stand-in forecaster.

## Left to do (effort estimates)
1. Full baseline run (400 snapshots per site), 23 NM sensitivity and day-level uncertainty: 3 to 5 h.
2. Flow-matching forecasts in the sparse state: needs torch and 4-report prefixes re-extracted from the
   archive: 6 to 10 h after install approval.
3. Ladder prompts, response schema, parser and dry-run cost counter (levels below): 8 to 12 h.
4. Agent runs and analysis: 6 to 10 h plus spend approval.

## Autonomy ladder (estimated calls, budget 4, 400 snapshots x 2 sites)
1. Fixed rule: closest approach. 0 calls.
2. Shortlist: agent picks 4 from the rule's top 8. 800 calls.
3. Partial guidance: agent gets the pair table and decides how to combine it. 800 calls.
4. Full procedure: step-by-step scoring instructions. 800 calls.
5. Free agent with tools (forecast draws, pair queries): about 3 to 5 calls per snapshot, 2,400 to 4,000.
6. Self-chosen level per snapshot: 1 to 2 calls per snapshot, 800 to 1,600.
A budget sweep (1, 2, 4, 8) multiplies levels 2 to 6 by four. These are estimates; count tokens in a dry run
before any spending.
