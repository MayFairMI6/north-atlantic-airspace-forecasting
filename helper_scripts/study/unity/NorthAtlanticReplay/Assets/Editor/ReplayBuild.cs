using System;
using System.IO;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;

// PROCEDURAL: create the editable scene and package an offline Apple Silicon player.
public static class ReplayBuild
{
    const string Scene = "Assets/NorthAtlanticReplay.unity";

    public static void Mac()
    {
        string output = Environment.GetEnvironmentVariable("OCEANIC_REPLAY_APP");
        if (string.IsNullOrEmpty(output) || !output.EndsWith(".app", StringComparison.Ordinal))
            throw new InvalidOperationException("Set OCEANIC_REPLAY_APP to the destination .app path.");
        var data = AssetDatabase.LoadAssetAtPath<TextAsset>("Assets/Data/replay.json");
        ReplayData.Parse(data);
        var shader = Shader.Find("Sprites/Default");
        if (shader == null)
            throw new InvalidOperationException("The replay material shader is missing.");
        var scene = File.Exists(Scene)
            ? EditorSceneManager.OpenScene(Scene)
            : EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        OceanicReplay replay = UnityEngine.Object.FindFirstObjectByType<OceanicReplay>();
        if (replay == null)
            replay = new GameObject("North Atlantic forecast replay").AddComponent<OceanicReplay>();
        replay.Configure(data, shader);
        if (!EditorSceneManager.SaveScene(scene, Scene))
            throw new IOException("Unity could not save the replay scene.");
        EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(Scene, true) };
        PlayerSettings.productName = "North Atlantic Forecast Replay";
        PlayerSettings.companyName = "Aircraft Forecast Research";
        PlayerSettings.defaultScreenWidth = 1440;
        PlayerSettings.defaultScreenHeight = 900;
        PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
        PlayerSettings.resizableWindow = true;
        PlayerSettings.SetArchitecture(UnityEditor.Build.NamedBuildTarget.Standalone, 1);
        BuildReport build = BuildPipeline.BuildPlayer(new[] { Scene }, output, BuildTarget.StandaloneOSX, BuildOptions.None);
        if (build.summary.result != BuildResult.Succeeded)
            throw new InvalidOperationException($"Replay build ended with {build.summary.result}.");
    }
}
