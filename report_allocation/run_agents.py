"""SUBSTANTIVE: run the autonomy ladder and score it against the baselines.

Dry run (default, no key, no network): build every first prompt and print the
call and cost estimate.

    python -m report_allocation.run_agents --study STUDY --snapshots 100

Live run, under a hard cap:

    ~/.local/bin/with-openai python -m report_allocation.run_agents --study STUDY \
        --snapshots 100 --live --cap-usd 2 --out report_allocation/results/agents_v1

Snapshots are the baselines' snapshots (same seed; a smaller count is a
prefix).  Sites alternate, so a run stopped by the cap stays balanced, and
only snapshots finished at every level are scored.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path

import numpy as np

from . import agents, conflicts, features, llm, policies, snapshots
from .forecasts import FlowDraws
from .run_baselines import FLOW_DRAWS
from .uncertainty import day_bootstrap
from .windows import SITES, load_site

MAX_OUTPUT_TOKENS = 4096
# Dry-run assumptions only; the live ledger records what was actually used.
BYTES_PER_TOKEN = 2.7
ASSUMED_OUTPUT_TOKENS = 1000
ASSUMED_FREE_TURNS = 4
ASSUMED_BYTES_PER_TOOL_TURN = 1500


def body(args, instructions, prompt, *, text=None, tools=None, tool_choice=None):
    out = {"model": args.model, "store": False, "reasoning": {"effort": args.effort},
           "max_output_tokens": MAX_OUTPUT_TOKENS, "instructions": instructions, "input": prompt}
    if text:
        out["text"] = {"format": text}
    if tools:
        out.update(tools=tools, tool_choice=tool_choice, parallel_tool_calls=True)
    return out


def output_text(receipt):
    return "".join(part.get("text", "") for item in receipt["output"]
                   for part in item.get("content") or [] if part.get("type") == "output_text")


def make_views(args, forecaster):
    """Snapshot views, alternating sites: what the agent sees plus the sealed score."""
    per_site = {}
    for site in SITES:
        windows = load_site(args.study, site)
        per_site[site] = (windows, snapshots.build(windows, args.snapshots, seed=args.seed))
    for k in range(args.snapshots):
        for site, (windows, groups) in per_site.items():
            w = windows.subset(groups[k])
            yield {"site": site, "snapshot": k, "windows": w, "forecaster": forecaster,
                   "separation_nm": args.separation_nm, "flag_probability": args.flag_probability,
                   "aircraft": features.aircraft_table(w),
                   "pairs": features.pair_table(w, forecaster, separation_nm=args.separation_nm)}


def run_level(args, client, view, level):
    """One level on one snapshot: (mask, valid, extra info)."""
    n, budget = len(view["windows"]), args.budget
    label = f"{view['site']}/{view['snapshot']}/{agents.LEVELS[level]}"
    if level == 1:
        return policies.rule_closest(view["aircraft"], view["pairs"], budget), True, {}
    if level in (2, 3, 4):
        instructions, prompt, schema, shortlist = agents.one_shot_request(level, view, budget)
        receipt = client.request(label, body(args, instructions, prompt, text=schema))
        allowed = None if shortlist is None else set(shortlist.tolist())
        mask, valid = agents.parse_selection(output_text(receipt), n, budget, allowed)
        return mask, valid, {"receipts": [receipt]}
    if level == 5:
        transcript, receipts = [], []
        for turn in range(1, agents.MAX_TOOL_TURNS + 1):
            instructions, prompt, tools, choice = agents.free_request(view, budget, transcript, turn)
            receipt = client.request(f"{label}/{turn}", body(args, instructions, prompt, tools=tools,
                                                              tool_choice=choice))
            receipts.append(receipt)
            calls = [item for item in receipt["output"] if item.get("type") == "function_call"]
            if not calls:
                break
            answered = 0
            for call in calls:
                if call["name"] == "submit_selection":
                    mask, valid = agents.parse_selection(call["arguments"], n, budget)
                    return mask, valid, {"receipts": receipts, "turns": turn}
                if answered < agents.MAX_TOOLS_PER_TURN:
                    try:
                        answer = agents.run_tool(view, call["name"], json.loads(call["arguments"]))
                    except (ValueError, TypeError, IndexError):
                        answer = "invalid arguments"
                    transcript.append(f"{call['name']}({call['arguments']}):\n{answer}")
                    answered += 1
        return np.zeros(n, bool), False, {"receipts": receipts, "turns": len(receipts)}
    instructions, prompt, schema = agents.choose_level_request(view, budget)
    receipt = client.request(label, body(args, instructions, prompt, text=schema))
    try:
        chosen = int(json.loads(output_text(receipt))["level"])
        assert chosen in (1, 2, 3, 4, 5)
    except (ValueError, KeyError, TypeError, AssertionError):
        return np.zeros(n, bool), False, {"receipts": [receipt], "chosen_level": None}
    # Identical requests are answered from the ledger, so the chosen level is not paid twice.
    mask, valid, info = run_level(args, client, view, chosen)
    return mask, valid, {"receipts": [receipt, *info.get("receipts", [])], "chosen_level": chosen}


def run_snapshot(args, client, view):
    return view, {level: run_level(args, client, view, level) for level in agents.LEVELS}


def estimate(args, views):
    """Calls, tokens and dollars before anything is sent."""
    calls = {level: 0 for level in agents.LEVELS}
    most = dict(calls)
    input_tokens = dict.fromkeys(calls, 0.0)
    for view in views:
        sizes = {}
        for level in (2, 3, 4):
            instructions, prompt, schema, _ = agents.one_shot_request(level, view, args.budget)
            sizes[level] = len(json.dumps(body(args, instructions, prompt, text=schema)))
        instructions, prompt, tools, choice = agents.free_request(view, args.budget, [], 1)
        first = len(json.dumps(body(args, instructions, prompt, tools=tools, tool_choice=choice)))
        instructions, prompt, schema = agents.choose_level_request(view, args.budget)
        sizes[6] = len(json.dumps(body(args, instructions, prompt, text=schema)))
        for level, size in sizes.items():
            calls[level] += 1
            most[level] += 1
            input_tokens[level] += size / BYTES_PER_TOKEN
        calls[5] += ASSUMED_FREE_TURNS
        most[5] += agents.MAX_TOOL_TURNS
        input_tokens[5] += sum(first + turn * ASSUMED_BYTES_PER_TOOL_TURN
                               for turn in range(ASSUMED_FREE_TURNS)) / BYTES_PER_TOKEN
    total_calls, total_input = sum(calls.values()), sum(input_tokens.values())
    costs = {}
    for model, r in llm.RATES.items():
        expected = (total_input * r["write"] + total_calls * ASSUMED_OUTPUT_TOKENS * r["output"]) / 1e6
        heavy = (total_input * r["write"] + total_calls * 2.5 * ASSUMED_OUTPUT_TOKENS * r["output"]) / 1e6
        costs[model] = {"expected_usd": round(expected, 2), "heavy_usd": round(heavy, 2)}
    return {"snapshots_per_site": args.snapshots, "sites": len(SITES), "budget": args.budget,
            "calls_expected": {agents.LEVELS[k]: v for k, v in calls.items()},
            "total_calls_expected": total_calls, "total_calls_max": sum(most.values()),
            "input_tokens_estimated": int(total_input), "cost": costs}


def score(args, finished):
    """Totals per site and level, against the rule and no extra reports, on finished snapshots."""
    out = {}
    for site in SITES:
        rows = sorted((f for f in finished if f[0]["site"] == site), key=lambda f: f[0]["snapshot"])
        if not rows:
            continue
        names = ["no_extra_reports", *agents.LEVELS.values(), "best_in_hindsight"]
        flags = {name: [] for name in names}
        meta = {name: {"reports": 0, "calls": 0, "cost_usd": 0.0, "invalid": 0} for name in names}
        chosen_levels, days, truth = {}, [], []
        for view, results in rows:
            w = view["windows"]
            sealed = conflicts.score_snapshot(w, view["forecaster"], separation_nm=args.separation_nm,
                                              flag_probability=args.flag_probability)
            days.append(w.utc_day[sealed.pairs])
            truth.append(sealed.developing)
            flags["no_extra_reports"].append(sealed.flags(np.zeros(len(w), bool)))
            best, _ = policies.best_allocation(sealed, args.budget)
            flags["best_in_hindsight"].append(sealed.flags(best))
            meta["best_in_hindsight"]["reports"] += int(best.sum())
            for level, (mask, valid, info) in results.items():
                name = agents.LEVELS[level]
                flags[name].append(sealed.flags(mask))
                meta[name]["reports"] += int(mask.sum())
                meta[name]["invalid"] += int(not valid)
                receipts = info.get("receipts", [])
                meta[name]["calls"] += len(receipts)
                meta[name]["cost_usd"] += sum(r["cost_usd"] for r in receipts)
                if level == 6:
                    key = str(info.get("chosen_level"))
                    chosen_levels[key] = chosen_levels.get(key, 0) + 1
        days, truth = np.concatenate(days), np.concatenate(truth)
        flags = {name: np.concatenate(v) for name, v in flags.items()}
        table = {}
        for name in names:
            row = dict(meta[name], caught=int(np.sum(flags[name] & truth)),
                       false_flags=int(np.sum(flags[name] & ~truth)))
            for reference in ("fixed_rule", "no_extra_reports"):
                difference = flags[name].astype(int) - flags[reference].astype(int)
                row[f"vs_{reference}"] = {
                    "caught": day_bootstrap(days[:, 0], days[:, 1], difference * truth, seed=args.seed),
                    "false_flags": day_bootstrap(days[:, 0], days[:, 1], difference * ~truth, seed=args.seed)}
            table[name] = row
        out[site] = {"snapshots": len(rows), "developing_conflicts": int(truth.sum()),
                     "levels": table, "level_6_choices": chosen_levels}
    return out


def report(args, results, spent):
    lines = ["# Extra-report allocation: agent levels", "",
             f"Model {args.model} (reasoning {args.effort}), budget {args.budget} extra reports per snapshot, "
             f"{args.separation_nm:.0f} NM, flow-matching forecasts. Total ledger spend ${spent:.4f}.", "",
             "Differences are total pairs with a 95% interval from resampling UTC days.", ""]
    for site, r in results.items():
        none = r["levels"]["no_extra_reports"]
        lines += [f"## {site}", "",
                  f"{r['snapshots']} snapshots, {r['developing_conflicts']} developing near-conflicts.", "",
                  "| Policy | caught | false flags | caught per extra report, over none | false flags removed per "
                  "extra report | caught minus rule | false flags minus rule | calls | cost USD | invalid |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for name, row in r["levels"].items():
            reports = row["reports"]
            per = ["-", "-"] if not reports else [f"{(row['caught'] - none['caught']) / reports:+.4f}",
                                                  f"{(none['false_flags'] - row['false_flags']) / reports:+.4f}"]
            contrast = ["{:+.0f} [{:+.0f}, {:+.0f}]".format(*row["vs_fixed_rule"][k])
                        for k in ("caught", "false_flags")]
            lines.append(f"| {name} | {row['caught']} | {row['false_flags']} | {per[0]} | {per[1]} | {contrast[0]} | "
                         f"{contrast[1]} | {row['calls']} | {row['cost_usd']:.4f} | {row['invalid']} |")
        lines += ["", f"Level chosen by the self-chosen agent: {r['level_6_choices']}", ""]
    lines += ["The self-chosen row's calls and cost include the chosen level's calls, which are shared with that "
              "level's row and paid once.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("report_allocation/results/agents_v1"))
    parser.add_argument("--snapshots", type=int, default=100, help="per site")
    parser.add_argument("--budget", type=int, default=4)
    parser.add_argument("--separation-nm", type=float, default=conflicts.DEFAULT_SEPARATION_NM)
    parser.add_argument("--flag-probability", type=float, default=conflicts.DEFAULT_FLAG_PROBABILITY)
    parser.add_argument("--seed", type=int, default=20261224)
    parser.add_argument("--model", choices=sorted(llm.RATES), default="gpt-6-luna")
    parser.add_argument("--effort", default="low")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--cap-usd", type=float)
    args = parser.parse_args()
    views = make_views(args, FlowDraws(FLOW_DRAWS))
    if not args.live:
        print(json.dumps(estimate(args, views), indent=1))
        return
    if not args.cap_usd or args.cap_usd <= 0:
        parser.error("--live needs a positive --cap-usd")
    client = llm.Client(args.out / "calls.jsonl", args.cap_usd)
    finished, stopped = [], None
    with ThreadPoolExecutor(args.workers) as pool:
        futures = [pool.submit(run_snapshot, args, client, view) for view in views]
        for future in as_completed(futures):
            if future.cancelled():
                continue
            try:
                finished.append(future.result())
            except (llm.CapReached, llm.FatalAPIError) as error:
                if stopped is None:
                    stopped = f"{type(error).__name__}: {error}"
                    for other in futures:
                        other.cancel()
            else:
                if len(finished) % 20 == 0:
                    print(f"{len(finished)} snapshots done, ${client.spent:.4f} spent", flush=True)
    results = score(args, finished)
    args.out.mkdir(parents=True, exist_ok=True)
    config = {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items() if k != "study"}
    (args.out / "results.json").write_text(json.dumps(
        {"config": config, "spent_usd": client.spent, "stopped": stopped, "sites": results}, indent=1) + "\n")
    (args.out / "REPORT.md").write_text(report(args, results, client.spent))
    print(report(args, results, client.spent))
    print("stopped early:" if stopped else "complete.", stopped or "")


if __name__ == "__main__":
    main()
