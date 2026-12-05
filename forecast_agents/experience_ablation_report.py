"""SUBSTANTIVE. Score frozen candidate choices and render the paired memory comparison."""

import argparse
import hashlib
import json
from collections import Counter
from math import comb, isfinite, sqrt
from pathlib import Path
from statistics import mean, median

ARMS = ("literature", "experience")
LABELS = {"literature": "Literature only", "experience": "Literature + experience"}
TIE_KM = 1e-8
EFFECT = "signed_flow_gap_turn_interaction_km"
BOUNDARY_LABELS = {
    "gander_shanwick": "Gander–Shanwick",
    "new_york_santa_maria": "New York–Santa Maria",
}
USAGE_FIELDS = (
    "calls", "estimated_cost_usd", "reserved_usd", "input_tokens", "output_tokens",
    "cached_input_tokens", "cache_write_tokens",
)


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _paired_summary(rows, metric):
    # The test counts whole profile pairs. Forecast cells, schedules and candidates
    # contribute to each pair's loss and do not enter the binomial denominator.
    losses = {arm: [row["arms"][arm][metric] for row in rows] for arm in ARMS}
    deltas = [experience - literature for literature, experience in zip(*losses.values())]
    experience_wins = sum(delta < -TIE_KM for delta in deltas)
    literature_wins = sum(delta > TIE_KM for delta in deltas)
    non_ties = experience_wins + literature_wins
    tail = min(experience_wins, literature_wins)
    # Twice the smaller Binomial(n, 0.5) tail, capped at one.
    sign_p = None
    if non_ties:
        sign_p = min(1.0, 2 * sum(comb(non_ties, k) for k in range(tail + 1)) / 2**non_ties)
    means = {arm: mean(values) for arm, values in losses.items()}
    centered = {arm: [value - means[arm] for value in losses[arm]] for arm in ARMS}
    raw_variances = [sum(value**2 for value in centered[arm]) for arm in ARMS]
    denominator = sqrt(raw_variances[0] * raw_variances[1])
    covariance = sum(a * b for a, b in zip(*centered.values()))
    pair_correlation = covariance / denominator if denominator else None

    return {
        "pairs": len(rows),
        "pairs_with_different_choices": sum(row["arms"][ARMS[0]]["candidate_id"] !=
                                            row["arms"][ARMS[1]]["candidate_id"] for row in rows),
        "experience_wins": experience_wins,
        "literature_wins": literature_wins,
        "ties": len(deltas) - non_ties,
        "mean_loss_km": means,
        "mean_paired_delta_km": mean(deltas),
        "median_paired_delta_km": median(deltas),
        "paired_loss_correlation": pair_correlation,
        "sign_test_non_ties": non_ties,
        "two_sided_exact_sign_p": sign_p,
    }


