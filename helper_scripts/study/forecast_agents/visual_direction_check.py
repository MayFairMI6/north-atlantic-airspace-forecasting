"""SUBSTANTIVE. Post-hoc direction-matched comparator on the frozen visual study panels."""
import json
from itertools import combinations
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parents[1] / "outputs/forecast_pilot/atlantic_visual_decisions_v1"
METRIC = "signed_flow_gap_turn_interaction_km"

def score(directory=ROOT):
    frozen = json.loads((directory/"frozen_selections.json").read_text())["selections"]
    profiles = []
    for case, decisions in sorted(frozen.items()):
        candidates = json.loads((directory/"scoring/panels"/(case+".json")).read_text())["candidates"]
        by_id = {c["candidate_id"]: c for c in candidates}
        mean = fmean(c[METRIC] for c in candidates)
        pairs = [(a,b) for a,b in combinations(candidates,2) if a["wind"]!=b["wind"]
                 and a["initial_bearing_deg"]!=b["initial_bearing_deg"]]
        if len(pairs)!=8:
            raise ValueError("Expected eight opposite-direction, cross-wind pairs per profile")
        opposite = sum(by_id[a]["initial_bearing_deg"]!=by_id[b]["initial_bearing_deg"]
                       for a,b in (d["final_pair"] for d in decisions))
        profiles.append({"case":case,"opposite_direction_decisions":opposite,"total_decisions":len(decisions),
                         "eligible_pairs":len(pairs),"expected_loss_km":fmean(
                             abs((a[METRIC]+b[METRIC])/2-mean) for a,b in pairs)})
    return {"status":"Post hoc descriptive check after viewing selection directions; primary comparator remains wind-stratified.",
            "profiles":profiles,"expected_loss_km":fmean(p["expected_loss_km"] for p in profiles),
            "opposite_direction_decisions":sum(p["opposite_direction_decisions"] for p in profiles)}

if __name__=="__main__":
    print(json.dumps(score(),indent=2))
