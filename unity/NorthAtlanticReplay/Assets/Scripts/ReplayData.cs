using System;
using System.Collections.Generic;
using UnityEngine;

// PROCEDURAL: decode and validate the audited Python export before creating scene objects.
[Serializable]
public sealed class ReplayData
{
    [Serializable] public sealed class Point
    {
        public float eastM, northM, pressureAltitudeM;
    }

    [Serializable] public sealed class Aircraft
    {
        public string id;
        public Point[] track;
        public int[] reportIndices;
    }

    [Serializable] public sealed class Method
    {
        public string id, name;
    }

    [Serializable] public sealed class Forecast
    {
        public string aircraftId, method;
        public int horizonS, targetS;
        public Point centre;
        public float radiusM, eastRadiusM;
    }

    public int schemaVersion, cutoffS, reportCadenceS, flowSeed;
    public string scenario, west, east, provenance;
    public int[] clockS, horizonsS;
    public Point[] boundary;
    public Aircraft[] aircraft;
    public Method[] methods;
    public Forecast[] forecasts;

    public static ReplayData Parse(TextAsset json)
    {
        if (json == null)
            throw new InvalidOperationException("The verified replay data file is missing.");
        ReplayData data = JsonUtility.FromJson<ReplayData>(json.text);
        data.Validate();
        return data;
    }

    public int FrameAt(float time)
    {
        return Mathf.Clamp(Mathf.FloorToInt(time / (clockS[1] - clockS[0])), 0, clockS.Length - 1);
    }

    void Validate()
    {
        if (schemaVersion != 1 || clockS == null || clockS.Length < 2 || clockS[0] != 0 ||
            clockS[1] <= 0 || boundary == null || boundary.Length != 2 ||
            aircraft == null || aircraft.Length != 4 || methods == null || methods.Length != 3 ||
            horizonsS == null || horizonsS.Length != 3 || forecasts == null)
            throw new FormatException("The replay file is incomplete or uses a different schema.");

        int step = clockS[1];
        for (int i = 0; i < clockS.Length; i++)
            if (clockS[i] != i * step)
                throw new FormatException("Replay timestamps are not on the simulator clock.");

        var aircraftIds = new HashSet<string>();
        foreach (Aircraft item in aircraft)
        {
            if (!aircraftIds.Add(item.id) || item.track == null || item.track.Length != clockS.Length ||
                item.reportIndices == null || item.reportIndices.Length != 3)
                throw new FormatException("An aircraft track is incomplete.");
            foreach (Point state in item.track)
                ValidatePoint(state);
            for (int i = 0; i < item.reportIndices.Length; i++)
            {
                int index = item.reportIndices[i];
                if (index < 0 || index >= clockS.Length || clockS[index] != cutoffS + (i - 2) * reportCadenceS)
                    throw new FormatException("An observation lies outside the specified history.");
            }
        }

        var methodIds = new HashSet<string>();
        foreach (Method method in methods)
            if (!methodIds.Add(method.id))
                throw new FormatException("The replay lists a forecast method more than once.");
        var checkedForecasts = new HashSet<(string, string, int)>();
        foreach (Forecast item in forecasts)
        {
            if (!aircraftIds.Contains(item.aircraftId) || !methodIds.Contains(item.method) ||
                Array.IndexOf(horizonsS, item.horizonS) < 0 || cutoffS + item.horizonS != item.targetS ||
                item.targetS > clockS[^1] || clockS[FrameAt(item.targetS)] != item.targetS ||
                !(item.eastRadiusM > 0) || !(item.radiusM > 0) ||
                !checkedForecasts.Add((item.aircraftId, item.method, item.horizonS)))
                throw new FormatException("A forecast cannot be matched to the simulator clock.");
            ValidatePoint(item.centre);
        }
        foreach (Point point in boundary)
            ValidatePoint(point);
        if (checkedForecasts.Count != aircraft.Length * methods.Length * horizonsS.Length)
            throw new FormatException("Replay forecasts are missing.");
    }

    static void ValidatePoint(Point point)
    {
        if (point == null || !float.IsFinite(point.eastM) || !float.IsFinite(point.northM) ||
            !float.IsFinite(point.pressureAltitudeM))
            throw new FormatException("A replay position is invalid.");
    }
}
