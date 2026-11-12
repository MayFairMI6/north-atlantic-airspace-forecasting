# Haneda visual evidence diagnostic

GAIVI job 587327 completed in 1 min 42 s. Citation audit 587331 completed in 24 s. Both used frozen Qwen2.5-VL-3B-Instruct on a TITAN RTX. The run evaluated five assistant-reviewed questions from a single recording across eight conditions. Two current frames and the causal time cutoff were identical in every condition. The oracle condition received hand-specified supporting frames as a perception control.

| Condition | Complete evidence available / 3 | Correct answers / 3 | Grounded answers, original / 3 | Grounded answers, neutral audit / 3 |
|---|---:|---:|---:|---:|
| current_only | 0 | 0 | 0 | 0 |
| recent_b2 | 0 | 1 | 0 | 0 |
| spaced_b2 | 0 | 1 | 0 | 0 |
| feature_change_b2 | 0 | 0 | 0 | 0 |
| recent_b4 | 0 | 1 | 0 | 0 |
| spaced_b4 | 1 | 1 | 0 | 0 |
| feature_change_b4 | 1 | 1 | 1 | 0 |
| oracle_evidence | 3 | 1 | 1 | 0 |

Four-frame change selection included the 20-second frame and matched the four-frame recent condition on answer correctness. Its original citation supported the answer, while recent history cited 27 seconds. Spaced history also contained 20 seconds but cited the first frame at 1 second. The original prompt named the first source identifier as an example, and all six nonempty citations selected it.

The neutral audit kept all 40 answers and frame orders identical. Its six attempted citations mixed `unknown` with a source identifier, so the existing parser rejected them. The corrected strict score is zero across every arm. The initial grounded improvement is therefore sensitive to citation wording. Qwen answered one of the three oracle questions and abstained on the pole and pitch questions even with the reference frames available. All arms correctly abstained on both unobservable controls.

A Gemini comparison could help diagnose the reader after fixing the citation contract and reviewing the event labels. Start with the five oracle cases. If it improves supported answers on those cases, proceed to recent and selected frames under matched budgets. Keep model outputs and citation-format validity separate. Verify the remaining cumulative $5 cap before paid inference.

This is an exploratory single-clip result. The 24-question, six-group joint evaluation still requires more annotated data and independent review. Haneda QA is separate from the Heathrow forecasting comparison.
