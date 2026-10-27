# International airport samples — October 16, 2026

> Current checkpoint (October 27): these source records/annotations are historical. Schiphol/Zurich have now been evaluated as development data after contract debugging. See `outputs/audit/SCENE_ADAPTER_RESULTS.md` and `outputs/NEXT_SESSION.md`; frozen inference/reference files are preserved unchanged.


All three original Commons files are downloaded privately on GAIVI. Published sizes and SHA1 checksums match. A CPU-only job (539969, 44 seconds, zero allocated GPUs) extracted eight timestamped frames from each clip; the assistant inspected all three contact sheets. The first decoder setup attempt 539968 failed in two seconds and is retained in accounting. No model evaluation has run on these real videos.

| Source | Verified length | License | Observed viewpoint and intended use |
|---|---|---|---|
| Schiphol | 127.373 s | CC BY-SA 3.0 | Window-view approach/landing. Candidate for visible-landmark recall and sampled event-order probes. |
| Zurich | 587.227 s | CC BY-SA 4.0 | Cabin window with engine foreground. Candidate for engine/scene persistence and temporal landmark probes. |
| Hong Kong | 60.194 s | CC BY-SA 4.0 | Distant panorama. Sampled aircraft detail is too weak for reliable aircraft-movement questions at 448 pixels; closer replacement/further visibility evidence needed. |

Sparse sampling establishes candidate suitability, not complete event coverage or ground truth. Exact event intervals and multi-turn question/evidence labels remain to be checked. Do not infer a precise touchdown or first-appearance time from these eight samples. Cabin-view results must be separate from external aircraft tracking; one video per airport cannot isolate airport effects from camera/viewpoint effects. Hong Kong is not accepted as a movement-evaluation source on this audit.

Sources and attribution (original files; sampled thumbnails are private audit derivatives):

- Quahadi, [Landing Schiphol 121512](https://commons.wikimedia.org/wiki/File:Landing_Schiphol_121512.webm), CC BY-SA 3.0.
- Jo-Jo Eumerus, [Airplane landing at Zurich Kloten Airport](https://commons.wikimedia.org/wiki/File:Airplane_landing_at_Zurich_Kloten_Airport.webm), CC BY-SA 4.0.
- IamCristYe, [An Airplane landing at HKIA 202010311319](https://commons.wikimedia.org/wiki/File:An_Airplane_landing_at_HKIA_202010311319.webm), CC BY-SA 4.0.

Preserve creator credit, source/license links, change notices and applicable share-alike conditions when releasing derivatives. Original files and per-sample actual timestamps are recorded in sample_audit.json. TartanAviation's public KAGC sample is still not downloaded or admitted here; its dataset-specific reuse terms and suitability need checking before use. It is a US regional-airport source, not evidence for international-airport coverage.

To make international evaluation a required deliverable: define a separate cabin-view task set, annotate evidence intervals in the accepted clips, freeze model/protocol settings on development data and verify a suitably close external clip if external multi-airport aircraft tracking is required. The proposal currently treats these extensions as conditional; this audit does not silently change the agreed deliverable.
