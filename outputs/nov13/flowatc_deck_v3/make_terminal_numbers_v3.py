"""PROCEDURAL: numbers and one schematic for the terminal-departure part of the Slot A deck (v3).
Reads the saved results of the JFK smoothing, calibration and European recalibration studies, asserts the
headline values quoted in each report, and writes deck_numbers_terminal_v3.json plus fig_correction_schematic.png.
Usage (project root):  .venv/bin/python outputs/nov13/flowatc_deck_v3/make_terminal_numbers_v3.py
Units: coverage gaps and flag rates are fractions in the JSON (shown as percentage points / percent on slides);
errors are metres. Intervals are paired 95% source-date or flight bootstrap intervals taken from the result files.
"""
import json
from pathlib import Path
from statistics import NormalDist

import matplotlib
import matplotlib.image
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
FP = ROOT / "outputs/forecast_pilot"
NAVY, TEAL, VIOLET, AMBER, CORAL, SLATE, MIST, INK = "#0A1F33", "#0E8A8A", "#6E56B8", "#E39B16", "#D4482F", "#4A5B6C", "#C9D3DC", "#14263A"


def load(name):
    return json.loads((FP / name / "results.json").read_text())


T = {}


def approx(a, b, tol=0.005):
    assert abs(a - b) <= tol, (a, b)


def block(m):
    """One method's headline numbers. Gap/flag values stay fractions; widths and energies are metres."""
    cov = np.array(m["coverage"])      # [horizon 6][axis 3][interval level 3]
    wid = np.array(m["interval_width_m"])
    mt = m.get("metrics", m)           # the first calibration audit stores the metrics flat
    pe = m.get("point_errors_m")
    return {"gap": mt["coverage_gap_primary"], "gap_all": mt["coverage_gap_all_horizons"],
            "widest": float(cov[1:5, :, 2].mean()), "width": float(wid[1:5, :, 2].mean()),
            "flags": mt.get("combined_draw_flag_rate"), "energy": mt["joint_path_energy_m"],
            "crps": mt["crps_primary_m"], "energy3d": mt["energy_primary_m"],
            "ade3d": pe["three_d"]["ade"] if pe else None, "fde3d": pe["three_d"]["fde"] if pe else None,
            "by_date": {d: {"gap": v["coverage_gap_primary"], "flags": v["combined_draw_flag_rate"], "n": v["flights"]} for d, v in m.get("by_date", {}).items()}}


def retained(blocks, key):
    """Share of smoothing's raw-to-smoothed flag reduction kept by a method."""
    return (blocks["raw"]["flags"] - blocks[key]["flags"]) / (blocks["raw"]["flags"] - blocks["smoothed"]["flags"])


def pack(res, keys, n):
    b = {k: block(res["methods"][k]) for k in keys}
    out = {"n": n, "m": b, "ci": res["paired_source_date_ci95"]}
    for k in keys:
        if k not in ("raw", "smoothed"):
            out.setdefault("retained", {})[k] = retained(b, k)
    return out


# ---------- JFK smoothing: mean path versus individual draws (85 later and 61 original departures) ----------
S = load("jfk_cutoff_smoothness_v1")
T["smooth"] = {}
for c in ("original", "fresh"):
    C = S["cohorts"][c]
    T["smooth"][c] = {"n": C["flights"], "m": {}}
    for k in ("raw", "prior", "constrained", "mean_preserving"):
        mm = C["methods"][k]
        T["smooth"][c]["m"][k] = {"point_flags": mm["violations"]["point"]["1.0"]["any_including_cutoff"]["rate"],
                                  "draw_flags": mm["violations"]["draw"]["1.0"]["any_including_cutoff"]["rate"],
                                  "ade": mm["point_errors_m"]["three_d"]["ade"], "fde": mm["point_errors_m"]["three_d"]["fde"],
                                  "draw_ade": mm["draw_errors_3d_m"]["ade_3d_m"]}
    T["smooth"][c]["cap_vs_raw_ade"] = [C["paired_vs_raw"]["constrained"]["point"]["ade_3d_m"]["delta"], C["paired_vs_raw"]["constrained"]["point"]["ade_3d_m"]["ci95"]]
    T["smooth"][c]["mp_vs_raw_draw_ade"] = [C["paired_vs_raw"]["mean_preserving"]["draw"]["ade_3d_m"]["delta"], C["paired_vs_raw"]["mean_preserving"]["draw"]["ade_3d_m"]["ci95"]]
T["smooth"]["selected"] = {"strength": S["validation"]["selected"]["strength"], "cap": S["validation"]["selected"]["cap_mps"], "spread_strength": S["validation"]["spread_selected"]}
f = T["smooth"]["fresh"]["m"]
approx(f["raw"]["draw_flags"] * 100, 98.6, 0.05); approx(f["mean_preserving"]["draw_flags"] * 100, 51.5, 0.05)
approx(f["raw"]["ade"], 271.31); approx(f["mean_preserving"]["ade"], 271.31); approx(f["constrained"]["ade"], 285.36)
approx(f["raw"]["draw_ade"], 342.82); approx(f["mean_preserving"]["draw_ade"], 322.90)
approx(f["constrained"]["draw_flags"] * 100, 8.8, 0.05); approx(f["prior"]["draw_flags"] * 100, 34.0, 0.05)
approx(T["smooth"]["fresh"]["cap_vs_raw_ade"][0], 14.05); approx(T["smooth"]["fresh"]["cap_vs_raw_ade"][1][0], 4.15); approx(T["smooth"]["fresh"]["cap_vs_raw_ade"][1][1], 23.23)
approx(T["smooth"]["original"]["m"]["raw"]["draw_flags"] * 100, 99.0, 0.05); approx(T["smooth"]["original"]["m"]["mean_preserving"]["draw_flags"] * 100, 72.5, 0.05)
approx(T["smooth"]["original"]["m"]["constrained"]["ade"] - T["smooth"]["original"]["m"]["raw"]["ade"], 13.73)

