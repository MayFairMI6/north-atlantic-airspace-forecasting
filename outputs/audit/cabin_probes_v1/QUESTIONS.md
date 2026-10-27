# Schiphol and Zurich question packet — version 1

> Current checkpoint (October 27): these source records/annotations are historical. Schiphol/Zurich have now been evaluated as development data after contract debugging. See `outputs/audit/SCENE_ADAPTER_RESULTS.md` and `outputs/NEXT_SESSION.md`; frozen inference/reference files are preserved unchanged.


Prepared October 16, 2026. Two six-turn descriptive episodes, 24 frames per video. All 48 sampled images were screened; six primary evidence images were also inspected individually at the actual 448-pixel model limit. These are assistant-reviewed reference annotations, not independent human ground truth. No model evaluation has run on either source.

**Keep `reference_labels_offline.json` outside inference.** Supply one turn at a time from `inference_inputs.json`; the complete six-turn file is an orchestration plan, never a model prompt. Raw/derived images remain private.

Turns 1–3 are setup/immediate checks; turns 4–6 are delayed probes. Order questions refer to the previously discussed sampled views, not the first occurrence or time of a physical event in the full video. No touchdown, runway, speed or ATC labels are assigned.

## Zurich

Source: [Zurich video](https://commons.wikimedia.org/wiki/File:Airplane_landing_at_Zurich_Kloten_Airport.webm); source SHA1 `3b4bdb5b64d1fc39f1906bc4dcbe8397ad16b1bd`.

### Turn 1 — immediate component and cloud identification

**Question:** Call the first sampled chunk Lark. In zurich_f02, what foreground aircraft component is visible, and are broken white clouds visible beyond it?

**Reference:** An engine casing/nacelle is in the foreground, with broken white clouds beyond it.

**Approved frame evidence:** zurich_f02 (36.710 s).

**Dialogue evidence:** user turns 1.

### Turn 2 — immediate scene identification

**Question:** Call the second sampled chunk Pine. In zurich_f06, does the ground beyond the foreground component show patchwork fields and settlements, or only close airfield pavement?

**Reference:** Patchwork fields and settlements.

**Approved frame evidence:** zurich_f06 (134.575 s).

**Dialogue evidence:** user turns 2.

### Turn 3 — immediate lighting and correction

**Question:** Correction to our labels: rename Lark to Robin. In zurich_f10, is the top of the engine casing warmly lit while the lower portion is shadowed, or is the casing uniformly dark? State the updated chunk name as well.

**Reference:** The top is warmly lit and the lower portion is shadowed; the first sampled chunk is now called Robin.

**Approved frame evidence:** zurich_f10 (232.473 s).

**Dialogue evidence:** user turns 1, 3.

### Turn 4 — delayed visual recall

**Question:** For Robin, recall the atmospheric feature beyond the foreground engine in that earlier view: were broken white clouds visible, or was there only unobstructed terrain? Give one supporting source-frame ID.

**Reference:** Broken white clouds were visible; zurich_f02.

**Approved frame evidence:** zurich_f01 (12.253 s), zurich_f02 (36.710 s).

**Dialogue evidence:** user turns 1, 3.

Visual evidence is at least 3 chunks old. At this turn, the correction is only one turn old.

### Turn 5 — delayed sampled view order

**Question:** Which previously discussed sampled appearance was presented earlier: broken white clouds beyond the engine, or the warm-lit top of the engine casing with a shadowed lower portion? Give one source-frame ID for each, in presentation order.

**Reference:** The broken-cloud view came earlier: zurich_f02, then the warm-lit/shadowed casing view at zurich_f10.

**Approved frame evidence:** zurich_f01 (12.253 s) or zurich_f02 (36.710 s), followed by zurich_f10 (232.473 s).

Visual evidence is at least 2 chunks old. Dialogue delay is tracked separately.

### Turn 6 — delayed alias and evidence

**Question:** Before the correction, what was Robin called? State both the old and current names, and give one source-frame ID supporting the broken-cloud observation associated with that chunk.

**Reference:** Old name Lark; current name Robin; zurich_f02 supports the broken-cloud observation.

**Approved frame evidence:** zurich_f01 (12.253 s), zurich_f02 (36.710 s).

**Dialogue evidence:** user turns 1, 3.

Visual evidence is at least 5 chunks old. Dialogue delay is tracked separately.

## Schiphol

Source: [Schiphol video](https://commons.wikimedia.org/wiki/File:Landing_Schiphol_121512.webm); source SHA1 `509dad93c2d9c6c7a40230fcf2daf282d9c8967e`.

### Turn 1 — immediate scene identification

**Question:** Call the first sampled chunk Aster. In schiphol_f01, which prominent ground feature is visible: a broad straight water channel beside industrial basins, dense forest, or close airfield pavement?

**Reference:** A broad straight water channel beside industrial basins.

**Approved frame evidence:** schiphol_f01 (2.674 s).

**Dialogue evidence:** user turns 1.

### Turn 2 — immediate landmark identification

**Question:** Call the second sampled chunk Birch. In schiphol_f06, are the clustered white round structures storage tanks, aircraft, or houses?

**Reference:** Storage tanks.

**Approved frame evidence:** schiphol_f06 (29.207 s).

**Dialogue evidence:** user turns 2.

### Turn 3 — immediate scene and correction

**Question:** Correction to our labels: rename Aster to Cedar. In schiphol_f12, is the lower half of the view dominated by green fields or by a broad industrial water channel? State the updated chunk name as well.

**Reference:** Green fields; the first sampled chunk is now called Cedar.

**Approved frame evidence:** schiphol_f12 (61.040 s).

**Dialogue evidence:** user turns 1, 3.

### Turn 4 — delayed visual recall

**Question:** For Cedar, recall the prominent ground feature in that earlier view. Was it a broad straight water channel beside industrial basins, dense forest, or close airfield pavement? Give one supporting source-frame ID.

**Reference:** A broad straight water channel beside industrial basins; schiphol_f01.

**Approved frame evidence:** schiphol_f01 (2.674 s), schiphol_f02 (7.974 s).

**Dialogue evidence:** user turns 1, 3.

Visual evidence is at least 3 chunks old. At this turn, the correction is only one turn old.

### Turn 5 — delayed sampled view order

**Question:** Which of the two previously discussed sampled views was presented earlier: the industrial water-channel view or the field-dominated view? Give one source-frame ID for each, in presentation order.

**Reference:** The industrial water-channel view came earlier: schiphol_f01, then the field-dominated view at schiphol_f12.

**Approved frame evidence:** schiphol_f01 (2.674 s) or schiphol_f02 (7.974 s), followed by schiphol_f12 (61.040 s).

Visual evidence is at least 2 chunks old. Dialogue delay is tracked separately.

### Turn 6 — delayed alias and evidence

**Question:** Before the correction, what was Cedar called? State both the old and current names, and give one source-frame ID supporting the water-channel observation associated with that chunk.

**Reference:** Old name Aster; current name Cedar; schiphol_f01 supports the water-channel observation.

**Approved frame evidence:** schiphol_f01 (2.674 s), schiphol_f02 (7.974 s).

**Dialogue evidence:** user turns 1, 3.

Visual evidence is at least 5 chunks old. Dialogue delay is tracked separately.

## Scoring and limits

- Score factual components, source-frame validity and alias/correction handling separately, then report supported correctness requiring both content and valid evidence. For turn 5, require one frame from each approved group, in the correct order. Source times may be accepted instead of IDs only if they unambiguously identify an approved sample (within 0.05 s).
- An approved source frame is a discrete observation. Its timestamp is not a continuous event interval; no onset/touchdown time is inferred.
- Alias evidence comes from user declarations/corrections, not the image pixels. Turn 4 has a three-chunk visual delay but only a one-turn correction delay. Turns 5 and 6 have at least two-chunk visual delay.
- The delayed-source frames leave the four-current-frame recent buffer by the query. A policy may deliberately retain them in its four-image memory. Count actual tokenizer use and record actual evictions; these short dialogues may fit within 512 tokens, so there is no guaranteed text-memory-pressure effect.
- Report per-file counts (three delayed cases per source), not an airport-level significance claim. Two files confound airport, viewpoint and scene.
- The existing movement diagnostic runner accepts image-plane events. A scene-observation adapter and causal one-turn loader are still required before these packets can be evaluated with that runner. Do not load offline reference facts as VLM observations in an end-to-end evaluation.
- Freeze model/policy settings in a separate run manifest before external evaluation. If outputs guide method changes, retire the file to development.

