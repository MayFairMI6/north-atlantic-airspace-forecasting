# Haneda Gemini frame selection and citation results

Gemini 3.8 Flash completed five oracle cases before the matched-budget comparison. Both stages used a structured answer with an explicit status and an array restricted to supplied frame identifiers. A local validator rejects mixed abstention and citation states. All 15 responses passed the format check.

| Condition | Complete supporting frames available / 3 | Correct answers / 3 | Correct answers with valid supporting citations / 3 | Correct abstentions on unobservable controls / 2 |
|---|---:|---:|---:|---:|
| Exact reference evidence | 3 | 3 | 3 | 2 |
| Four recent frames | 0 | 0 | 0 | 2 |
| Four change-selected frames | 1 | 1 | 1 | 2 |

The oracle gate required all three grounded answers and both control abstentions. The comparison held the two current frames, four historical slots, query cutoff, questions, model and response format fixed. Change selection kept the 20-second frame. Gemini used it to answer that the aircraft was near the runway. Recent history started at 27 seconds and Gemini abstained on that question. Both policies lacked complete evidence for the pole and pitch questions, and Gemini abstained on those cases.

This is one clip with three answerable probes. The Gemini and Qwen diagnostics also differ in response format, so their score difference combines the reader and its output interface. The matched comparison within Gemini keeps that interface fixed. The planned multi-recording joint forecast and QA evaluation remains pending.

## Cost verification

AI Studio showed $0.24 of project usage against its $5 monthly cap before execution, with $0.24 in savings. The local gross ledger started at $0.57791475. The plan reserved at most $0.0834 for the oracle and $0.1668 for the conditional comparison, using current standard rates and the verified input/output envelope. Fifteen generations used $0.10020750 of conservative gross allowance. The cumulative ledger is $0.67812225, leaving $4.32187775. No credits were subtracted when checking the cap. These values are local accounting based on response metadata and reservations.

Pricing reference: https://ai.google.dev/gemini-api/docs/pricing#gemini-3.8-flash

Oracle responses, gated review, matched responses, frame IDs, preflight plans, ledger snapshots and case scores are in this folder. The runner is scripts/gemini_haneda.py. Public Haneda footage and frozen references are documented in the parent folder.
