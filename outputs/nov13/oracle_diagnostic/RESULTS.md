# Qwen diagnostic with relevant prior frames

GAIVI job 581869 completed on November 7, 2026, exit 0, in 55 seconds on one NVIDIA TITAN RTX. The frozen Qwen backbone and shared answer/source-selection contract are unchanged. All 12 cases passed preflight and post-run integrity checks; maximum retained memory was 136 actual Qwen tokens, with at most two retained and four current images. Seven diagnostic tests passed remotely.

The diagnostic gives each question label-selected source images and complete causal user naming history. Reference answer text is never supplied. Current cached captions remain unchanged, including missing historical captions. This is an oracle source-selection and dialogue-availability diagnostic, not a retention method, held-out evaluation, or perception-only isolation.

| Procedure | Fully supported answers | Delayed fully supported answers |
|---|---:|---:|
| Frozen FIFO baseline, job 581676 | 2/12 | 0/6 |
| Frozen untrained structured baseline, job 581676 | 2/12 | 0/6 |
| Oracle diagnostic, job 581869 | 3/12 | 1/6 |

Schiphol turns 1, 2 and 5 have correct content and valid dedicated citations. The diagnostic fixes the Schiphol presentation-order case with the earlier water-channel and later field frames. Zurich still misidentifies the foreground engine as a wing and fails the order question. Several other answers have correct content but the separate source selector returns unknown, even when a source ID appears in answer prose. Such prose is not retroactively counted as a validated citation. Both historical/current alias pairs are correct through canonical naming code, not learned VLM reasoning.

Correct earlier image availability alone does not reliably repair this readout. The next controlled experiment should distinguish visual answering from source selection while preserving the archived baseline. The Gemini transfer comparison is prepared offline to test whether the bottleneck persists with another frozen solver. Its execution is blocked pending credit/account and billing-bound verification; it is not a result.

These are twelve development questions from two videos, with assistant adjudication against assistant-reviewed reference labels. There is no independent human review or statistical generalization claim. Raw results, citation checks, separate semantic adjudication, integrity audit, job provenance and frozen settings are archived alongside this file. The original run artifacts and their checksums remain unchanged.