# ---------- first calibration check of the smoother: 104 later departures ----------
C0 = load("jfk_calibration_v1")["results"]
cal = {k: block(C0["methods"][k]) for k in ("raw", "smoothed")}
T["calib"] = {"n": 104, "m": cal, "date_ci": C0["source_date_bootstrap_delta_ci95"]["coverage_gap_primary"], "flight_ci": C0["flight_bootstrap_delta_ci95"]["coverage_gap_primary"],
              "by_date_worse": sum(C0["by_date"][d]["smoothed"]["coverage_gap_primary"] > C0["by_date"][d]["raw"]["coverage_gap_primary"] for d in C0["by_date"])}
approx(cal["raw"]["gap"] * 100, 9.33); approx(cal["smoothed"]["gap"] * 100, 27.01); approx(cal["raw"]["gap_all"] * 100, 9.72); approx(cal["smoothed"]["gap_all"] * 100, 32.38)
approx(cal["raw"]["widest"] * 100, 84.13); approx(cal["smoothed"]["widest"] * 100, 60.74); approx(cal["raw"]["width"], 436.32); approx(cal["smoothed"]["width"], 329.42)
approx(cal["raw"]["crps"], 99.84); approx(cal["smoothed"]["crps"], 103.69); approx(cal["raw"]["energy"], 282.82); approx(cal["smoothed"]["energy"], 287.42)
approx(T["calib"]["date_ci"][0] * 100, 14.57); approx(T["calib"]["date_ci"][1] * 100, 19.60); assert T["calib"]["by_date_worse"] == 6

# ---------- first correction (blend family), validated on JFK: 91 departures ----------
R1 = load("jfk_recalibration_v1")
T["recal91"] = pack(R1["results"], ("raw", "smoothed", "half_benefit", "five_point_benefit"), R1["departures"])
r = T["recal91"]["m"]
approx(r["raw"]["gap"] * 100, 7.36); approx(r["five_point_benefit"]["gap"] * 100, 4.68); approx(r["half_benefit"]["gap"] * 100, 9.49); approx(r["smoothed"]["gap"] * 100, 23.66)
approx(r["raw"]["flags"] * 100, 95.38); approx(r["five_point_benefit"]["flags"] * 100, 82.31); approx(r["half_benefit"]["flags"] * 100, 59.40); approx(r["smoothed"]["flags"] * 100, 36.10)
approx(r["raw"]["energy"], 267.59); approx(r["five_point_benefit"]["energy"], 268.74); approx(r["half_benefit"]["energy"], 269.52)
approx(T["recal91"]["retained"]["half_benefit"] * 100, 60.7, 0.05); approx(T["recal91"]["retained"]["five_point_benefit"] * 100, 22.1, 0.05)
assert T["recal91"]["n"] == 91

# ---------- earlier European blend corrections: frozen JFK transfer, then local fit of the same family ----------
TR = load("jfk_recalibration_transfer_v1")
T["transfer"] = {a: pack(TR["airports"][a]["results"], ("raw", "smoothed", "half_benefit", "five_point_benefit"), TR["airports"][a]["departures"]) for a in ("EGLL", "EHAM")}
approx(T["transfer"]["EGLL"]["m"]["raw"]["gap"] * 100, 24.84); approx(T["transfer"]["EGLL"]["m"]["half_benefit"]["gap"] * 100, 29.13); approx(T["transfer"]["EGLL"]["m"]["five_point_benefit"]["flags"] * 100, 99.17)
approx(T["transfer"]["EHAM"]["m"]["raw"]["gap"] * 100, 22.04); approx(T["transfer"]["EHAM"]["m"]["half_benefit"]["flags"] * 100, 86.04); approx(T["transfer"]["EHAM"]["m"]["five_point_benefit"]["energy"], 417.54)
assert (T["transfer"]["EGLL"]["n"], T["transfer"]["EHAM"]["n"]) == (320, 130)
LO = load("jfk_recalibration_local_v1")
lk = ("raw", "smoothed", "jfk_half_benefit", "jfk_five_point_benefit", "half_benefit", "five_point_benefit")
T["local"] = {a: pack(LO["airports"][a]["results"], lk, LO["airports"][a]["departures"]) for a in ("EGLL", "EHAM")}
approx(T["local"]["EGLL"]["m"]["raw"]["gap"] * 100, 23.00); approx(T["local"]["EGLL"]["m"]["half_benefit"]["gap"] * 100, 27.02); approx(T["local"]["EGLL"]["m"]["five_point_benefit"]["flags"] * 100, 87.47)
approx(T["local"]["EHAM"]["m"]["raw"]["gap"] * 100, 31.52); approx(T["local"]["EHAM"]["m"]["five_point_benefit"]["gap"] * 100, 36.20); approx(T["local"]["EHAM"]["m"]["half_benefit"]["flags"] * 100, 93.53)
assert (T["local"]["EGLL"]["n"], T["local"]["EHAM"]["n"]) == (265, 92)

