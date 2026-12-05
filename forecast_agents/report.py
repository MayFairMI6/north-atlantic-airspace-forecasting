"""PROCEDURAL: Audit saved benchmark receipts and render the offline report."""

import argparse
from decimal import Decimal
from itertools import groupby
import json
import os
from pathlib import Path
from statistics import mean
from tempfile import NamedTemporaryFile

from .transport import NANODOLLARS_PER_USD, TOKEN_FIELDS, _usage_cost


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "outputs/forecast_pilot"
INITIAL = RESULTS / "atlantic_agent_comparison_v1"
HOLDOUT = RESULTS / "atlantic_agent_holdout_v1" / "agents"
FOCAL_CASE = "new_york_santa_maria"
ARCHITECTURES = {"single_agent": ("Single agent", "single"), "three_agent": ("Three agents", "team")}
METHODS = {"two_report_constant_velocity": "Two-report constant velocity",
           "source_residual_resampling": "Source residual resampling",
           "source_heading_aligned_flow": "Source heading-aligned flow"}
METRICS = ("absolute_signed_distance_error_km", "horizontal_error_km", "energy_score_km",
           "area80_km2", "covered80")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def link(label, path, base):
    relative = os.path.relpath(path, base)
    return f"[{label}](<{relative}>)"


def dollars(value):
    return f"{value:.9f}"


def usd_to_nanodollars(value):
    return Decimal(str(value)) * NANODOLLARS_PER_USD


def audit_arm(folder, row):
    label, directory = ARCHITECTURES[row["architecture"]]
    path = folder / row["case"] / directory
    receipt = read_json(path / "result.json")
    usage = read_json(path / "usage.json")
    exchange = read_json(path / "exchange.json")
    final = read_json(path / "final.json")
    attempts = usage["attempts"]
    cost = 0
    totals = dict.fromkeys(TOKEN_FIELDS, 0)
    dispatched_tools = []
    for number, attempt in enumerate(attempts, 1):
        response = attempt["response"]
        counts, charge = _usage_cost(response)
        if (attempt["state"] != "accounted" or number != attempt["number"]
                or counts != attempt["token_counts"] or charge != attempt["cost_nanodollars"]
                or charge != usd_to_nanodollars(attempt["estimated_cost_usd"])
                or charge > attempt["ceiling_nanodollars"]):
            raise ValueError(f"Request {number} has an inconsistent usage receipt in {path}")
        cost += charge
        for field, value in counts.items():
            totals[field] += value
        for item in response["output"]:
            if item["type"] == "function_call":
                dispatched_tools.append((attempt["role"], item["name"], json.loads(item["arguments"])))
    saved_tools = [(event["role"], event["tool"], event["arguments"]) for event in exchange]
    transfers = [event["result"] for event in exchange if event["tool"] == "handoff"]
    if (len(attempts) != usage["calls"] or usage["calls"] > usage["max_calls"]
            or any(usage[key] != value for key, value in totals.items())
            or cost != usd_to_nanodollars(usage["estimated_cost_usd"])
            or cost != usd_to_nanodollars(usage["committed_usd"]) or usage["reserved_usd"] != 0
            or cost > usd_to_nanodollars(usage["cap_usd"])
            or cost != usd_to_nanodollars(row["cost_usd"])
            or {key: value for key, value in row.items() if key != "cost_usd"} != receipt):
        raise ValueError(f"Per-request usage disagrees with the run summary in {path}")
    if (saved_tools != dispatched_tools or len(exchange) != receipt["tool_count"]
            or transfers != receipt["handoffs"]):
        raise ValueError(f"The exchange and dispatched tool sequence disagree in {path}")
    final_response = attempts[-1]["response"]
    final_text = "".join(part["text"] for item in final_response["output"]
                         for part in item.get("content", []) if part["type"] == "output_text")
    if final_response["status"] != "completed" or json.loads(final_text) != final:
        raise ValueError(f"The saved final answer differs from the API response in {path}")
    expected_phases = ["load_scenario", "observe", "forecast", "reveal_outcome", "score"]
    expected_handoffs = []
    if row["architecture"] == "three_agent":
        expected_phases = ["load_scenario", "handoff", "observe", "handoff", "forecast", "reveal_outcome", "score"]
        expected_handoffs = [("experiment", "observer"), ("observer", "analyst")]
    phases = [tool for tool, _ in groupby(event["tool"] for event in exchange)]
    ages_by_tool = [[event["arguments"]["age"] for event in exchange if event["tool"] == tool]
                    for tool in ("observe", "forecast", "score")]
    if (phases != expected_phases or any(sorted(ages) != [0, 10] for ages in ages_by_tool)
            or [(entry["from"], entry["to"]) for entry in transfers] != expected_handoffs):
        raise ValueError(f"Evidence timing or role transfer disagrees with the protocol in {path}")
    return {"receipt": row, "label": label, "usage": usage, "path": path, "exchange": exchange}


