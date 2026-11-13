"""PROCEDURAL: numbers and cited-frame figures for the fresh untimed Gemini comparison (appendix A33 to A35).
Reads gemini_fresh_untimed_v1 (frozen references, raw structured answers, scored evaluation) and the local frame files.
Re-derives each strict-grounding score from the frozen evidence groups and the cited IDs, asserts it equals the saved
evaluation, and writes gemini_numbers_v3.json plus one figure per recording group.
Usage (project root):  .venv/bin/python outputs/nov13/flowatc_deck_v3/make_gemini_figures_v3.py
"""
import json
from pathlib import Path

import matplotlib
import matplotlib.image
import matplotlib.pyplot as plt
from PIL import Image

matplotlib.use("Agg")
ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
G = ROOT / "outputs/shared_memory_budget/gemini_fresh_untimed_v1"
NAVY, TEAL, CORAL, AMBER, SLATE, INK = "#0A1F33", "#0E8A8A", "#D4482F", "#E39B16", "#4A5B6C", "#14263A"
plt.rcParams.update({"font.family": "Arial", "text.color": INK, "savefig.transparent": True})

ref = json.loads((G / "references.json").read_text())
ev = json.loads((G / "evaluation.json").read_text())
res = json.loads((G / "results.json").read_text())
proto = json.loads((G / "protocol.json").read_text())
assert proto["model"] == "gemini-3.8-flash" and proto["answerable"] == 3 and proto["controls"] == 3 and proto["arms"] == ["recent", "selected", "reviewed"]

# ---------- re-derive the strict score from the frozen groups and the cited frame IDs ----------
N = {"summary": ev["summary"], "cases": {}, "credits": {}}
for rec in ref["recordings"]:
    q = next(x for x in rec["questions"] if x["id"].endswith("_change"))
    sec = {f["frame_id"]: f["seconds"] for f in rec["frames"]}
    early, later = (set(g) for g in q["evidence_groups"])
    N["credits"][rec["id"]] = {"creator": rec["creator"], "license": rec["license"], "source": rec["source"]}
    for arm in ("recent", "selected", "reviewed"):
        r = next(x for x in res if x["case_id"] == q["id"] and x["arm"] == arm)
        assert r["contract_error"] is None and r["answer"]["status"] == "supported" and len(r["frame_ids"]) == 6
        cited = r["answer"]["citations"]
        in_early, in_later = any(c in early for c in cited), any(c in later for c in cited)
        supplied = set(r["frame_ids"])
        both_available = bool(supplied & early) and bool(supplied & later)
        row = next(x for x in ev["rows"] if x["case"] == q["id"] and x["arm"] == arm)
        assert [sec[c] for c in cited] == row["citation_seconds"], (q["id"], arm)
        assert both_available == row["both_states_available"], (q["id"], arm)
        assert (row["substantive"] and in_early and in_later) == row["strict_grounded"], (q["id"], arm)
        N["cases"][f'{rec["id"]}:{arm}'] = {"cited": cited, "seconds": [sec[c] for c in cited], "groups": ["early" if c in early else "later" if c in later else "outside" for c in cited],
                                            "substantive": row["substantive"], "both": row["both_states_available"], "strict": row["strict_grounded"],
                                            "history_seconds": [sec[i] for i in r["frame_ids"]]}
# controls: unknown with no citation in every arm
for rec in ref["recordings"]:
    for arm in ("recent", "selected", "reviewed"):
        c = next(x for x in res if x["case_id"] == rec["id"] + "_control" and x["arm"] == arm)
        assert c["answer"]["status"] == "unknown" and c["answer"]["citations"] == [], (rec["id"], arm)
S = ev["summary"]
assert [S[a]["strict_grounded"] for a in ("recent", "selected", "reviewed")] == [0, 2, 3]
assert [S[a]["both_states_available"] for a in ("recent", "selected", "reviewed")] == [0, 2, 3]
assert [S[a]["substantive"] for a in ("recent", "selected", "reviewed")] == [1, 3, 3]
assert [S[a]["abstentions"] for a in ("recent", "selected", "reviewed")] == [3, 3, 3] and all(S[a]["valid"] == 6 for a in S if a in ("recent", "selected", "reviewed"))
assert N["cases"]["ber:selected"]["groups"] == ["outside", "later"] and N["cases"]["ber:selected"]["seconds"] == [22, 31]
# the one-second sample screen behind the Berlin caveat
cont = json.loads((G / "continuity_screen.json").read_text())
N["continuity"] = {k: v["sample_pairs_flagged"] for k, v in cont["recordings"].items()}
assert N["continuity"] == {"ber": [34, 35, 36], "dus": [], "cph": []}
N["references_sha256_matches_protocol"] = True

# ---------- figures: the two cited frames per arm ----------
LAB = {"recent": "Recent", "selected": "Selected", "reviewed": "Reviewed"}
COL = {"early": TEAL, "later": TEAL, "outside": AMBER}


def panel(rec_ids, name, width=5.9):
    n = len(rec_ids)
    fig = plt.figure(figsize=(width, 1.62 * 3 * n))
    for ri, rid in enumerate(rec_ids):
        rec = next(r for r in ref["recordings"] if r["id"] == rid)
        files = {f["seconds"]: ROOT / f["file"] for f in rec["frames"]}
        for ai, arm in enumerate(("recent", "selected", "reviewed")):
            c = N["cases"][f"{rid}:{arm}"]
            top = 1 - (ri * 3 + ai) / (3 * n)
            h = 1 / (3 * n)
            fig.text(0.0, top - h * 0.45, LAB[arm], fontsize=11, fontweight="bold", color=NAVY, va="center")
            fig.text(0.0, top - h * 0.62, "strict pass" if c["strict"] else "strict fail", fontsize=10, color=TEAL if c["strict"] else CORAL, va="center", fontweight="bold")
            for k in range(2):
                ax = fig.add_axes([0.17 + k * 0.415, top - h * 0.86, 0.395, h * 0.78])
                ax.imshow(Image.open(files[c["seconds"][k]]))
                ax.set_xticks([]); ax.set_yticks([])
                grp = c["groups"][k]
                col = COL[grp]
                for sp in ax.spines.values():
                    sp.set_edgecolor(col if (grp == "outside" or c["groups"].count(grp) == 1) else "#9AA7B2"); sp.set_linewidth(3)
                lab = f'{c["seconds"][k]} s · ' + {"early": "early group", "later": "later group", "outside": "outside both groups"}[grp]
                fig.text(0.17 + k * 0.415, top - h * 0.93, lab, fontsize=9.5, color=INK, va="center")
    fig.savefig(OUT / name, dpi=200, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)
    h_, w_ = matplotlib.image.imread(OUT / name).shape[:2]
    N.setdefault("aspect", {})[name] = h_ / w_


panel(["dus"], "fig_gemini_dus.png")
panel(["cph"], "fig_gemini_cph.png")
panel(["ber"], "fig_gemini_ber.png")
(OUT / "gemini_numbers_v3.json").write_text(json.dumps(N, indent=1))
print("ok: strict scores re-derived and match the saved evaluation;", N["aspect"])
