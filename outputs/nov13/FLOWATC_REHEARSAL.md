# FlowATC rehearsal

Use the submitted slides without notes during the talk. The default slot is 10 minutes followed by 6 minutes of Q&A. Practise from the slide content and the saved forecast replay beforehand. [Course rubric](../../docs/project_guidelines_reference.txt#L556)

| Time | What to explain |
|---|---|
| 0:00–1:10 | State the forecasting question and give a concrete definition of a retained observation. |
| 1:10–3:35 | Explain FlowATC's trajectory inpainting and the local residual MLP. Write the straight-path velocity target and describe one Euler update aloud. |
| 3:35–5:25 | Explain the six-of-twelve JFK comparison, the two latest points used by CV and the 22.18 m result. |
| 5:25–7:05 | Explain the four-frame Heathrow comparison, its two common current frames, the track-only ablation and the camera-relative metrics. |
| 7:05–8:35 | Show the frame swap and the forecast drift in the saved Heathrow case. |
| 8:35–10:00 | State what the two pilots establish and describe the fresh, prefix-eligible test. |

## Seven Q&A prompts

1. **Your code.** Find the sampling loop and explain one update. The network reads the noisy residual, history and flow time. Euler adds the predicted velocity divided by 20. Rescale the final residual and add CV. [JFK sampling loop](../../scripts/forecast_flow_pilot.py#L38)
2. **Design choices.** Why predict residuals? CV supplies a strong physical reference from the common recent tail. The learned flow models deviations around that reference. Each policy is fitted separately with matched training settings, so the experiment compares trained policy pipelines.
3. **Fundamentals.** Why regress to `r−z`? The derivative of `(1−t)z+tr` with respect to flow time is `r−z`. Squared loss fits the conditional vector field that moves samples from the noise distribution toward residuals.
4. **Counterfactuals.** What would removing the visual embeddings test? The track-only ablation masks image slots and retains the same position information. In the saved run it achieved 5.61 px ADE, the lowest Heathrow result. Reducing the historical budget also changes which frames can be selected.
5. **Your data.** How do you know the model saw only the observed prefix? The predictor receives past observations and the saved audit perturbs future labels without changing conditioning. JFK splits by day. Its offline eligibility filter does use future tracking quality, which limits interpretation. Heathrow has one evaluation recording. [JFK audit](../forecast_pilot/CODE_REVIEW.md) · [Heathrow audit](../shared_memory_budget/FOUR_FRAME_AUDIT.md)
6. **Your numbers.** Does the 0.37 px difference between recent and feature-change history establish a preference? Each policy has lower ADE on seven windows. The sign can change when one window is removed. These windows overlap and the experiment used one seed.
7. **Limits.** What could make the failure case misleading? Image-plane labels combine camera and aircraft motion. Measure annotation agreement, record camera motion and evaluate a fresh recording split before drawing a broader conclusion.

## Saved case to replay

From the project folder:

```sh
.venv/bin/python scripts/report_shared_budget.py \
  --data outputs/shared_memory_budget \
  --run outputs/shared_memory_budget/run_584920 \
  --verify-only --case heathrow_006
```

Locate the frame selector, the shared current input, the masked network and the final error in the walkthrough. [Full code walkthrough](../../CODE_WALKTHROUGH.md)