# ---------- smooth-spread correction at Heathrow and Schiphol (fitted locally, six unused dates) ----------
MO = load("jfk_recalibration_modes_v1")
mk = ("raw", "smoothed", "half_benefit", "five_point_benefit", "jfk_half_benefit", "jfk_five_point_benefit", "mode_five_point", "mode_half_benefit")
T["modes"] = {a: pack(MO["airports"][a]["results"], mk, MO["airports"][a]["departures"]) for a in ("EGLL", "EHAM")}
for a in ("EGLL", "EHAM"):
    T["modes"][a]["validation_n"] = MO["airports"][a]["validation_departures"]
mH, mS = T["modes"]["EGLL"]["m"], T["modes"]["EHAM"]["m"]
approx(mH["raw"]["gap"] * 100, 22.52); approx(mH["mode_half_benefit"]["gap"] * 100, 13.04); approx(mH["raw"]["flags"] * 100, 99.48); approx(mH["mode_half_benefit"]["flags"] * 100, 92.74)
approx(mH["mode_five_point"]["gap"] * 100, 28.07); approx(mH["mode_five_point"]["flags"] * 100, 88.96); approx(mH["half_benefit"]["gap"] * 100, 26.86); approx(mH["smoothed"]["gap"] * 100, 37.10)
approx(mH["raw"]["energy"], 498.33); approx(mH["mode_half_benefit"]["energy"], 476.62); approx(mH["mode_half_benefit"]["widest"] * 100, 78.88); approx(mH["raw"]["widest"] * 100, 65.88)
approx(mS["raw"]["gap"] * 100, 30.67); approx(mS["mode_half_benefit"]["gap"] * 100, 19.31); approx(mS["raw"]["flags"] * 100, 99.64); approx(mS["mode_half_benefit"]["flags"] * 100, 95.97)
approx(mS["five_point_benefit"]["gap"] * 100, 38.32); approx(mS["smoothed"]["gap"] * 100, 51.36); approx(mS["raw"]["energy"], 349.28); approx(mS["mode_half_benefit"]["energy"], 332.53); approx(mS["mode_half_benefit"]["widest"] * 100, 77.04)
approx((mS["raw"]["flags"] - mS["mode_half_benefit"]["flags"]) * 100, 3.67); assert abs(mS["mode_half_benefit"]["gap"] - mS["mode_five_point"]["gap"]) < 1e-12
approx(T["modes"]["EGLL"]["retained"]["mode_half_benefit"] * 100, 64.0, 0.05); approx(T["modes"]["EHAM"]["retained"]["mode_half_benefit"] * 100, 52.6, 0.05)
assert (T["modes"]["EGLL"]["n"], T["modes"]["EHAM"]["n"]) == (307, 98)
# dates on which the new setting beat raw (coverage gap, flags)
for a in ("EGLL", "EHAM"):
    bd = T["modes"][a]["m"]; ds = bd["raw"]["by_date"]
    T["modes"][a]["dates_gap_better"] = sum(bd["mode_half_benefit"]["by_date"][d]["gap"] < ds[d]["gap"] for d in ds)
    T["modes"][a]["dates_flags_better"] = sum(bd["mode_half_benefit"]["by_date"][d]["flags"] < ds[d]["flags"] for d in ds)
assert (T["modes"]["EGLL"]["dates_gap_better"], T["modes"]["EHAM"]["dates_gap_better"]) == (5, 6)
assert (T["modes"]["EGLL"]["dates_flags_better"], T["modes"]["EHAM"]["dates_flags_better"]) == (6, 3)
# paired source-date intervals for the new setting versus raw, from the result file
T["modes"]["ci_vs_raw"] = {a: MO["airports"][a]["results"]["paired_source_date_ci95"]["mode_half_benefit"]["raw"] for a in ("EGLL", "EHAM")}

# ---------- Frankfurt: frozen Heathrow and Schiphol settings, two blocks, no Frankfurt fitting ----------
fk = ("raw", "smoothed", "heathrow_frozen", "schiphol_frozen")
F1 = load("jfk_recalibration_frankfurt_v1")
F2 = load("jfk_recalibration_frankfurt_fresh_v1")
T["fra1"] = pack(F1["results"], fk, F1["departures"])
T["fra2"] = pack(F2["results"], fk, F2["departures"])
T["fra2"]["loo"] = F2["leave_one_source_date_out_vs_raw"]
T["fra2"]["settings"] = F2["settings"]
for name, F, exp in (("fra1", T["fra1"], dict(rg=23.17, sg=11.94, rf=98.89, sf=81.56, n=122, rga=22.39, sga=16.39, rw=64.34, sw=78.48, hg=19.78, hf=84.06)),
                     ("fra2", T["fra2"], dict(rg=18.12, sg=8.61, rf=98.33, sf=73.30, n=135, rga=17.25, sga=13.81, rw=69.57, sw=83.77, hg=17.30, hf=77.93))):
    m_ = F["m"]
    approx(m_["raw"]["gap"] * 100, exp["rg"]); approx(m_["schiphol_frozen"]["gap"] * 100, exp["sg"]); approx(m_["raw"]["flags"] * 100, exp["rf"]); approx(m_["schiphol_frozen"]["flags"] * 100, exp["sf"])
    approx(m_["raw"]["gap_all"] * 100, exp["rga"]); approx(m_["schiphol_frozen"]["gap_all"] * 100, exp["sga"]); approx(m_["raw"]["widest"] * 100, exp["rw"]); approx(m_["schiphol_frozen"]["widest"] * 100, exp["sw"])
    approx(m_["heathrow_frozen"]["gap"] * 100, exp["hg"]); approx(m_["heathrow_frozen"]["flags"] * 100, exp["hf"]); assert F["n"] == exp["n"]
