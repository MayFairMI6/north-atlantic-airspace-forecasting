"""SUBSTANTIVE. Retrieve scoped reference evidence and independently rerun experience.

The curated corpus is local. A separate memory accepts numerical development
receipts only when an offline repeat reproduces the complete result. Retrieval
never reads agent prose, request logs or held-out answers.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cache
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile


ROOT = Path(__file__).resolve().parents[1]
LIBRARY_PATH = Path(__file__).with_name("specialist_sources.json")
ROLE_ALIASES = {
    "experiment": "experiment", "designer": "experiment", "coordinator": "experiment",
    "experiment_design": "experiment", "experimenter": "experiment", "scenario": "experiment",
    "observer": "observer", "observation": "observer", "observation_specialist": "observer", "surveillance": "observer",
    "analyst": "analyst", "forecast": "analyst", "forecast_analyst": "analyst",
    "forecaster": "analyst", "numerical": "analyst", "verification": "analyst",
    "single": "single", "generalist": "single", "fixed": "single",
}
CARD_ROLES = {"experiment", "observer", "analyst"}
KINDS = {"primary_research", "official_documentation", "data_documentation",
         "project_evidence", "verified_experience"}
STOPWORDS = set("a an and are as at be by can for from in into is it of on or that the this to use was what when with".split())
DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
IDENTIFIER_RE = re.compile(r"[a-z0-9.-]+\Z")
METHODS = ("two_report_constant_velocity", "source_residual_resampling", "source_heading_aligned_flow")
METHOD_NAMES = dict(zip(METHODS, ("two-report constant velocity", "source residual resampling",
                                  "source heading-aligned flow")))
METRIC_NAMES = {
    "horizontal_error_km": "horizontal error",
    "energy_score_km": "endpoint energy score",
    "absolute_signed_distance_error_km": "absolute boundary-distance error",
}
CELL_NAMES = ("straight_short", "straight_long", "turn_short", "turn_long")
PENALTY_NAMES = ("straight_long_minus_short", "turn_long_minus_short", "turn_minus_straight")
COUNT_NAMES = ("matched_schedule_pairs", "forecast_windows", "distinct_simulated_endpoints",
               "simulated_profile_pairs")
BOUNDARY_NAMES = {"gander_shanwick": "Gander–Shanwick", "new_york_santa_maria": "New York Oceanic East–Santa Maria"}
DEVELOPMENT_PAIR = "405km_445kt"


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _sha(value):
    return sha256(_canonical(value).encode("utf-8")).hexdigest()


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _digest(value):
    return isinstance(value, str) and DIGEST_RE.fullmatch(value) is not None


@cache
def _curated_cards():
    library = json.loads(LIBRARY_PATH.read_text(encoding="utf-8"))
    if library["schema_version"] != 1:
        raise ValueError("Unsupported forecast specialist library version")
    sources = {}
    for source_id, source in library["sources"].items():
        if (not IDENTIFIER_RE.fullmatch(source_id)
                or not all(_text(source.get(field)) for field in ("title", "version", "locator"))
                or not (_text(source.get("url")) or (_text(source.get("path")) and _digest(source.get("sha256"))))):
            raise ValueError(f"Invalid specialist source {source_id}")
        sources[source_id] = {"id": source_id, **source}
    cards = {}
    for card in library["cards"]:
        card_id = card["id"]
        if (not IDENTIFIER_RE.fullmatch(card_id) or card_id in cards
                or card["kind"] not in KINDS - {"verified_experience"}
                or not card["roles"] or not set(card["roles"]) <= CARD_ROLES
                or not card["topics"] or not all(map(_text, card["topics"]))
                or not card["source_ids"]
                or not all(_text(card.get(field)) for field in ("title", "claim", "forecast_use", "limitations"))):
            raise ValueError(f"Invalid specialist card {card_id}")
        cards[card_id] = {**card, "sources": [sources[source_id] for source_id in card["source_ids"]]}
    # Cache serialized cards so callers cannot mutate later retrievals.
    return tuple(_canonical(card) for card in cards.values())


def _words(value):
    return set(re.findall(r"[a-z0-9]+", value.casefold())) - STOPWORDS


def _relevance(card, role, query):
    if query.strip().casefold() == card["id"]:
        return 1000
    terms = _words(query)
    title_overlap = len(terms & _words(card["title"]))
    topic_overlap = len(terms & _words(" ".join(card["topics"])))
    claim_overlap = len(terms & _words(card["claim"]))
    role_rank = len(card["roles"]) - card["roles"].index(role) if role in card["roles"] else 0
    return 4 * topic_overlap + 2 * title_overlap + claim_overlap + role_rank


@dataclass(frozen=True)
class ExperienceSnapshot:
    """An immutable, locally verified view to reuse across a matched comparison."""

    records: tuple[str, ...]
    sha256: str


def load_memory_snapshot(memory_dir: Path | None = None) -> ExperienceSnapshot:
    """Pin the available development records before starting either study arm."""
    paths = sorted(Path(memory_dir).glob("experience-*.json")) if memory_dir is not None else ()
    records = tuple(_canonical(_read_experience(path)) for path in paths)
    return ExperienceSnapshot(records, _sha(records))


def memory_snapshot_sha256(memory_dir: Path | None = None) -> str:
    return load_memory_snapshot(memory_dir).sha256


def retrieve(role: str, query: str, *, limit: int = 4, memory_dir: Path | None = None,
             snapshot: ExperienceSnapshot | None = None,
             exclude_source_sha256: Iterable[str] = (), include_kinds: Iterable[str] | None = None) -> list[dict]:
    """Rank reference cards by their role, title and topic overlap, entirely offline.

    The active study can supply source hashes to suppress a reused receipt. Pass
    the same immutable snapshot to both matched arms, even if later jobs write
    new development memory in the meantime.
    """
    role = ROLE_ALIASES.get(role.strip().casefold().replace(" ", "_")) if isinstance(role, str) else None
    if role is None or not isinstance(query, str) or type(limit) is not int or limit < 0:
        raise ValueError("A known specialist role, text query, and nonnegative integer limit are required")
    if snapshot is not None and memory_dir is not None:
        raise ValueError("Use either a memory directory or a pinned snapshot")
    kinds = KINDS if include_kinds is None else set(include_kinds)
    excluded = set(exclude_source_sha256)
    if not kinds <= KINDS or not all(map(_digest, excluded)):
        raise ValueError("Unknown source kind or invalid excluded source SHA-256")
    cards = [json.loads(card) for card in _curated_cards()]
    memory = snapshot if snapshot is not None else load_memory_snapshot(memory_dir)
    if memory.sha256 != _sha(memory.records):
        raise ValueError("Memory snapshot digest does not match its records")
    for saved_record in memory.records:
        record = _valid_experience(json.loads(saved_record))
        if record["observed_result_sha256"] not in excluded:
            cards.append(_experience_card(record))
    selected = (card for card in cards
                if (role == "single" or role in card["roles"])
                and card["kind"] in kinds
                and all(source.get("sha256") not in excluded for source in card["sources"]))
    return sorted(selected, key=lambda card: (-_relevance(card, role, query), card["id"]))[:limit]


def _nonnegative(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _numeric_summary(design, result):
    """Validate controlled-cell arithmetic and retain no coordinates or textual output."""
    if (design.get("boundary") not in BOUNDARY_NAMES or design.get("profile_pair") != DEVELOPMENT_PAIR
            or result.get("design") != design):
        raise ValueError("The repeated design must match its locked 405 km, 445 kt development pair")
    metric = design.get("primary_metric")
    if metric not in METRIC_NAMES:
        raise ValueError("Development memory requires a prespecified numerical primary metric")
    provenance = result["provenance"]
    if (provenance.get("source_type") not in {"simulation_archive_replay", "bluebird_simulation"}
            or provenance.get("endpoint_source") != "bluebird_simulation"
            or provenance.get("schedule_source") != "opensky_development_history_time_s"
            or provenance.get("live_data") is not False):
        raise ValueError("Development memory requires simulated endpoints and recorded development timing")
    counts = {name: result["counts"][name] for name in COUNT_NAMES}
    if any(type(value) is not int or value <= 0 for value in counts.values()):
        raise ValueError("Development memory requires positive matched counts")
    cells = result["cells"]
    if set(cells) != set(CELL_NAMES):
        raise ValueError("Development memory requires all four matched turn and gap cells")
    per_cell_count = [cells[name]["schedule_pair_count"] for name in CELL_NAMES]
    if (any(type(count) is not int or count != counts["matched_schedule_pairs"] for count in per_cell_count)
            or sum(per_cell_count) != counts["forecast_windows"]):
        raise ValueError("Development memory counts do not reconcile across the four cells")
    penalties = {}
    for method in METHODS:
        values = [cells[name]["methods"][method][metric] for name in CELL_NAMES]
        if not all(map(_nonnegative, values)):
            raise ValueError("Development memory contains a missing or invalid numerical score")
        straight_short, straight_long, turn_short, turn_long = values
        straight_penalty = straight_long - straight_short
        turn_penalty = turn_long - turn_short
        expected = (straight_penalty, turn_penalty, turn_penalty - straight_penalty)
        measured = result["paired_gap_penalty"][method][metric]
        for field, value in zip(PENALTY_NAMES, expected):
            recorded = measured[field]
            if type(recorded) not in (int, float) or not math.isclose(recorded, value, rel_tol=1e-9, abs_tol=1e-8):
                raise ValueError(f"Paired development result fails the independent arithmetic check for {method} {field}")
        penalties[method] = dict(zip(PENALTY_NAMES, expected))
    return {"counts": counts, "metric": metric, "penalties_km": penalties}


def _receipt_contains(document, observed_sha):
    if not isinstance(document, dict):
        return False
    candidates = [document, *(document.get(key) for key in
                               ("result", "numerical_result", "observed_result", "experiment"))]
    return any(isinstance(value, dict) and _sha(value) == observed_sha for value in candidates)


def _receipts(paths, observed_sha):
    receipts = []
    result_found = False
    for path in sorted({Path(path).resolve(strict=True) for path in paths}):
        data = path.read_bytes()
        digest = sha256(data).hexdigest()
        locator = "Archived trial receipt"
        try:
            if _receipt_contains(json.loads(data), observed_sha):
                result_found = True
                locator = "Deterministic numerical development result and matched-cell values"
        except ValueError:
            pass
        receipts.append({"id": f"development-receipt-{digest[:16]}", "title": path.name,
                         "version": "Reproduced development trial", "locator": locator,
                         "path": os.path.relpath(path, ROOT), "sha256": digest})
    if not result_found:
        raise ValueError("A saved receipt containing the matched numerical result is required")
    return receipts


def _valid_experience(record):
    if not isinstance(record, dict) or record.get("schema_version") != 1 or record.get("split") != "development":
        raise ValueError("Memory contains a nondevelopment or unsupported record")
    expected_fields = {"schema_version", "split", "source_boundary", "source_profile_pair", "design_sha256",
                       "observed_result_sha256", "repeated_result_sha256", "sources", "summary", "record_sha256"}
    if (set(record) != expected_fields or record["source_boundary"] not in BOUNDARY_NAMES
            or record["source_profile_pair"] != DEVELOPMENT_PAIR
            or not all(_digest(record[key]) for key in ("design_sha256", "observed_result_sha256", "record_sha256"))
            or record["observed_result_sha256"] != record["repeated_result_sha256"]
            or record["record_sha256"] != _sha({key: value for key, value in record.items() if key != "record_sha256"})
            or not record["sources"] or not all(_digest(source.get("sha256")) for source in record["sources"])):
        raise ValueError("Verified experience record has inconsistent development provenance")
    summary = record["summary"]
    if (set(summary) != {"counts", "metric", "penalties_km"}
            or summary["metric"] not in METRIC_NAMES or set(summary["counts"]) != set(COUNT_NAMES)
            or any(type(value) is not int or value <= 0 for value in summary["counts"].values())
            or set(summary["penalties_km"]) != set(METHODS)
            or any(set(penalty) != set(PENALTY_NAMES)
                   or any(type(value) not in (int, float) or not math.isfinite(value) for value in penalty.values())
                   for penalty in summary["penalties_km"].values())):
        raise ValueError("Verified experience record has invalid numerical evidence")
    return record


def _read_experience(path):
    record = _valid_experience(json.loads(path.read_text(encoding="utf-8")))
    if path.name != f"experience-{record['design_sha256']}.json":
        raise ValueError("Verified experience filename does not match its design digest")
    return record


def _experience_card(record):
    summary = record["summary"]
    metric = METRIC_NAMES[summary["metric"]]
    measurements = ", ".join(f"{METHOD_NAMES[method]} {summary['penalties_km'][method]['turn_minus_straight']:+.3f} km"
                             for method in METHODS)
    counts = summary["counts"]
    boundary = BOUNDARY_NAMES[record["source_boundary"]]
    return {
        "id": f"experience-{record['design_sha256'][:16]}",
        "title": f"Reproduced development experiment on {metric}",
        "kind": "verified_experience",
        "roles": ["experiment", "analyst"],
        "topics": ["verified development experience", "report gap schedule matched profile turn interaction",
                   metric, "synthetic design sensitivity baseline comparison"],
        "claim": (f"One {boundary} development design reproduced across {counts['matched_schedule_pairs']} "
                  f"matched timing pairs and {counts['distinct_simulated_endpoints']} distinct simulated endpoints. "
                  f"Its turn-minus-straight gap penalty on {metric} was {measurements}."),
        "forecast_use": ("Prespecify the primary metric and match short and long schedules on each trajectory. "
                         "Measure both gap contrasts before interpreting their difference and repeat them on the new boundary."),
        "limitations": ("Repeated reporting schedules reuse the same simulated endpoints. These development values "
                        "cannot serve as transfer outcomes, live evidence or coverage calibration."),
        "source_ids": [source["id"] for source in record["sources"]],
        "sources": record["sources"],
        "provenance": {key: record[key] for key in ("split", "source_boundary", "source_profile_pair", "design_sha256",
                                                   "observed_result_sha256", "repeated_result_sha256")},
        "numerical_summary": summary,
    }


def write_verified_experience(memory_dir: Path, design: Mapping, observed_result: Mapping, repeat_result: Mapping,
                              *, split: str, source_paths: Iterable[Path] = ()) -> Path:
    """Persist a strictly numerical development result following an offline rerun.

    Full-result comparison gates admission. The memory record retains only
    controlled counts and recomputed numeric contrasts. Its filename makes a
    repeated write idempotent even when two processes race to save one design.
    """
    if (split != "development" or design.get("split", split) != split
            or observed_result.get("split", split) != split or repeat_result.get("split", split) != split):
        raise ValueError("Only verified development trials may enter forecasting experience")
    if observed_result is repeat_result:
        raise ValueError("Supply a separate independent numerical repeat")
    design, observed_result, repeat_result = map(dict, (design, observed_result, repeat_result))
    observed_sha = _sha(observed_result)
    repeat_sha = _sha(repeat_result)
    if observed_sha != repeat_sha:
        raise ValueError("Independent numerical repeat does not match the original trial result")
    summary = _numeric_summary(design, observed_result)
    sources = _receipts(source_paths, observed_sha)
    record = {"schema_version": 1, "split": split, "source_boundary": design["boundary"],
              "source_profile_pair": design["profile_pair"],
              "design_sha256": _sha(design), "observed_result_sha256": observed_sha,
              "repeated_result_sha256": repeat_sha, "sources": sources, "summary": summary}
    record["record_sha256"] = _sha(record)
    memory_dir = Path(memory_dir)
    memory_dir.mkdir(parents=True, exist_ok=True)
    path = memory_dir / f"experience-{record['design_sha256']}.json"
    with NamedTemporaryFile(dir=memory_dir, prefix=".experience-", mode="w", encoding="utf-8", delete=False) as staged:
        staged_path = Path(staged.name)
        try:
            staged.write(json.dumps(record, indent=2, allow_nan=False, ensure_ascii=False) + "\n")
            staged.flush()
            os.fsync(staged.fileno())
            try:
                os.link(staged_path, path)
            except FileExistsError:
                if _read_experience(path)["observed_result_sha256"] != observed_sha:
                    raise ValueError("An existing verified design has a different numerical result") from None
        finally:
            staged_path.unlink()
    return path