def score_cases(cases):
    """Score precommitted choices once against each complete, equally weighted panel."""
    rows = []
    boundaries = {}
    seen_cases = set()
    for case in cases:
        case_id = case["id"]
        if case_id in seen_cases:
            raise ValueError(f"Repeated profile pair: {case_id}")
        seen_cases.add(case_id)
        candidates = case["candidates"]
        effects = {c["candidate_id"]: c[EFFECT] for c in candidates}
        cells = {(c["aircraft"], c["weather"]) for c in candidates}
        if (len(candidates) != 8 or len(effects) != 8 or len(cells) != 8
                or len({c["aircraft"] for c in candidates}) != 4
                or len({c["weather"] for c in candidates}) != 2
                or not all(isfinite(effect) for effect in effects.values())):
            raise ValueError(f"{case_id} must have a complete four-aircraft by two-wind panel")
        if set(case["choices"]) != set(ARMS) or any(
            chosen not in effects for chosen in case["choices"].values()
        ):
            raise ValueError(f"{case_id} is missing a valid committed choice for each arm")

        target = mean(effects.values())
        median_target = median(effects.values())
        losses = {name: abs(effect - target) for name, effect in effects.items()}
        oracle_loss = min(losses.values())
        details = {}
        for arm in ARMS:
            choice = case["choices"][arm]
            details[arm] = {
                "candidate_id": choice,
                "interaction_km": effects[choice],
                "loss_km": losses[choice],
                "median_target_loss_km": abs(effects[choice] - median_target),
                "oracle_regret_km": losses[choice] - oracle_loss,
            }
        row = {
            "case_id": case_id,
            "boundary": case["boundary"],
            "profile_pair": case.get("profile_pair"),
            "target_mean_km": target,
            "target_median_km": median_target,
            "uniform_random_expected_loss_km": mean(losses.values()),
            "nearest_candidate_ids": [
                name for name, loss in losses.items() if loss - oracle_loss <= TIE_KM
            ],
            "nearest_candidate_loss_km": oracle_loss,
            "paired_delta_km": details["experience"]["loss_km"] - details["literature"]["loss_km"],
            "arms": details,
        }
        rows.append(row)
        boundaries.setdefault(row["boundary"], []).append(row)

    if not rows:
        raise ValueError("No completed pairs to score")
    return {
        "tie_threshold_km": TIE_KM,
        "primary": _paired_summary(rows, "loss_km"),
        "median_target_sensitivity": _paired_summary(rows, "median_target_loss_km"),
        "by_boundary": {
            boundary: _paired_summary(group, "loss_km") for boundary, group in boundaries.items()
        },
        "uniform_random_expected_loss_km": mean(row["uniform_random_expected_loss_km"] for row in rows),
        "nearest_candidate_mean_loss_km": mean(row["nearest_candidate_loss_km"] for row in rows),
        "mean_oracle_regret_km": {
            arm: mean(row["arms"][arm]["oracle_regret_km"] for row in rows) for arm in ARMS
        },
        "pairs": rows,
    }


def _inline(text):
    return " ".join(str(text).split()).replace("|", "&#124;")


def _citations(decision):
    return ", ".join(f"`{name}`" for name in decision.get("citations", [])) or "none recorded"


def _candidate_text(candidate):
    return f"{candidate['aircraft']} / {candidate['weather']}"


def _money(amount):
    return f"${amount:.8f}"


def _load_cases(root, protocol):
    cases = []
    commitments = _read(root / "choices_frozen.json")
    checked_commitments = {}
    for item in protocol["cases"]:
        case_id = item["case_id"] if isinstance(item, dict) else item
        folder = root / case_id
        menu = _read(folder / "menu.json")
        oracle = _read(folder / "oracle.json")
        if menu["case_id"] != case_id or oracle["case_id"] != case_id:
            raise ValueError(f"Receipt identities differ for {case_id}")
        for key in ("boundary", "profile_pair", "clock", "method", "primary_metric", "tail_definition"):
            if menu.get(key) != oracle.get(key):
                raise ValueError(f"Menu and scored specifications differ for {case_id} / {key}")
        menu_cells = {c["candidate_id"]: (c["aircraft"], c["weather"]) for c in menu["candidates"]}
        oracle_cells = {c["candidate_id"]: (c["aircraft"], c["weather"]) for c in oracle["candidates"]}
        if len(menu["candidates"]) != 8 or menu_cells != oracle_cells:
            raise ValueError(f"Menu and scored candidates differ for {case_id}")
        arms = {}
        for arm in ARMS:
            arm_dir = folder / arm
            decision_bytes = (arm_dir / "decision.json").read_bytes()
            checked_commitments[f"{case_id}/{arm}"] = hashlib.sha256(decision_bytes).hexdigest()
            decision = json.loads(decision_bytes)
            events = _read(arm_dir / "exchange.json")
            frozen_events = [event["decision"] for event in events if event["kind"] == "freeze"]
            if frozen_events != [decision]:
                raise ValueError(f"Frozen event and decision differ for {case_id} / {arm}")
            arms[arm] = {
                "decision": decision,
                "events": events,
                "usage": _read(arm_dir / "usage.json"),
            }
        cases.append({
            "id": case_id,
            "boundary": menu["boundary"],
            "profile_pair": menu.get("profile_pair"),
            "profile": menu.get("profile", {}),
            "candidates": oracle["candidates"],
            "choices": {arm: arms[arm]["decision"]["candidate_id"] for arm in ARMS},
            "arms": arms,
        })
    if checked_commitments != commitments:
        raise ValueError("Decisions differ from the commitment made before scoring")
    return cases


