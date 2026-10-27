# Core dataset audit — October 16, 2026

AirTrackSim25 is the only dataset downloaded in part during this audit. TartanAviation and Commons remain optional and have not been downloaded.

Completed: read ZIP index, retrieve all twelve annotation files and 35 unique raw JPEG frames with per-member CRC32 checks; parse annotations and inspect a first-frame contact sheet plus a 24-frame SEQ01 pilot. The full archive MD5 has not been verified because the full archive was not downloaded. Raw data and contact sheets stay private; share code and permitted abstract metadata only.

Findings: all GT files have ten columns, versus seven documented. Treat the trailing three as uninterpreted. Exclude nonpositive-area boxes. SEQ06 and SEQ08 contain frames without annotation rows; missing annotation does not establish an empty scene. No duplicate frame/track keys were found. Different views and common geometry do not establish independent movement timelines. All split assignments remain unresolved; pilot is development-only.

Pilot: six causal turns with four raw frames per chunk; separate offline references. Includes alias correction at turn 3, delayed image-plane recall at turn 5, and evidence tracing at turn 6. SEQ01 track 2 center shifts from x=232 to x=252 pixels over frames 23–41. The question explicitly asks screen-relative direction. Reference answers were checked against GT and raw imagery, not produced by a solver. No model accuracy is available. Human review remains pending.

Effort guidance: Medium suffices for inventory/parsing/harness work. Recommend High before finalizing the split independence or camera/world-motion label protocol. This is a recommendation, not evidence that the current runtime effort changed.

GAIVI: isolated directory /home/a/aravindav/generativeai_video_memory/audit_20261016. First CPU-only attempt 539944 failed before parsing all files because transfer was incomplete. Transfer subsequently verified complete (12 GT files); rerun 539945 COMPLETED on GPU42 in 2 seconds with exit 0. Saved gaivi_annotation_audit.json and gaivi_accounting.txt confirm 23,534 indexed raw frames, 131,726 annotation rows, and 835 nonpositive-area rows. No GPU request in the job.
