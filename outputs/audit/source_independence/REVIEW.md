# AirTrackSim source-independence check — October 16, 2026

> Current checkpoint (October 27): these source records/annotations are historical. Schiphol/Zurich have now been evaluated as development data after contract debugging. See `outputs/audit/SCENE_ADAPTER_RESULTS.md` and `outputs/NEXT_SESSION.md`; frozen inference/reference files are preserved unchanged.


**Conclusion: independent simulation sources cannot be established from the public release.** This is an unresolved provenance question, not a finding that all sequences share one simulation. Keep the 12 released sequences development-only under one conservative unresolved group. SEQ01 has been used to refine the method and remains outside unseen evaluation.

## Evidence checked

- [Repository at pinned commit cf4752a6f9b280225c911b19bd26e6939d9f43c9](https://github.com/cbelez/AirTrackSim25/tree/cf4752a6f9b280225c911b19bd26e6939d9f43c9): current tree contains README, LICENSE and two images; no public generator/run manifest. All 16 README revisions checked. One branch, no tags, no public issues returned at review time. Describes consecutive sequence frames, without assigning source runs.
- [Zenodo version 17287924](https://zenodo.org/records/17287924): one version and one ZIP. Metadata provides no sequence/run or seed mapping. The released ZIP directory contains only SEQ01–SEQ12, each with image/GT/visualization content; no split or run sidecar. Although the README mentions vis_annotations.py, no such file is listed in this archive or current repository tree.
- [Paper, printed pp. 81–82](https://matcos.iam.upr.si/en/resources/files/published-material/is2025volume-n.pdf): procedural trajectories and randomized camera parameters are described; no mapping to released sequence names is given. The paper describes 14 views/23,278 frames and a 2,428-image validation set, versus 12 sequences/23,534 raw frames in the released archive. Its image validation set cannot be assumed to be a sequence-independent split for this study.
- All 12 local GT files: ten fields per row, with three trailing -1 placeholders; no run metadata recovered. Frames are indexed per sequence. Local track identifiers and bounding boxes alone cannot identify independent simulation realizations.
- All raw JPG ZIP entries: no repeated size+CRC32 pairs. This rules out byte-identical files in the indexed raw-image set, but different images/cameras can still share trajectories. It does not establish source independence.

## Decision and next evidence

Do not random-split questions, frames, track IDs or camera folders and label the result independent-source evaluation. The conditional 36/12/12 episode target stays unfrozen. An author-provided grouping of released sequences by simulation realization (including shared-camera trajectories) or equivalent generator provenance could resolve the gate. Needed: SEQ-to-run mapping, whether runs share aircraft trajectories/timestamps, disjoint group assignment, and any mapping to the paper's validation set. No message has been sent to the authors.

A within-source study remains useful for development and clearly labeled diagnostics. For learned retention, independently sourced train/validation/test data are still needed for the planned unseen-source claim. Reducing episode counts alone does not fix dependence. The two Commons source files remain separately reserved descriptive cabin-view probes, not a replacement core training corpus.

## Reproducibility

Raw GitHub API responses, all retrieved README revisions and Zenodo metadata are saved beside this report. Archive inventory and GT audits are in the parent audit directory. No full archive checksum or cross-view trajectory proof is claimed. The existing source-eligibility guard continues to reject a formal split until this evidence is supplied.
