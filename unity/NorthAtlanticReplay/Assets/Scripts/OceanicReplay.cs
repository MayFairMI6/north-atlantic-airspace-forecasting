using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

// PROCEDURAL: display a minute-by-minute simulation using independently scored forecast regions.
public sealed class OceanicReplay : MonoBehaviour
{
    const int MinWidth = 1280, MinHeight = 800;
    const float SceneMetres = 10000f, FeetPerMetre = 3.2808399f, VerticalScale = 18f;
    static readonly Color Ink = Hex(0x112239), Muted = Hex(0x4D5C68), Ivory = Hex(0xF8F6EF);
    static readonly Color Cream = Hex(0xFFFDF8), Edge = Hex(0xCFD4D1), Teal = Hex(0x117B74);
    static readonly Color[] MethodColors = { Hex(0x657585), Hex(0x117B74), Hex(0xA84D1B) };

    [SerializeField] TextAsset replayData;
    [SerializeField] Shader spriteShader;

    ReplayData data;
    Camera view;
    Material lineMaterial;
    GameObject[] planes, observationGroups, regionGroups;
    Vector3[][] tracks;
    LineRenderer[] trails;
    readonly bool[] visible = { true, true, true };
    readonly Dictionary<Color, Texture2D> colors = new();
    bool playing, chooseAircraft;
    int selected, horizonIndex = 1, lastFrame = -1;
    float time, scale, width, height, orbit = -12f, elevation = 46f, zoom = 30f;
    GUIStyle heading, subtitle, label, small, center, button, pressed, slider, thumb;
    string startError;

    public void Configure(TextAsset file, Shader shader)
    {
        replayData = file;
        spriteShader = shader;
    }

    void Awake()
    {
        try
        {
            data = ReplayData.Parse(replayData);
            time = data.cutoffS + data.horizonsS[0];
            Application.targetFrameRate = 60;
            CreateScene();
            UpdateCamera();
            Refresh();
            foreach (string argument in Environment.GetCommandLineArgs())
                if (argument.StartsWith("--verify-replay=", StringComparison.Ordinal))
                    StartCoroutine(VerifyPlayback(argument.Substring("--verify-replay=".Length)));
        }
        catch (Exception error)
        {
            startError = error.Message;
            Debug.LogException(error);
        }
    }

    static Color Hex(int rgb) => new Color32((byte)(rgb >> 16), (byte)(rgb >> 8), (byte)rgb, 255);

    static Vector3 ScenePoint(ReplayData.Point p) => new(
        p.eastM / SceneMetres,
        (p.pressureAltitudeM - 30000f / FeetPerMetre) * VerticalScale / SceneMetres,
        p.northM / SceneMetres);

    LineRenderer Line(string name, Transform parent, Color color, float thickness, Vector3[] points = null)
    {
        var obj = new GameObject(name);
        obj.transform.SetParent(parent);
        var line = obj.AddComponent<LineRenderer>();
        line.sharedMaterial = lineMaterial;
        line.startColor = line.endColor = color;
        line.startWidth = line.endWidth = thickness;
        line.positionCount = points?.Length ?? 0;
        if (points != null)
            line.SetPositions(points);
        return line;
    }

