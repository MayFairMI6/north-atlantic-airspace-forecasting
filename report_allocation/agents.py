"""SUBSTANTIVE: the six-level autonomy ladder for choosing extra reports.

1 fixed rule (no model), 2 shortlist, 3 partial guidance, 4 full procedure,
5 free agent with tools, 6 self-chosen level.  Every level reads the same
sparse-state tables (``features``); none sees a withheld report, a truth
position or any score.  Levels differ only in how much is decided for the
agent.
"""
import json

import numpy as np

from . import features, policies
from .conflicts import NM, closest_approach
from .forecasts import SPARSE

LEVELS = {1: "fixed_rule", 2: "shortlist", 3: "partial_guidance", 4: "full_procedure",
          5: "free_agent", 6: "self_chosen"}
MAX_PAIR_ROWS = 60       # table rows shown to an agent, closest predicted first
MAX_TOOL_TURNS = 5       # model calls a free agent may use per snapshot
MAX_TOOLS_PER_TURN = 12  # tool results returned per model call
SHORTLIST_FACTOR = 2     # shortlist size = factor x budget


def task_text(budget, separation_nm, flag_probability):
    return (
        "You support an oceanic air traffic controller. The aircraft below report position by ADS-C, and the "
        "newest report held for each is several minutes old. You may request one extra position report, "
        f"right now, from exactly {budget} aircraft.\n"
        f"A near-conflict is two aircraft at the same level (within 1,000 ft) coming within {separation_nm:.0f} NM "
        "before their next routine reports. A forecaster flags a pair when at least "
        f"{flag_probability:.0%} of its forecast draws come within {separation_nm:.0f} NM. An extra report sharpens "
        "that aircraft's forecast, which can add a missed flag or remove a false one. You cannot know the report "
        "before requesting it.\n"
        f"Pairs already within {separation_nm:.0f} NM right now are known to the controller and do not count, "
        "either as near-conflicts or as false flags. Only pairs that are still farther apart count. "
        "distance_now_nm is an estimate from the last reports.\n"
        "Goal, in order: (1) as many real near-conflicts flagged as possible; (2) as few false flags as possible.")


def aircraft_rows(aircraft):
    xy = aircraft["estimated_xy_km"] - aircraft["estimated_xy_km"].mean(axis=0)
    lines = ["id | report_age_min | east_km | north_km | speed_kt | track_deg | flight_level | next_report_in_min"]
    for i in range(len(xy)):
        lines.append(f"{i} | {aircraft['report_age_min'][i]:.0f} | {xy[i, 0]:.0f} | {xy[i, 1]:.0f} | "
                     f"{aircraft['ground_speed_kt'][i]:.0f} | {aircraft['track_deg'][i]:.0f} | "
                     f"{aircraft['flight_level'][i]} | {aircraft['look_ahead_min'][i]:.0f}")
    return "\n".join(lines)


PAIR_HEADER = "i | j | distance_now_nm | predicted_min_nm | minutes_to_min | closing_kt | share_of_draws_in_conflict"


def pair_row(pairs, q):
    return (f"{pairs['i'][q]} | {pairs['j'][q]} | {pairs['distance_now_nm'][q]:.0f} | "
            f"{pairs['predicted_min_nm'][q]:.0f} | {pairs['minutes_to_min'][q]:.0f} | "
            f"{pairs['closure_kt'][q]:.0f} | {pairs['conflict_share'][q]:.2f}")


def listed_pairs(pairs, separation_nm, among=None):
    """Indices of pairs worth showing: any draw conflict or a close prediction."""
    keep = (pairs["conflict_share"] > 0) | (pairs["predicted_min_nm"] < 2 * separation_nm)
    if among is not None:
        keep &= np.isin(pairs["i"], among) | np.isin(pairs["j"], among)
    index = np.flatnonzero(keep)
    return index[np.argsort(pairs["predicted_min_nm"][index], kind="stable")]


def pair_rows(pairs, index):
    shown = index[:MAX_PAIR_ROWS]
    note = f"\n({len(index) - len(shown)} farther pairs not shown.)" if len(index) > len(shown) else ""
    return "\n".join([PAIR_HEADER, *(pair_row(pairs, q) for q in shown)]) + note


