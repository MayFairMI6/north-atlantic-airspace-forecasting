# Issue-time forecast region routing

The router reads one forecast ellipse on a North Atlantic issue-time map. Luna low reads first. The checker uses the case's projected east semiaxis and the horizontal center-to-meridian distance to calculate signed clearance in kilometres. Zero gives a tangency and counts as intersection. The result in `final.verified_intersects` always comes from this calculation.

Astra medium reads when the absolute clearance is at most 3.2917 native pixels or when Luna's binary judgment disagrees with the checker. The pixel threshold is half the combined stroke widths plus one raster pixel. Both readers receive the same issue-time PNG and prompt in independent calls. A visual result abstains when the selected reader is unavailable or uncertain, or when the second reader still disagrees with the checker. When Luna abstains on a clear frame, the route returns the verified geometry with that abstention.

From the repository root, this command submits one archived frame through the normal route. The frozen protocol binds the issue-case file and the PNG by their content hashes.

```sh
archive=outputs/forecast_pilot/astra_clearance_challenge_v1
route=outputs/forecast_pilot/atlantic_geometry_router_v1/live
.venv-visual-agents/bin/python -m forecast_agents.geometry_router \
  --case-json "$archive/cases.json" --case-id C06 \
  --image "$archive/frames/C06.png" --manifest "$archive/protocol.json" \
  --cache-dir "$route/api" --output "$route/C06.json"
```

For a standalone issue-case JSON, omit `--case-id`. For a new case produced by the approved renderer, omit `--manifest`. The router checks the supplied PNG against a fresh issue-only render and submits the canonical bytes. It checks the native raster dimensions, frame chronology, and visibility of the complete ellipse before reading.

Add `--cache-only` and use a separate `--output` path to audit the same case offline using the existing cache. The JSON records the exact issue geometry and evidence digests, the two individual stage statuses, each sanitized SDK receipt and its digest, the reason for escalation, and any visual abstention. Reported estimates under `provider_usage.this_invocation` reflect only new dispatches. Raw provider token counts and response IDs are preserved in the SDK receipts.

The offline replay applied the rule to 24 existing per-frame labels at Gander–Shanwick and New York Oceanic East–Santa Maria. The balanced simulation bank produced 16 Luna confirmations and 8 Astra confirmations. All eight escalations came from pixel ambiguity. The historical labels came from six-image requests. Every historical group included a frame that would have escalated, so the replay supports a per-region routing count. It provides no measurement of single-image request cost or latency. [Archived label replay](../outputs/forecast_pilot/atlantic_geometry_router_v1/archived_challenge_replay.json)