    void CreateScene()
    {
        lineMaterial = new Material(spriteShader);
        view = new GameObject("Airspace camera").AddComponent<Camera>();
        view.orthographic = true;
        view.clearFlags = CameraClearFlags.SolidColor;
        view.backgroundColor = Hex(0xB8D7E5);
        view.farClipPlane = 400f;
        Color grid = new Color(1f, 1f, 1f, .35f);
        for (int i = -7; i <= 7; i++)
        {
            float offset = 9f * i;
            Line("East grid", transform, grid, .035f, new[] { new Vector3(offset, -2, -63), new Vector3(offset, -2, 63) });
            Line("North grid", transform, grid, .035f, new[] { new Vector3(-72, -2, offset), new Vector3(72, -2, offset) });
        }
        Vector3 a = ScenePoint(data.boundary[0]), b = ScenePoint(data.boundary[1]);
        a.y = b.y = -1.95f;
        for (int i = 0; i < 52; i += 2)
            Line("Sector boundary", transform, Hex(0x496577), .11f,
                new[] { Vector3.Lerp(a, b, i / 52f), Vector3.Lerp(a, b, (i + 1) / 52f) });

        planes = new GameObject[data.aircraft.Length];
        tracks = new Vector3[data.aircraft.Length][];
        trails = new LineRenderer[data.aircraft.Length];
        observationGroups = new GameObject[data.aircraft.Length];
        for (int i = 0; i < planes.Length; i++)
        {
            ReplayData.Aircraft aircraft = data.aircraft[i];
            tracks[i] = Array.ConvertAll(aircraft.track, ScenePoint);
            planes[i] = CreateAircraft(aircraft.id);
            trails[i] = Line(aircraft.id + " track", transform, Ink, .14f);
            observationGroups[i] = new GameObject(aircraft.id + " reports");
            observationGroups[i].transform.SetParent(transform);
            foreach (int index in aircraft.reportIndices)
                Marker(observationGroups[i].transform, tracks[i][index], Teal, .57f);
        }
        regionGroups = new GameObject[data.forecasts.Length];
        for (int i = 0; i < data.forecasts.Length; i++)
            regionGroups[i] = MakeRegion(data.forecasts[i]);
    }

    GameObject CreateAircraft(string name)
    {
        var aircraft = new GameObject(name);
        aircraft.transform.SetParent(transform);
        aircraft.transform.localScale = Vector3.one * 1.35f;
        // The symbol faces the local +Z axis. Its apparent size is a display convention.
        var mesh = new Mesh
        {
            vertices = new[] { new Vector3(0,.05f,1.55f), new Vector3(-.17f,0,.65f), new Vector3(-.96f,0,-.34f),
                new Vector3(-.95f,0,-.64f), new Vector3(-.19f,0,-.36f), new Vector3(-.43f,0,-.98f),
                new Vector3(-.4f,0,-1.14f), new Vector3(0,.03f,-.96f), new Vector3(.4f,0,-1.14f),
                new Vector3(.43f,0,-.98f), new Vector3(.19f,0,-.36f), new Vector3(.95f,0,-.64f),
                new Vector3(.96f,0,-.34f), new Vector3(.17f,0,.65f), new Vector3(0,.13f,-.06f) },
            triangles = new[] { 0,1,14, 1,2,3, 1,3,4, 1,4,14, 4,5,6, 4,6,7, 4,7,14,
                7,8,10, 8,9,10, 7,10,14, 10,11,12, 10,12,13, 10,13,14, 13,0,14 }
        };
        mesh.RecalculateNormals();
        aircraft.AddComponent<MeshFilter>().sharedMesh = mesh;
        var material = new Material(spriteShader) { color = Cream };
        aircraft.AddComponent<MeshRenderer>().sharedMaterial = material;
        Line("Aircraft centre", aircraft.transform, Ink, .13f,
             new[] { new Vector3(0,.16f,-1.01f), new Vector3(0,.16f,1.44f) }).useWorldSpace = false;
        return aircraft;
    }

    void Marker(Transform parent, Vector3 position, Color color, float size)
    {
        GameObject obj = GameObject.CreatePrimitive(PrimitiveType.Sphere);
        obj.name = "Measured position";
        obj.transform.SetParent(parent);
        obj.transform.position = position;
        obj.transform.localScale = Vector3.one * size;
        Destroy(obj.GetComponent<Collider>());
        obj.GetComponent<MeshRenderer>().sharedMaterial = new Material(spriteShader) { color = color };
    }

