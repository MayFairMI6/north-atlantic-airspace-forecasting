"""PROCEDURAL: numbers for the matched architecture benchmark (main slide 9, A16, A17) and the Qwen retention comparison (A44).
Re-reads outputs/forecast_pilot/jfk_flowatc_benchmark_v1/results.json and outputs/dataset_v2/video_memory_v5/local_qwen_retention_v2/*.json,
asserts the report values and the claims on the slides, and writes benchmark_qwen_numbers_v3.json.
Benchmark metres: seed-averaged scores of each seed's equal-weight mean path; ADE = mean 3D error over six forecast times, FDE = error at +30 s.
Usage (project root):  .venv/bin/python outputs/nov13/flowatc_deck_v3/make_benchmark_qwen_v3.py
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
B = json.loads((ROOT / "outputs/forecast_pilot/jfk_flowatc_benchmark_v1/results.json").read_text())
PR = json.loads((ROOT / "outputs/forecast_pilot/jfk_flowatc_benchmark_v1/protocol.json").read_text())
ARMS = ["constant_velocity", "compact_residual", "compact_direct", "transformer_residual", "transformer_direct"]
PH = {"arr": "arrival_proxy", "dep": "departure_proxy"}
N = {"bench": {"cells": {}, "vert": {}, "sd": {}, "paired": {}, "ens": {}, "n": {}}}


def approx(a, b, tol=0.006):
    assert abs(a - b) <= tol, (a, b)


assert (B["train"], B["validation"]) == (211, 125) and PR["training_seeds"] == [17, 29, 41] and PR["updates"] == 1500 and PR["draws"] == 20 and PR["euler_steps"] == 20
assert {B["fits"][a]["17"]["parameters"] for a in ("compact_residual", "compact_direct")} == {24466} and {B["fits"][a]["17"]["parameters"] for a in ("transformer_residual", "transformer_direct")} == {34275}
for coh in ("original", "later"):
    seeds = B["cohorts"][coh]["per_seed"]
    assert sorted(seeds) == ["17", "29", "41"]
    for ph, key in PH.items():
        N["bench"]["n"][f"{coh}:{ph}"] = B["cohorts"][coh]["comparison"][key]["n"]
        for a in ARMS:
            ade = np.array([seeds[s][key]["errors_m"][a]["three_d"]["ade"] for s in seeds]); fde = np.array([seeds[s][key]["errors_m"][a]["three_d"]["fde"] for s in seeds])
            vert = np.array([seeds[s][key]["errors_m"][a]["vertical"]["ade"] for s in seeds])
            N["bench"]["cells"][f"{coh}:{ph}:{a}"] = [float(ade.mean()), float(fde.mean())]
            N["bench"]["vert"][f"{coh}:{ph}:{a}"] = float(vert.mean())
            N["bench"]["sd"][f"{coh}:{ph}:{a}"] = float(ade.std(ddof=1)) if a != "constant_velocity" else 0.0
        N["bench"]["paired"][f"{coh}:{ph}"] = {k: [v["mean"], v["ci95"]] for k, v in B["cohorts"][coh]["comparison"][key]["paired_three_d_mean"].items()}
        N["bench"]["ens"][f"{coh}:{ph}"] = {a: [e["best_of_20_mean_m"], e["best_of_20_endpoint_m"], e["joint_energy_m"]] for a, e in B["cohorts"][coh]["comparison"][key]["ensemble"].items()}
assert N["bench"]["n"] == {"original:arr": 58, "original:dep": 61, "later:arr": 77, "later:dep": 85}
rep = {"original:arr": [(161.16, 274.41), (119.32, 184.37), (108.99, 161.35), (117.38, 180.73), (112.64, 190.48)], "original:dep": [(635.82, 1408.45), (258.85, 512.88), (249.71, 495.05), (279.58, 546.88), (254.90, 513.05)],
       "later:arr": [(150.91, 268.36), (112.13, 182.58), (108.12, 175.01), (109.30, 172.25), (107.68, 187.18)], "later:dep": [(501.34, 1124.40), (283.26, 588.68), (305.47, 616.92), (332.16, 676.87), (295.83, 612.68)]}
for k, rows in rep.items():
    for a, (ade, fde) in zip(ARMS, rows):
        approx(N["bench"]["cells"][f"{k}:{a}"][0], ade); approx(N["bench"]["cells"][f"{k}:{a}"][1], fde)
c = N["bench"]["cells"]
for k in rep:                                    # all four learned configurations beat constant velocity everywhere, with intervals excluding zero
    for a in ARMS[1:]:
        assert c[f"{k}:{a}"][0] < c[f"{k}:constant_velocity"][0]
        lo, hi = N["bench"]["paired"][k][f"{a}_minus_constant_velocity"][1]; assert hi < 0, (k, a)
p = N["bench"]["paired"]
approx(p["later:dep"]["transformer_residual_minus_compact_residual"][0], 48.90); approx(p["later:dep"]["transformer_residual_minus_compact_residual"][1][0], 30.44); approx(p["later:dep"]["transformer_residual_minus_compact_residual"][1][1], 66.80)
approx(p["original:dep"]["transformer_residual_minus_compact_residual"][0], 20.73); approx(p["original:dep"]["transformer_residual_minus_compact_residual"][1][0], 3.85); approx(p["original:dep"]["transformer_residual_minus_compact_residual"][1][1], 37.94)
approx(p["later:arr"]["transformer_residual_minus_compact_residual"][0], -2.83); approx(p["later:arr"]["transformer_residual_minus_compact_residual"][1][0], -8.78); approx(p["later:arr"]["transformer_residual_minus_compact_residual"][1][1], 3.42)
for ph in ("arr", "dep"):                        # direct-target architecture contrasts on the later cohort span zero
    lo, hi = p[f"later:{ph}"]["transformer_direct_minus_compact_direct"][1]; assert lo < 0 < hi
approx(N["bench"]["sd"]["later:dep:compact_residual"], 15.43); approx(N["bench"]["sd"]["later:dep:transformer_residual"], 47.28)
v = N["bench"]["vert"]
approx(v["later:arr:transformer_direct"], 13.89); approx(v["later:arr:constant_velocity"], 18.41); approx(v["later:arr:compact_residual"], 19.88)
approx(v["later:dep:transformer_direct"], 30.79); approx(v["later:dep:compact_residual"], 32.05)
e = N["bench"]["ens"]
for k, a, t3 in (("later:arr", "compact_residual", (83.30, 77.17, 229.61)), ("later:arr", "transformer_residual", (74.48, 75.08, 227.62)), ("later:dep", "compact_residual", (159.42, 276.65, 640.82)),
                 ("later:dep", "transformer_direct", (183.18, 264.45, 664.91)), ("later:arr", "transformer_direct", (90.06, 86.35, 224.68)), ("later:dep", "compact_direct", (180.26, 243.18, 662.69))):
    for x, y in zip(e[k][a], t3): approx(x, y)

# ---------- Qwen retention comparison ----------
Q = ROOT / "outputs/dataset_v2/video_memory_v5/local_qwen_retention_v2"
S = json.loads((Q / "test_summary.json").read_text()); COV = json.loads((Q / "coverage.json").read_text())
N["qwen"] = {}
for arm in ("frozen", "tuned"):
    a = S[arm]
    N["qwen"][arm] = {"all_n": a["all"]["n"], "complete_all_revised": a["all"]["semantic_correct"], "supported_complete_revised": a["supported"]["semantic_correct"],
                      "delayed_complete_revised": a["delayed_or_dialogue"]["semantic_correct"], "valid_revised": a["all"]["valid_schema"], "truncated_revised": a["all"]["truncated"],
                      "citations_strict_revised": a["supported"]["jointly_grounded"], "abstain_revised": a["unobservable"]["jointly_grounded"], "abstain_exact_revised": a["unobservable"]["exact"]}
assert [N["qwen"][a]["complete_all_revised"] for a in ("frozen", "tuned")] == [13, 13] and [N["qwen"][a]["supported_complete_revised"] for a in ("frozen", "tuned")] == [7, 7]
assert [N["qwen"][a]["citations_strict_revised"] for a in ("frozen", "tuned")] == [0, 0] and [N["qwen"][a]["abstain_revised"] for a in ("frozen", "tuned")] == [0, 6]
assert [N["qwen"][a]["valid_revised"] for a in ("frozen", "tuned")] == [1, 12] and [N["qwen"][a]["truncated_revised"] for a in ("frozen", "tuned")] == [8, 0]
cov = lambda arm: (sum(r["covered"] for r in COV[arm] if r["supported"]), sum(r["supported"] for r in COV[arm]))
assert (cov("old"), cov("new")) == ((10, 30), (30, 30))
SC = json.loads((Q / "scored_test.json").read_text())["frozen"]
delayed = [r["id"] for r in SC if r["task"] in ("delayed_visual", "dialogue_and_delayed_visual", "delayed_order")]
cov_by = {arm: {r["id"]: r["covered"] for r in COV[arm]} for arm in ("old", "new")}
N["qwen"]["coverage"] = {"supported": {"old": cov("old"), "new": cov("new")}, "delayed_or_dialogue": {"old": [sum(cov_by["old"][i] for i in delayed), len(delayed)], "new": [sum(cov_by["new"][i] for i in delayed), len(delayed)]}}
assert N["qwen"]["coverage"]["delayed_or_dialogue"] == {"old": [6, 18], "new": [18, 18]}    # same 18 delayed or dialogue-dependent test questions
PQ = json.loads((Q / "protocol.json").read_text())
N["qwen"]["protocol_keys"] = list(PQ.keys())
(OUT / "benchmark_qwen_numbers_v3.json").write_text(json.dumps(N, indent=1, default=float))
print("ok", N["qwen"]["coverage"])