def _process(cases):
    totals = {}
    for arm in ARMS:
        receipts = [case["arms"][arm] for case in cases]
        events = [event for receipt in receipts for event in receipt["events"]]
        counts = Counter(event["kind"] for event in events)
        experience_cards = {
            card["id"]
            for event in events if event["kind"] == "retrieval"
            for card in event["cards"]
            if card.get("kind") == "verified_experience" or card["id"].startswith("experience-")
        }
        totals[arm] = {
            "event_counts": dict(sorted(counts.items())),
            "retrieved_experience_ids": sorted(experience_cards),
            "freezes_citing_experience": sum(
                bool(experience_cards.intersection(receipt["decision"].get("citations", [])))
                for receipt in receipts
            ),
            "usage": {key: sum(receipt["usage"].get(key, 0) for receipt in receipts)
                      for key in USAGE_FIELDS},
        }
    return totals


def _historical_usage(root, protocol):
    # With no explicit path the report only uses the known sibling study if present.
    historical = protocol.get("experience_source_run", "../atlantic_specialist_autonomy_v1")
    directory = root / historical
    ledgers = [directory / "development" / arm / "usage.json" for arm in ("single", "team")]
    if not all(path.is_file() for path in ledgers):
        return None
    return {
        arm: {"receipt": str(Path(historical) / "development" / arm / "usage.json"),
              "calls": use["calls"], "estimated_cost_usd": use["estimated_cost_usd"]}
        for arm, use in zip(("single", "team"), map(_read, ledgers))
    }


def _process_lines(case, arm):
    data = case["arms"][arm]
    lines = []
    for event in data["events"]:
        kind = event["kind"]
        role = event.get("role", "")
        decision = event.get("decision", {})
        if kind == "retrieval":
            literature, development = [], []
            for card in event["cards"]:
                group = development if card.get("kind") == "verified_experience" else literature
                group.append(f"`{card['id']}` ({_inline(card['title'])})")
            lines.append(f"- **{role.title()} literature search** “{_inline(event['query'])}” · "
                         f"{', '.join(literature)}.")
            if development:
                lines.append(f"- **{role.title()} retrieved development experience** {', '.join(development)}.")
        elif kind in ("proposal", "reply", "revision"):
            lines.append(f"- **{role.title()} {kind}** `{decision['candidate_id']}` · "
                         f"“{_inline(decision['rationale'])}” Evidence {_citations(decision)}.")
        elif kind == "handoff":
            lines.append(f"- **Handoff** {event['sender']} → {event['recipient']} "
                         f"with `{decision['candidate_id']}`.")
        elif kind in ("challenge", "revision_request"):
            details = decision or event
            lines.append(f"- **Analyst challenge to {details['target']}** “{_inline(details['question'])}”")
        elif kind == "freeze":
            lines.append(f"- **Analyst committed** `{decision['candidate_id']}` · "
                         f"“{_inline(decision['rationale'])}” Evidence {_citations(decision)}.")
            if decision.get("tradeoff"):
                lines.append(f"- **Trade-off recorded at commitment** “{_inline(decision['tradeoff'])}”")
    path = f"{case['id']}/{arm}"
    usage = data["usage"]
    lines.append(f"- {usage['calls']} API calls, {_money(usage['estimated_cost_usd'])} estimated. "
                 f"[Exchange]({path}/exchange.json) · [Decision]({path}/decision.json) · "
                 f"[API receipts]({path}/usage.json)")
    return lines