    GameObject MakeRegion(ReplayData.Forecast forecast)
    {
        int method = Array.FindIndex(data.methods, item => item.id == forecast.method);
        Color color = MethodColors[method];
        var region = new GameObject(forecast.aircraftId + " " + forecast.method + " " + forecast.horizonS);
        region.transform.SetParent(transform);
        Vector3 centrePoint = ScenePoint(forecast.centre);
        const int sides = 64;
        var outline = new Vector3[sides + 1];
        var vertices = new Vector3[sides + 1];
        var triangles = new int[sides * 3];
        vertices[0] = centrePoint;
        for (int i = 0; i < sides; i++)
        {
            float angle = i * Mathf.PI * 2 / sides;
            outline[i] = centrePoint + new Vector3(
                Mathf.Cos(angle) * forecast.eastRadiusM / SceneMetres, 0f,
                Mathf.Sin(angle) * forecast.radiusM / SceneMetres);
            vertices[i + 1] = outline[i];
            triangles[3 * i] = 0;
            triangles[3 * i + 1] = (i + 1) % sides + 1;
            triangles[3 * i + 2] = i + 1;
        }
        outline[sides] = outline[0];
        Line("Region outline", region.transform, color, .095f, outline);
        var fill = new GameObject("Region fill");
        fill.transform.SetParent(region.transform);
        var mesh = new Mesh { vertices = vertices, triangles = triangles };
        mesh.RecalculateNormals();
        fill.AddComponent<MeshFilter>().sharedMesh = mesh;
        color.a = .10f;
        fill.AddComponent<MeshRenderer>().sharedMaterial = new Material(spriteShader) { color = color };
        Marker(region.transform, centrePoint, MethodColors[method], .25f);
        return region;
    }

    void Update()
    {
        if (data == null || startError != null)
            return;
        if (Input.GetKeyDown(KeyCode.Space))
            TogglePlayback();
        if (playing)
            Advance(Time.unscaledDeltaTime);
        UpdateCamera();
        Refresh();
    }

    void Advance(float seconds)
    {
        time = Mathf.Min(data.clockS[^1], time + 30f * seconds);
        if (time >= data.clockS[^1])
            playing = false;
    }

    void TogglePlayback()
    {
        if (!playing && time >= data.clockS[^1])
            time = 0;
        playing = !playing;
    }

    Rect Plot() => new(20, 122, width - 321, height - 256);

    void UpdateCamera()
    {
        scale = Mathf.Min(Screen.width / (float)MinWidth, Screen.height / (float)MinHeight);
        if (scale <= 0)
            return;
        width = Screen.width / scale;
        height = Screen.height / scale;
        Rect plot = Plot();
        var pointer = new Vector2(Input.mousePosition.x / scale, (Screen.height - Input.mousePosition.y) / scale);
        if (plot.Contains(pointer))
        {
            if (Input.GetMouseButton(1))
            {
                orbit += Input.GetAxis("Mouse X") * 3f;
                elevation = Mathf.Clamp(elevation - Input.GetAxis("Mouse Y") * 2f, 30f, 78f);
            }
            zoom = Mathf.Clamp(zoom - Input.mouseScrollDelta.y * 2.5f, 23f, 66f);
        }
        view.rect = new Rect(plot.x / width, (height - plot.yMax) / height, plot.width / width, plot.height / height);
        view.orthographicSize = zoom;
        view.transform.rotation = Quaternion.Euler(elevation, orbit, 0);
        view.transform.position = new Vector3(0f, 3.5f, 0f) - view.transform.forward * 145f;
    }

    void Refresh()
    {
        int frame = data.FrameAt(time);
        int next = Mathf.Min(frame + 1, data.clockS.Length - 1);
        float alpha = next == frame ? 0 : Mathf.InverseLerp(data.clockS[frame], data.clockS[next], time);
        for (int i = 0; i < planes.Length; i++)
        {
            Vector3[] track = tracks[i];
            planes[i].transform.position = Vector3.Lerp(track[frame], track[next], alpha);
            Vector3 direction = track[next] - track[Mathf.Max(0, frame - 1)];
            if (direction.sqrMagnitude > 0)
                planes[i].transform.rotation = Quaternion.LookRotation(direction, Vector3.up);
            LineRenderer trail = trails[i];
            trail.startColor = trail.endColor = i == selected ? Ink : Hex(0x486477);
            if (lastFrame != frame)
            {
                trail.positionCount = frame + 1;
                for (int j = 0; j <= frame; j++)
                    trail.SetPosition(j, track[j]);
            }
            // Future dots stay hidden when a viewer scrubs backward before an observation.
            Transform reports = observationGroups[i].transform;
            for (int j = 0; j < reports.childCount; j++)
                reports.GetChild(j).gameObject.SetActive(data.aircraft[i].reportIndices[j] <= frame);
        }
        lastFrame = frame;
        for (int i = 0; i < regionGroups.Length; i++)
        {
            ReplayData.Forecast forecast = data.forecasts[i];
            int method = Array.FindIndex(data.methods, item => item.id == forecast.method);
            regionGroups[i].SetActive(time >= data.cutoffS && forecast.aircraftId == data.aircraft[selected].id &&
                                      forecast.horizonS == data.horizonsS[horizonIndex] && visible[method]);
        }
    }

