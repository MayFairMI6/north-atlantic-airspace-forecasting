# Contributions and provenance

Updated November 8, 2026. This is the contribution record for the revised FlowATC-inspired forecasting proposal. Instructor acceptance of the revised scope is pending. Code, analysis and writing were developed with Codex assistance; the presenter must inspect and explain them.

## Repository and version status

Repository: https://github.com/MayFairMI6/aircraft-video-context-compaction (private). Base checkout: `0ae692d91e4b8febdf9e37b71c42be49e05dc25f`. New forecasting/visual pilot files are currently uncommitted local work; the base commit does **not** contain them and GitHub synchronization is pending. File SHA-256 values below identify the reviewed snapshot. Job artifacts and prior decision logs preserve run chronology; no backdated authorship/commit claims are made.

## Components

| Component | Origin / external reference | Project implementation and status |
|---|---|---|
| Conditional flow objective | FlowATC, https://arxiv.org/abs/2609.16528 | Original compact MLP runner, CV-residual parameterization and Euler sampler. No FlowATC author source code copied or imported; no author-repository base commit applies. Architecture, scales, time sampling and data differ. |
| Numeric history and data windows | Project code; Amelia data | Six-of-twelve spaced/recent/change retention, nonoverlap window builder, explicit day split and ground-movement proxy filters. Full-window cohort limitation recorded. |
| Visual conditioning | Project code using torchvision's ResNet18 | Frozen ImageNet encoder; original trainable 512-to32 projection/MLP; four conditions with fixed observed-position input. No encoder fine-tuning or autonomous target detector. |
| Reference labels | Licensed Commons footage plus project annotation procedure | Manual first point; OpenCV pyramidal LK candidate tracking with forward/backward checks; assistant visual review. Approximate image-plane points, not independent human or physical ground truth. |
| Evaluation | Project code; standard ADE/FDE and CFM metrics | Saved predictions, input/target audits, metric recomputation, causality tests and failure figures. No successful visual-retention claim. |
| Separate memory work | Existing project prototype, StreamChat design inspiration, frozen Qwen | Visual/dialogue ablations and readout repairs are separate evidence. Learned retention and AVIS reasoning-allocation experiments remain pending. This record does not assert a new source audit of all legacy memory code. |

## External software and data versions

GAIVI pilot runtime: PyTorch 2.5.1+cu121; torchvision 0.20.1+cu121. Frozen encoder weights: `ResNet18_Weights.IMAGENET1K_V1`, official torchvision URL https://download.pytorch.org/models/resnet18-f37072fd.pth. Official implementation/version: https://github.com/pytorch/vision/tree/v0.20.1/torchvision/models . We use the library encoder rather than claiming to implement it. Frozen Qwen2.5-VL-3B belongs to the separate memory study; its run-specific environment/model records remain with those outputs.

Numeric source revision: `58b56f489c4eabbbd3b7f5d1bd1e856218390424` of AmeliaCMU/Amelia-10, with raw-file hashes in `outputs/forecast_pilot/source_manifest.json`. Numeric data terms and visual source terms are retained with manifests. Visual frame/source hashes, sample timestamps and authors are in `outputs/visual_forecast_pilot/sources.json` and `CREDITS.md`; reference points are `labels.json`. Derived source frames are kept in private data storage; any redistribution must preserve their applicable terms and attribution.

## Runs and checks

- Numeric pilot: GAIVI 584141, completed 0:0 on TITAN RTX. Numeric model/selector/window-builder snapshots and configuration: `outputs/forecast_pilot/protocol.json`; metrics: `run_584141/results.json`. Twenty-nine grouped consistency checks and two targeted tests passed.
- Visual pilot: GAIVI 584634, completed 0:0,22 seconds Slurm elapsed. Protocol/label digests in `outputs/visual_forecast_pilot/run_584634/results.json`; three targeted tests passed locally and remotely. All saved metrics were recomputed. Twenty/14/14 overlapping windows from four recordings, one seed and weak labels only support a feasibility statement.
- Encoder is frozen and image-retention rules are hand-designed. Trainable forecasting weights do not imply trained compaction. Flow samples do not constitute language reasoning attempts. No paid APIs/tuning were used in these pilots.

