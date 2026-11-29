# Bluebird replay validation across seeds

The local Bluebird DT 0.4.0 run passed the replay timing and separation checks in 20 simulations and 60 forecast windows. Five seeds (0, 1, 2, 11, 41) were run in each `TwoAircraft` mode. The `random` mode produced one overflier, two climbers and two descenders. Every run recorded both aircraft from simulator time 0 to 1,200 s at 5 s intervals.

The audit used the same fixed cutoffs in every run.

| Simulator cutoff | Observed timestamps (5 s spacing) | Future timestamps (5 s spacing) |
| --- | --- | --- |
| 300 s | 245–300 s | 305–330 s |
| 585 s | 530–585 s | 590–615 s |
| 900 s | 845–900 s | 905–930 s |

Every forecast accepted only the 12 observed positions through cutoff. Across the six scored times (+5 to +30 s), the shared constant-velocity baseline matched an independent extrapolation from the final 5 s of history. The two original seed-41 fixtures matched their stored histories, futures, forecasts, and separation values exactly. Rerunning the original exporter also reproduced its JSON byte for byte. Both fixtures use simulator cutoff 585 s and show their closest sampled approach at +15 s, with 0 m horizontal separation and 0 ft (overflier) or 2,000 ft (climber) vertical separation.

Across all 4,820 paired samples, the horizontal distance in the replay's local projection matched the WGS84 geodesic within 1.15 × 10⁻⁹ m. The vertical difference matched Bluebird's conversion of 100 ft (30.48 m) of pressure altitude per flight-level unit within 7.4 × 10⁻¹³ m. Every run crossed at 600 s with zero sampled horizontal separation. Vertical separation at that instant ranged from 0 to 8,000 ft across the batch.

The runs assign the aircraft to either direction along a single straight route. Each aircraft stayed at its entry flight level for the entire logged span, including the nominal climber and descender cases. This checks replay geometry, timestamp handling, and altitude conversion for straight, level synthetic tracks. Forecasting a maneuver or estimating real-world separation risk requires different evidence.

## Reproduce locally

From the project root, use the local Bluebird 0.4.0 environment. The two processes below produced byte-identical exports, including the full-trajectory digests. The saved file's SHA-256 is `395d3e3b61e7613ce31a9179b0522fc67d5bb51a416e172a1d52bfd1ad9ff313`.

```sh
run_dir=$(mktemp -d)
bluebird_python=/Users/mayfairmi6/Downloads/BluebirdATC-v0.4.0/.venv/bin/python
PYTHONHASHSEED=11 "$bluebird_python" scripts/audit_bluebird_replay_variation.py --out "$run_dir/first.json"
PYTHONHASHSEED=73 "$bluebird_python" scripts/audit_bluebird_replay_variation.py --out "$run_dir/second.json"
cmp "$run_dir/first.json" "$run_dir/second.json"
```

[Audit data](audit.json) · [Audit script](../../../scripts/audit_bluebird_replay_variation.py)