approx(T["fra2"]["m"]["smoothed"]["flags"] * 100, 63.41); approx(T["fra2"]["m"]["heathrow_frozen"]["gap_all"] * 100, 21.47); approx(T["fra2"]["m"]["smoothed"]["gap_all"] * 100, 40.23)
approx(T["fra1"]["retained"]["schiphol_frozen"] * 100, 72.3, 0.05); approx(T["fra2"]["retained"]["schiphol_frozen"] * 100, 71.7, 0.05)
approx(T["fra1"]["retained"]["heathrow_frozen"] * 100, 61.9, 0.05)
# every one of the six dates improves with the frozen Schiphol setting on the later block, and it survives each leave-one-date-out check
d2 = T["fra2"]["m"]
T["fra2"]["dates_better"] = {k: [sum(d2[k]["by_date"][d]["gap"] < d2["raw"]["by_date"][d]["gap"] for d in d2["raw"]["by_date"]), sum(d2[k]["by_date"][d]["flags"] < d2["raw"]["by_date"][d]["flags"] for d in d2["raw"]["by_date"])] for k in ("heathrow_frozen", "schiphol_frozen")}
d1 = T["fra1"]["m"]
T["fra1"]["dates_better"] = {k: [sum(d1[k]["by_date"][d]["gap"] < d1["raw"]["by_date"][d]["gap"] for d in d1["raw"]["by_date"]), sum(d1[k]["by_date"][d]["flags"] < d1["raw"]["by_date"][d]["flags"] for d in d1["raw"]["by_date"])] for k in ("heathrow_frozen", "schiphol_frozen")}
assert T["fra2"]["dates_better"]["schiphol_frozen"] == [6, 6] and T["fra1"]["dates_better"]["schiphol_frozen"] == [5, 6]
loo = F2["leave_one_source_date_out_vs_raw"]
T["fra2"]["loo_range"] = {k: {"gap": [min(v["coverage_gap_primary"] for v in loo[k].values()), max(v["coverage_gap_primary"] for v in loo[k].values())],
                              "flags": [min(v["combined_draw_flag_rate"] for v in loo[k].values()), max(v["combined_draw_flag_rate"] for v in loo[k].values())]} for k in loo}
assert T["fra2"]["loo_range"]["schiphol_frozen"]["gap"][1] < 0 and T["fra2"]["loo_range"]["schiphol_frozen"]["flags"][1] < 0
approx(-T["fra2"]["loo_range"]["schiphol_frozen"]["gap"][1] * 100, 7.19); approx(-T["fra2"]["loo_range"]["schiphol_frozen"]["gap"][0] * 100, 10.62)
approx(-T["fra2"]["loo_range"]["schiphol_frozen"]["flags"][1] * 100, 21.89); approx(-T["fra2"]["loo_range"]["schiphol_frozen"]["flags"][0] * 100, 29.52)
assert T["fra2"]["loo_range"]["heathrow_frozen"]["gap"][0] < 0 < T["fra2"]["loo_range"]["heathrow_frozen"]["gap"][1]   # Heathrow coverage sign flips
ci = T["fra2"]["ci"]["schiphol_frozen"]["raw"]
approx(ci["coverage_gap_primary"][0] * 100, -12.84); approx(ci["coverage_gap_primary"][1] * 100, -3.17); approx(ci["combined_draw_flag_rate"][0] * 100, -35.89); approx(ci["combined_draw_flag_rate"][1] * 100, -13.07)
approx(d2["schiphol_frozen"]["by_date"] and (d2["raw"]["energy"] - d2["schiphol_frozen"]["energy"]), 9.44)
approx(d2["schiphol_frozen"]["ade3d"], 421.05); approx(d2["schiphol_frozen"]["fde3d"], 847.02)

# ---------- altitude-history ablation (original 119 JFK flights) ----------
AB = load("jfk_altitude_ablation_v1")["metrics"]
T["altitude"] = {ph: {"n": AB[ph]["n_windows"], **{k: {ax: [AB[ph]["errors_m"][k][ax]["ade"], AB[ph]["errors_m"][k][ax]["fde"]] for ax in ("horizontal", "vertical", "three_d")} for k in ("cv", "cv_z_fit", "last_altitude_only", "cv_altitude_only", "full")},
                 "full_vs_last": {ax: [AB[ph]["paired_ade_delta_m"]["full_minus_last_altitude_only"][ax]["mean"], AB[ph]["paired_ade_delta_m"]["full_minus_last_altitude_only"][ax]["ci95"]] for ax in ("vertical", "three_d")},
                 "full_vs_cvalt": {ax: [AB[ph]["paired_ade_delta_m"]["full_minus_cv_altitude_only"][ax]["mean"], AB[ph]["paired_ade_delta_m"]["full_minus_cv_altitude_only"][ax]["ci95"]] for ax in ("vertical", "three_d")}}
              for ph in ("arrival_proxy", "departure_proxy")}
ar = T["altitude"]["arrival_proxy"]; dp = T["altitude"]["departure_proxy"]
approx(ar["cv"]["three_d"][0], 161.16); approx(ar["cv_z_fit"]["three_d"][0], 159.23); approx(ar["last_altitude_only"]["three_d"][0], 188.28); approx(ar["cv_altitude_only"]["three_d"][0], 172.03); approx(ar["full"]["three_d"][0], 125.93)
approx(dp["cv"]["three_d"][0], 635.82); approx(dp["cv_z_fit"]["three_d"][0], 635.95); approx(dp["last_altitude_only"]["three_d"][0], 256.89); approx(dp["cv_altitude_only"]["three_d"][0], 252.67); approx(dp["full"]["three_d"][0], 238.64)
approx(ar["cv_z_fit"]["vertical"][0], 8.58); approx(dp["cv"]["vertical"][0], 28.50); approx(-ar["full_vs_last"]["three_d"][0], 62.35); approx(-ar["full_vs_cvalt"]["three_d"][0], 46.10)
approx(-dp["full_vs_last"]["three_d"][0], 18.25); approx(-dp["full_vs_cvalt"]["three_d"][0], 14.03)
assert (ar["n"], dp["n"]) == (58, 61)

