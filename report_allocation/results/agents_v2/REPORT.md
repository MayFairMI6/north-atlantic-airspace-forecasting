# Extra-report allocation: agent levels

Model gpt-6-luna (reasoning low), 4 extra reports per snapshot, 50 NM, flow-matching forecasts, flag cutoff 20%. Ledger spend $2.42.

Intervals are 95%, from resampling UTC days, and are not adjusted for the number of comparisons.

## gander_shanwick

400 snapshots, 372 near-conflicts (121 distinct aircraft pairs) from 29 days.

| Policy | caught | false flags | extra caught per report | false flags removed per report | Brier x1000 | calls | USD | invalid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| no_extra_reports | 297 | 243 | - | - | 12.84 | 0 | 0.00 | 0 |
| every_aircraft | 283 | 108 | -0.0015 | +0.0144 | 11.28 | 0 | 0.00 | 0 |
| borderline_rule | 289 | 140 | -0.0050 | +0.0644 | 12.17 | 0 | 0.00 | 0 |
| procedure_in_code | 285 | 146 | -0.0075 | +0.0606 | 12.15 | 0 | 0.00 | 0 |
| best_in_hindsight | 299 | 103 | +0.0069 | +0.4844 | 11.09 | 0 | 0.00 | 0 |
| fixed_rule | 290 | 154 | -0.0044 | +0.0556 | 11.77 | 0 | 0.00 | 0 |
| shortlist | 287 | 129 | -0.0063 | +0.0715 | 11.58 | 400 | 0.17 | 5 |
| partial_guidance | 285 | 123 | -0.0075 | +0.0750 | 11.62 | 400 | 0.18 | 0 |
| full_procedure | 287 | 146 | -0.0063 | +0.0607 | 11.91 | 400 | 0.22 | 3 |
| free_agent | 282 | 131 | -0.0094 | +0.0700 | 11.84 | 1470 | 0.58 | 0 |
| self_chosen | 284 | 142 | -0.0081 | +0.0632 | 12.02 | 838 | 0.27 | 2 |
| random | 294.9 | 219.5 | | | | 0 | 0.00 | 0 |

| Policy | caught, minus fixed rule | false flags, minus fixed rule | caught, minus borderline rule | false flags, minus borderline rule |
|---|---:|---:|---:|---:|
| borderline_rule | -1 [-12, +7] | -14 [-62, +34] | +0 [+0, +0] | +0 [+0, +0] |
| procedure_in_code | -5 [-17, +2] | -8 [-43, +28] | -4 [-13, +5] | +6 [-25, +40] |
| best_in_hindsight | +9 [-2, +31] | -51 [-99, -14] | +10 [+0, +38] | -37 [-69, -10] |
| fixed_rule | +0 [+0, +0] | +0 [+0, +0] | +1 [-7, +12] | +14 [-34, +62] |
| shortlist | -3 [-14, +5] | -25 [-59, +2] | -2 [-11, +7] | -11 [-43, +16] |
| partial_guidance | -5 [-19, +5] | -31 [-70, -3] | -4 [-18, +4] | -17 [-52, +12] |
| full_procedure | -3 [-16, +7] | -8 [-44, +25] | -2 [-13, +15] | +6 [-23, +37] |
| free_agent | -8 [-25, +3] | -23 [-59, +5] | -7 [-21, +0] | -9 [-39, +13] |
| self_chosen | -6 [-20, +2] | -12 [-41, +15] | -5 [-19, +5] | +2 [-31, +34] |

Caught / false flags at other cutoffs, and catches with minimum warning:

| Policy | cutoff 0.1 | cutoff 0.2 | cutoff 0.3 | cutoff 0.5 | 2+ min warning (of 317) | 5+ min warning (of 177) |
|---|---:|---:|---:|---:|---:|---:|
| no_extra_reports | 325 / 477 | 297 / 243 | 286 / 148 | 266 / 52 | 242 | 105 |
| every_aircraft | 297 / 200 | 283 / 108 | 273 / 67 | 265 / 26 | 228 | 98 |
| borderline_rule | 300 / 234 | 289 / 140 | 282 / 111 | 268 / 48 | 234 | 103 |
| procedure_in_code | 307 / 265 | 285 / 146 | 278 / 98 | 268 / 48 | 230 | 99 |
| best_in_hindsight | 322 / 376 | 299 / 103 | 286 / 82 | 266 / 33 | 244 | 107 |
| fixed_rule | 309 / 336 | 290 / 154 | 280 / 89 | 266 / 39 | 235 | 101 |
| shortlist | 305 / 287 | 287 / 129 | 279 / 85 | 269 / 40 | 232 | 100 |
| partial_guidance | 305 / 281 | 285 / 123 | 279 / 79 | 268 / 38 | 230 | 99 |
| full_procedure | 309 / 271 | 287 / 146 | 279 / 97 | 268 / 42 | 232 | 99 |
| free_agent | 300 / 273 | 282 / 131 | 277 / 89 | 268 / 40 | 227 | 97 |
| self_chosen | 304 / 282 | 284 / 142 | 277 / 94 | 266 / 42 | 229 | 98 |