    Texture2D Texture(Color color)
    {
        if (colors.TryGetValue(color, out Texture2D cached))
            return cached;
        var texture = new Texture2D(1, 1, TextureFormat.RGBA32, false);
        texture.SetPixel(0, 0, color);
        texture.Apply();
        colors.Add(color, texture);
        return texture;
    }

    void RectFill(Rect rect, Color color) => GUI.DrawTexture(rect, Texture(color));

    static GUIStyle Text(int size, Color color, bool bold = false, TextAnchor anchor = TextAnchor.MiddleLeft)
    {
        var style = new GUIStyle(GUI.skin.label) { fontSize = size, alignment = anchor,
            fontStyle = bold ? FontStyle.Bold : FontStyle.Normal, clipping = TextClipping.Clip };
        style.normal.textColor = color;
        return style;
    }

    GUIStyle ButtonStyle(Color color, Color foreground)
    {
        var style = Text(15, foreground, true, TextAnchor.MiddleCenter);
        style.normal.background = Texture(color);
        style.hover.background = Texture(Color.Lerp(color, Ink, .12f));
        style.hover.textColor = foreground;
        style.active.background = Texture(Color.Lerp(color, Ink, .20f));
        style.active.textColor = foreground;
        return style;
    }

    void MakeStyles()
    {
        heading = Text(34, Ink, true);
        subtitle = Text(19, Muted);
        label = Text(16, Ink, true);
        small = Text(13, Muted);
        center = Text(14, Ink, true, TextAnchor.MiddleCenter);
        button = ButtonStyle(Hex(0xEBF1EE), Ink);
        pressed = ButtonStyle(Teal, Color.white);
        slider = new GUIStyle(GUI.skin.horizontalSlider) { fixedHeight = 7 };
        slider.normal.background = Texture(Edge);
        thumb = new GUIStyle(GUI.skin.horizontalSliderThumb) { fixedWidth = 16, fixedHeight = 16 };
        thumb.normal.background = thumb.active.background = thumb.hover.background = Texture(Teal);
    }

    static string ClockTime(float t) => $"{(int)t / 60:00}:{(int)t % 60:00}";

    void OnGUI()
    {
        if (heading == null)
            MakeStyles();
        if (startError != null)
        {
            GUI.Label(new Rect(20, 20, Screen.width - 40, 50), startError, subtitle);
            return;
        }
        if (data == null || scale <= 0)
            return;
        GUI.matrix = Matrix4x4.Scale(new Vector3(scale, scale, 1));
        Rect plot = Plot();
        RectFill(new Rect(0, 0, width, plot.y), Ivory);
        RectFill(new Rect(0, plot.y, plot.x, plot.height), Ivory);
        RectFill(new Rect(plot.xMax, plot.y, width - plot.xMax, plot.height), Ivory);
        RectFill(new Rect(0, plot.yMax, width, height - plot.yMax), Ivory);
        GUI.Label(new Rect(26, 20, width - 52, 43), "North Atlantic forecast replay", heading);
        GUI.Label(new Rect(26, 66, width - 52, 29), data.scenario + "  ·  " + data.provenance, subtitle);
        GUI.Label(new Rect(plot.x + 23, plot.y + 15, 250, 27), data.west, label);
        GUI.Label(new Rect(plot.xMax - 143, plot.y + 15, 130, 27), data.east, label);
        RectFill(new Rect(plot.x + 12, plot.yMax - 52, 280, 40), Hex(0xD6EAF1));
        RectFill(new Rect(plot.x + 20, plot.yMax - 43, 8, 8), Teal);
        GUI.Label(new Rect(plot.x + 33, plot.yMax - 49, 110, 20), "Position reports", small);
        RectFill(new Rect(plot.x + 144, plot.yMax - 39, 18, 2), Ink);
        GUI.Label(new Rect(plot.x + 168, plot.yMax - 49, 116, 20), "Simulated track", small);
        GUI.Label(new Rect(plot.x + 19, plot.yMax - 29, 266, 17), "Pressure altitude · vertical scale ×18", small);
        DrawSidebar(new Rect(plot.xMax + 13, plot.y, width - plot.xMax - 31, plot.height));
        DrawTimeline(new Rect(20, plot.yMax + 16, width - 40, 81));
        GUI.Label(new Rect(25, height - 31, width - 50, 22), "Simulated tracks · FlowATC forecasting anchor", small);
    }