# ---------- interval and difference checks for text on the appendix slides ----------
so = T["smooth"]["original"]; sf = T["smooth"]["fresh"]
approx(so["cap_vs_raw_ade"][1][0], 2.10); approx(so["cap_vs_raw_ade"][1][1], 24.14)
approx(sf["mp_vs_raw_draw_ade"][0], -19.92); approx(sf["mp_vs_raw_draw_ade"][1][0], -21.85); approx(sf["mp_vs_raw_draw_ade"][1][1], -18.18)
approx(T["calib"]["flight_ci"][0] * 100, 14.02); approx(T["calib"]["flight_ci"][1] * 100, 20.11)
approx((cal["smoothed"]["gap"] - cal["raw"]["gap"]) * 100, 17.68)
c91 = T["recal91"]["ci"]
approx(c91["half_benefit"]["raw"]["coverage_gap_primary"][0] * 100, 0.79); approx(c91["half_benefit"]["raw"]["coverage_gap_primary"][1] * 100, 4.05)
approx(c91["five_point_benefit"]["raw"]["coverage_gap_primary"][0] * 100, -3.60); approx(c91["five_point_benefit"]["raw"]["coverage_gap_primary"][1] * 100, -0.44)
approx(c91["five_point_benefit"]["raw"]["combined_draw_flag_rate"][0] * 100, -17.56); approx(c91["five_point_benefit"]["raw"]["combined_draw_flag_rate"][1] * 100, -7.73)
approx(c91["five_point_benefit"]["raw"]["joint_path_energy_m"][0], -0.72); approx(c91["five_point_benefit"]["raw"]["joint_path_energy_m"][1], 2.30)
approx((r["half_benefit"]["gap"] - r["raw"]["gap"]) * 100, 2.14); approx((r["five_point_benefit"]["gap"] - r["raw"]["gap"]) * 100, -2.68)
approx((r["five_point_benefit"]["flags"] - r["raw"]["flags"]) * 100, -13.08); approx(r["five_point_benefit"]["energy"] - r["raw"]["energy"], 1.15)
approx(T["transfer"]["EGLL"]["retained"]["half_benefit"] * 100, 36.6, 0.05); approx(T["transfer"]["EHAM"]["retained"]["half_benefit"] * 100, 52.2, 0.05)
for a, g, fl in (("EGLL", (-10.66, -5.79), (-15.33, -2.25)), ("EHAM", (-13.28, -7.80), (-8.27, -0.05))):
    cm = MO["airports"][a]["results"]["paired_source_date_ci95"]["mode_half_benefit"]["raw"]
    approx(cm["coverage_gap_primary"][0] * 100, g[0]); approx(cm["coverage_gap_primary"][1] * 100, g[1])
    approx(cm["combined_draw_flag_rate"][0] * 100, fl[0]); approx(cm["combined_draw_flag_rate"][1] * 100, fl[1])
approx((mH["mode_half_benefit"]["gap"] - mH["raw"]["gap"]) * 100, -9.48); approx((mH["mode_half_benefit"]["flags"] - mH["raw"]["flags"]) * 100, -6.74)
approx((mS["mode_half_benefit"]["gap"] - mS["raw"]["gap"]) * 100, -11.36)
c1 = T["fra1"]["ci"]; c2 = T["fra2"]["ci"]
approx(c1["schiphol_frozen"]["raw"]["coverage_gap_primary"][0] * 100, -13.52); approx(c1["schiphol_frozen"]["raw"]["coverage_gap_primary"][1] * 100, -6.58)
approx(c1["schiphol_frozen"]["raw"]["combined_draw_flag_rate"][0] * 100, -31.05); approx(c1["schiphol_frozen"]["raw"]["combined_draw_flag_rate"][1] * 100, -6.58)
approx(c1["heathrow_frozen"]["raw"]["combined_draw_flag_rate"][0] * 100, -25.13); approx(c1["heathrow_frozen"]["raw"]["combined_draw_flag_rate"][1] * 100, -6.89)
approx(c1["heathrow_frozen"]["raw"]["coverage_gap_primary"][0] * 100, -6.61); approx(c1["heathrow_frozen"]["raw"]["coverage_gap_primary"][1] * 100, 0.79)
approx(c2["heathrow_frozen"]["raw"]["coverage_gap_primary"][0] * 100, -5.67); approx(c2["heathrow_frozen"]["raw"]["coverage_gap_primary"][1] * 100, 4.65)
for F_, kk, dg, df in ((T["fra1"], "schiphol_frozen", -11.23, -17.34), (T["fra1"], "heathrow_frozen", -3.39, -14.84), (T["fra2"], "schiphol_frozen", -9.51, -25.04), (T["fra2"], "heathrow_frozen", -0.82, -20.41)):
    approx((F_["m"][kk]["gap"] - F_["m"]["raw"]["gap"]) * 100, dg); approx((F_["m"][kk]["flags"] - F_["m"]["raw"]["flags"]) * 100, df)