def cohort(title, folder):
    comparison = read_json(folder / "comparison.json")
    profiles = {}
    for row in comparison["results"]:
        pair = profiles.setdefault(row["case"], {})
        if row["architecture"] in pair:
            raise ValueError(f"Multiple receipts for {row['case']} {row['architecture']}")
        pair[row["architecture"]] = audit_arm(folder, row)
    if not profiles or any(pair.keys() != ARCHITECTURES.keys() for pair in profiles.values()):
        raise ValueError(f"Completed comparison lacks a matched pair in {folder}")
    return {"title": title, "comparison": comparison, "profiles": profiles, "folder": folder}


def case_label(case, study):
    number = study["comparison"]["comparison"]["profiles"][case]["profile_index"]
    crossing = "New York–Santa Maria" if case.startswith(FOCAL_CASE) else "Gander–Shanwick"
    return f"{crossing}, profile {number}"


def checked_value(pair, path):
    values = [arm["receipt"]["evaluation"]["checks"][path]["expected"] for arm in pair.values()]
    if values[0] != values[1]:
        raise ValueError(f"Matched arms have different reference scores for {path}")
    return values[0]


def tool_list(exchange):
    sequence = []
    for event in exchange:
        tool = event["tool"]
        args = event["arguments"]
        if "age" in args:
            tool += f"({args['age']})"
        sequence.append(f"`{tool}`")
    return " → ".join(sequence)