    void Panel(Rect rect)
    {
        RectFill(rect, Edge);
        RectFill(new Rect(rect.x + 1, rect.y + 1, rect.width - 2, rect.height - 2), Cream);
    }

    void DrawSidebar(Rect panel)
    {
        Panel(panel);
        float x = panel.x + 15, w = panel.width - 30, y = panel.y + 15;
        GUI.Label(new Rect(x, y, w, 25), "Aircraft", label);
        if (GUI.Button(new Rect(x, y + 31, w, 33), data.aircraft[selected].id + "   ▾", button))
            chooseAircraft = !chooseAircraft;
        if (chooseAircraft)
        {
            for (int i = 0; i < data.aircraft.Length; i++)
                if (GUI.Button(new Rect(x + i * w / 4, y + 70, w / 4 - 2, 28),
                               data.aircraft[i].id, i == selected ? pressed : button))
                {
                    selected = i;
                    chooseAircraft = false;
                }
        }
        GUI.Label(new Rect(x, y + 109, w, 24), "Forecast horizon", label);
        for (int i = 0; i < data.horizonsS.Length; i++)
            if (GUI.Button(new Rect(x + i * w / 3, y + 138, w / 3 - 2, 34), $"+{data.horizonsS[i] / 60} min",
                           i == horizonIndex ? pressed : button))
                horizonIndex = i;
        RectFill(new Rect(x, y + 189, w, 1), Edge);
        for (int i = 0; i < data.methods.Length; i++)
        {
            float row = y + 205 + i * 40;
            if (GUI.Button(new Rect(x, row, 25, 25), visible[i] ? "✓" : "", visible[i] ? pressed : button))
                visible[i] = !visible[i];
            RectFill(new Rect(x + 33, row + 6, 13, 13), MethodColors[i]);
            GUI.Label(new Rect(x + 51, row - 3, w - 51, 20), data.methods[i].name, small);
            if (time >= data.cutoffS)
            {
                ReplayData.Forecast entry = Array.Find(data.forecasts, f => f.method == data.methods[i].id &&
                    f.aircraftId == data.aircraft[selected].id && f.horizonS == data.horizonsS[horizonIndex]);
                GUI.Label(new Rect(x + 51, row + 13, w - 51, 19), $"{entry.radiusM / 1000f:F1} km radius", small);
            }
        }
        int frame = data.FrameAt(time);
        float altitudeFeet = data.aircraft[selected].track[frame].pressureAltitudeM * FeetPerMetre;
        GUI.Label(new Rect(x, y + 337, w, 23), $"{data.aircraft[selected].id}   {altitudeFeet:N0} ft", label);
        GUI.Label(new Rect(x, y + 367, w, 23), $"{data.reportCadenceS / 60}-minute reports · Flow seed {data.flowSeed}", small);
        GUI.Label(new Rect(x, y + 391, w, 23), "Regions shown at issue altitude", small);
    }

    void DrawTimeline(Rect panel)
    {
        Panel(panel);
        float x = panel.x + 110, y = panel.y + 12, w = panel.width - 132;
        if (GUI.Button(new Rect(panel.x + 13, y + 11, 80, 40), playing ? "Pause" : "Play", pressed))
            TogglePlayback();
        GUI.Label(new Rect(x, y, 130, 24), $"Time {ClockTime(time)}", label);
        float max = data.clockS[^1];
        float updated = GUI.HorizontalSlider(new Rect(x, y + 30, w, 18), time, 0, max, slider, thumb);
        if (!Mathf.Approximately(updated, time))
        {
            time = Mathf.Round(updated);
            playing = false;
        }
        float cutoffX = x + w * data.cutoffS / max;
        RectFill(new Rect(cutoffX, y + 30, 1.5f, 13), Ink);
        if (GUI.Button(new Rect(cutoffX - 60, y + 45, 120, 20), $"Issue {ClockTime(data.cutoffS)}", center))
        {
            time = data.cutoffS;
            playing = false;
        }
        foreach (int horizon in data.horizonsS)
        {
            float targetX = x + w * (data.cutoffS + horizon) / max;
            GUI.Label(new Rect(Mathf.Min(targetX - 30, panel.xMax - 72), y + 45, 64, 20),
                      $"+{horizon / 60} min", center);
        }
    }

