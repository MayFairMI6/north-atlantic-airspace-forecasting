# Scene-observation adapter and GAIVI development test

GAIVI job **539998 completed October 16, 2026** in 111 seconds (exit 0:0). The adapter ran all 12 frozen Schiphol/Zurich questions with FIFO, recursive summary and structured retention: **36 answers**. This checkpoint was finalized October 27 from saved outputs; it is not a new cluster run.

The adapter binds one plain-text VLM caption to the actual input frame in code. It accepts only current frame identities and preserves uncertainty, user aliases/corrections and unverified assistant reports as separate roles. It uses no reference answers or GT observations during inference. Seven scene-adapter tests passed locally and on GAIVI; actual Qwen-tokenizer preflight passed. Saved states reload after each turn. Post-run review found no token-budget, image-budget, future-frame, episode-reset or archive-retrieval violations.

**The engineering checks passed; task-level answer quality remains inadequate.**

| Policy | Complete factual content, all questions | Valid reference-frame citations | Complete supported delayed answers | Original alias component |
|---|---:|---:|---:|---:|
| FIFO | 3/12 | 0/12 | 0/6 | 0/2 |
| Recursive summary | 3/12 | 2/12 | 0/6 | 0/2 |
| Structured | 3/12 | 1/12 | 0/6 | 2/2 |

A complete supported delayed answer must supply all requested factual components and valid available source evidence. Partial answers are not counted as full successes. For example, structured retention returned `Lark` and `Aster` for the old-name questions, with the corresponding USER name/correction records retained. It omitted the requested current names and source frames. Other answers often contained only an engine label, an updated alias or a frame ID. The alias component demonstrates a narrow retention behavior, not full task success or a learned-method advantage. Reference annotations and answer adjudication are assistant-reviewed, without an independent human review.

45/48 captions were accepted. `zurich_f13`, `schiphol_f07` and `schiphol_f11` finished at EOS but exceeded the 240-character contract and were rejected, without clipping or replacement by reference facts. Current raw images remained available. VLM captions also made semantic errors or omitted relevant cloud/lighting details. A valid source binding does not make a caption true.

Maximum serialized state: 512 tokens; maximum rendered memory: 403 tokens. Each answer used at most four retained plus four current images. The frozen backbone was Qwen2.5-VL-3B-Instruct, revision `66285546d2b821cf421d4f5eb2576359d3770cd3`, CUDA fp16/SDPA, seed 17, on NVIDIA TITAN RTX. Image selection differs by policy, so the comparison does not isolate text retention from image selection. There is no trained retention scorer yet.

The initial JSON-ID contract failed in job 539996: the model copied placeholder frame IDs or omitted required fields. That job was stopped after 12 saved answers and four rejected extractions; v1 code/settings/results remain preserved. The v2 contract changed after inspecting those outputs. **Both videos are now development sources**, not reserved unseen tests. Future external claims require fresh footage and a frozen method. AirTrackSim independent source groups remain unverified.

Raw outputs, last states, executed code and frozen settings: `cabin_run_539998/`. Per-case assistant adjudication: `offline_review.json`; aggregate counts: `checked_metrics.json`; minimal job/environment record: `provenance.json`. No cumulative GPU accounting is maintained.

Next: establish complete answer/citation behavior on development fixtures, review caption failures, verify independent training/validation/test sources and fresh external footage, then implement/train the learned scorer. Use High when changing readout/retention semantics or interpreting research outcomes; Medium for routine implementation under fixed rules.