def workflow_summary(study, base):
    elapsed_deltas = []
    cost_deltas = []
    check_deltas = []
    totals = dict.fromkeys(ARCHITECTURES, 0)
    rows = ["| Paired profile | Workflow | Checks | OpenAI requests | Local tools | Input tokens | Output tokens | Cache-write tokens | Reasoning tokens | Estimated USD | Elapsed s | Evidence |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    chronology = []
    failures = []
    for case, pair in study["profiles"].items():
        label = case_label(case, study)
        single, team = (pair[name]["receipt"] for name in ARCHITECTURES)
        elapsed_deltas.append(Decimal(str(team["latency_s"])) - Decimal(str(single["latency_s"])))
        cost_deltas.append(Decimal(str(team["cost_usd"])) - Decimal(str(single["cost_usd"])))
        check_deltas.append(team["evaluation"]["check_fraction"] - single["evaluation"]["check_fraction"])
        for name in ARCHITECTURES:
            arm = pair[name]
            usage, row, path = (arm[key] for key in ("usage", "receipt", "path"))
            grade = row["evaluation"]
            totals[name] += grade["task_success"]
            evidence = " · ".join(link(text, path / file, base) for text, file in
                                  (("usage", "usage.json"), ("answer", "final.json"), ("checks", "result.json")))
            rows.append(f"| {label} | {arm['label']} | {grade['passed_checks']}/{grade['total_checks']} | "
                        f"{usage['calls']} | {row['tool_count']} | {usage['input_tokens']:,} | "
                        f"{usage['output_tokens']:,} | {usage['cache_write_tokens']:,} | "
                        f"{usage['reasoning_tokens']:,} | {dollars(row['cost_usd'])} | {row['latency_s']:.3f} | {evidence} |")
            exchange_link = link("exchange", path / "exchange.json", base)
            chronology.append(f"- **{label}, {arm['label'].lower()}.** {tool_list(arm['exchange'])}. {exchange_link}")
            failed = [check for check, result in grade["checks"].items() if not result["passed"]]
            if failed:
                fields = ", ".join(f"`{field}`" for field in failed)
                failures.append(f"- **{label}, {arm['label'].lower()}.** Failed checks were {fields}. "
                                + link("Expected and returned values", path / "result.json", base))
    n = len(study["profiles"])
    summary = (f"The single agent passed every check on {totals['single_agent']}/{n} profiles and the three-agent "
               f"workflow on {totals['three_agent']}/{n}. Giving each profile equal weight, the three-agent minus "
               f"single-agent differences were {mean(check_deltas) * 100:+.2f} percentage points in checks passed, "
               f"{mean(cost_deltas):+.10f} USD, and {mean(elapsed_deltas):+.4f} seconds. "
               + link("Paired comparison data", study["folder"] / "comparison.json", base))
    failed_checks = [*failures, ""] if failures else []
    return [summary, "", *rows, "", *failed_checks,
            "**Chronological tool calls**", "", *chronology, ""]


def forecast_metrics(study):
    lines = ["| Paired profile | Method | Boundary error km | Horizontal error km | Energy score km | Nominal 80% disk area km² | Disk hit fraction |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    changes = []
    for case, pair in study["profiles"].items():
        label = case_label(case, study)
        change = checked_value(pair, "flow_horizontal_error_change_km")
        changes.append(f"For {label}, heading-aligned flow horizontal error changed by {change:+.2f} km.")
        for method, method_label in METHODS.items():
            values = []
            for metric in METRICS:
                young, old = (checked_value(pair, f"age_{age}.methods.{method}.{metric}") for age in (0, 10))
                values.append(f"{young:,.2f} → {old:,.2f}")
            lines.append(" | ".join((f"| {label}", method_label, *values, "")).rstrip())
    return ["The arrow shows the change from a current report to a report ten minutes old. "
            "Both workflows use these same frozen values. A disk hit fraction is the share of frozen fits whose "
            "nominal 80% disk contained that profile's endpoint. " + " ".join(changes), "", *lines, ""]


def handoff_excerpt(study, base):
    arm = study["profiles"][FOCAL_CASE]["three_agent"]
    receipt = arm["receipt"]
    lines = ["## New York–Santa Maria handoffs", "",
             "The exchange records the two messages that moved the focal profile from setup to observation and "
             "then to forecast analysis. " + link("Full exchange", arm["path"] / "exchange.json", base), ""]
    for handoff in receipt["handoffs"]:
        lines += [f"**{handoff['from'].capitalize()} → {handoff['to'].capitalize()}**", ""]
        lines.extend(f"> {line}" for line in handoff["message"].splitlines())
        lines.append("")
    return lines


def render(initial, holdout):
    first = cohort("Initial archived profiles", initial)
    studies = [first]
    if (holdout / "comparison.json").is_file():
        studies.append(cohort("Preselected holdout profiles", holdout))
    runs = [arm for study in studies for pair in study["profiles"].values() for arm in pair.values()]
    count = len(runs)
    total_calls = sum(arm["usage"]["calls"] for arm in runs)
    total_cost = sum(Decimal(str(arm["receipt"]["cost_usd"])) for arm in runs)
    total_seconds = sum(arm["receipt"]["latency_s"] for arm in runs)
    cap = first["comparison"]["max_per_run_usd"]
    lines = ["# North Atlantic forecast agent comparison", "",
             "The single agent and three-agent team answered the same question using frozen numerical forecasts "
             "and outcome records from Bluebird simulations. Both used GPT-6 Luna with low reasoning effort, "
             f"a limit of 2,048 output tokens per response, and up to 12 requests and ${cap:.2f} per workflow and profile. "
             "Both inspected observations and registered forecasts from both views before the application released "
             "the simulated endpoint for scoring.", "",
             f"The {count} completed workflow runs used {total_calls} OpenAI requests, cost an estimated "
             f"${dollars(total_cost)}, and took {total_seconds:.3f} seconds in summed per-arm time. The three-agent "
             "workflow adds two role handoffs. Each profile contributes one matched workflow pair and one simulated endpoint.", "",
             "The age-0 view uses reports at minutes 10, 15, and 20. The age-10 view uses reports at minutes 0, 5, "
             "and 10. Both views issue the forecast at minute 20 and score the same minute-30 endpoint. The lead "
             "from the latest available report grows from 10 to 20 minutes.", "",
             "These are descriptive tests of how faithfully each workflow handled archived evidence. The deterministic "
             "checks cover structure, timing, numerical results, and explicit flags about the evidence. A human review "
             "is needed to judge the accuracy, clarity, and nuance of the free-text interpretations. The repeated views "
             "of a single endpoint describe one simulated flight. The observed disk hits provide no population calibration "
             "or live-flight validation.", "",
             "Pricing estimates use returned token counts at standard rates. Cache writes are a subset of input tokens, "
             "and reasoning tokens are included in output tokens. Each table separates OpenAI requests from function calls "
             "made by the local application. " + link("Archived scoring study", RESULTS / "boundary_age_v1" / "REPORT.md", initial), ""]
    for study in studies:
        lines += [f"## {study['title']}", ""]
        if study is not first:
            lines += ["The two profiles were selected before generating their agent answers. "
                      + link("Holdout protocol", holdout.parent / "protocol.json", initial), ""]
        lines += [*workflow_summary(study, initial), "**Frozen forecast metrics**", "", *forecast_metrics(study)]
    if len(studies) == 1:
        status = "The preselected holdout profiles are pending a completed paired run."
        if (holdout / "partial.json").is_file():
            status = "The holdout benchmark recorded partial results and has yet to complete both pairs."
        lines += ["## Preselected holdout profiles", "", status + " "
                  + link("Holdout protocol", holdout.parent / "protocol.json", initial), ""]
    lines += handoff_excerpt(first, initial)
    lines += ["## Inspect in Visual Studio Code", "",
              "Open the `transatlantic-twin` folder. The files for "
              + ", ".join(link(label, ROOT / "forecast_agents" / filename, initial) for label, filename in
                          (("role prompts", "roles.py"), ("tool ordering", "experiment.py"),
                           ("experiment execution", "run.py"), ("independent checks", "evaluation.py"),
                           ("API usage and spending", "transport.py"))) + " are under `forecast_agents`.", "",
              "Rebuild this report from the project root to verify the saved request receipts, exchanges, and final "
              "answers. This command runs offline.", "", "```sh", "python3 -m forecast_agents.report", "```", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--initial", type=Path, default=INITIAL)
    parser.add_argument("--holdout", type=Path, default=HOLDOUT)
    options = parser.parse_args()
    content = render(options.initial, options.holdout)
    output = options.initial / "REPORT.md"
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(content)
            handle.flush()
            temp.replace(output)
        finally:
            temp.unlink(missing_ok=True)
    print(output)


if __name__ == "__main__":
    main()
