"""PROCEDURAL: seal and verify completed specialist studies for offline replay."""

import argparse
from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .specialist_library import load_memory_snapshot
from .transport import MODEL, NANODOLLARS_PER_USD, RATES, TOKEN_FIELDS, _payload, _usage_cost


HASH_CHUNK_BYTES = 1024 * 1024  # Stream one MiB at a time when hashing replay inputs.

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_NAME = "replay_manifest.json"
SCHEMA_VERSION = 1
STAGES = ("development", "transfer")
ARMS = ("fixed", "single", "team")
DEPENDENCIES = (
    "forecast_agents/cache_policy.py",
    "forecast_agents/run.py",
    "forecast_agents/scenario_lab.py",
    "forecast_agents/specialist_assessment.py",
    "forecast_agents/specialist_library.py",
    "forecast_agents/specialist_roles.py",
    "forecast_agents/specialist_run.py",
    "forecast_agents/specialist_sources.json",
    "forecast_agents/transport.py",
    "scripts/audit_gander_shanwick_crossings.py",
    "scripts/boundary_age_geometry.py",
    "scripts/confirm_oceanic_transfer_2025.py",
    "scripts/run_atlantic_crossings.py",
    "scripts/run_jfk_corridor_forecasts.py",
    "scripts/run_oceanic_report_forecasts.py",
    "scripts/run_oceanic_transfer.py",
    "scripts/score_oceanic_twin_cadence.py",
    "scripts/simulate_oceanic_twin_cadence.py",
    "outputs/forecast_pilot/nat_boundaries_v1/calibration_positions.npz",
    "outputs/forecast_pilot/nat_boundaries_v1/development_positions.npz",
    "outputs/forecast_pilot/oceanic_twin_cadence_v1/protocol.json",
    "outputs/forecast_pilot/oceanic_twin_cadence_v1/source_manifest.json",
    "outputs/forecast_pilot/oceanic_twin_cadence_v1/states.npz",
)
ARM_FILES = ("design.json", "exchange.json", "reproduced.json", "result.json", "study.json")


class ReplayError(ValueError):
    """The completed artifacts or their replay dependencies cannot be verified."""


def _digest(value):
    body = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(body.encode()).hexdigest()


