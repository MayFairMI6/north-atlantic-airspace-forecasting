"""Capacity-matched developmental CFM budget sweep using a shared manifest."""
import argparse
import json
import os
import time
from pathlib import Path

import numpy as np

from shared_visual_memory import digest, forecast_features, read_rows


def make_network(numeric_dim=4):
    import torch
    from torch import nn

    class BudgetForecaster(nn.Module):
        def __init__(self):
            super().__init__()
            self.project = nn.Linear(512, 32)
            # Six slots: projected feature, relative time, explicit presence mask.
            input_dim = 6 * (32 + 2) + numeric_dim + 6 + 1
            self.net = nn.Sequential(nn.Linear(input_dim, 128), nn.SiLU(),
                                     nn.Linear(128, 128), nn.SiLU(), nn.Linear(128, 6))

        def forward(self, x, data, t):
            mask = data["mask"][..., None]
            # Mask after projection: padding must not expose projection bias.
            images = torch.cat([self.project(data["features"]) * mask,
                                data["times"][..., None] * mask, mask], dim=-1).flatten(1)
            return self.net(torch.cat([x, images, data["numeric"], t], dim=1))

    return BudgetForecaster()


def pack(rows, targets, cache, device, track_only=False):
    import torch
    values = []
    for row in rows:
        f, seconds, mask = forecast_features(row, cache, track_only)
        target = targets[row["case_id"]]
        values.append(dict(features=f, times=seconds, mask=mask,
                           numeric=target["numeric"], target=np.array(target["residual"]).flatten()))
    return {k: torch.tensor(np.array([v[k] for v in values]), dtype=torch.float32, device=device)
            for k in values[0]}


def main():
    import torch
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--features", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--steps", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=17)
    args = parser.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        raise ValueError("Use a fresh output directory; completed results are immutable")
    args.out.mkdir(parents=True, exist_ok=True)
    protocol = json.loads((args.data / "protocol.json").read_text())
    reference_kind = protocol.get("reference_kind", "cv")
    reference_key = "cv" if reference_kind == "cv" else "reference"
    if args.steps != protocol["training"]["steps"] or args.seed not in protocol["training"]["seeds"]:
        raise ValueError("Training configuration differs from frozen protocol")
    state = json.loads((args.data / "manifest_status.json").read_text())
    for filename, key in [("inference_manifest.jsonl", "manifest_sha256"),
                          ("forecast_targets.jsonl", "targets_sha256")]:
        if digest(args.data / filename) != state[key]:
            raise ValueError("Changed manifest/targets")
    if digest(args.features) != state["features_sha256"]:
        raise ValueError("Changed feature cache")
    rows = read_rows(args.data / "inference_manifest.jsonl")
    targets = {v["case_id"]: v for v in read_rows(args.data / "forecast_targets.jsonl")}
    cache = dict(np.load(args.features, allow_pickle=False))
    torch.set_num_threads(2)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    arms = ["track_only"] + state["conditions"]
    report = dict(completed=False, job_id=os.environ.get("SLURM_JOB_ID"),
                  protocol_sha256=digest(args.data / "protocol.json"),
                  manifest_sha256=state["manifest_sha256"], seed=args.seed, steps=args.steps,
                  device=device, gpu=torch.cuda.get_device_name() if device == "cuda" else None,
                  torch=torch.__version__, arms={}, paid_calls=0,
                  evaluation="Previously inspected weak-label developmental sources; not confirmatory",
                  qa="Pending independently reviewed event labels; not evaluated")
    begin = time.time()
    for arm in arms:
        base = "current_only" if arm == "track_only" else arm
        groups = {s: [v for v in rows if v["arm"] == base and v["split"] == s]
                  for s in ["train", "validation", "test"]}
        data = {s: pack(v, targets, cache, device, arm == "track_only") for s, v in groups.items()}
        torch.manual_seed(args.seed)
        model = make_network(data["train"]["numeric"].shape[1]).to(device)
        optimizer = torch.optim.AdamW(model.parameters(), lr=.001)
        generator = torch.Generator(device=device).manual_seed(29)
        validation = data["validation"]
        noise = torch.randn(validation["target"].shape, device=device, generator=generator)
        times = torch.rand((len(noise), 1), device=device, generator=generator)
        best, best_step, history = float("inf"), None, []
        for step in range(1, args.steps + 1):
            ix = torch.randint(len(data["train"]["target"]), (32,), device=device)
            batch = {k: v[ix] for k, v in data["train"].items()}
            z = torch.randn_like(batch["target"])
            t = torch.rand((len(ix), 1), device=device)
            loss = (model((1 - t) * z + t * batch["target"], batch, t) - (batch["target"] - z)).square().mean()
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1)
            optimizer.step()
            if step % 100 == 0 or step == args.steps:
                with torch.no_grad():
                    val = float((model((1 - times) * noise + times * validation["target"], validation, times)
                                 - (validation["target"] - noise)).square().mean())
                history.append(dict(step=step, validation_loss=val))
                if val < best:
                    best, best_step = val, step
                    torch.save(model.state_dict(), args.out / (arm + ".pt"))
        model.load_state_dict(torch.load(args.out / (arm + ".pt"), weights_only=True))
        generator = torch.Generator(device=device).manual_seed(41)
        test = {k: v.repeat_interleave(20, 0) for k, v in data["test"].items()}
        x = torch.randn((len(test["target"]), 6), device=device, generator=generator)
        with torch.no_grad():
            for j in range(20):
                x += model(x, test, torch.full((len(x), 1), j / 20, device=device)) / 20
        truth = np.array([targets[v["case_id"]]["truth"] for v in groups["test"]])
        reference = np.array([targets[v["case_id"]][reference_key] for v in groups["test"]])
        samples = x.cpu().numpy().reshape(-1, 20, 3, 2) * 32 + reference[:, None]
        errors = np.linalg.norm(samples.mean(1) - truth, axis=-1)
        samples_error = np.linalg.norm(samples - truth[:, None], axis=-1)
        # Empirical V-statistic averaged over marginal 2D positions, matching the prior pilot convention.
        cross = np.linalg.norm(samples[:, :, None] - samples[:, None, :], axis=-1)
        energy = samples_error.mean() - .5 * cross.mean()
        metrics = dict(mean_ADE_px=float(errors.mean()), mean_FDE_px=float(errors[:, -1].mean()),
                       minADE20_px=float(samples_error.mean(2).min(1).mean()),
                       marginal_energy_px=float(energy), n=len(truth))
        np.savez(args.out / (arm + "_predictions.npz"), samples=samples, truth=truth,
                 case_ids=np.array([v["case_id"] for v in groups["test"]]), **{reference_key: reference})
        report["arms"][arm] = dict(parameters=sum(v.numel() for v in model.parameters()),
                                   budget=0 if arm == "track_only" else groups["test"][0]["budget"],
                                   images="none" if arm == "track_only" else "selected plus fixed current",
                                   counts={s: len(v) for s, v in groups.items()},
                                   best_step=best_step, validation_loss=best, history=history, metrics=metrics)
        (args.out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
        print(arm, json.dumps(metrics), flush=True)
    error = np.linalg.norm(reference - truth, axis=-1)
    report.update(completed=True, elapsed_seconds=time.time() - begin)
    report[reference_key] = dict(mean_ADE_px=float(error.mean()), mean_FDE_px=float(error[:, -1].mean()))
    if reference_kind != "cv":
        report["reference_kind"] = reference_kind
    (args.out / "results.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