def selection_schema():
    return {"type": "json_schema", "name": "selection", "strict": True, "schema": {
        "type": "object", "additionalProperties": False, "required": ["aircraft", "reason"],
        "properties": {"aircraft": {"type": "array", "items": {"type": "integer"}},
                       "reason": {"type": "string", "description": "At most 30 words."}}}}


def one_shot_request(level, view, budget):
    """(instructions, input, text format) for levels 2 to 4."""
    aircraft, pairs, separation = view["aircraft"], view["pairs"], view["separation_nm"]
    instructions = task_text(budget, separation, view["flag_probability"])
    if level == 2:
        rule = policies.rule_closest(aircraft, features.developing_pairs(pairs, separation),
                                     min(SHORTLIST_FACTOR * budget, len(aircraft["report_age_min"])))
        shortlist = np.flatnonzero(rule)
        instructions += (f"\nA screening rule has shortlisted these aircraft: {shortlist.tolist()}. "
                         f"Choose exactly {budget} of the shortlisted ids.")
        index = listed_pairs(pairs, separation, among=shortlist)
    else:
        shortlist = None
        index = listed_pairs(pairs, separation)
        if level == 3:
            instructions += ("\nConsider how near each pair's conflict share is to the flag threshold, how close it "
                             "is predicted to come, and how old each report is. How to combine these is up to you.")
        else:
            instructions += (
                "\nFollow this procedure exactly.\n"
                f"0. Ignore every pair with distance_now_nm below {separation:.0f}.\n"
                "1. For each remaining pair set u. If share > 0: u = 1 - min(1, abs(share - 0.2) / 0.8). If share = 0 "
                f"and predicted_min_nm < {1.5 * separation:.0f}: u = 0.25. Otherwise u = 0.\n"
                "2. Multiply u by (mean report_age_min of the two aircraft) / (median report_age_min of all "
                "aircraft).\n"
                "3. Score each aircraft as the sum of u over its pairs.\n"
                "4. Pick the highest score. Then halve u for every pair containing that aircraft, recompute the "
                f"scores of the others and pick again, until {budget} are picked.\n"
                "5. Break ties by the older report, then the lower id.")
    prompt = f"Aircraft:\n{aircraft_rows(aircraft)}\n\nSame-level pairs:\n{pair_rows(pairs, index)}"
    return instructions, prompt, selection_schema(), shortlist


def procedure_in_code(view, budget):
    """The level 4 procedure computed exactly, to separate its merit from the agent's arithmetic."""
    aircraft, separation = view["aircraft"], view["separation_nm"]
    pairs = features.developing_pairs(view["pairs"], separation)
    share, age = pairs["conflict_share"], aircraft["report_age_min"]
    u = np.where(share > 0, 1 - np.minimum(1, np.abs(share - 0.2) / 0.8),
                 np.where(pairs["predicted_min_nm"] < 1.5 * separation, 0.25, 0.0))
    u = u * (age[pairs["i"]] + age[pairs["j"]]) / 2 / np.median(age)
    mask = np.zeros(len(age), bool)
    for _ in range(min(budget, len(age))):
        total = np.bincount(pairs["i"], u, len(age)) + np.bincount(pairs["j"], u, len(age))
        total[mask] = -1
        pick = np.lexsort((np.arange(len(age)), -age, -total))[0]
        mask[pick] = True
        u = np.where((pairs["i"] == pick) | (pairs["j"] == pick), u / 2, u)
    return mask


def _tool(name, description, properties):
    return {"type": "function", "name": name, "description": description, "strict": True,
            "parameters": {"type": "object", "additionalProperties": False,
                           "required": list(properties), "properties": properties}}


TOOLS = [
    _tool("list_pairs", "All same-level pairs that contain one aircraft.", {"aircraft": {"type": "integer"}}),
    _tool("forecast_pair", "Spread of closest distance over forecast draws for one same-level pair.",
          {"i": {"type": "integer"}, "j": {"type": "integer"}}),
    _tool("submit_selection", "Final choice of aircraft to request an extra report from.",
          {"aircraft": {"type": "array", "items": {"type": "integer"}}, "reason": {"type": "string"}}),
]


