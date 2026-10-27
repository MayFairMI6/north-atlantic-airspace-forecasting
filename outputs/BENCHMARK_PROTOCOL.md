# Source and task review — October 16, 2026

The eligibility rules and task templates below are fixed for the next annotation pass. Core split assignments remain **unfrozen**. Model/policy settings were pinned for the October 16 development run. Schiphol/Zurich reference annotations are now frozen in `audit/cabin_probes_v1/`; the October 16 development run is now reviewed in `audit/SCENE_ADAPTER_RESULTS.md`. The completed structured-memory experiment remains a development diagnostic with checked observations, not a held-out video result. No additional GPU experiment was needed for this review.

## Current status — October 27

The original reservation plan below is historical. Both Schiphol/Zurich files became development sources after inspecting the first output-contract failures. Run 539998 completed all 36 policy answers on October 16; see `audit/SCENE_ADAPTER_RESULTS.md`. Complete supported delayed answers were 0/6 for each policy. No unseen-source benefit is established. Seven adapter tests and all 25 repository unit tests pass. The next gates are readout reliability, independent core data, independent label review and fresh external footage. Frozen input/label/config snapshots remain unchanged for provenance.

## Core source independence

The released AirTrackSim archive contains 12 sequences and 23,534 raw frames. The [primary dataset paper, pp. 81–82](https://matcos.iam.upr.si/en/resources/files/published-material/is2025volume-n.pdf) describes 14 viewpoints, 23,278 frames, procedural trajectories, randomized camera parameters and a 2,428-image validation set. It does not provide a released-SEQ-to-simulation-run mapping. Those paper counts do not match this release; its validation split cannot be imported by assumption.

Conservatively put all 12 sequences in one unresolved shared-timeline group. This is a leakage precaution, not evidence that the timelines are actually identical. Keep all sequences development-only until run IDs, generation seeds, documented disjoint simulation runs, or equivalent provenance establish independent groups. Different views, different local track IDs, disjoint frame indices and visual dissimilarity alone do not establish independent simulations. SEQ01 is repeatedly inspected and used to refine the runner; it cannot become an unseen validation/test source.

The proposed 60 six-turn episodes and 36/12/12 allocation are conditional targets. Assign whole verified simulation groups first, then generate episodes; balance questions within those assignments without splitting a source across sets. If only one independent group is available, report a within-source development study and obtain independently sourced data before claiming held-out learned-compaction performance. Reducing episode counts or dividing one timeline into windows does not resolve source dependence. A temporal holdout, if later justified, must be explicitly labeled as within-run evaluation with nonoverlapping source intervals and no cross-boundary memory; it is not independent-source generalization.

`audit/benchmark_sources.json` records eligibility. `scripts/check_benchmark_splits.py` rejects shared groups/content crossing formal splits, development/holdout overlap, unresolved formal provenance, unfrozen formal labels and premature external evaluation. Its planning pass is separate from readiness: `--require-core-ready` currently fails intentionally. This is an explicit preflight command; it does not yet enforce a future training runner automatically.

## Core annotation rules

- Use one causal timeline per episode and only raw frames. Keep GT IDs/reference answers in offline files. Frames with absent annotations are not automatically empty scenes; drop nonpositive-area boxes and audit gaps/identity switches.
- Label **image-plane** displacement from checked visible positions. Do not translate camera-relative left/right into compass direction, runway direction or physical taxiing without calibration. Label region entry only for a predefined visible image region.
- Record source ID, simulation group, raw frame IDs, sampled timestamps, evidence interval, entity description, uncertainty and reviewer status. Repeated appearance is insufficient to resolve an ambiguous identity.
- Freeze answers and evidence spans before model evaluation. For each delayed question, require evidence at least two chunks/turns earlier and outside the recent buffer. Exclude boundary/occlusion ambiguities and disclose exclusions.
- Keep two tracks: shared checked observations isolate retention (oracle perception); frozen VLM observations evaluate the full pipeline. Never silently replace VLM errors with GT in the latter.

## International cabin-view probes

Reserve the entire downloaded Schiphol and Zurich files as external **descriptive** probes. Neither has been evaluated with the model. Suitability inspection for annotation is documented; it does not make them representative airport samples. Freeze core settings, frame plan, answers and scoring rules before external inference. If model outputs are subsequently used to revise the method, retire that file to development and obtain a fresh external source for a later holdout claim.

| Source | Planned episode | Permitted questions | Current gate |
|---|---|---|---|
| Schiphol, Quahadi, CC BY-SA 3.0 | One six-turn episode | Visible terrain/landmark recall, sampled scene order, alias/correction follow-ups, evidence tracing | 24 frames screened; 6 reference questions frozen; run settings pending |
| Zurich, Jo-Jo Eumerus, CC BY-SA 4.0 | One six-turn episode | Same task family, with cabin-window/engine context | Same gate |
| Hong Kong, IamCristYe, CC BY-SA 4.0 | Excluded from movement evaluation | No aircraft-motion labels at present visibility/resolution | Closer footage needed if a third airport becomes required |

Candidate descriptions must be verified in the actual model-resolution inputs. The sparse review suggests water/industrial terrain and later airfield pavement at Schiphol, and engine/cloud/terrain/pavement views at Zurich. The frozen question packet records the selected answer/evidence pairs after 24-frame inspection; these annotations have assistant visual review, not independent human review. Do not label exact touchdown, runway identifiers, ground speed, ATC clearances, slot allocation or traffic-management decisions from these views. Cabin footage supports memory for the own-aircraft view; it does not substitute for external aircraft tracking.

Use six consecutive time bins per complete file and four raw frame samples per bin. Request midpoint times `(j + 0.5) × duration / 24`, `j=0..23`, retain actual decoded timestamps, preserve aspect ratio and cap the model long edge at 448 pixels. Reveal each bin only at its turn; never infer an unseen event time from sparse samples. If visibility is inadequate, exclude/revise the source plan **before** model results and record why. Do not fill missing visual evidence with the file title.

The six-turn template is: (1) visible scene/landmark identification plus a user-defined alias; (2) a second checked observation; (3) an explicit alias correction plus a current observation question; (4) delayed recall of turn-1 evidence; (5) temporal order involving an earlier observation; (6) old/current alias resolution plus source-frame tracing. Turns 1–3 are setup/immediate checks; turns 4–6 are candidate delayed probes. Verify the two-chunk delay separately for each. Distinguish scripted user facts from visually supported facts. Instantiate questions and freeze reference evidence before execution; do not select tasks based on which model answers succeed.

Target: **12 questions across two source files**, not 24 questions or three evaluated airports. Report per-file counts, supported correctness, alias/correction accuracy, evidence validity and exclusions. Do not pool cabin tasks with external-aircraft movement accuracy. The two files confound airport, viewpoint, scene and domain: report descriptive results, no airport-level significance or cross-airport robustness claim. Three training seeds do not create three independent video sources.

File identities, checksum verification, creators and exact page/license links are in `audit/airport_samples/sample_audit.json`. Keep raw/derived footage private in this workspace; any future release must honor the attribution/share-alike requirements and AirTrackSim's separate restrictions.

## Other data and reporting

TartanAviation's KAGC sample remains an alternate, not acquired or accepted. Verify data-specific reuse terms and movement visibility before adoption; its software license alone is insufficient. It is not an international-airport substitute. A different data source/viewpoint does not change StreamChat as the memory/dialogue anchor.

Report learned retention only after implementing/training it and passing split/label gates. For core uncertainty, resample whole independent source groups; if source counts are too small, present per-source results and acknowledge that limitation instead of treating questions/seeds as independent samples. Keep full-history and structured retention as diagnostic/baseline comparisons; the inspected pilot is never counted as final test evidence.

## Saturday execution and compute records

One Saturday evening session, 6–9 p.m. Eastern: preparation 30 minutes, prioritized work 90 minutes, analysis/checkpoint 60 minutes. Use the Mac for audits/labels and lightweight checks; submit bounded GAIVI work when a model run is needed. Keep job limits and minimal job ID/status/runtime/model/environment provenance. Preserve old accounting records, but stop routine running totals, remaining-allowance updates and GPU-accounting reminders. Retain prospective compute estimates in the proposal for feasibility and required reporting.

Current check: `audit/source_independence/REVIEW.md` records the release/history/archive audit. Independent AirTrack simulation groups remain unverified. The frozen real-clip questions and checked evidence are in `audit/cabin_probes_v1/QUESTIONS.md`. The adapter is implemented and tested. Next: fix complete answer/citation behavior and obtain independent core-source provenance/data before learned-retention evaluation. Medium suits fixed annotation/implementation work. Use High when revising source-independence assumptions, tasks, or statistical claims.

## October 16 execution checkpoint

CPU job 539983 completed in 72 seconds, extracting the declared 24 frames per file. Job 539982 failed before extraction because stream-level duration was absent; container duration fallback fixed it. No GPU job was submitted. Five packet tests plus image/hash/causality checks pass locally. All three delayed questions per file have at least two-chunk-old visual evidence. Dialogue correction at turn 4 is only one turn old and is tracked separately. The short dialogues do not guarantee 512-token pressure; any later comparison must report actual memory occupancy/evictions. The movement runner needs a scene-observation adapter; do not inject offline labels as end-to-end VLM observations.
