# Visual history and image-plane aircraft forecasting

**Status:** completed feasibility pilot on GAIVI, job **584634**, NVIDIA TITAN RTX, COMPLETED 0:0, Slurm elapsed **22 seconds**. No paid APIs or tuning. Same-agent annotation/review and automated audits; independent human review is pending.

## Question and relation to the project

Does retaining four visual feature vectors from eight observed frames help a small conditional-flow forecaster beyond the same two latest annotated positions? FlowATC remains the primary methodological anchor for aircraft forecasting. This is an original 52,134-parameter MLP implementation with a frozen ImageNet ResNet18 image encoder, not FlowATC's Transformer and not a trained visual-reasoning/dialogue model.

This is a real image-conditioned experiment, with important limits: current target identity and the last two cockpit-point annotations are supplied in every condition. It is **oracle-track-assisted image-plane forecasting**, not autonomous aircraft detection or calibrated ground-trajectory forecasting. No synchronized ADS-B data are used.

## Data and supervision

Four independently sourced licensed recordings, 88 sampled frames:

| Source | Use | Frames | Overlapping windows | Terms |
|---|---|---:|---:|---|
| Taipei Taoyuan | Train | 24 | 14 | CC BY 3.0 |
| Dubai airport | Train | 16 | 6 | CC BY 3.0 |
| Toronto Pearson | Validation | 24 | 14 | CC BY 4.0 |
| Heathrow | Evaluation | 24 | 14 | CC BY-SA 2.0 |

See CREDITS.md and sources.json for original pages, authors, hashes and sampled times. Taipei and Toronto were acquired in earlier work; new Dubai and Heathrow footage were acquired for this pilot. The Dubai location is inferred to be DXB from its source caption, May 2010 date and passenger-aircraft setting; it is not independently geolocated. Dubai Airports documents DWC passenger opening in October 2013 (https://media.dubaiairports.ae/al-maktoum-international-at-dubai-world-central-opens-for-passengers/). Do not describe exact geolocation as independently verified. Heathrow's target is a military C-17; other clips show commercial aircraft. Airport, aircraft type, camera and recording are confounded.

No ready-made, independently annotated major-airport aligned dataset was acquired. Instead, extracted frames were paired with approximate cockpit-region reference points: manual initial point plus forward/backward-checked local pyramidal Lucas–Kanade tracking. All 88 marked sampled frames and full-resolution endpoints were visually reviewed by the assistant. These are weak reference tracks, not independent ground truth. The protocol declares an assumed eight-pixel annotation uncertainty at 640×360; this has not been measured against a human annotation study. Camera motion, zoom, perspective and genuine aircraft motion are mixed. The labels concern image coordinates, not physical speeds or airport movement authority.

Each window uses eight observations around 1 Hz and predicts the next three image positions (approximately +1,+2,+3 seconds). Windows overlap within a recording and are strongly correlated. There are only two train recordings, one validation recording and one evaluation recording. Counts must not be presented as independent aircraft events. Existing source familiarity and label review make the study descriptive development evidence.

## Controlled comparison

Frozen torchvision ResNet18 IMAGENET1K_V1 processes clean, unmarked frames resized to 224×224 with ImageNet normalization. L2-normalized 512-D features are retained for four observed frames. A trainable 512→32 projection and small MLP condition CFM on selected features, their relative times and the same latest position/velocity proxy. The encoder is not fine-tuned.

- Numeric-only CFM: image features are zeroed, retaining the same network structure and numeric input.
- Spaced: indices [0,2,4,7].
- Recent: indices [4,5,6,7].
- Visual-change: three observed feature-change-selected indices plus the latest frame.
- CV: extrapolates the same two supplied annotated observed positions.

Every visual policy retains four features. Selection can inspect all eight past features, so this does not establish encoder/acquisition savings. Policies are hand-designed, not learned retention. CFM learns residuals around CV, scaled by 32 pixels. All trained conditions use the same seed 17, capacity, AdamW learning rate .001, batch32 and 1,000 steps. Select checkpoints using fixed-noise validation CFM loss every100steps. Inference uses20 Euler steps and20 samples with seed41. No test-driven model revision was performed.

## Result

| Method | Mean-forecast ADE (px) | Mean-forecast FDE (px) |
|---|---:|---:|
| CV | 6.99 | 10.06 |
| Numeric-only CFM | 6.08 | 7.63 |
| Spaced visual CFM | 9.38 | 11.81 |
| Recent visual CFM | 8.66 | 11.52 |
| Visual-change CFM | 10.00 | 16.18 |

**Adding visual features did not improve mean error in this pilot.** Visual-change retention did not beat spaced or recent retention. Numeric-only's small difference from CV is below the declared annotation-uncertainty scale and is not a robust superiority claim. One seed, one evaluation source and weak labels do not establish generalization or statistical significance. Best-of20 is separately saved as oracle sample coverage, not an operational win.

![Pilot results](results.png)

Three targeted tests passed locally and on GAIVI: equal retention capacity; future label/feature perturbations cannot alter inputs; numeric ablation and CV units. Source/frame/label hashes were checked. All reported metrics were independently recomputed from saved predictions; saved truth/CV/retained indices match the frozen protocol. See metric_verification.json. This verification is automated and same-agent; it does not validate the physical meaning of coordinates or replace human labels.

## November 13 interpretation and next steps

Use one supplemental slide: a working visual-conditioning feasibility test with a negative result. Keep the larger JFK numeric pilot as the main result. Do not call this successful visual reasoning, learned visual compaction, long-term memory, dialogue integration, airport transfer or synchronized video/ADS-B fusion. It establishes that real frame features can feed the forecasting comparison.

Before stronger claims: obtain independent cockpit/track annotations and camera stabilization/calibration; include more independent recordings; reserve fresh evaluation sources; compare seeds and feature extractors without tuning on this inspected evaluation. A language-model dialogue interface and AVIS-style reasoning-effort comparison remain separate experiments. This pilot does not require Gemini tuning.

Scripts: prepare_visual_forecast_pilot.py, label_visual_forecast_pilot.py, visual_forecast_pilot.py, gaivi_visual_forecast_pilot.sbatch, test_visual_forecast_pilot.py, report_visual_forecast_pilot.py. Remote checkpoints remain under /home/a/aravindav/generativeai_video_memory/visual_forecast_pilot/outputs/run_584634/. Full images remain in ignored local data/private/visual_forecast/. Training code and figures were developed with Codex assistance; presenter review remains necessary.