    IEnumerator VerifyPlayback(string directory)
    {
        Time.timeScale = 1;
        time = data.cutoffS - 1;
        Refresh();
        bool hidesEarly = ActiveRegions() == 0;
        time = data.cutoffS;
        Refresh();
        bool showsAtIssue = ActiveRegions() == data.methods.Length;
        visible[0] = false;
        Refresh();
        bool toggle = ActiveRegions() == data.methods.Length - 1;
        visible[0] = true;
        horizonIndex = 2;
        selected = 1;
        Refresh();
        bool selection = true;
        for (int i = 0; i < regionGroups.Length; i++)
        {
            if (!regionGroups[i].activeSelf)
                continue;
            ReplayData.Forecast target = data.forecasts[i];
            selection &= target.aircraftId == data.aircraft[1].id && target.horizonS == data.horizonsS[2];
        }
        playing = true;
        Advance(1);
        bool advances = time == data.cutoffS + 30;
        playing = false;
        time = data.cutoffS + data.horizonsS[0];
        horizonIndex = 1;
        selected = 0;
        Refresh();
        bool position = Vector3.Distance(planes[0].transform.position, ScenePoint(data.aircraft[0].track[data.FrameAt(time)])) < .0001f;
        bool regions = true;
        for (int i = 0; i < regionGroups.Length; i++)
        {
            ReplayData.Forecast forecast = data.forecasts[i];
            Transform group = regionGroups[i].transform;
            Vector3 centrePoint = ScenePoint(forecast.centre);
            Transform marker = group.Find("Measured position");
            LineRenderer outline = group.Find("Region outline").GetComponent<LineRenderer>();
            Vector3 east = outline.GetPosition(0) - centrePoint;
            Vector3 north = outline.GetPosition(16) - centrePoint;
            regions &= Vector3.Distance(marker.position, centrePoint) < .0001f &&
                       Mathf.Abs(east.x * SceneMetres - forecast.eastRadiusM) < .06f &&
                       Mathf.Abs(north.z * SceneMetres - forecast.radiusM) < .06f;
        }
        Directory.CreateDirectory(directory);
        // Wait for the player splash and first presentation before capturing the scene.
        yield return new WaitForSecondsRealtime(4);
        yield return new WaitForEndOfFrame();
        string image = Path.Combine(directory, "Unity_Replay.png");
        ScreenCapture.CaptureScreenshot(image);
        for (int i = 0; i < 4; i++)
            yield return new WaitForEndOfFrame();
        bool ok = hidesEarly && showsAtIssue && toggle && selection && advances && position && regions && File.Exists(image);
        File.WriteAllText(Path.Combine(directory, "unity_checks.json"),
            JsonUtility.ToJson(new Verification { passed = ok, hidesEarly = hidesEarly, showsAtIssue = showsAtIssue,
                methodToggle = toggle, aircraftAndHorizon = selection, playbackAdvance = advances,
                exportedPosition = position, exportedRegions = regions, checkedRegions = regionGroups.Length,
                screenshotSaved = File.Exists(image) }, true) + "\n");
        Application.Quit(ok ? 0 : 2);
    }

    int ActiveRegions()
    {
        int count = 0;
        foreach (GameObject region in regionGroups)
            if (region.activeSelf)
                count++;
        return count;
    }

    [Serializable] sealed class Verification
    {
        public bool passed, hidesEarly, showsAtIssue, methodToggle, aircraftAndHorizon, playbackAdvance;
        public bool exportedPosition, exportedRegions, screenshotSaved;
        public int checkedRegions;
    }
}