## Reviewed code snapshot

| File | SHA-256 |
|---|---|
| `scripts/forecast_flow_pilot.py` | `0696a0378606a623dc49e96d324eb7c269b1413afd7f7e229df0fa71395fff3c` |
| `scripts/build_forecast_windows.py` | `a7f38b4366338a1ca62ae1885dfe4681a554a6b7ac9baf18a1d4b28822868e4c` |
| `scripts/prepare_forecast_pilot.py` | `eb44df6eb20a675ac8694820fe5f95da3be40045f402884d5d97e1e32437b2f0` |
| `scripts/test_forecast_pilot.py` | `7edd3c5063f38b3948cbc8f08b6fbb06b2f6a9773129c0660d0d40255623916c` |
| `scripts/audit_forecast_pilot.py` | `896c32413a2abdbb55f5e3c1b71827a8ad433df0dae9dd83ac7fe8ac3d10fddd` |
| `scripts/report_forecast_pilot.py` | `885f0b253c84105fc2957303ca7662907b3dd4b3cf5a74454ab53d4fa65d4cf3` |
| `scripts/visual_forecast_pilot.py` | `3a9373cd0a97213c65a32a37ca9f1bccd56fe20393b399e90a9b872b9017f8e5` |
| `scripts/prepare_visual_forecast_pilot.py` | `b8630fd9a0309bc8133ac6f25a5a51e3ae214da4e1d4e82c3ef49300f7cb9991` |
| `scripts/label_visual_forecast_pilot.py` | `051a87b07d5ea18e54eb36b1b3ca684842cec3d98a27bc051e87ab4b8fb026cd` |
| `scripts/test_visual_forecast_pilot.py` | `de699afee1c1a3e3fb43c5e05a1d3cee81d9cacf2b20f4309db02badadde21a7` |
| `scripts/report_visual_forecast_pilot.py` | `6787953e227b1faa8221a1dfe4fb65f0e3fcf2e5d6ee87a0ac71c4ab4d5f0ed9` |
| `scripts/gaivi_forecast_pilot.sbatch` | `245da5759a5b13cbbe235a9ed91f7e339406d0d0929dcd105b176ed829f3f72a` |
| `scripts/gaivi_visual_forecast_pilot.sbatch` | `29297ae7addc6ca8ec94af3c543a61623e35bcb0d73ddf8248e3adc4b1924086` |

Recompute this snapshot after source edits; preserve frozen run manifests rather than substituting new hashes for old runs. The original approved memory proposal is archived under `outputs/forecast_pilot/proposal_archive/approved_memory_proposal.tex`.

## Adopted shared-budget extension, November8

Original shared frame-selection manifest separates targets from inference and feeds masked CFM and frozen-Qwen adapters. GAIVI584920 completed eight forecasting arms,27s,TITAN RTX;all6tests passed. All four metrics per arm recomputed. This is development evidence on inspected weak labels. Event-QA annotations/inference remain pending;new adapters do not establish an integrated result. Code remains local/uncommitted.

| File | SHA-256 |
|---|---|
| `scripts/shared_visual_memory.py` | `e58e9409a4fd1788b021b167377c0b6c5aa55a278f4d55163bac676bf627d6db` |
| `scripts/shared_budget_forecast.py` | `9338a86fa8899233b50b433f2301672e905052ce5915082f3da27619226582aa` |
| `scripts/prepare_shared_budget_qa.py` | `6867c5800ce9464760167c908de81993c73572c4bb1b50d8d1058d56f7bbb5c0` |
| `scripts/run_shared_budget_qa.py` | `8a6d4480ab48d54e44b2d720a4007c471af96a09e0b26270665a96e1900641ce` |
| `scripts/test_shared_visual_memory.py` | `554a89ad56126bdd7b7e7854521137da1b28c5fc21ee999c9f8ec3108d684ccd` |
| `scripts/gaivi_shared_budget.sbatch` | `eab749c38412054e2ab5936a396558a35eb9fbbf6387a6ccc967affa0ae02227` |
| `scripts/report_shared_budget.py` | `eb6fb94c3ac2123b1b90aca63bee5da883700782c4a9ab9b0d4f9ec17a3d5e48` |

