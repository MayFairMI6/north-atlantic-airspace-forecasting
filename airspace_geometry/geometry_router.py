"""SUBSTANTIVE. Route independent visual judgments and verify them against issue-time geometry."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
from math import isfinite
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from typing import Literal

from PIL import Image, ImageChops
from pydantic import BaseModel, ConfigDict, ValidationError

from . import clearance_challenge as geometry
from . import visual_frames as frames
from . import visual_frames_render as renderer
from .transport import _write_ledger
from .visual_sdk import VisualAgentsSDK, VisualSDKError, VisualTurn


POLICY_ID = "atlantic-geometry-router-v1"
# The routing threshold is measured on the registered raster. Checking its dimensions prevents
# a resized display from silently changing which cases receive a second reading.
NATIVE_SIZE_PX = (1716, 1161)
MAX_OUTPUT_TOKENS = 2048
ISSUE_MAP_REGION_COUNT = 1
CAMERA_EXTENT_COORDINATE_COUNT = 4  # Left, right, bottom and top in projected kilometres.
OPAQUE_ALPHA_EXTREMA = (255, 255)  # Minimum and maximum 8-bit PNG alpha.
HTTP_NOT_FOUND = 404
EXPECTED_PROVIDER_CALL_COUNT = 1
INSTRUCTIONS = (
    "Read a single issue-time North Atlantic forecast map. The ellipse bounds a forecast region. "
    "The vertical dashed meridian separates the labeled sectors. Use intersects if the closed "
    "region touches or spans the meridian, separate if you can see a gap, or uncertain if the "
    "visual evidence is insufficient. Classify only the forecast region shown."
)
PROMPT = "Using only this issue-time image, does its forecast region intersect the vertical boundary meridian?"


class VisualJudgment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    judgment: Literal["intersects", "separate", "uncertain"]


@dataclass(frozen=True)
class IssueEvidence:
    metadata: dict
    png: bytes


def route_decision(
    *,
    signed_clearance_km: float,
    pixels_per_km: float,
    luna_intersects: bool | None,
    astra_intersects: bool | None = None,
) -> dict:
    """Apply the issue-time routing policy without reading files or invoking models."""
    if type(signed_clearance_km) not in (int, float) or not isfinite(signed_clearance_km):
        raise ValueError("Signed clearance must be finite")
    if type(pixels_per_km) not in (int, float) or not isfinite(pixels_per_km) or pixels_per_km <= 0:
        raise ValueError("The native horizontal pixel scale must be finite and positive")
    if any(item is not None and type(item) is not bool for item in (luna_intersects, astra_intersects)):
        raise ValueError("A visual judgment must be a boolean or None")

    # The ellipse and the meridian have visible stroke width. The registered
    # threshold includes half their combined stroke widths and one raster pixel.
    geometry_intersects = signed_clearance_km <= 0
    clearance_px = signed_clearance_km * pixels_per_km
    if not isfinite(clearance_px):
        raise ValueError("Clearance in native pixels must be finite")
    ambiguous = abs(clearance_px) <= geometry.AMBIGUOUS_PX
    reasons = []
    if ambiguous:
        reasons.append("pixel_ambiguity")
    if luna_intersects is not None and luna_intersects != geometry_intersects:
        reasons.append("luna_disagrees_with_geometry")
    escalate = bool(reasons)

    if not escalate and astra_intersects is not None:
        raise ValueError("An Astra judgment requires escalation")

    if escalate:
        confirmed = astra_intersects == geometry_intersects
        visual_status = "confirmed_astra" if confirmed else "abstained"
        abstention = ("astra_unavailable_or_uncertain" if astra_intersects is None
                      else "astra_disagrees_with_geometry")
    else:
        confirmed = luna_intersects == geometry_intersects
        visual_status = "confirmed_luna" if confirmed else "abstained"
        abstention = "luna_unavailable_or_uncertain"
    return {
        "geometry_intersects": geometry_intersects,
        "verified_intersects": geometry_intersects,
        "signed_clearance_km": signed_clearance_km,
        "clearance_px": clearance_px,
        "ambiguous": ambiguous,
        "escalate": escalate,
        "escalation_reasons": reasons,
        "visual_status": visual_status,
        "visual_intersects": geometry_intersects if confirmed else None,
        "visual_abstention_reason": None if confirmed else abstention,
    }


def _digest(value: bytes) -> str:
    return sha256(value).hexdigest()


def _json_bytes(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def _number(value) -> bool:
    return type(value) in (int, float) and isfinite(value)


def _issue_view(case: dict) -> dict:
    """Allow only a canonical issue view with a visible meridian and complete single region."""
    issue, target = case["issue_s"], case["target_s"]
    if type(issue) is not int or type(target) is not int or not 0 <= issue < target:
        raise ValueError("The case requires nonnegative elapsed seconds and a target after issue")
    clocks = [frame["clock_s"] for frame in case["frames"]]
    ids = [frame["frame_id"] for frame in case["frames"]]
    if (not clocks or any(type(clock) is not int for clock in clocks)
            or clocks != sorted(set(clocks)) or clocks[0] < 0 or clocks[-1] != issue
            or len(ids) != len(set(ids)) or any(not isinstance(frame_id, str) or not frame_id for frame_id in ids)):
        raise ValueError("Frame IDs and clocks must be unique and ordered through issue time")
    if len(case["regions"]) != ISSUE_MAP_REGION_COUNT:
        raise ValueError("The issue map requires exactly one forecast region")

    current = case["frames"][-1]
    region, = case["regions"]
    camera, meridian = case["camera_km"], case["boundary_east_km"]
    if len(camera) != CAMERA_EXTENT_COORDINATE_COUNT or not all(_number(value) for value in [*camera, meridian]):
        raise ValueError("The boundary and camera coordinates must be finite projected kilometres")
    left, right, bottom, top = camera
    if not left < meridian < right or not bottom < top:
        raise ValueError("The meridian must be visible inside an ordered camera extent")

    x, y, east, north = (region[name] for name in ("center_east_km", "center_north_km", "east_radius_km", "radius_km"))
    if (not all(_number(value) for value in (x, y, east, north)) or min(east, north) <= 0
            or not (left < x - east < x + east < right and bottom < y - north < y + north < top)):
        raise ValueError("The case requires a positive, completely visible forecast ellipse")

    aircraft_ids = [plane["aircraft_id"] for plane in current["aircraft"]]
    if (len(aircraft_ids) != len(set(aircraft_ids)) or region["aircraft_id"] not in aircraft_ids
            or any(not _number(plane[key]) for plane in current["aircraft"] for key in ("east_km", "north_km"))
            or any(not (left < plane["east_km"] < right and bottom < plane["north_km"] < top)
                   for plane in current["aircraft"])):
        raise ValueError("Issue-time reports must be visible and identify the forecast aircraft")
    return frames.visible_frame(case, ids[-1])


def load_issue_evidence(
    case_json: Path,
    image: Path,
    *,
    case_id: str | None = None,
    manifest: Path | None = None,
) -> IssueEvidence:
    """Bind a PNG to a canonical issue-time record before any model sees it."""
    case_bytes = case_json.read_bytes()
    source_sha = _digest(case_bytes)
    source = json.loads(case_bytes)
    case = source if case_id is None else source[case_id]
    if case_id is not None and case["case_id"] != case_id:
        raise ValueError("The selected case key and case ID differ")
    view = _issue_view(case)
    png = image.read_bytes()
    source_png_sha = _digest(png)
    renderer_sha = _digest(Path(renderer.__file__).read_bytes())
    if renderer_sha != geometry.APPROVED_RENDERER_SHA256:
        raise ValueError("The renderer differs from the source of the native pixel scale")

    with Image.open(BytesIO(png)) as picture:
        if picture.format != "PNG" or getattr(picture, "is_animated", False) or picture.size != NATIVE_SIZE_PX:
            raise ValueError(f"The evidence must be a native {NATIVE_SIZE_PX[0]} × {NATIVE_SIZE_PX[1]} still PNG")
        if manifest is not None:
            manifest_bytes = manifest.read_bytes()
            declared = json.loads(manifest_bytes)
            archive_frame = f"frames/{view['frame_id']}.png"
            if (declared["renderer_sha256"] != renderer_sha or declared["case_sha256"] != source_sha
                    or declared["image_sha256"].get(archive_frame) != source_png_sha):
                raise ValueError("The frozen manifest does not bind this case file and issue image")
            picture.verify()
            binding = {"method": "frozen_manifest", "manifest_sha256": _digest(manifest_bytes)}
        else:
            # Compare pixels with an issue-only render. This lets new case files
            # use the route and rejects mismatched images or future overlays.
            with TemporaryDirectory(prefix="geometry-check-") as temporary:
                expected_png = Path(temporary) / "issue.png"
                renderer.render_frame(case, view["frame_id"], expected_png)
                with Image.open(expected_png) as expected:
                    different = ImageChops.difference(picture.convert("RGB"), expected.convert("RGB")).getbbox()
                    alpha = picture.convert("RGBA").getchannel("A")
                    if different or alpha.getextrema() != OPAQUE_ALPHA_EXTREMA:
                        raise ValueError("The PNG differs from the canonical issue-only render")
                # The canonical bytes also exclude arbitrary ancillary text or
                # other nonvisual metadata in the supplied copy of the PNG.
                png = expected_png.read_bytes()
            binding = {"method": "matched_canonical_issue_render"}

    region, = view["regions"]
    return IssueEvidence({
        "issue_case": view,
        "issue_case_sha256": _digest(_json_bytes(view)),
        "case_source_sha256": source_sha,
        "image_sha256": _digest(png),
        "source_image_sha256": source_png_sha,
        "image_dimensions_px": list(NATIVE_SIZE_PX),
        "image_binding": binding,
        "renderer_sha256": renderer_sha,
        "pixels_per_km": geometry.horizontal_scale(view["camera_km"]),
        "signed_clearance_km": geometry.signed_clearance(region, view["boundary_east_km"]),
    }, png)


class _CacheOnlySDK(VisualAgentsSDK):
    @staticmethod
    def _credential_present():
        return False


def _stage(family, image, evidence, sdk, *, cache_only):
    model, effort = geometry.MODELS[family]
    subject = {
        "issue_case_sha256": evidence["issue_case_sha256"], "image_sha256": evidence["image_sha256"],
        "model": model, "effort": effort, "instructions": INSTRUCTIONS, "prompt": PROMPT,
        "max_output_tokens": MAX_OUTPUT_TOKENS, "schema": VisualJudgment.model_json_schema(),
    }
    request_id = f"{POLICY_ID}:{family}:{_digest(_json_bytes(subject))}"
    turn = VisualTurn(request_id=request_id, agent_name=f"{family.title()} issue-map reader",
                      instructions=INSTRUCTIONS, prompt=PROMPT, output_type=VisualJudgment,
                      model=model, reasoning_effort=effort, max_output_tokens=MAX_OUTPUT_TOKENS,
                      image_paths=(image,), image_detail="high")
    path = sdk.receipt_dir / f"{_digest(request_id.encode())}.json"
    result = {
        "status": "abstained", "reason": None, "judgment": None, "intersects": None,
        "requested_model": model, "reasoning_effort": effort, "request_id": request_id, "cache_hit": None,
        "sdk_receipt_sha256": None, "sdk_receipt": None,
    }
    try:
        receipt = sdk.run(turn)
    except VisualSDKError as error:
        # Report stable categories. Do not serialize exception text or headers.
        missing_key = str(error) == "OPENAI_API_KEY is unavailable in this process."
        reason = "cache_miss" if cache_only and missing_key else "credential_unavailable" if missing_key else "sdk_error"
        return {**result, "reason": reason}

    result.update(cache_hit=receipt.get("cache_hit"), sdk_receipt=receipt,
                  sdk_receipt_sha256=_digest(path.read_bytes()) if path.is_file() else None)
    calls = receipt.get("provider_calls") or []
    if receipt.get("status") != "completed":
        unavailable = any(call.get("error_code") in {"model_not_found", "invalid_model"}
                          or call.get("http_status") == HTTP_NOT_FOUND for call in calls)
        return {**result, "reason": "model_unavailable" if unavailable else "response_unavailable"}
    if len(calls) != EXPECTED_PROVIDER_CALL_COUNT or calls[0].get("status") != "completed":
        return {**result, "reason": "response_unverified"}
    provider_model = calls[0].get("model")
    if not isinstance(provider_model, str) or not re.fullmatch(re.escape(model) + r"(?:-\d{4}-\d{2}-\d{2})?", provider_model):
        return {**result, "reason": "provider_model_unverified"}

    try:
        judgment = VisualJudgment.model_validate(receipt.get("output"), strict=True).judgment
    except ValidationError:
        return {**result, "reason": "response_invalid"}
    if judgment == "uncertain":
        return {**result, "reason": "model_uncertain", "judgment": judgment}
    return {**result, "status": "completed", "judgment": judgment, "intersects": judgment == "intersects"}


def _provider_usage(stages):
    receipts = [stage["sdk_receipt"] for stage in stages if stage.get("sdk_receipt") is not None]

    def summarize(items):
        calls = [call for item in items for call in item["provider_calls"]]
        costs = [call.get("estimated_cost_usd") for call in calls]
        total = sum((Decimal(str(cost)) for cost in costs if cost is not None), Decimal(0))
        return {
            "provider_calls": len(calls),
            "priced_calls": sum(cost is not None for cost in costs),
            "known_estimated_cost_usd": float(total),
            "estimated_cost_usd": None if None in costs else float(total),
        }

    return {"all_receipts": summarize(receipts),
            "this_invocation": summarize(receipt for receipt in receipts if not receipt["cache_hit"])}


def run_route(evidence: IssueEvidence, sdk: VisualAgentsSDK, *, cache_only: bool = False) -> dict:
    metadata = evidence.metadata
    if _digest(evidence.png) != metadata["image_sha256"]:
        raise ValueError("The issue image differs from the validated evidence")
    if cache_only and not isinstance(sdk, _CacheOnlySDK):
        sdk = _CacheOnlySDK(sdk.receipt_dir)
    policy_inputs = {
        "signed_clearance_km": metadata["signed_clearance_km"],
        "pixels_per_km": metadata["pixels_per_km"],
    }
    # Take one validated snapshot for both stages. The SDK reads and hashes
    # these bytes independently and uses its durable cache for each turn.
    with TemporaryDirectory(prefix="geometry-route-") as temporary:
        image = Path(temporary) / "issue.png"
        image.write_bytes(evidence.png)
        luna = _stage("luna", image, metadata, sdk, cache_only=cache_only)
        preliminary = route_decision(**policy_inputs, luna_intersects=luna["intersects"])
        astra = (
            _stage("astra", image, metadata, sdk, cache_only=cache_only)
            if preliminary["escalate"] else {"status": "not_requested", "intersects": None}
        )
    return {
        "policy": {
            "id": POLICY_ID,
            "ambiguity_threshold_native_px": geometry.AMBIGUOUS_PX,
            "escalation_conditions": ["pixel_ambiguity", "luna_disagrees_with_geometry"],
            "signed_clearance_formula": "abs(center_east_km - boundary_east_km) - east_radius_km",
            "vision_evidence": "identical single issue-time PNG for each requested reader",
            "readers": {family: {"model": model, "reasoning_effort": effort}
                        for family, (model, effort) in geometry.MODELS.items()},
            "final_authority": "canonical_issue_time_geometry",
        },
        "evidence": metadata,
        "luna": luna,
        "astra": astra,
        "final": route_decision(**policy_inputs, luna_intersects=luna["intersects"],
                                astra_intersects=astra["intersects"]),
        "provider_usage": _provider_usage((luna, astra)),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-json", required=True, type=Path)
    parser.add_argument("--case-id", help="key in a JSON case bank")
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--manifest", type=Path, help="optional frozen challenge protocol with case/image hashes")
    parser.add_argument("--cache-dir", required=True, type=Path, help="directory for durable SDK receipts")
    parser.add_argument("--cache-only", action="store_true", help="read matching receipts without provider dispatch")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    inputs = [path.resolve() for path in (args.case_json, args.image, args.manifest) if path is not None]
    output = args.output.resolve()
    if output in inputs or output.is_relative_to(args.cache_dir.resolve()):
        parser.error("The audit output must be separate from the evidence files and SDK cache")
    try:
        evidence = load_issue_evidence(args.case_json, args.image, case_id=args.case_id, manifest=args.manifest)
    except (KeyError, TypeError, ValueError, OSError) as error:
        parser.error(f"Invalid issue evidence ({type(error).__name__}): {error}")
    sdk_class = _CacheOnlySDK if args.cache_only else VisualAgentsSDK
    result = run_route(evidence, sdk_class(args.cache_dir), cache_only=args.cache_only)
    output.parent.mkdir(parents=True, exist_ok=True)
    _write_ledger(output, result)
    print(json.dumps({"output": str(output), "final": result["final"], "provider_usage": result["provider_usage"]}))


if __name__ == "__main__":
    main()
