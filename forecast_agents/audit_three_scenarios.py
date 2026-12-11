"""SUBSTANTIVE. Reconstruct the retrospective triplet experiment from Bluebird error cells."""
from hashlib import sha256
from itertools import combinations
import json
from math import isclose
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parents[1] / "outputs/forecast_pilot"
BASE = ROOT / "atlantic_mixed_panel_routing_v1"
RUN = ROOT / "atlantic_three_scenario_v1"
ARMS = ["luna_only", "selective_astra"]


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def audit():
    frozen = read(RUN / "live_analyst_choices.json")
    results = read(RUN / "live_analyst_results.json")
    assert digest(RUN / "live_analyst_choices.json") == results["choice_sha256"]
    prior = read(BASE / "frozen_choices.json")
    protocol = read(RUN / "protocol.json")
    assert digest(BASE / "frozen_choices.json") == protocol["source_choices_sha256"]
    assert digest(BASE / "input_manifest.json") == protocol["menu_manifest_sha256"]
    assert digest(Path(__file__).with_name("three_scenario_selection.py")) == protocol["code_sha256"]
    original = {row["case_id"]: row for row in read(BASE / "results.json")["profiles"]}
    assert set(frozen) == set(original) and len(frozen) == 8
    assert [item["case_id"] for item in results["profiles"]] == prior["profile_order"]
    requests, rows = {}, []
    for item in results["profiles"]:
        cid = item["case_id"]
        path = BASE / "unblinded_panels" / (cid + ".json")
        assert digest(path) == original[cid]["panel_sha256"]
        menu = {c["candidate_id"]: c for c in read(path)["candidates"]}
        effects = {}
        for key, candidate in menu.items():
            cell = candidate["flow_cell_horizontal_error_km"]
            effects[key] = (cell["turn_long"] - cell["straight_long"]) - (cell["turn_short"] - cell["straight_short"])
        panel = fmean(effects.values())
        losses = {group: abs(fmean(effects[k] for k in group) - panel)
                  for group in combinations(sorted(menu), 3)}
        assert len(losses) == 56 and isclose(fmean(losses.values()), item["uniform"], abs_tol=1e-10)
        mixed = [loss for group, loss in losses.items() if len({menu[k]["wind"] for k in group}) == 2]
        assert len(mixed) == 48 and isclose(fmean(mixed), item["mixed_wind"], abs_tol=1e-10)
        row = {"case": cid, "routed": item["routed"], "random_m": 1000*fmean(losses.values())}
        for arm in ARMS:
            choice = frozen[cid][arm]
            receipt = choice["receipt"]
            saved = RUN / receipt["receipt_path"]
            assert digest(saved) == receipt["receipt_sha256"]
            record = read(saved)
            assert record["status"] == "completed" and record["output"] == choice["answer"]
            requests[receipt["provider_response_id"]] = receipt["estimated_cost_usd"]
            keys = tuple(sorted(choice["selection"]))
            assert list(choice["selection"]) == [record["output"][k] for k in ("first","second","third")]
            assert isclose(losses[keys], item["arms"][arm]["loss"], abs_tol=1e-10)
            pair = prior["profiles"][cid]["final"][arm]["pair"]
            random_third = fmean(losses[tuple(sorted((*pair, k)))] for k in menu if k not in pair)
            assert isclose(random_third, item["arms"][arm]["random_third_given_pair"], abs_tol=1e-10)
            row[arm] = dict(ids=keys, loss_m=losses[keys]*1000,
                            old_pair_m=1000*abs(fmean(effects[k] for k in pair)-panel),
                            both_winds=len({menu[k]["wind"] for k in keys})==2,
                            both_directions=len({menu[k]["initial_bearing_deg"] for k in keys})==2,
                            repeated_aircraft=len({menu[k]["aircraft_id"] for k in keys})==2)
        rows.append(row)
    assert len(requests) == results["provider_calls"] == 10
    assert isclose(sum(requests.values()), results["new_estimated_cost_usd"])
    summary = {}
    for arm in ARMS:
        cells = [r[arm] for r in rows]
        summary[arm] = {k:fmean(c[k] for c in cells) for k in ("loss_m","old_pair_m")}
        assert isclose(summary[arm]["loss_m"] / 1000, results["mean_loss"][arm], abs_tol=1e-10)
        summary[arm].update({k:sum(c[k] for c in cells) for k in ("both_winds","both_directions","repeated_aircraft")})
        summary[arm]["beats_pair"] = sum(c["loss_m"] < c["old_pair_m"] for c in cells)
        summary[arm]["beats_random"] = sum(r[arm]["loss_m"] < r["random_m"] for r in rows)
    uniform_m = fmean(row["random_m"] for row in rows)
    assert isclose(uniform_m / 1000, results["uniform"], abs_tol=1e-10)
    result = dict(summary=summary, receipts=len(requests), estimated_usd=sum(requests.values()),
                  changed=sum(r[ARMS[0]]["ids"] != r[ARMS[1]]["ids"] for r in rows), rows=rows)
    return {**result, "uniform_random_loss_m": uniform_m}


if __name__ == "__main__":
    result = audit()
    uniform_m = result.pop("uniform_random_loss_m")
    (RUN / "triplet_audit.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f"Uniform random loss: {uniform_m:.2f} m")
    print(result["summary"], result["changed"], result["estimated_usd"])
