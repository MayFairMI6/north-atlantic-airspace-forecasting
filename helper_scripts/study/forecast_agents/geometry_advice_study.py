"""SUBSTANTIVE. Test issue-time geometry evidence in paired SDK decisions."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from statistics import fmean
from threading import Event

from . import geometry_fresh_profiles as fresh
from . import visual_decisions as decisions
from . import visual_decisions_score as scores
from . import visual_frames as frames
from . import map_reading as records

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/forecast_pilot/atlantic_geometry_advice_v1"
ARMS = ("map_only", "map_and_checked_geometry")


def geometry_tool(cases):
    """Compute forecast outline intersections from issue geometry alone."""
    result = []
    for case in cases.values():
        issue = case["frames"][-1]
        if issue["clock_s"] != case["issue_s"]:
            raise ValueError("Geometry requires the issue frame")
        for region in case["regions"]:
            result.append({
                "candidate_id": region["region_id"],
                "frame_id": issue["frame_id"],
                "forecast_intersection": "intersects" if frames.intersects_boundary(
                    region, case["boundary_east_km"]) else "separate",
            })
    return sorted(result, key=lambda r: r["candidate_id"])


def prepare(out):
    manifest = {
        "profiles": fresh.preregistered_profiles(),
        "arms": list(ARMS),
        "model": "gpt-6-luna",
        "effort": "low",
        "consultation": "Exactly one in both arms; same independent proposals and source images.",
        "treatment": "Compute and supply issue-time boundary intersections to the advisor before it replies.",
        "primary": "Paired difference in absolute scenario-selection loss, checked minus map only.",
        "secondary": "Correct structured intersection claims and their denominators; changes in final pairs.",
        "outcomes": "All final choices are saved before any panel scoring.",
    }
    records.commit(out/"protocol.json", manifest)
    for key in fresh.CASES:
        folder = out/"inputs"/key
        if not (folder/"asset_manifest.json").exists():
            result = fresh.prepare(key, folder)
            paths = result["image_paths"]
            records.commit(folder/"asset_manifest.json", {
                "image_files": [str(p.relative_to(out)) for p in paths],
                "hashes": {str(p.relative_to(out)): records.digest(p) for p in
                           [*paths, folder/"geometry.json", folder/"menu.json"]},
            })


def choices(out, key, index):
    folder = out/"inputs"/key
    manifest = records.read(folder/"asset_manifest.json")
    if any(records.digest(out/name) != digest for name, digest in manifest["hashes"].items()):
        raise ValueError("Issue-time evidence changed")
    cases = records.read(folder/"geometry.json")
    menu = records.read(folder/"menu.json")
    protocol = {"specialist_model": "gpt-6-luna", "specialist_reasoning_effort": "low",
                "public_inputs": {key: manifest}}
    stop = Event()
    proposals = decisions._shared_proposals(out, key, 1, menu, True, stop)
    answers = {}
    for arm in ARMS[::1 if index % 2 == 0 else -1]:
        dest = out/"comparisons"/key/arm
        turn = decisions._condition_turn(out, key, 1, "mandatory", "ordered_maps",
                                         protocol, menu, proposals["proposals"], cases)
        if arm == ARMS[1]:
            exact = geometry_tool(cases)
            turn = replace(turn, advisor=replace(turn.advisor,
                prompt=turn.advisor.prompt+"\n\nIssue-time geometry tool results:\n"+decisions._json(exact),
                instructions=turn.advisor.instructions+" Use the tool result for every intersection claim."))
            records.commit(dest/"geometry_tool.json", exact)
        turn = replace(turn, request_id=f"geometry-advice-v1:{key}:{arm}")
        receipt, decision, digest = decisions._read_or_run(dest, turn, True, stop)
        advisor, = receipt["advisor_calls"]
        advice = advisor["output"]
        final = decisions._pair(decision["final_first"], decision["final_second"], menu)
        provisional = decisions._pair(decision["provisional_first"], decision["provisional_second"], menu)
        args = advisor["arguments"]
        if set(provisional) != {args["provisional_first"], args["provisional_second"]}:
            raise ValueError("The logged provisional pair disagrees with the consultation")
        answers[arm] = {"final_pair": final, "provisional_pair": provisional, "advice": advice,
                        "question": args["question"], "decision": decision, "receipt_sha256": digest,
                        "estimated_cost_usd": receipt["estimated_cost_usd"]}
        records.commit(dest/"decision.json", answers[arm])
    print(key, "paired choices recorded", flush=True)
    return answers


def score(out):
    frozen = records.read(out/"frozen_choices.json")
    if list(frozen) != list(fresh.CASES) or any(set(v) != set(ARMS) for v in frozen.values()):
        raise ValueError("Complete paired choices required before opening any outcome")
    rows = []
    for key, pair in frozen.items():
        cases = records.read(out/"inputs"/key/"geometry.json")
        path = out/"panels"/(key+".json")
        if not path.exists():
            records.commit(path, fresh.panel(key))
        panel = records.read(path)
        index = {c["candidate_id"]: c for c in panel["candidates"]}
        center = fmean(c[scores.lab.INTERACTION] for c in index.values())
        row = {"profile": key}
        for arm, decision in pair.items():
            claims = [scores.compare_claim(c, cases) for c in decision["advice"]["claims"]
                      if c["feature"] == "forecast_intersection"]
            row[arm] = {
                **scores.score_pair(decision["final_pair"], index, center),
                "intersection_claims": claims}
        rows.append(row)
    effects = [r[ARMS[1]]["loss_km"]-r[ARMS[0]]["loss_km"] for r in rows]
    records.commit(out/"results.json", {"profiles": rows, "paired": scores._summarize_differences(effects)})
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["prepare", "run", "score"])
    p.add_argument("--out", type=Path, default=OUT)
    args = p.parse_args()
    if args.action == "prepare":
        prepare(args.out)
    elif args.action == "run":
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = [pool.submit(choices, args.out, case, i) for i, case in enumerate(fresh.CASES)]
            all_choices = {key: job.result() for key, job in zip(fresh.CASES, jobs, strict=True)}
        records.commit(args.out/"frozen_choices.json", all_choices)
    else:
        score(args.out)

if __name__ == "__main__":
    main()