approx((T["fra1"]["m"]["heathrow_frozen"]["gap_all"] - T["fra1"]["m"]["raw"]["gap_all"]) * 100, 2.00); approx((T["fra2"]["m"]["heathrow_frozen"]["gap_all"] - T["fra2"]["m"]["raw"]["gap_all"]) * 100, 4.22)
T["limits"] = S["limits"]
assert S["limits"] == {"horizontal_speed_mps": 160.0, "vertical_rate_mps": 30.0, "horizontal_acceleration_mps2": 5.0, "vertical_acceleration_mps2": 5.0}

(OUT / "deck_numbers_terminal_v3.json").write_text(json.dumps(T, indent=1, default=float))


# ---------- schematic: how the correction is built (synthetic draws, one coordinate) ----------
# Rank rule and shape copied from scripts/run_jfk_recalibration_modes.py (rank_scores, mode_shape); the raw draws are synthetic.
rng = np.random.default_rng(7)
H = np.array([0, 5, 10, 15, 20, 25, 30.0])
n = 20
tt = H / 30
walk = np.cumsum(rng.normal(0, 1, (n, 7)), axis=1)
walk = walk - walk[:, :1]
raw = walk * 24 + (rng.normal(0, 1, (n, 1)) * 70) * tt[None, :] ** 1.6   # jagged paths with endpoint spread
raw[:, 0] = 0
raw -= raw.mean(axis=0)                                                    # all three versions share this mean path
smoothed = raw * 0.22 * tt[None, :] ** 0.5 + raw[:, -1:] * (tt[None, :] ** 3) * 0.78  # collapsed early, endpoint kept
smoothed[:, -1] = raw[:, -1]; smoothed[:, 0] = 0
smoothed -= smoothed.mean(axis=0) - 0
interior = raw[:, 1:-1].mean(axis=1)
ranks = np.argsort(np.argsort(interior))
nd = NormalDist()
scores = np.array([nd.inv_cdf((r_ + 0.5) / n) for r_ in range(n)])[ranks]
shape = np.sin(np.pi * tt)
shape[-1] = 0
corrected = smoothed + scores[:, None] * shape[None, :] * 95
plt.rcParams.update({"font.family": "Arial", "font.size": 13, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#8795A1", "savefig.transparent": True, "text.color": INK, "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK})
plt.rcParams.update({"font.size": 12})
fig, axs = plt.subplots(1, 4, figsize=(10.2, 2.3), sharey=True, gridspec_kw={"width_ratios": [1, 1, 1, 0.8]})
for ax, (data, col, ttl) in zip(axs[:3], ((raw, SLATE, "Raw draws"), (smoothed, AMBER, "Smoothed draws"), (corrected, TEAL, "Smoothed + shape"))):
    for row in data:
        ax.plot(H, row, color=col, lw=1.0, alpha=0.7)
    ax.plot(H, data.mean(axis=0), color=NAVY, lw=2.2)
    ax.set_title(ttl, fontsize=14.5, fontweight="bold", color=NAVY, loc="left", pad=4)
    ax.set_xticks([0, 10, 20, 30])
    ax.axhline(0, color="#C9D3DC", lw=0.8, zorder=0)
axs[0].set_ylabel("offset from mean", fontsize=12.5)
axs[3].plot(H, shape * 95, color=TEAL, lw=3)
axs[3].fill_between(H, 0, shape * 95, color=TEAL, alpha=0.15)
axs[3].set_title("Shape × rank score", fontsize=14.5, fontweight="bold", color=NAVY, loc="left", pad=4)
axs[3].set_xticks([0, 10, 20, 30]); axs[3].set_yticks([])
axs[3].spines["left"].set_visible(False)
for ax in axs:
    ax.set_xlabel("seconds after cutoff", fontsize=12.5, labelpad=1)
    ax.tick_params(labelsize=12.5, length=3)
fig.subplots_adjust(wspace=0.12)
name = "fig_correction_schematic.png"
fig.savefig(OUT / name, dpi=250, bbox_inches="tight"); plt.close(fig)
h_, w_ = matplotlib.image.imread(OUT / name).shape[:2]
T["aspect"] = {name: h_ / w_}

# ---------- the correction as code: run the project's own functions and check the written equation ----------
# torch is not needed for these three functions, so read their source from the script and execute it here.
import ast
src = (ROOT / "scripts/run_jfk_recalibration_modes.py").read_text()
want = {"rank_scores", "mode_shape", "add_mode"}
fn_src = "\n".join(ast.get_source_segment(src, n) for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name in want)
ns = {"np": np, "NormalDist": NormalDist, "HORIZONS": np.arange(5, 31, 5)}
exec(fn_src, ns)
rs, ms_, am = ns["rank_scores"], ns["mode_shape"], ns["add_mode"]
g = np.random.default_rng(3)
raw_t = g.normal(0, 100, (40, 20, 6, 3)).cumsum(axis=2)                    # [flight, draw, horizon, axis], metres from the cutoff
sm_t = raw_t.mean(axis=1, keepdims=True) + 0.3 * (raw_t - raw_t.mean(axis=1, keepdims=True))
sm_t[:, :, -1] = raw_t[:, :, -1]                                           # smoother keeps every +30 s draw
sm_t += raw_t.mean(axis=1, keepdims=True) - sm_t.mean(axis=1, keepdims=True)
z_t = rs(raw_t)
amp = np.array([25.0, 300.0, 25.0])
out_t = am(sm_t, z_t, "sine", amp)
t_ = np.arange(5, 31, 5)
rank = raw_t[:, :, :-1].mean(axis=2).argsort(axis=1).argsort(axis=1)
z_eq = np.vectorize(lambda r_: NormalDist().inv_cdf((r_ + 0.5) / 20))(rank)
eq_t = sm_t + amp * z_eq[:, :, None, :] * np.where(t_ == 30, 0.0, np.sin(np.pi * t_ / 30))[None, None, :, None]
assert np.abs(eq_t - out_t).max() < 1e-9                                  # the written equation is what the code computes
assert np.abs(z_t.sum(axis=1)).max() < 1e-12                              # rank scores sum to zero: the mean is untouched
assert np.abs(out_t.mean(axis=1) - sm_t.mean(axis=1)).max() < 1e-9
assert np.abs(out_t[:, :, -1] - sm_t[:, :, -1]).max() == 0                # every +30 s draw is untouched
shape_ = ms_("sine")
assert np.allclose(shape_, [0.5, np.sqrt(3) / 2, 1.0, np.sqrt(3) / 2, 0.5, 0.0])
zs = np.array([NormalDist().inv_cdf((r_ + 0.5) / 20) for r_ in range(20)])
T["math"] = {"shape": shape_.tolist(), "z_min": float(zs.min()), "z_max": float(zs.max()), "z_rms": float(np.sqrt((zs ** 2).mean())), "z_sum": float(zs.sum())}
approx(T["math"]["z_max"], 1.96, 0.005); approx(T["math"]["z_rms"], 0.969, 0.0005)

# ---------- validation fits behind the frozen settings ----------
MP = json.loads((FP / "jfk_recalibration_modes_v1/protocol.json").read_text())
T["fit"] = {"amplitude_grid_m": MP["amplitude_m"], "modes": MP["modes"]}
for code, key in (("egll", "EGLL"), ("eham", "EHAM")):
    f = json.loads((FP / f"jfk_recalibration_modes_v1/{code}_validation_fit.json").read_text())
    T["fit"][key] = {"flights": f["flights"], "settings": len(f["grid"]), "raw": f["raw"], "smoothed": f["smoothed"], "ceilings": f["ceilings"], "selected": f["selected"]}
assert T["fit"]["amplitude_grid_m"] == [0, 25, 50, 75, 100, 150, 200, 300, 400] and T["fit"]["modes"] == ["sine", "early"]
assert T["fit"]["EGLL"]["settings"] == 1457 and T["fit"]["EHAM"]["settings"] == 1457 and 9 ** 3 + (9 ** 3 - 1) == 1457
assert (T["fit"]["EGLL"]["flights"], T["fit"]["EHAM"]["flights"]) == (177, 64)
assert T["fit"]["EGLL"]["selected"]["half_benefit"]["amplitude_m"] == [25, 300, 25] and T["fit"]["EGLL"]["selected"]["five_point"]["amplitude_m"] == [0, 0, 25]
assert T["fit"]["EHAM"]["selected"]["half_benefit"]["amplitude_m"] == [150, 150, 25] == T["fit"]["EHAM"]["selected"]["five_point"]["amplitude_m"]
assert all(T["fit"][k]["selected"][r_]["mode"] == "sine" for k in ("EGLL", "EHAM") for r_ in ("half_benefit", "five_point"))
for k in ("EGLL", "EHAM"):   # the constraint as coded: ceiling = raw - 5 pp, or the raw/smoothed midpoint, all on validation flights
    ft = T["fit"][k]
    approx(ft["ceilings"]["five_point"], ft["raw"]["combined_draw_flag_rate"] - 0.05, 1e-12)
    approx(ft["ceilings"]["half_benefit"], (ft["raw"]["combined_draw_flag_rate"] + ft["smoothed"]["combined_draw_flag_rate"]) / 2, 1e-12)
    assert ft["selected"]["half_benefit"]["combined_draw_flag_rate"] <= ft["ceilings"]["half_benefit"] + 1e-12
approx(T["fit"]["EGLL"]["raw"]["coverage_gap_primary"] * 100, 25.22); approx(T["fit"]["EGLL"]["selected"]["half_benefit"]["coverage_gap_primary"] * 100, 15.49)
approx(T["fit"]["EHAM"]["raw"]["coverage_gap_primary"] * 100, 25.71); approx(T["fit"]["EHAM"]["selected"]["half_benefit"]["coverage_gap_primary"] * 100, 10.84)
# frozen settings used at Frankfurt are exactly the saved Heathrow and Schiphol half-benefit selections
assert F2["settings"]["heathrow"]["parameters"]["amplitude_m"] == [25, 300, 25] and F2["settings"]["schiphol"]["parameters"]["amplitude_m"] == [150, 150, 25]
assert F1["settings"] == F2["settings"]

# ---------- checks for statements on the appendix slides ----------
approx(ar["full_vs_cvalt"]["vertical"][0], 0.49); approx(ar["full_vs_cvalt"]["vertical"][1][0], -0.37); approx(ar["full_vs_cvalt"]["vertical"][1][1], 1.36)
approx(-ar["full_vs_last"]["three_d"][1][1], 45.19); approx(-ar["full_vs_last"]["three_d"][1][0], 80.40); approx(-ar["full_vs_cvalt"]["three_d"][1][1], 31.20); approx(-ar["full_vs_cvalt"]["three_d"][1][0], 61.02)
approx(-dp["full_vs_last"]["three_d"][1][1], 1.97); approx(-dp["full_vs_last"]["three_d"][1][0], 33.86); approx(-dp["full_vs_cvalt"]["three_d"][1][1], -4.95); approx(-dp["full_vs_cvalt"]["three_d"][1][0], 32.08)
for a_, ade, fde in (("EGLL", 550.67, 1030.66), ("EHAM", 427.13, 889.50)):
    approx(T["transfer"][a_]["m"]["raw"]["ade3d"], ade); approx(T["transfer"][a_]["m"]["raw"]["fde3d"], fde)
approx(T["fra1"]["m"]["raw"]["ade3d"], 594.49); approx(T["fra1"]["m"]["raw"]["fde3d"], 1126.73); approx(T["fra2"]["m"]["raw"]["ade3d"], 421.05); approx(T["fra2"]["m"]["raw"]["fde3d"], 847.02)
for a_ in ("EGLL", "EHAM"):
    tm = T["transfer"][a_]["m"]
    assert all(tm[k]["gap"] > tm["raw"]["gap"] for k in ("half_benefit", "five_point_benefit"))          # neither correction matched raw coverage
    assert all(tm[k]["by_date"][d]["flags"] < tm["raw"]["by_date"][d]["flags"] for k in ("half_benefit", "five_point_benefit") for d in tm["raw"]["by_date"])
    lm = T["local"][a_]["m"]
    assert all(lm[k]["by_date"][d]["gap"] > lm["raw"]["by_date"][d]["gap"] for k in ("half_benefit", "five_point_benefit") for d in lm["raw"]["by_date"])   # worse than raw on each date
lc = T["local"]
approx((lc["EGLL"]["m"]["half_benefit"]["flags"] - lc["EGLL"]["m"]["raw"]["flags"]) * 100, -8.51); approx(lc["EGLL"]["retained"]["half_benefit"] * 100, 64.8, 0.05)
approx((lc["EGLL"]["m"]["half_benefit"]["gap"] - lc["EGLL"]["m"]["raw"]["gap"]) * 100, 4.02)
approx(lc["EGLL"]["ci"]["half_benefit"]["raw"]["coverage_gap_primary"][0] * 100, 3.07); approx(lc["EGLL"]["ci"]["half_benefit"]["raw"]["coverage_gap_primary"][1] * 100, 5.07)
approx((lc["EHAM"]["m"]["five_point_benefit"]["flags"] - lc["EHAM"]["m"]["raw"]["flags"]) * 100, -3.26); approx((lc["EHAM"]["m"]["five_point_benefit"]["gap"] - lc["EHAM"]["m"]["raw"]["gap"]) * 100, 4.67)
approx(lc["EHAM"]["ci"]["five_point_benefit"]["raw"]["coverage_gap_primary"][0] * 100, 2.28); approx(lc["EHAM"]["ci"]["five_point_benefit"]["raw"]["coverage_gap_primary"][1] * 100, 7.80)
approx((lc["EGLL"]["m"]["jfk_five_point_benefit"]["gap"] - lc["EGLL"]["m"]["raw"]["gap"]) * 100, -0.31); approx((lc["EHAM"]["m"]["jfk_five_point_benefit"]["gap"] - lc["EHAM"]["m"]["raw"]["gap"]) * 100, 3.95)
approx(lc["EGLL"]["ci"]["jfk_five_point_benefit"]["raw"]["coverage_gap_primary"][0] * 100, -2.45); approx(lc["EGLL"]["ci"]["jfk_five_point_benefit"]["raw"]["coverage_gap_primary"][1] * 100, 2.06)

# ---------- equations as images ----------
matplotlib.rcParams["mathtext.fontset"] = "stixsans"


def eq_image(name, tex, size=30, color=NAVY):
    fig = plt.figure(figsize=(8, 1))
    fig.text(0.0, 0.5, tex, fontsize=size, color=color, va="center", ha="left")
    fig.savefig(OUT / name, dpi=250, bbox_inches="tight", transparent=True, pad_inches=0.03); plt.close(fig)
    h2, w2 = matplotlib.image.imread(OUT / name).shape[:2]
    T["aspect"][name] = h2 / w2
    T.setdefault("eq_dpi_w", {})[name] = w2 / 250


eq_image("eqc_main.png", r"$x^{\mathrm{corr}}_{j,a}(t)\;=\;x^{\mathrm{smooth}}_{j,a}(t)\;+\;A_a\,z_{j,a}\,\sin\!\left(\frac{\pi\,t}{30}\right)$", 34)
eq_image("eqc_z.png", r"$z_{j,a}\;=\;\Phi^{-1}\!\left(\frac{r_{j,a}+0.5}{20}\right)$", 30)
eq_image("eqc_rank.png", r"$s_{j,a}\;=\;\frac{1}{5}\sum_{t\in\{5,10,15,20,25\}} x^{\mathrm{raw}}_{j,a}(t)\qquad r_{j,a}=\mathrm{rank\ of\ }s_{j,a}\ \mathrm{among\ the\ 20\ draws\ (0\ to\ 19)}$", 24)
eq_image("eqc_sum.png", r"$\sum_{j=1}^{20} z_{j,a}\;=\;0\ \Rightarrow\ \frac{1}{20}\sum_{j} x^{\mathrm{corr}}_{j,a}(t)=\frac{1}{20}\sum_{j} x^{\mathrm{smooth}}_{j,a}(t)$", 24)
eq_image("eqc_sel.png", r"$\hat{A}\;=\;\arg\min_{A}\ \mathrm{gap}_{\mathrm{val}}(A)\quad\mathrm{subject\ to}\quad \mathrm{flags}_{\mathrm{val}}(A)\ \leq\ c$", 26)

(OUT / "deck_numbers_terminal_v3.json").write_text(json.dumps(T, indent=1, default=float))
print("ok: all assertions passed;", json.dumps({k: T[k] for k in ("aspect", "math")}))