def _hash_file(path):
    if not path.is_file():
        raise ReplayError(f"Missing replay input {path}")
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(HASH_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ReplayError(f"Cannot read replay record {path}") from error


def _usd(nanodollars):
    return nanodollars / NANODOLLARS_PER_USD


def _matches_usd(amount, nanodollars):
    return type(amount) in (int, float) and abs(
        Decimal(str(amount)) * NANODOLLARS_PER_USD - nanodollars
    ) < Decimal("0.5")


def capture_inputs(run_dir, *, root=ROOT):
    """Fingerprint frozen local inputs after protocol writing and before dispatch."""
    run_dir, root = Path(run_dir), Path(root)
    protocol = _load(run_dir / "protocol.json")
    if tuple(protocol.get("stages", ())) != STAGES or tuple(protocol.get("arms", ())) != ARMS:
        raise ReplayError("The run does not declare the expected stages and arms")
    return {
        "protocol_sha256": _hash_file(run_dir / "protocol.json"),
        "model": MODEL,
        "standard_rates_nanodollars_per_token": dict(RATES),
        "dependencies": {name: _hash_file(root / name) for name in DEPENDENCIES},
    }


def _audit_ledger(path):
    ledger = _load(path)
    rates = ledger.get("pricing_nanodollars_per_token")
    attempts = ledger.get("attempts")
    if ledger.get("model") != MODEL or rates != RATES or not isinstance(attempts, list) or not attempts:
        raise ReplayError(f"Unsupported or incomplete usage receipt {path}")
    totals = dict.fromkeys(TOKEN_FIELDS, 0)
    totals.update(paid_api_requests=len(attempts), requests_with_cached_reads=0,
                  requests_with_cache_writes=0, ttl_30m_write_tokens=0, ttl_12h_write_tokens=0,
                  actual_nanodollars=0, uncached_counterfactual_nanodollars=0)
    signatures = set()
    for number, attempt in enumerate(attempts, 1):
        request, response = attempt.get("request"), attempt.get("response")
        if (attempt.get("state") != "accounted" or attempt.get("number") != number
                or not isinstance(request, dict) or not isinstance(response, dict)
                or response.get("status") != "completed" or response.get("model") != MODEL
                or (response.get("service_tier") or "default") != "default"):
            raise ReplayError(f"Unsettled or unsupported API attempt {path} #{number}")
        try:
            _, payload, _, ceiling = _payload(request)
            signature = sha256(attempt["role"].encode() + b"\0" + payload).hexdigest()
            counts, charge = _usage_cost(response)
        except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as error:
            raise ReplayError(f"Invalid request or response receipt {path} #{number}") from error
        if (signature != attempt.get("request_sha256") or signature in signatures
                or len(payload) != attempt.get("request_bytes") or ceiling != attempt.get("ceiling_nanodollars")
                or charge > ceiling or counts != attempt.get("token_counts")
                or charge != attempt.get("cost_nanodollars")
                or not _matches_usd(attempt.get("estimated_cost_usd"), charge)):
            raise ReplayError(f"Inconsistent API attempt {path} #{number}")
        signatures.add(signature)
        for field, count in counts.items():
            totals[field] += count
        detail = response["usage"].get("input_tokens_details", {}).get("cache_write_tokens_details", {})
        extended = detail.get("ttl_12h_tokens", 0)
        totals["ttl_12h_write_tokens"] += extended
        totals["ttl_30m_write_tokens"] += counts["cache_write_tokens"] - extended
        totals["requests_with_cached_reads"] += bool(counts["cached_input_tokens"])
        totals["requests_with_cache_writes"] += bool(counts["cache_write_tokens"])
        totals["actual_nanodollars"] += charge
        totals["uncached_counterfactual_nanodollars"] += (
            counts["input_tokens"] * rates["input"] + counts["output_tokens"] * rates["output"]
        )
    actual = totals["actual_nanodollars"]
    if (ledger.get("calls") != len(attempts) or len(attempts) > ledger.get("max_calls", 0)
            or ledger.get("reserved_usd") != 0
            or not _matches_usd(ledger.get("estimated_cost_usd"), actual)
            or not _matches_usd(ledger.get("committed_usd"), actual)
            or actual > Decimal(str(ledger.get("cap_usd"))) * NANODOLLARS_PER_USD
            or any(ledger.get(field) != totals[field] for field in TOKEN_FIELDS)):
        raise ReplayError(f"Latest usage totals disagree with the attempt receipts in {path}")
    return totals


def _cost_summary(totals):
    actual = totals["actual_nanodollars"]
    uncached = totals["uncached_counterfactual_nanodollars"]
    return {
        **totals,
        "actual_estimated_usd": _usd(actual),
        "same_usage_without_provider_cache_usd": _usd(uncached),
        "provider_cache_saving_usd": _usd(uncached - actual),
    }


def accounting(run_dir):
    """Audit historical API requests and compute the same-usage cost comparison."""
    run_dir = Path(run_dir)
    totals = defaultdict(int)
    rounds = {}
    for stage in STAGES:
        for arm in ARMS:
            usage_path = run_dir / stage / arm / "usage.json"
            if arm == "fixed":
                if usage_path.exists():
                    raise ReplayError(f"Fixed arm unexpectedly has API usage in {stage}")
                continue
            cost = _audit_ledger(usage_path)
            rounds[f"{stage}/{arm}"] = _cost_summary(cost)
            for key, value in cost.items():
                totals[key] += value
    return {
        "historical_model": MODEL,
        "historical": _cost_summary(dict(totals)),
        "by_paid_arm": rounds,
        "this_offline_replay": {"paid_api_requests": 0, "incremental_api_usd": 0},
        "individual_local_retry_hits_counted": False,
    }


def _audit_exchange(folder, result, design, study):
    events = _load(folder / "exchange.json")
    stages = ("freeze", "observation_release", "result", "reading")
    locations = [[i for i, event in enumerate(events) if event.get("kind") == kind] for kind in stages]
    if not all(len(location) == 1 for location in locations):
        raise ReplayError(f"Incomplete evidence-release trace in {folder}")
    ordered = [location[0] for location in locations]
    freeze, release, scored, reading = [events[i] for i in ordered]
    if (ordered != sorted(ordered) or freeze.get("design") != design
            or release.get("design_sha256") != _digest(design)
            or scored.get("study_sha256") != _digest(study)
            or reading.get("reading") != result.get("reading")):
        raise ReplayError(f"Evidence-release trace differs from the completed result in {folder}")
    replicate_events = [event for event in events if event.get("kind") == "replicate"]
    expected_challenge = "replicate_schedule" if result.get("has_replicate") else "none"
    if freeze.get("challenge") != expected_challenge or len(replicate_events) != int(result["has_replicate"]):
        raise ReplayError(f"Evidence-release trace has an inconsistent sensitivity replay in {folder}")
    if replicate_events:
        repeat = _load(folder / "replicate.json")
        if replicate_events[0].get("study_sha256") != _digest(repeat):
            raise ReplayError(f"Sensitivity-replay digest differs from the exchange in {folder}")


def _sealed_records(run_dir):
    fixed_files = ["protocol.json", "completion.json"]
    completion = _load(run_dir / "completion.json")
    memory = load_memory_snapshot(run_dir / "verified_experience")
    if memory.sha256 != completion.get("memory_snapshot_sha256"):
        raise ReplayError("Verified experience differs from the recorded transfer snapshot")
    paths = fixed_files + [
        str(path.relative_to(run_dir))
        for path in sorted((run_dir / "verified_experience").glob("experience-*.json"))
    ]
    if not (run_dir / "verified_experience").is_dir() or len(paths) == len(fixed_files):
        raise ReplayError("The completed transfer requires a verified experience snapshot")
    for stage in STAGES:
        paths.extend((f"{stage}/brief.json", f"{stage}/frozen_designs.json"))
        designs = _load(run_dir / stage / "frozen_designs.json")
        brief = _load(run_dir / stage / "brief.json")
        if "memory_snapshot_sha256" in brief:
            expected_snapshot = memory.sha256 if stage == "transfer" else None
            if brief["memory_snapshot_sha256"] != expected_snapshot:
                raise ReplayError(f"Saved experience snapshot differs from the {stage} design brief")
        for arm in ARMS:
            relative = f"{stage}/{arm}"
            folder = run_dir / relative
            result = _load(folder / "result.json")
            design = _load(folder / "design.json")
            study = _load(folder / "study.json")
            repeated = _load(folder / "reproduced.json")
            if (result.get("arm") != arm or result.get("stage") != stage or result.get("design") != design
                    or designs.get(arm) != design or study.get("design") != design
                    or result.get("study_sha256") != _digest(study) or _digest(repeated) != _digest(study)):
                raise ReplayError(f"Frozen designs or independently repeated results do not match in {relative}")
            paths.extend(f"{relative}/{name}" for name in ARM_FILES)
            if type(result.get("has_replicate")) is not bool:
                raise ReplayError(f"Missing sensitivity-replay status in {relative}")
            has_replicate = (folder / "replicate.json").is_file()
            if has_replicate != result["has_replicate"]:
                raise ReplayError(f"Sensitivity-replay receipt is inconsistent in {relative}")
            _audit_exchange(folder, result, design, study)
            if has_replicate:
                paths.append(f"{relative}/replicate.json")
            if arm != "fixed":
                paths.append(f"{relative}/usage.json")
    return {name: _hash_file(run_dir / name) for name in paths}, {
        "development": None,
        "transfer": memory.sha256,
    }


def _build_manifest(run_dir, root, capture):
    inputs = capture_inputs(run_dir, root=root)
    if capture is not None and capture != inputs:
        raise ReplayError("Experiment inputs changed after their pre-dispatch fingerprint")
    files, stage_snapshots = _sealed_records(run_dir)
    charges = accounting(run_dir)
    amount = _load(run_dir / "completion.json").get("new_estimated_usd")
    if not _matches_usd(amount, charges["historical"]["actual_nanodollars"]):
        raise ReplayError("Saved completion cost differs from the API attempt receipts")
    return {
        "schema_version": SCHEMA_VERSION,
        "use": "offline_completed_replay_only",
        "input_capture": "pre_dispatch" if capture is not None else "at_seal_time",
        "inputs": inputs,
        "stage_experience_snapshot_sha256": stage_snapshots,
        "receipts_sha256": files,
        "accounting": charges,
    }


def _write_new_manifest(path, value):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, prefix=".replay-", delete=False) as file:
        temp = Path(file.name)
        try:
            json.dump(value, file, sort_keys=True, allow_nan=False, indent=2)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
            # Link the completed file atomically without replacing a previous seal.
            os.link(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def seal_run(run_dir, *, captured_inputs=None, root=ROOT):
    """Create an immutable-by-workflow fingerprint for a completed result."""
    run_dir = Path(run_dir)
    path = run_dir / MANIFEST_NAME
    if path.exists():
        return verify_run(run_dir, root=root)
    manifest = _build_manifest(run_dir, root, captured_inputs)
    try:
        _write_new_manifest(path, manifest)
    except FileExistsError:
        return verify_run(run_dir, root=root)
    return {**manifest, "manifest_sha256": _hash_file(path)}


def verify_run(run_dir, *, expected_manifest_sha256=None, root=ROOT):
    """Verify immutable receipts and dependency hashes or fail without dispatch."""
    run_dir = Path(run_dir)
    path = run_dir / MANIFEST_NAME
    manifest_sha256 = _hash_file(path)
    if expected_manifest_sha256 is not None and manifest_sha256 != expected_manifest_sha256:
        raise ReplayError("Replay seal differs from the separately retained manifest digest")
    saved = _load(path)
    if saved.get("schema_version") != SCHEMA_VERSION or saved.get("input_capture") not in (
        "pre_dispatch", "at_seal_time"
    ):
        raise ReplayError("Unsupported replay seal")
    current = capture_inputs(run_dir, root=root)
    if saved.get("inputs") != current:
        previous = saved.get("inputs", {}).get("dependencies", {})
        changed = sorted(name for name, digest in current["dependencies"].items() if previous.get(name) != digest)
        detail = ", ".join(changed) or "protocol or model settings"
        raise ReplayError(f"Replay dependencies changed ({detail})")
    captured_before_dispatch = saved["input_capture"] == "pre_dispatch"
    expected = _build_manifest(run_dir, root, current if captured_before_dispatch else None)
    if saved != expected:
        changed = sorted(
            name for name, digest in expected["receipts_sha256"].items()
            if saved.get("receipts_sha256", {}).get(name) != digest
        )
        detail = ", ".join(changed) or "receipt inventory, accounting, or experience snapshot"
        raise ReplayError(f"Completed replay differs from its seal ({detail})")
    return {**expected, "manifest_sha256": manifest_sha256}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("seal", "verify", "accounting"))
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--expected-manifest-sha256")
    args = parser.parse_args()
    try:
        if args.action == "seal":
            result = seal_run(args.run_dir)
        elif args.action == "verify":
            result = verify_run(args.run_dir, expected_manifest_sha256=args.expected_manifest_sha256)
        else:
            result = accounting(args.run_dir)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
