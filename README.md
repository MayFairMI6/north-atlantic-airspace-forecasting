# Context Compaction for Delayed Recall in Aircraft Video Question Answering

Retaining scene evidence and dialogue history under fixed token and image budgets.

This research prototype studies how a video assistant can answer delayed follow-up questions after earlier frames and conversation turns leave its recent context. It retains source-frame references, user-defined names and corrections, and visual observations within a 512-token memory and four retained-image limit. Each new chunk supplies four current frames. The planned learned retention scorer is still pending; the current implementation compares untrained structured retention, FIFO and recursive summaries.

## Current evidence

The latest matched comparison completed on GAIVI in job **581676 on November 7, 2026**: 12 development questions under FIFO and untrained structured retention, 24 answers, all 33 unit tests passing. Both policies used identical image inputs, canonical record encoding, cached observations and a shared field/source-selection readout. Post-run checks found no memory-budget, causal-candidate, reset, matched-image or archive-retrieval violations. See [the results and controls](outputs/nov13/RESULTS.md).

**Answer quality remains a blocker:** complete supported accuracy was 2/12 for each policy, with delayed supported accuracy 0/6. Structured retention recovered both old/current alias pairs (2/2 versus FIFO 0/2) and retained approved source-ID groups for four of six delayed probes (FIFO zero). The model still failed to supply usable delayed citations. This is a narrow retention finding, not an end-to-end improvement or an established advantage of learned compaction.

A follow-up [Qwen oracle diagnostic](outputs/nov13/oracle_diagnostic/RESULTS.md), job **581869**, supplied relevant earlier frames and causal naming history to the same frozen readout. It scored **3/12 fully supported answers, 1/6 delayed**. Source selection remains unreliable despite source availability. This diagnostic is separate from retention performance. The completed [Gemini transfer comparison](outputs/nov13/gemini_comparison/RESULTS.md) scores 6/12 fully supported for FIFO and 8/12 for structured retention (delayed 0/6 versus 2/6), with all 24 retained input states matched. Conservative usage accounting is $0.57791475 within the cumulative $5 allowance. This is a development finding on two cabin-view videos; Heathrow queue behavior has not been evaluated.

Historical job 539998 (October 16) generated 45/48 accepted captions and 36 answers under three policies. Its image/record encoding differed across policies. Those observations are cached for the latest comparison, but historical answer metrics are not pooled with the new procedure.

The first output contract failed, and development continued after inspecting results. Both real-video files are therefore development sources. Fresh reserved footage is needed for external evaluation. AirTrackSim simulation-run independence remains unverified, so independent-source train/validation/test splits are not frozen. Labels and answer adjudication are assistant-reviewed, without an independent human review.

## Start here

- [Historical scene-adapter results](outputs/audit/SCENE_ADAPTER_RESULTS.md)
- [November 13 matched comparison](outputs/nov13/RESULTS.md)
- [Code walkthrough and VS Code debugging](CODE_WALKTHROUGH.md)
- [Lecture relevance review](outputs/nov13/LECTURE_RELEVANCE.md)
- [Per-case review and aggregate metrics](outputs/audit/cabin_run_539998/checked_metrics.json)
- [Schiphol and Zurich questions with offline reference evidence](outputs/audit/cabin_probes_v1/QUESTIONS.md)
- [Source-independence audit](outputs/audit/source_independence/REVIEW.md)
- [Benchmark protocol](outputs/BENCHMARK_PROTOCOL.md)
- [Current pending work and next session](outputs/NEXT_SESSION.md)
- [Editable proposal](outputs/Venkatesan_proposal.tex)
- [Data provenance and reuse terms](DATA_SOURCES.md)
- [Handoff prompt for comparison with the safety-coach proposal](HANDOFF.md)

## Implementation

`scene_memory.py` binds each single-image VLM caption to caller-owned frame metadata. Captions remain uncertain model observations; user declarations/corrections and unverified assistant answers have separate roles. Only current frames and previously retained state can be used. Image pointers and complete records are bounded, saved and reloaded each turn. Diagnostic archives are never queried for retrieval.

`cabin_scene_runner.py` shares frozen visual observations across the three policies and loads one question at a time. It does not open offline reference labels. `review_cabin_run.py` uses those labels only after inference. Image retention differs by policy, so that historical comparison does not isolate text retention from image selection. There is no training or operational air-traffic decision system in this repository.

The newer `fair_comparison.py` and `fair_memory.py` isolate text-record selection under matched image inputs and candidate encoding. `answer_contract.py` decomposes the declared development question templates into explicit fields, resolves user names from retained/current user facts, and validates source-menu selections. Empty citations do not erase affirmative raw answer text: such answers remain unsupported. `review_fair_comparison.py` performs post-inference integrity/evidence checks; semantic adjudication remains separate. The neutral report history excludes answer-feedback effects, and no learned scorer is implemented.

## Verification

The standard-library unit suite can run without imagery, weights, CUDA or the cluster:

```sh
python3 -m unittest discover -s scripts -p 'test_*.py' -v
python3 scripts/check_benchmark_splits.py outputs/audit/benchmark_sources.json
python3 scripts/demo_retention.py
```

The planning manifest can be valid while formal split readiness remains blocked. Use `--require-core-ready` only when checking whether independently sourced core data is ready; it currently fails deliberately.

Full image/hash validation needs the private source frames. The historical GAIVI environment used Python 3.11.17, PyTorch 2.5.1+cu121, Transformers 4.51.3, PyAV 14.2.0 and Pillow 11.1.0. The frozen Qwen2.5-VL-3B-Instruct revision is `66285546d2b821cf421d4f5eb2576359d3770cd3`. Executed code and settings are archived with each run. The GAIVI submission scripts contain deployment-specific paths; review those before using another environment. The Mac backend has not been benchmarked for equivalent accuracy/runtime.

## Repository scope

Code, permitted abstract annotations, manifests, reports and the editable proposal are included. Raw or derived dataset imagery, weights, synced reference documents, unrelated temporary files and credentials are excluded. Historical job records support reproducibility; no running GPU-usage ledger is maintained. The saved local proposal PDF predates the latest source and is excluded; the source compiled successfully in the desktop editor, but a current PDF export remains pending.