def free_request(view, budget, transcript, turn):
    """(instructions, input, tools, tool_choice) for one turn of level 5."""
    instructions = (task_text(budget, view["separation_nm"], view["flag_probability"])
                    + f"\nInvestigate with the tools as you see fit, then call submit_selection. You have "
                      f"{MAX_TOOL_TURNS} turns in total and this is turn {turn}; up to {MAX_TOOLS_PER_TURN} "
                      "tool calls are answered per turn.")
    index = listed_pairs(view["pairs"], view["separation_nm"])
    # Same tables as levels 3 and 4: the levels differ in autonomy, not in information.
    prompt = (f"Aircraft:\n{aircraft_rows(view['aircraft'])}\n\nSame-level pairs:\n{pair_rows(view['pairs'], index)}"
              "\n\nTool results so far:\n" + ("\n".join(transcript) or "none"))
    choice = {"type": "function", "name": "submit_selection"} if turn == MAX_TOOL_TURNS else "required"
    return instructions, prompt, TOOLS, choice


def run_tool(view, name, arguments):
    """Answer a free agent's query from sparse-state information only."""
    pairs, windows, forecaster = view["pairs"], view["windows"], view["forecaster"]
    if name == "list_pairs":
        a = arguments.get("aircraft")
        index = np.flatnonzero((pairs["i"] == a) | (pairs["j"] == a))
        index = index[np.argsort(pairs["predicted_min_nm"][index])][:MAX_PAIR_ROWS]
        return "\n".join([PAIR_HEADER, *(pair_row(pairs, q) for q in index)]) if len(index) else "no pairs"
    if name == "forecast_pair":
        i, j = sorted((arguments.get("i"), arguments.get("j")))
        match = np.flatnonzero((pairs["i"] == i) & (pairs["j"] == j))
        if not len(match):
            return "not a same-level pair within range"
        start, velocity = forecaster.draw_paths(windows, SPARSE)
        horizon = min(windows.horizon_s[i], windows.horizon_s[j])
        distance = closest_approach(start[i][:, None] - start[j][None],
                                    velocity[i][:, None] - velocity[j][None], horizon)[0] / NM
        q10, q50, q90 = np.quantile(distance, [0.1, 0.5, 0.9])
        return (f"closest distance over draws, NM: 10th {q10:.0f}, median {q50:.0f}, 90th {q90:.0f}; "
                f"share within {view['separation_nm']:.0f} NM: {np.mean(distance < view['separation_nm']):.2f}")
    return "unknown tool"


def choose_level_request(view, budget):
    """(instructions, input, text format) for the first step of level 6."""
    pairs, separation = view["pairs"], view["separation_nm"]
    share = pairs["conflict_share"]
    age = view["aircraft"]["report_age_min"]
    instructions = (
        task_text(budget, separation, view["flag_probability"])
        + "\nBefore anyone chooses aircraft, pick how this snapshot should be handled:\n"
          "1 = fixed rule, no model call: aircraft in the closest predicted approaches among pairs that count.\n"
          "2 = one call: choose from the fixed rule's shortlist.\n"
          "3 = one call: full pair table with general guidance.\n"
          "4 = one call: full pair table with a step-by-step scoring procedure.\n"
          f"5 = up to {MAX_TOOL_TURNS} calls: free investigation with forecast tools.\n"
          "Prefer the cheapest level you expect to do as well as any.")
    prompt = (f"Snapshot summary: {len(age)} aircraft; report age {age.min():.0f} to {age.max():.0f} min; "
              f"{len(listed_pairs(pairs, separation))} same-level pairs close or with draws in conflict; "
              f"{int(np.sum(share >= view['flag_probability']))} currently flagged; "
              f"{int(np.sum((share > 0.05) & (share < 0.5)))} with share between 0.05 and 0.5.")
    schema = {"type": "json_schema", "name": "level", "strict": True, "schema": {
        "type": "object", "additionalProperties": False, "required": ["level", "reason"],
        "properties": {"level": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
                       "reason": {"type": "string", "description": "At most 30 words."}}}}
    return instructions, prompt, schema


def parse_selection(payload, n, budget, allowed=None):
    """(mask over n aircraft, valid flag).  Invalid ids are dropped, never filled in."""
    mask = np.zeros(n, bool)
    try:
        data = json.loads(payload) if isinstance(payload, str) else payload
        ids = list(data["aircraft"])
    except (TypeError, ValueError, KeyError):
        return mask, False
    good = []
    for i in ids:
        if type(i) is int and 0 <= i < n and i not in good and (allowed is None or i in allowed):
            good.append(i)
    mask[good[:budget]] = True
    return mask, len(good) == len(ids) == min(budget, n)