Agent picks matching the procedure computed in code: 73%. Levels picked by the self-chosen agent: {'1': 62, '3': 34, '4': 268, '5': 36}.

## santa_maria_shanwick

400 snapshots, 394 near-conflicts (231 distinct aircraft pairs) from 74 days.

| Policy | caught | false flags | extra caught per report | false flags removed per report | Brier x1000 | calls | USD | invalid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| no_extra_reports | 325 | 287 | - | - | 15.81 | 0 | 0.00 | 0 |
| every_aircraft | 360 | 119 | +0.0040 | +0.0192 | 6.81 | 0 | 0.00 | 0 |
| borderline_rule | 346 | 190 | +0.0131 | +0.0606 | 12.04 | 0 | 0.00 | 0 |
| procedure_in_code | 345 | 204 | +0.0125 | +0.0519 | 12.49 | 0 | 0.00 | 0 |
| best_in_hindsight | 364 | 107 | +0.0882 | +0.4072 | 8.12 | 0 | 0.00 | 0 |
| fixed_rule | 339 | 211 | +0.0088 | +0.0475 | 12.20 | 0 | 0.00 | 0 |
| shortlist | 340 | 180 | +0.0094 | +0.0670 | 11.51 | 400 | 0.17 | 3 |
| partial_guidance | 341 | 177 | +0.0100 | +0.0688 | 11.34 | 400 | 0.18 | 1 |
| full_procedure | 341 | 203 | +0.0101 | +0.0531 | 12.38 | 400 | 0.21 | 6 |
| free_agent | 341 | 176 | +0.0100 | +0.0694 | 11.36 | 1508 | 0.60 | 0 |
| self_chosen | 343 | 197 | +0.0113 | +0.0563 | 11.81 | 859 | 0.28 | 2 |
| random | 330.7 | 266.1 | | | | 0 | 0.00 | 0 |

| Policy | caught, minus fixed rule | false flags, minus fixed rule | caught, minus borderline rule | false flags, minus borderline rule |
|---|---:|---:|---:|---:|
| borderline_rule | +7 [-2, +19] | -21 [-66, +22] | +0 [+0, +0] | +0 [+0, +0] |
| procedure_in_code | +6 [-7, +21] | -7 [-51, +37] | -1 [-17, +11] | +14 [-6, +36] |
| best_in_hindsight | +25 [+5, +64] | -104 [-189, -51] | +18 [+1, +55] | -83 [-148, -39] |
| fixed_rule | +0 [+0, +0] | +0 [+0, +0] | -7 [-19, +2] | +21 [-22, +66] |
| shortlist | +1 [-9, +11] | -31 [-63, -5] | -6 [-20, +4] | -10 [-43, +21] |
| partial_guidance | +2 [-10, +14] | -34 [-69, -6] | -5 [-19, +6] | -13 [-44, +20] |
| full_procedure | +2 [-14, +18] | -8 [-54, +34] | -5 [-24, +10] | +13 [-13, +44] |
| free_agent | +2 [-8, +12] | -35 [-76, -3] | -5 [-19, +6] | -14 [-47, +19] |
| self_chosen | +4 [-8, +18] | -14 [-56, +21] | -3 [-20, +11] | +7 [-26, +40] |

Caught / false flags at other cutoffs, and catches with minimum warning:

| Policy | cutoff 0.1 | cutoff 0.2 | cutoff 0.3 | cutoff 0.5 | 2+ min warning (of 284) | 5+ min warning (of 134) |
|---|---:|---:|---:|---:|---:|---:|
| no_extra_reports | 341 / 408 | 325 / 287 | 314 / 222 | 298 / 141 | 225 | 110 |
| every_aircraft | 372 / 177 | 360 / 119 | 357 / 94 | 340 / 65 | 260 | 118 |
| borderline_rule | 351 / 244 | 346 / 190 | 345 / 167 | 325 / 124 | 246 | 118 |
| procedure_in_code | 352 / 262 | 345 / 204 | 337 / 168 | 320 / 124 | 246 | 117 |
| best_in_hindsight | 367 / 232 | 364 / 107 | 353 / 94 | 327 / 56 | 259 | 118 |
| fixed_rule | 345 / 294 | 339 / 211 | 336 / 161 | 319 / 112 | 243 | 115 |
| shortlist | 345 / 256 | 340 / 180 | 339 / 145 | 321 / 107 | 244 | 117 |
| partial_guidance | 349 / 247 | 341 / 177 | 340 / 143 | 321 / 105 | 244 | 117 |
| full_procedure | 349 / 266 | 341 / 203 | 335 / 165 | 319 / 124 | 243 | 117 |
| free_agent | 346 / 262 | 341 / 176 | 340 / 145 | 321 / 101 | 244 | 117 |
| self_chosen | 350 / 259 | 343 / 197 | 339 / 154 | 319 / 111 | 245 | 117 |

Agent picks matching the procedure computed in code: 76%. Levels picked by the self-chosen agent: {'1': 80, '2': 1, '3': 20, '4': 249, '5': 50}.

The self-chosen row's calls and cost include its chosen level's calls, which are shared with that level's row and paid once.
