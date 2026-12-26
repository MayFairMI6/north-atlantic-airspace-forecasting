# Extra-report allocation: agent levels

Model gpt-6-luna (reasoning low), budget 4 extra reports per snapshot, 50 NM, flow-matching forecasts. Total ledger spend $0.0312.

Differences are total pairs with a 95% interval from resampling UTC days.

## gander_shanwick

5 snapshots, 6 developing near-conflicts.

| Policy | caught | false flags | caught per extra report, over none | false flags removed per extra report | caught minus rule | false flags minus rule | calls | cost USD | invalid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| no_extra_reports | 6 | 4 | - | - | +0 [+0, +0] | +0 [+0, +0] | 0 | 0.0000 | 0 |
| fixed_rule | 6 | 4 | +0.0000 | +0.0000 | +0 [+0, +0] | +0 [+0, +0] | 0 | 0.0000 | 0 |
| shortlist | 6 | 4 | +0.0000 | +0.0000 | +0 [+0, +0] | +0 [+0, +0] | 5 | 0.0022 | 0 |
| partial_guidance | 6 | 3 | +0.0000 | +0.0500 | +0 [+0, +0] | -1 [-5, +0] | 5 | 0.0023 | 0 |
| full_procedure | 6 | 4 | +0.0000 | +0.0000 | +0 [+0, +0] | +0 [+0, +0] | 5 | 0.0030 | 0 |
| free_agent | 6 | 3 | +0.0000 | +0.0500 | +0 [+0, +0] | -1 [-5, +0] | 25 | 0.0070 | 0 |
| self_chosen | 6 | 4 | +0.0000 | +0.0000 | +0 [+0, +0] | +0 [+0, +0] | 18 | 0.0053 | 0 |
| best_in_hindsight | 6 | 3 | +0.0000 | +0.5000 | +0 [+0, +0] | -1 [-5, +0] | 0 | 0.0000 | 0 |

Level chosen by the self-chosen agent: {'4': 3, '5': 2}

## santa_maria_shanwick

5 snapshots, 5 developing near-conflicts.

| Policy | caught | false flags | caught per extra report, over none | false flags removed per extra report | caught minus rule | false flags minus rule | calls | cost USD | invalid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| no_extra_reports | 5 | 5 | - | - | +0 [+0, +0] | +0 [+0, +0] | 0 | 0.0000 | 0 |
| fixed_rule | 5 | 5 | +0.0000 | +0.0000 | +0 [+0, +0] | +0 [+0, +0] | 0 | 0.0000 | 0 |
| shortlist | 5 | 5 | +0.0000 | +0.0000 | +0 [+0, +0] | +0 [-5, +5] | 5 | 0.0023 | 0 |
| partial_guidance | 4 | 4 | -0.0500 | +0.0500 | -1 [-7, +0] | -1 [-8, +5] | 5 | 0.0022 | 0 |
| full_procedure | 5 | 6 | +0.0000 | -0.0500 | +0 [+0, +0] | +1 [+0, +6] | 5 | 0.0029 | 0 |
| free_agent | 5 | 4 | +0.0000 | +0.0500 | +0 [+0, +0] | -1 [-6, +0] | 23 | 0.0077 | 0 |
| self_chosen | 5 | 6 | +0.0000 | -0.0500 | +0 [+0, +0] | +1 [+0, +6] | 16 | 0.0059 | 0 |
| best_in_hindsight | 5 | 2 | +0.0000 | +0.5000 | +0 [+0, +0] | -3 [-10, +0] | 0 | 0.0000 | 0 |

Level chosen by the self-chosen agent: {'5': 2, '4': 2, '1': 1}

The self-chosen row's calls and cost include the chosen level's calls, which are shared with that level's row and paid once.
