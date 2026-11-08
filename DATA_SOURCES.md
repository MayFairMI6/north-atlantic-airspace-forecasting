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

A November 7 source review identified a 27:01 Galt cabin-view departure and a 33:29 Approach and Departure Videos cockpit-view candidate. Neither is cleared for dataset use: continuous queue visibility, stable identities and reuse permission remain unverified. Openly licensed Commons Heathrow videos were also identified, without verified departure-queue content. See [source review and protocol](outputs/nov13/heathrow_queue/README.md). The six-turn question packet is explicitly non-executable, with unfilled reference answers/timestamps. No Heathrow result is included in the November 7 comparisons.
