# Data sources and reuse

The repository contains source manifests and abstract reference annotations, not dataset imagery or videos. Review the original terms before acquiring or distributing any dataset material.

## AirTrackSim25

[Dataset record](https://zenodo.org/records/17287924), [repository](https://github.com/cbelez/AirTrackSim25), [license](https://github.com/cbelez/AirTrackSim25/blob/main/LICENSE). Cite Mansour et al., “A Synthetic Multi-View Tracking and 3D Pose Dataset for Automated Airport Visual Surveillance,” MATCOS 2025.

The terms permit noncommercial research with attribution and prohibit redistribution of the source or modified imagery. Abstract, non-reconstructive annotations/models are permitted under the stated conditions. Raw frames, GT source files, overlay videos and derived contact sheets stay outside Git. The archive was selectively retrieved with ZIP-member CRC verification; no full-archive MD5 verification is claimed. Source-group independence remains unresolved; see the audit report.

## Wikimedia Commons cabin-view development clips

- Schiphol: Quahadi, [Landing Schiphol 121512](https://commons.wikimedia.org/wiki/File:Landing_Schiphol_121512.webm), CC BY-SA 3.0.
- Zurich: Jo-Jo Eumerus, [Airplane landing at Zurich Kloten Airport](https://commons.wikimedia.org/wiki/File:Airplane_landing_at_Zurich_Kloten_Airport.webm), CC BY-SA 4.0.
- Hong Kong candidate: IamCristYe, [An Airplane landing at HKIA 202010311319](https://commons.wikimedia.org/wiki/File:An_Airplane_landing_at_HKIA_202010311319.webm), CC BY-SA 4.0. Excluded from the present movement-probe plan because sampled aircraft detail was inadequate.

Exact file identities, sizes, checksums, creator metadata and license URLs are in the manifests. Videos and derived images are excluded from Git. Any future distribution of imagery must follow the corresponding attribution/share-alike terms. The Schiphol/Zurich question files are now development material because adapter changes followed model-output inspection. No claim of representative cross-airport evaluation is made.

## Other references

StreamChat (Xiong et al., ICLR 2025) remains the methodological anchor; the contribution table in the proposal records the pinned base and license. AVIS is supporting literature, not a second primary paper. Qwen supplies the frozen backbone; model weights are not included. TartanAviation remains an unacquired alternate pending data-specific terms/visibility checks. No third-party license is replaced or expanded by this repository.

## Real Heathrow queue candidates

A November 7 review selected Approach and Departure Videos / Stefan Buntenbach’s real Heathrow cockpit recording for a linked classroom example. Six timestamped questions/reference answers cover earlier visible details, a scripted alias correction and selected-view order. The original player shows 33:28; no footage or frames are copied into Git. This is not a scored model dataset: full continuity, stable identity tracks and dataset reuse rights remain unverified. See [source review](outputs/nov13/heathrow_queue/README.md), [classroom handout](outputs/nov13/heathrow_queue/classroom_example.html), and [reference packet](outputs/nov13/heathrow_queue/classroom_demo.json). Galt’s wing-facing recording remains an unselected alternative. No Heathrow score is included in the November 7 Qwen/Gemini comparisons.