def _example_lines(summary, cases_by_id):
    different = [row for row in summary["pairs"] if row["arms"]["literature"]["candidate_id"] !=
                 row["arms"]["experience"]["candidate_id"]]
    if not different:
        return ["Both conditions committed to the same candidate on every profile pair."]
    smallest = min(different, key=lambda row: row["paired_delta_km"])
    largest = max(different, key=lambda row: row["paired_delta_km"])
    examples = {
        smallest["case_id"]: "Largest decrease with experience" if smallest["paired_delta_km"] < -TIE_KM
        else "Smallest loss difference among changed choices",
    }
    if largest["case_id"] != smallest["case_id"]:
        examples[largest["case_id"]] = (
            "Largest increase with experience" if largest["paired_delta_km"] > TIE_KM
            else "Least improvement among changed choices"
        )
    lines = ["These examples were selected after scoring to illustrate how the decisions changed.", ""]
    by_id = {row["case_id"]: row for row in summary["pairs"]}
    for case_id, title in examples.items():
        delta = by_id[case_id]["paired_delta_km"]
        lines.extend([f"**{title} · {case_id} ({delta:+.5f} km)**", ""])
        for arm in ARMS:
            decision = cases_by_id[case_id]["arms"][arm]["decision"]
            lines.append(f"- {LABELS[arm]} committed to `{decision['candidate_id']}`. "
                         f"“{_inline(decision['rationale'])}” Evidence {_citations(decision)}.")
        lines.append("")
    return lines


