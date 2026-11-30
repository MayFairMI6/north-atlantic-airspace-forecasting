# North Atlantic forecast replay

An offline Unity 6 replay of a Bluebird run at New York Oceanic East–Santa Maria. Use the timeline to play, pause, scrub, or return to the forecast issue at **20:00**. Select an aircraft and a horizon to compare its three forecast regions. Right-drag to rotate and scroll to zoom. The trace reveals simulator states up to the current time.

Each horizontal region uses a source-calibrated radius and is drawn at the aircraft’s issue pressure altitude. The replay exaggerates vertical spacing by a factor of 18. The altitude shown in feet is the simulator state. The forecast display uses flow seed 17. The [benchmark](../../outputs/forecast_pilot/oceanic_twin_cadence_v1/REPORT.md) averages all three frozen flow seeds.

## Open or rebuild

Open this project in Unity **6000.2.2f1** and load `Assets/NorthAtlanticReplay.unity`. The verified simulation export ships under `Assets/Data/replay.json`. To refresh the embedded data, copy the [benchmark replay export](../../outputs/forecast_pilot/oceanic_twin_cadence_v1/replay.json) into that location. Use an absolute destination ending in `.app` to build:

```sh
OCEANIC_REPLAY_APP="/absolute/path/North Atlantic Forecast Replay.app" \
  "/Applications/Unity/Hub/Editor/6000.2.2f1/Unity.app/Contents/MacOS/Unity" \
  -batchmode -nographics -quit -projectPath "/absolute/path/NorthAtlanticReplay" \
  -executeMethod ReplayBuild.Mac -logFile "/absolute/path/unity-build.log"
```

The Apple Silicon app embeds its complete replay data. The `--verify-replay=/absolute/path/verification` player argument runs the clock, forecast visibility, method, aircraft, and horizon checks and captures the rendered screen. FlowATC anchors the forecast method. [FlowATC](https://arxiv.org/abs/2609.16528)
