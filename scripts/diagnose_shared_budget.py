"""Validation-selected shrinkage of point forecasts; exploratory, not a new test claim."""
import argparse
import json
from pathlib import Path

import numpy as np

from shared_visual_memory import digest, read_rows
from shared_budget_forecast import make_network, pack


def main():
    import torch
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--features", type=Path, required=True)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        raise ValueError("Preserve prior outputs; choose a fresh output directory")
    args.out.mkdir(parents=True, exist_ok=True)
    protocol = json.loads((args.data / "mitigation_protocol.json").read_text())
    alphas = protocol["point_forecast_residual_scales"]
    rows = read_rows(args.data / "inference_manifest.jsonl")
    targets = {v["case_id"]: v for v in read_rows(args.data / "forecast_targets.jsonl")}
    features = dict(np.load(args.features, allow_pickle=False))
    previous = json.loads((args.run / "results.json").read_text())
    assert previous["completed"]
    state = json.loads((args.data / "manifest_status.json").read_text())
    assert digest(args.data / "inference_manifest.jsonl") == previous["manifest_sha256"]
    assert digest(args.features) == state["features_sha256"]
    torch.set_num_threads(2)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    report = dict(complete=False, protocol_sha256=digest(args.data / "mitigation_protocol.json"),
                  gpu=torch.cuda.get_device_name() if device == "cuda" else None,
                  status="Exploratory mitigation on inspected sources; validation chooses scale; not confirmatory",
                  training=False, paid_calls=0, arms={})
    for arm in previous["arms"]:
        model = make_network().to(device).eval()
        model.load_state_dict(torch.load(args.run / (arm + ".pt"), weights_only=True))
        base = "current_only" if arm == "track_only" else arm
        predictions = {}
        for split in ["validation", "test"]:
            rr = [r for r in rows if r["arm"] == base and r["split"] == split]
            data = pack(rr, targets, features, device, arm == "track_only")
            d = {k: v.repeat_interleave(20, 0) for k, v in data.items()}
            generator = torch.Generator(device=device).manual_seed(41)
            x = torch.randn((len(d["numeric"]), 6), generator=generator, device=device)
            with torch.inference_mode():
                for j in range(20):
                    x += model(x, d, torch.full((len(x), 1), j / 20, device=device)) / 20
            cv = np.array([targets[r["case_id"]]["cv"] for r in rr])
            truth = np.array([targets[r["case_id"]]["truth"] for r in rr])
            samples = x.cpu().numpy().reshape(-1, 20, 3, 2) * 32 + cv[:, None]
            predictions[split] = (samples.mean(1), truth, cv)
            if split == "test":
                prior = np.load(args.run / (arm + "_predictions.npz"), allow_pickle=False)
                np.testing.assert_allclose(samples, prior["samples"], rtol=1e-5, atol=1e-4)
        mean, truth, cv = predictions["validation"]
        losses = [float(np.linalg.norm(cv + a * (mean - cv) - truth, axis=-1).mean()) for a in alphas]
        index = int(np.argmin(losses))
        alpha = alphas[index]
        mean, truth, cv = predictions["test"]
        point = cv + alpha * (mean - cv)
        error = np.linalg.norm(point - truth, axis=-1)
        report["arms"][arm] = dict(selected_scale=alpha, validation_losses=dict(zip(map(str, alphas), losses)),
                                  mean_ADE_px=float(error.mean()), mean_FDE_px=float(error[:, -1].mean()),
                                  old_ADE_px=previous["arms"][arm]["metrics"]["mean_ADE_px"],
                                  samples_reproduced=True)
        np.savez(args.out / (arm + "_points.npz"), point=point, truth=truth, cv=cv)
    report["complete"] = True
    (args.out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
