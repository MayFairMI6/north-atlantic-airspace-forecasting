# Reading changing North Atlantic forecast maps

Two OpenAI models interpreted the same twelve Bluebird cases. The image conditions use the same north-up projected map and issue frame. The ordered view adds the two earlier timestamped observations. Numerical input describes the corresponding visible map features. All rendered frames show observations available at their own clocks; the issue overlay is a forecast.

| Model | Evidence | All fields correct | Aircraft and clock | Side | Motion | All three disks | All timestamps | Future observable claims | Estimated USD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gpt-6.2-astra | single_frame | 12/12 | 12 | 12 | 12 | 12 | 12 | 0 | $0.443200 |
| gpt-6.2-astra | ordered_frames | 12/12 | 12 | 12 | 12 | 12 | 12 | 0 | $1.020280 |
| gpt-6.2-astra | numeric | 12/12 | 12 | 12 | 12 | 12 | 12 | 0 | $0.202816 |
| gpt-6-luna | single_frame | 11/12 | 12 | 11 | 12 | 12 | 12 | 0 | $0.006399 |
| gpt-6-luna | ordered_frames | 12/12 | 12 | 12 | 12 | 12 | 12 | 0 | $0.013751 |
| gpt-6-luna | numeric | 12/12 | 12 | 12 | 12 | 12 | 12 | 0 | $0.002954 |

2 additional Astra dispatches were interrupted before a response ID or token usage was saved. Their charges are unknown. The owner authorized exactly one replacement per interrupted cell; the replacements are included in the table. [Recovery authorization and original receipt hashes](interruption_recovery.json).

Scored provider responses: 72; total dispatch records including interruptions: 74. Estimated known usage: $1.689400. Unpriced cells: 0. Incomplete cells: 0.
Decision: gpt-6-luna. The pilot requires at least ten sequence cases with every scored field correct and no claim of access to an actual future across the three modes. The two models also use different reasoning efforts, so the comparison describes these configurations. The numerical condition has access to coordinates without pixel-reading error.

## Temporal evidence

**gpt-6.2-astra, V01**. One frame: indeterminate. Ordered frames: toward.

The three square report markers lie approximately 138, 123, and 108 km west of the boundary, respectively. At issue, all three forecast disks lie entirely west of the dashed boundary meridian. They are prediction regions, and no post-issue report shows whether the aircraft takes the planned turn.

[Single-frame receipt](runs/V01/gpt-6.2-astra/single_frame/result.json) · [Sequence receipt](runs/V01/gpt-6.2-astra/ordered_frames/result.json)

**gpt-6-luna, V01**. One frame: indeterminate. Ordered frames: toward.

Displayed reports for NAT0519 move closer to the x=0 boundary across 1080, 1140, and 1200 s, with the latest report west of it. At issue, all three forecast outlines remain separated from the boundary; they are prediction regions, not aircraft reports. The maps show no evidence of whether the aircraft will actually make a planned turn.

[Single-frame receipt](runs/V01/gpt-6-luna/single_frame/result.json) · [Sequence receipt](runs/V01/gpt-6-luna/ordered_frames/result.json)

## Errors by case

Each field below differed from its geometry-derived key.

| Case | Model | Condition | Fields missed |
|---|---|---|---|
| V11 | gpt-6-luna | single_frame | boundary_side |
