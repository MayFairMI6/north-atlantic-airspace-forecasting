"""SUBSTANTIVE. Enforce information timing and record role-specific tool use."""

import json
from pathlib import Path
from .evidence import EvidenceArchive

AGES = (0, 10)
BASELINES = ("two_report_constant_velocity", "source_residual_resampling",
             "source_heading_aligned_flow")

DESCRIPTIONS = {
    "load_scenario": "Load the paired, archived simulated flight and its clock. No outcome.",
    "observe": "Retrieve only the three reports visible in the specified observation view.",
    "forecast": "Retrieve frozen numerical predictions for the specified view before revealing truth.",
    "reveal_outcome": "Release the saved simulated endpoint, only after forecasts from BOTH views.",
    "score": "Compute or retrieve verified paired endpoint errors and region metrics after reveal.",
    "handoff": "Send a concise evidence-based question or finding to the next agent.",
}

def tool_schema(name):
    if name in {"observe", "forecast", "score"}:
        properties = {"age": {"type": "integer", "enum": list(AGES)}}
    elif name == "handoff":
        properties = {"message": {"type": "string"}}
    else:
        properties = {}
    return {"type":"function", "name":name, "description":DESCRIPTIONS[name],
            "strict":True, "parameters":{"type":"object","properties":properties,
            "required":list(properties),"additionalProperties":False}}

class Experiment:
    def __init__(self, case, arm):
        if arm not in ("single","team"):
            raise ValueError("Unknown architecture")
        self.case = case
        self.arm = arm
        self.role = "single" if arm == "single" else "experiment"
        if case in ("gander_shanwick_p1", "new_york_santa_maria_p2"):
            from .holdout import HoldoutArchive
            self.archive = HoldoutArchive()
        else:
            self.archive = EvidenceArchive()
        self.loaded = self.revealed = False
        self.observed, self.forecasted, self.scored = set(), set(), set()
        self.transfers = []

    def available(self):
        if not self.loaded:
            return ["load_scenario"]
        if self.role == "experiment":
            return ["handoff"]
        if self.observed != set(AGES):
            return ["observe"]
        if self.role == "observer":
            return ["handoff"]
        if self.forecasted != set(AGES):
            return ["forecast"]
        if not self.revealed:
            return ["reveal_outcome"]
        if self.scored != set(AGES):
            return ["score"]
        return []

    def call(self, name, args):
        if name not in self.available():
            raise ValueError(f"Out of phase tool: {name}")
        if name == "handoff":
            dest = "observer" if self.role == "experiment" else "analyst"
            message = args["message"]
            if not isinstance(message,str) or not message.strip() or len(message)>1600:
                raise ValueError("Handoff requires a short message")
            self.transfers.append({"from":self.role,"to":dest,"message":message})
            self.role = dest
            return self.transfers[-1]
        if name == "load_scenario":
            data = self.archive.scenario(self.case)
            self.loaded = True
        elif name == "reveal_outcome":
            data = self.archive.outcome(self.case)
            self.revealed = True
        else:
            age = args["age"]
            if type(age) is not int or age not in AGES:
                raise ValueError("Invalid report age")
            used = {"observe":self.observed,"forecast":self.forecasted,"score":self.scored}[name]
            if age in used:
                raise ValueError("Duplicate observation view")
            data = getattr(self.archive,name)(self.case,age)
            used.add(age)
        # Prior API forecast arms are not baselines for this architecture study.
        if isinstance(data.get("methods"),dict):
            data = {**data,"methods":{k:v for k,v in data["methods"].items() if k in BASELINES}}
        if name == "score" and not data.get("energy_score_km"):
            path = (Path(__file__).resolve().parents[1] / "outputs/forecast_pilot" /
                    "atlantic_agent_comparison_v1/distributions" / (data["case_id"] + ".json"))
            regenerated = json.loads(path.read_text())
            if regenerated["case_id"] != data["case_id"]:
                raise ValueError("Mismatched distribution file")
            data.pop("energy_score_reason", None)
            data["energy_score_km"] = regenerated["energy_score_km"]
            for method, values in data["methods"].items():
                values["metrics"]["energy_score_km"] = regenerated["energy_score_km"][method]
                # Single-flight fractional coverage is averaged over frozen fits.
                # The archive retains the complete per-seed audit and coordinates.
                values.pop("predictions")
        return data


def text_evidence(events):
    """Replay only public tool inputs, results and handoffs, never model reasoning."""
    return json.dumps(events, separators=(",",":"),allow_nan=False)