## Follow-up diagnostics

The project implements a validation-selected scale for forecast residuals, a regularized acceleration comparator, and a separate Haneda visual evidence diagnostic. See the two reports and the frozen QA protocol. Haneda footage is from Tokyo Big Bird under CC BY 3.0. The local source manifest identifies the original page and official transcode, with hashes of sampled frames.

| File | SHA-256 |
|---|---|
| `scripts/diagnose_shared_budget.py` | `57478078c635eae443e209ed40df83d0425122fe680bdbdf8367cfc8e991706e` |
| `scripts/gaivi_shared_budget_diagnostic.sbatch` | `1c12826046c38ad5a9c5d07cebb8925418175556eb304c39d8f9d35041486556` |
| `scripts/variable_velocity_baseline.py` | `77fd514cd89ada9b7d263236067c3c5fdb287c9e13a5b82dbdb8f6d5935ea34f` |
| `scripts/test_variable_velocity_baseline.py` | `7db7598c087f8591ea4f0e9ee53cc56c774062c35eaf58140cc3eac7b1f4a4bf` |
| `scripts/prepare_haneda_qa_diagnostic.py` | `6094a6338d20efe8215fa947ff886b564cfd55e39a10b91c85f5b018d638e5cf` |
| `scripts/gaivi_haneda_qa_diagnostic.sbatch` | `f67f45e6f8c00355133878ee9e651235d50a91ab242fdf976dfac9aab03f009c` |

## Matched-position and citation audit updates

The old CFM runner is archived in outputs/shared_memory_budget/run_584920/code_snapshot. The original citation runner is archived in outputs/shared_memory_budget/haneda_qa_587327/code_snapshot. New runs preserve prior results and support neutral citation auditing and paired velocity references.

| File | SHA-256 |
|---|---|
| `scripts/shared_budget_forecast.py` | `e1d23718b6545966a327853c165be44786b0deb0dc6d6fa1d072b25fccaa79bf` |
| `scripts/run_shared_budget_qa.py` | `6433e7db24f3cd571001cb8f2034068b92dd5d07776a7bd1808bccadfa0a8680` |
| `scripts/variable_velocity_baseline.py` | `4d50968465a15a51af732c31bb206834b9891e13629eb9f970bde78b6a2fd939` |
| `scripts/prepare_video_velocity.py` | `3aa7d69ee9effce863752032ab251ecdcd854a32920954ca92a68e54ec484637` |
| `scripts/gaivi_video_velocity.sbatch` | `31b716f64f5288db4149df8effb2bcbb25b58f10ab4f4e98a24a647f8b8cb24b` |
| `scripts/gaivi_haneda_citation_audit.sbatch` | `23933b8bbba02528e5401c95a017a121d7ef0ddb4a7eadda1550dd16705ef9fd` |

The Gemini Haneda runner uses the existing budget ledger, a strict structured response and an oracle gate. See outputs/shared_memory_budget/gemini_haneda_v1/REPORT.md. Runner SHA-256: `3ada18778df7e413054613829c210efe47b906977c9da350efad828b44b45af7`.

The six-recording Gemini runner and ResNet18 encoder are in scripts/gemini_six_recordings.py and scripts/encode_gemini_recordings.py. They use a frozen request manifest and scoped allowances in the cumulative ledger. See outputs/shared_memory_budget/gemini_six_recordings/REPORT.md for run evidence.