def render(root):
    """Render observed profile losses, cost and exchanges from completed receipts."""
    root = Path(root)
    protocol = _read(root / "protocol.json")
    cases = _load_cases(root, protocol)
    by_id = {case["id"]: case for case in cases}
    summary = score_cases(cases)
    primary = summary["primary"]
    sign_p = primary["two_sided_exact_sign_p"]
    advantage = primary["mean_paired_delta_km"] < 0 and sign_p is not None and sign_p < 0.05
    summary["prespecified_advantage_criterion_met"] = advantage
    process = _process(cases)
    summary["process"] = process
    historical = _historical_usage(root, protocol)
    if historical:
        summary["historical_development_api"] = historical

    if primary["sign_test_non_ties"]:
        sign_test_text = (f"The two-sided exact sign-test p-value is "
                          f"**{primary['two_sided_exact_sign_p']:.4f}** "
                          f"across {primary['sign_test_non_ties']} non-tied pairs.")
    else:
        sign_test_text = "All pairs tied at the stated tolerance, leaving no signs to test."
    corr = primary["paired_loss_correlation"]
    correlation_text = (f"The descriptive correlation between the paired loss columns is {corr:+.3f}."
                        if corr is not None else
                        "The paired loss correlation is undefined because there is too little variation.")
    means = primary["mean_loss_km"]
    count = primary["pairs"]
    decision_text = ("The result meets the predeclared criterion for an advantage."
                     if advantage else "The result fell short of the predeclared criterion for an advantage.")
    lines = [
        "# Does verified development experience improve scenario selection?",
        "",
        f"On {count} paired profile cases, the literature-only specialists had a mean absolute loss "
        f"of **{means['literature']:.5f} km**. With verified development experience, mean loss was "
        f"**{means['experience']:.5f} km**. The mean paired change with experience was "
        f"**{primary['mean_paired_delta_km']:+.5f} km** and the median paired change was "
        f"{primary['median_paired_delta_km']:+.5f} km. The selected candidate differed on "
        f"**{primary['pairs_with_different_choices']}/{count}** cases.",
        "",
        f"Experience lowered the loss in **{primary['experience_wins']}** pairs, literature only "
        f"lowered it in **{primary['literature_wins']}**, and **{primary['ties']}** tied. {sign_test_text}",
        "",
        f"{decision_text} That criterion required lower mean loss with experience and a two-sided "
        "sign-test p-value below 0.05.",
        "",
        "## Study design and primary score",
        "",
        "Each condition used the same specialist team, case menu, literature catalog and scoring rule. "
        "The experience condition could also retrieve frozen, independently reproduced development results. "
        "The team committed to one of eight aircraft and wind combinations for each profile case "
        "before any interaction outcomes were computed. The candidate panel used four aircraft under two wind conditions. "
        "Its arithmetic mean gave every combination equal weight. [Commitment ledger](choices_frozen.json)",
        "",
        "For each candidate, the interaction is the signed long-gap minus typical-gap change in "
        "ten-minute horizontal forecast error on the turning flight, minus that same change on the "
        "matched straight flight. The forecaster is the same source-heading-aligned flow method for "
        "all scores. The engine computes point error from each model seed's ensemble mean, then averages "
        "the errors across model seeds. Each candidate uses the same eight matched report-clock pairs "
        "within a profile case. Each arm's loss is the absolute difference between its chosen candidate's "
        "interaction and the eight-candidate panel mean. A negative paired change means the "
        "experience choice was closer to the mean. Differences of at most 0.00000001 km count as ties. "
        "[Frozen protocol](protocol.json)",
        "",
        "| Profile case | Boundary | Panel mean (km) | Literature choice | Signed interaction (km) | Loss (km) | Experience choice | Signed interaction (km) | Loss (km) | Experience − literature loss (km) |",
        "|---|---|---:|---|---:|---:|---|---:|---:|---:|",
    ]
    for row in summary["pairs"]:
        case_id = row["case_id"]
        candidates = {c["candidate_id"]: c for c in by_id[case_id]["candidates"]}
        cells = []
        for arm in ARMS:
            scored = row["arms"][arm]
            cells.extend([_candidate_text(candidates[scored["candidate_id"]]),
                          f"{scored['interaction_km']:+.5f}", f"{scored['loss_km']:.5f}"])
        boundary = BOUNDARY_LABELS.get(row["boundary"], row["boundary"])
        lines.append(f"| [{case_id}]({case_id}/oracle.json) | {boundary} | {row['target_mean_km']:+.5f} | "
                     + " | ".join(cells) + f" | {row['paired_delta_km']:+.5f} |")

    median_check = summary["median_target_sensitivity"]
    random_loss = summary["uniform_random_expected_loss_km"]
    nearest = summary["nearest_candidate_mean_loss_km"]
    regret = summary["mean_oracle_regret_km"]
    lines.extend([
        "",
        "## Sensitivity and chance comparison",
        "",
        f"A uniformly random choice, averaging the eight possible absolute losses within each case "
        f"and then across cases, has expected loss **{random_loss:.5f} km**. The best candidate "
        f"chosen with full outcome access would average **{nearest:.5f} km**. Relative to that "
        f"hindsight benchmark, mean excess loss is {regret['literature']:.5f} km for literature "
        f"only and {regret['experience']:.5f} km with experience.",
        "",
        f"With the panel median as a secondary target, the mean change with experience is "
        f"**{median_check['mean_paired_delta_km']:+.5f} km**. Experience led on "
        f"{median_check['experience_wins']} profiles, literature only led on "
        f"{median_check['literature_wins']}, and {median_check['ties']} tied.",
        "",
        "| Boundary | Profile pairs | Experience wins | Literature wins | Ties | Mean change (km) |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for boundary, result in summary["by_boundary"].items():
        lines.append(f"| {BOUNDARY_LABELS.get(boundary, boundary)} | {result['pairs']} | "
                     f"{result['experience_wins']} | {result['literature_wins']} | {result['ties']} | "
                     f"{result['mean_paired_delta_km']:+.5f} |")

    lines.extend([
        "",
        correlation_text + " The sign test assumes independent, equally likely directions under "
        "its null for non-tied pairs. These profiles share the simulator, fixed choices of forecast "
        "method and candidate design, and the recorded source of schedule histories. Profile cases "
        "within the same boundary may share additional structure. The test is a small-sample "
        "description conditional on this panel and one team run per condition. All aircraft outcomes "
        "are simulated using report timing drawn from recorded development data. The results "
        "measure selection accuracy against this panel and leave live forecast accuracy and "
        "performance on new menus unmeasured.",
        "",
        "## Searches, handoffs and spend",
        "",
        "The runner issued the same predefined literature query for each respective role in both conditions. "
        "For experience it also used “verified development horizontal forecast error gap turn representativeness” "
        "to retrieve the frozen development cards. Each analyst heard two independent proposals, directed one "
        "challenge to a specialist, received a reply and committed. The log below records the actual choices and reasoning.",
        "",
        "| Condition | API calls | Library retrieval events | Handoffs | Analyst challenges | Final decisions citing experience | Estimated API cost |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for arm in ARMS:
        row = process[arm]
        usage = row["usage"]
        counts = row["event_counts"]
        challenge_count = counts.get("challenge", 0) + counts.get("revision_request", 0)
        lines.append(f"| {LABELS[arm]} | {usage['calls']} | {counts.get('retrieval', 0)} | "
                     f"{counts.get('handoff', 0)} | {challenge_count} | "
                     f"{row['freezes_citing_experience']} | {_money(usage['estimated_cost_usd'])} |")

    calls = sum(process[arm]["usage"]["calls"] for arm in ARMS)
    cost = sum(process[arm]["usage"]["estimated_cost_usd"] for arm in ARMS)
    reserve = sum(process[arm]["usage"]["reserved_usd"] for arm in ARMS)
    summary["total_new_api_usage"] = {
        key: sum(process[arm]["usage"][key] for arm in ARMS) for key in USAGE_FIELDS
    }
    lines.extend(["", f"The matched experiment made **{calls} API calls** for **{_money(cost)} "
                  "estimated**. The estimates use the rates and token counts in the dispatch receipts."])
    if reserve:
        lines.extend(["", f"The ledgers also retain {_money(reserve)} as a ceiling for usage "
                      "pending provider accounting."])
    if historical:
        historical_cost = sum(row["estimated_cost_usd"] for row in historical.values())
        historical_calls = sum(row["calls"] for row in historical.values())
        historical_links = " · ".join(f"[{arm.title()} development usage]({row['receipt']})"
                                      for arm, row in historical.items())
        lines.extend(["", f"The earlier paid development runs used {historical_calls} calls at "
                      f"{_money(historical_cost)} estimated. The fixed development run used zero "
                      f"API calls. These receipts cover a separate study. {historical_links}"])

    lines.extend(["", "## Decisions that illustrate the comparison", ""])
    lines.extend(_example_lines(summary, by_id))
    lines.extend(["", "## Exchanges by profile case", ""])
    for case in cases:
        case_id = case["id"]
        lines.extend([f"### {case_id}", ""])
        profile = case["profile"]
        if profile:
            boundary = BOUNDARY_LABELS.get(case["boundary"], case["boundary"])
            lines.append(f"{boundary}, {profile['start_distance_km']} km starting distance, "
                         f"{profile['speed_kt']} kt.")
        lines.extend([f"[Candidate menu]({case_id}/menu.json) · [Scored panel]({case_id}/oracle.json)", ""])
        for arm in ARMS:
            lines.extend([f"**{LABELS[arm]}**", "", *_process_lines(case, arm), ""])

    (root / "summary.json").write_text(
        json.dumps(summary, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    (root / "REPORT.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    render(parser.parse_args().directory)
