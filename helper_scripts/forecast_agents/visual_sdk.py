"""PROCEDURAL: Run and account for the visual study's OpenAI Agents SDK turns."""

from __future__ import annotations

import asyncio
import base64
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
import hashlib
from importlib.metadata import version
import io
import json
import math
import os
from pathlib import Path
import re
import time
from typing import Literal
from uuid import uuid4

from agents import Agent, AgentOutputSchema, ModelSettings, RunConfig, Runner
from agents.models.openai_responses import OpenAIResponsesModel
from agents.retry import ModelRetrySettings
import httpx2
from jsonschema import Draft202012Validator
from openai import AsyncOpenAI
from openai.types.shared import Reasoning
from PIL import Image
from pydantic import BaseModel, ConfigDict

from .transport import _clean, _write_ledger



# Frozen SDK request and pricing bounds used by the published study.
MAX_INPUT_IMAGES = 1500
MAX_REQUEST_BYTES = 512_000_000
LONG_CONTEXT_THRESHOLD_TOKENS = 272_000
LONG_CONTEXT_INPUT_MULTIPLIER = 2
LONG_CONTEXT_OUTPUT_NUMERATOR = 3
LONG_CONTEXT_OUTPUT_DENOMINATOR = 2
DEFAULT_TIMEOUT_SECONDS = 300
NANODOLLARS_PER_USD = 1_000_000_000

_API_BASE = "https://api.openai.com/v1"
_PRICING_URL = "https://developers.openai.com/api/docs/pricing?latest-pricing=standard&latest-pricing-expanded=true"
# Short-context Standard prices in nanodollars per token. Each tuple orders
# regular input, cached input, 30-minute write, 12-hour write, and output.
_PRICES = {
    "gpt-6-luna": (100, 10, 125, 250, 500),
    "gpt-6-sol": (2000, 200, 2500, 5000, 10000),
    "gpt-6-astra": (10000, 1000, 12500, 25000, 50000),
    "gpt-6.1-terra": (1000, 50, 1250, 2500, 5000),
    "gpt-6.1-sol": (2000, 100, 2500, 5000, 10000),
    "gpt-6.2-astra": (8000, 400, 10000, 20000, 40000),
    "gpt-6.2-sol": (2000, 100, 2500, 5000, 10000),
}
_PRICING_DATE = "2026-12-04"
_IMAGE_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg", "GIF": "image/gif", "WEBP": "image/webp"}
_ROLE = ContextVar("visual_study_role")
_ID_PATTERN = re.compile(r"[A-Za-z0-9_.:/-]{1,250}\Z")
_SAFE_PROVIDER_VALUE = re.compile(r"[A-Za-z0-9_.:-]{1,160}\Z")
_DATA_URL = re.compile(r"data:[^;\s]+;base64,[A-Za-z0-9+/=]+", re.IGNORECASE)
_USAGE_FIELDS = ("input_tokens", "output_tokens", "total_tokens", "cached_input_tokens",
                 "cache_write_tokens", "reasoning_tokens", "image_input_tokens")


class VisualSDKError(RuntimeError):
    """A visual-study request cannot be executed with its declared controls."""


@dataclass(frozen=True)
class VisualAdvisor:
    agent_name: str
    tool_name: str
    tool_description: str
    instructions: str
    output_type: type[BaseModel]
    model: str
    reasoning_effort: str
    max_output_tokens: int
    prompt: str
    image_paths: tuple[Path, ...] | None = None
    fixed_question: str | None = None


@dataclass(frozen=True)
class VisualTurn:
    request_id: str
    agent_name: str
    instructions: str
    prompt: str
    output_type: type[BaseModel]
    model: str
    reasoning_effort: str
    max_output_tokens: int
    image_paths: tuple[Path, ...] = ()
    image_detail: Literal["low", "high", "original", "auto"] = "high"
    advisor: VisualAdvisor | None = None
    advisor_choice: Literal["auto", "required"] = "auto"


class _ConsultArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    question: str
    provisional_first: str
    provisional_second: str


@dataclass(frozen=True)
class _Image:
    item: dict
    metadata: dict


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"), sort_keys=True)


def _sha(value):
    return hashlib.sha256(value.encode("utf-8") if isinstance(value, str) else value).hexdigest()


def _now():
    return datetime.now(timezone.utc).isoformat()


def _printable_metadata(value):
    return value if isinstance(value, str) and _SAFE_PROVIDER_VALUE.fullmatch(value) else None


def _sanitize(value):
    # No transport payload, underlying exception message, or API response headers are saved.
    # Redaction also covers generated text that happens to echo an inline data URI or token.
    if isinstance(value, dict):
        return {_DATA_URL.sub("[redacted]", key): _sanitize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_sanitize(item) for item in value]
    if isinstance(value, str):
        return _DATA_URL.sub("[redacted]", _clean(value, ()))
    return value


def _images(paths, detail):
    if len(paths) > MAX_INPUT_IMAGES:
        raise VisualSDKError("The image count exceeds the Responses API request limit.")
    if sum(Path(path).stat().st_size for path in paths) * 4 / 3 >= MAX_REQUEST_BYTES:
        raise VisualSDKError("The encoded images exceed the Responses API request limit.")
    prepared = []
    for position, path in enumerate(paths, start=1):
        content = Path(path).read_bytes()
        try:
            with Image.open(io.BytesIO(content)) as picture:
                mime = _IMAGE_TYPES.get(picture.format)
                if mime is None or getattr(picture, "is_animated", False):
                    raise VisualSDKError("Each submitted frame must be a static PNG, JPEG, GIF, or WebP.")
                width, height = picture.size
                picture.verify()
        except (OSError, SyntaxError, Image.DecompressionBombError):
            raise VisualSDKError("A submitted frame is unreadable or invalid.") from None
        url = f"data:{mime};base64,{base64.b64encode(content).decode('ascii')}"
        prepared.append(_Image(
            {"type": "input_image", "image_url": url, "detail": detail},
            {"position": position, "sha256": _sha(content), "bytes": len(content), "mime_type": mime,
             "width_px": width, "height_px": height, "detail": detail},
        ))
    return tuple(prepared)


def _message(prompt, images):
    return [{"role": "user", "content": [{"type": "input_text", "text": prompt},
                                         *(image.item for image in images)]}]


def _output_schema(spec):
    if not isinstance(spec.output_type, type) or not issubclass(spec.output_type, BaseModel):
        raise VisualSDKError("Structured study responses require a Pydantic model class.")
    return AgentOutputSchema(spec.output_type, strict_json_schema=True)


def _request_metadata(spec, images):
    if (not isinstance(spec.agent_name, str) or not spec.agent_name.strip()
            or not isinstance(spec.instructions, str) or not spec.instructions.strip()
            or not isinstance(spec.prompt, str) or not spec.prompt.strip()):
        raise VisualSDKError("Each study role requires a name, instructions, and a prompt.")
    if (not isinstance(spec.model, str) or not _SAFE_PROVIDER_VALUE.fullmatch(spec.model)
            or spec.reasoning_effort not in {"none", "minimal", "low", "medium", "high", "xhigh", "max"}
            or type(spec.max_output_tokens) is not int or spec.max_output_tokens <= 0):
        raise VisualSDKError("Set an explicit model, reasoning effort, and positive output limit.")
    return {
        "agent_name": spec.agent_name,
        "model": spec.model,
        "reasoning_effort": spec.reasoning_effort,
        "max_output_tokens": spec.max_output_tokens,
        "prompt_sha256": _sha(spec.prompt),
        "instructions_sha256": _sha(spec.instructions),
        "output_schema_sha256": _sha(_json(_output_schema(spec).json_schema())),
        "images": [image.metadata for image in images],
    }


def _price(model, tier, usage):
    if not isinstance(usage, dict):
        return None, None
    input_details = usage.get("input_tokens_details") or {}
    output_details = usage.get("output_tokens_details") or {}
    if not isinstance(input_details, dict) or not isinstance(output_details, dict):
        return None, None
    counts = {
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "total_tokens": usage.get("total_tokens"),
        "cached_input_tokens": input_details.get("cached_tokens"),
        "cache_write_tokens": input_details.get("cache_write_tokens"),
        "reasoning_tokens": output_details.get("reasoning_tokens"),
        "image_input_tokens": input_details.get("image_tokens", input_details.get("image_input_tokens")),
    }
    writes_by_duration = input_details.get("cache_write_tokens_details") or {}
    if not isinstance(writes_by_duration, dict):
        return None, None
    base_names = sorted(_PRICES, key=len, reverse=True)
    base = next((name for name in base_names if model == name or
                 (model and re.fullmatch(re.escape(name) + r"-\d{4}-\d{2}-\d{2}", model))), None)
    if any(value is not None and (type(value) is not int or value < 0) for value in counts.values()):
        return None, None
    inputs, outputs, total = (counts[name] for name in ("input_tokens", "output_tokens", "total_tokens"))
    if (base is None or inputs is None or outputs is None or tier not in {"default", "standard", None}
            or (total is not None and total != inputs + outputs)
            or (counts["reasoning_tokens"] or 0) > outputs
            or (counts["image_input_tokens"] or 0) > inputs):
        return counts, None
    # Only the optional provider billing breakdowns are defaulted for pricing.
    # The receipt preserves absence in the actual counts above.
    cached = counts["cached_input_tokens"] or 0
    writes = counts["cache_write_tokens"] or 0
    long_write = writes_by_duration.get("ttl_12h_tokens", 0)
    if type(long_write) is not int or not 0 <= long_write <= writes:
        return counts, None
    short_write = writes_by_duration.get("ttl_30m_tokens", writes - long_write)
    if (type(short_write) is not int or not 0 <= short_write <= writes
            or short_write + long_write != writes or cached + writes > inputs):
        return counts, None
    normal_rate, cache_rate, short_rate, long_rate, output_rate = _PRICES[base]
    input_cost = ((inputs - cached - writes) * normal_rate + cached * cache_rate
                  + short_write * short_rate + long_write * long_rate)
    output_cost = outputs * output_rate
    if inputs > LONG_CONTEXT_THRESHOLD_TOKENS:
        input_cost *= LONG_CONTEXT_INPUT_MULTIPLIER
        output_cost = output_cost * LONG_CONTEXT_OUTPUT_NUMERATOR // LONG_CONTEXT_OUTPUT_DENOMINATOR
    return counts, input_cost + output_cost


def _reject_nonfinite(value):
    if isinstance(value, dict):
        for item in value.values():
            _reject_nonfinite(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _reject_nonfinite(item)
    elif isinstance(value, float) and not math.isfinite(value):
        raise VisualSDKError("The study response contains a nonfinite number.")


def _final_output(result, output_type):
    # The provider uses this same strict schema. Check the original JSON too,
    # since a permissive Pydantic type can discard unknown keys while parsing.
    messages = [item for item in result.raw_responses[-1].output if item.type == "message"]
    parts = [item.text for item in messages[-1].content if item.type == "output_text"] if messages else []
    if not parts:
        raise VisualSDKError("The provider did not return a structured response.")
    raw_value = json.loads("".join(parts))
    Draft202012Validator(AgentOutputSchema(output_type).json_schema()).validate(raw_value)
    _reject_nonfinite(raw_value)
    parsed = output_type.model_validate(result.final_output, strict=True)
    value = parsed.model_dump(mode="json", warnings="error")
    # Reject nonfinite values introduced by any output model transformation.
    _reject_nonfinite(parsed.model_dump(mode="python"))
    if not isinstance(value, dict):
        raise VisualSDKError("The study response must be a structured object.")
    return _sanitize(value)


class _RoleModel(OpenAIResponsesModel):
    """Keep provider attempts attributable even when roles use the same model."""

    def __init__(self, role, model, client):
        super().__init__(model=model, openai_client=client)
        self.role = role

    async def get_response(self, *args, **kwargs):
        token = _ROLE.set(self.role)
        try:
            return await super().get_response(*args, **kwargs)
        finally:
            _ROLE.reset(token)


class _Receipt:
    def __init__(self, path, content):
        self.path = path
        self.content = content
        self.calls = content["provider_calls"]
        self.advice = content["advisor_calls"]

    def save(self):
        by_model = {}
        for call in self.calls:
            by_model.setdefault(call["model"] or call["requested_model"], []).append(call)
        usage = self.summarize(self.calls)
        usage["by_model"] = {model: self.summarize(calls) for model, calls in by_model.items()}
        self.content.update(usage=usage, known_estimated_cost_usd=usage["known_estimated_cost_usd"],
                            estimated_cost_usd=usage["estimated_cost_usd"])
        _write_ledger(self.path, _sanitize(_clean(self.content, ())))

    @staticmethod
    def summarize(calls):
        known_cost = sum(item.get("cost_nanodollars") or 0 for item in calls) / NANODOLLARS_PER_USD
        priced = sum(item["estimated_cost_usd"] is not None for item in calls)
        counts = {}
        for field in _USAGE_FIELDS:
            values = [(item["token_counts"] or {}).get(field) for item in calls]
            counts[field] = None if None in values else sum(values)
        return {"calls": len(calls), "priced_calls": priced, "unpriced_calls": len(calls) - priced,
                **counts, "known_estimated_cost_usd": known_cost,
                "estimated_cost_usd": known_cost if priced == len(calls) else None}

    def replay(self):
        replay = dict(self.content, cache_hit=True)
        if replay["status"] == "pending":
            replay.update(status="unresolved", reason="dispatch_interrupted")
        return replay

    def output(self):
        return json.loads(self.path.read_text(encoding="utf-8"))


class VisualAgentsSDK:
    """A standalone SDK turn with optional one-shot consultation and durable receipts.

    The cache keys the experiment's request ID to one immutable input. Stale
    pending requests are reported as unresolved and never resubmitted, since
    the local process cannot establish whether OpenAI completed its request.
    """

    def __init__(self, receipt_dir: Path, *, timeout_s: float = DEFAULT_TIMEOUT_SECONDS):
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise VisualSDKError("Choose a positive API timeout.")
        self.receipt_dir = Path(receipt_dir)
        self.timeout_s = timeout_s

    def run(self, turn: VisualTurn) -> dict:
        if not isinstance(turn.request_id, str) or not _ID_PATTERN.fullmatch(turn.request_id):
            raise VisualSDKError("Use a stable study request ID with letters, digits, and simple separators.")
        if turn.image_detail not in {"low", "high", "original", "auto"}:
            raise VisualSDKError("Invalid Responses API image detail.")
        if turn.advisor_choice not in {"auto", "required"} or (turn.advisor is None and turn.advisor_choice == "required"):
            raise VisualSDKError("A required consultation needs an advisor configuration.")
        frames = _images(turn.image_paths, turn.image_detail)
        advisor = turn.advisor
        advisor_frames = ()
        specs = {"executor": (turn, frames)}
        metadata = _request_metadata(turn, frames)
        if advisor is not None:
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", advisor.tool_name):
                raise VisualSDKError("The advisor tool name is invalid.")
            advisor_frames = (frames if advisor.image_paths is None
                              else _images(advisor.image_paths, turn.image_detail))
            specs["advisor"] = (advisor, advisor_frames)
            metadata["advisor"] = {
                **_request_metadata(advisor, advisor_frames),
                "choice": turn.advisor_choice,
                "tool_name": advisor.tool_name,
                "tool_description_sha256": _sha(advisor.tool_description),
                "fixed_question_sha256": _sha(advisor.fixed_question) if advisor.fixed_question is not None else None,
            }
        runtime = {name: version(name) for name in ("openai-agents", "openai", "pydantic")}
        fingerprint = _sha(_json({"request": metadata, "runtime": runtime, "version": 1}))
        self.receipt_dir.mkdir(parents=True, exist_ok=True)
        key = _sha(turn.request_id)
        path = self.receipt_dir / f"{key}.json"
        lock_fd = os.open(self.receipt_dir / f"{key}.lock", os.O_CREAT | os.O_RDWR, 0o600)
        with os.fdopen(lock_fd, "r+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if path.exists():
                record = json.loads(path.read_text(encoding="utf-8"))
                if record.get("request_sha256") != fingerprint:
                    raise VisualSDKError("This request ID already belongs to different evidence or settings.")
                return _Receipt(path, record).replay()
            if not self._credential_present():
                raise VisualSDKError("OPENAI_API_KEY is unavailable in this process.")
            receipt = _Receipt(path, {
                "version": 1,
                "request_id": turn.request_id,
                "request_sha256": fingerprint,
                "request": metadata,
                "runtime": runtime,
                "pricing_source": _PRICING_URL,
                "pricing_verified_on": _PRICING_DATE,
                "endpoint": f"{_API_BASE}/responses",
                "service_tier": "default",
                "status": "pending",
                "started_at": _now(),
                "provider_calls": [],
                "advisor_calls": [],
                "output": None,
                "executor_output": None,
                "cache_hit": False,
            })
            receipt.save()
            asyncio.run(self._run_sdk(turn, specs, receipt))
            return receipt.output()

    @staticmethod
    def _credential_present():
        return bool(os.environ.get("OPENAI_API_KEY"))

    def _http_client(self, **kwargs):
        return httpx2.AsyncClient(**kwargs)

    async def _run_sdk(self, turn, specs, receipt):
        time_started = time.monotonic()
        attempts = {}

        async def on_request(request):
            if (request.method != "POST" or str(request.url) != f"{_API_BASE}/responses"
                    or len(request.content) >= MAX_REQUEST_BYTES):
                raise VisualSDKError("The SDK request does not match the visual study endpoint or size limit.")
            payload = json.loads(request.content)
            role = _ROLE.get()
            spec, allowed_images = specs[role]
            model_sequence = sum(item["role"] == role for item in receipt.calls) + 1
            one_shot = role == "advisor" or turn.advisor is None
            if model_sequence > (1 if one_shot else 2):
                raise VisualSDKError("Another model request would exceed this turn's study design.")
            if model_sequence == 2 and not receipt.advice:
                raise VisualSDKError("The executor cannot continue before an advisor invocation.")
            if (payload.get("store") is not False or payload.get("model") != spec.model
                    or payload.get("max_output_tokens") != spec.max_output_tokens
                    or (payload.get("reasoning") or {}).get("effort") != spec.reasoning_effort
                    or payload.get("service_tier") != "default" or payload.get("stream", False)
                    or payload.get("previous_response_id") or payload.get("conversation")):
                raise VisualSDKError("Outgoing Responses settings differ from the study request.")
            if not self._check_payload_images(payload.get("input"), allowed_images):
                raise VisualSDKError("Outgoing image evidence differs from the allowed frames.")
            expected_tool = role == "executor" and turn.advisor is not None and model_sequence == 1
            tool_names = [tool.get("name") for tool in payload.get("tools", [])]
            expected_tool_names = [turn.advisor.tool_name] if expected_tool else []
            if tool_names != expected_tool_names:
                raise VisualSDKError("Outgoing tool list differs from the study request.")
            if expected_tool and payload.get("tool_choice") != turn.advisor_choice:
                raise VisualSDKError("Outgoing advisor policy differs from the study request.")
            client_id = str(uuid4())
            request.headers["X-Client-Request-Id"] = client_id
            attempt = {
                "sequence": len(receipt.calls) + 1,
                "role": role,
                "status": "pending",
                "requested_model": spec.model,
                "model": None,
                "reasoning_effort": spec.reasoning_effort,
                "max_output_tokens": spec.max_output_tokens,
                "service_tier": "default",
                "wire_request_sha256": _sha(request.content),
                "input_images": [image.metadata for image in allowed_images],
                "image_count": len(allowed_images),
                "client_request_id": client_id,
                "started_at": _now(),
                "token_counts": None,
                "estimated_cost_usd": None,
                "elapsed_s": None,
            }
            attempts[id(request)] = (attempt, time.monotonic())
            receipt.calls.append(attempt)
            receipt.save()

        async def on_response(response):
            attempt, started = attempts[id(response.request)]
            await response.aread()
            try:
                result = response.json()
            except ValueError:
                result = {}
            if not isinstance(result, dict):
                result = {}
            model = _printable_metadata(result.get("model"))
            tier = _printable_metadata(result.get("service_tier")) or "default"
            usage, cost = _price(model or attempt["requested_model"], tier, result.get("usage"))
            status = _printable_metadata(result.get("status"))
            if response.is_error:
                status = "failed"
            attempt.update(
                status=status or "unresolved", model=model, service_tier=tier,
                http_status=response.status_code,
                openai_request_id=_printable_metadata(response.headers.get("x-request-id")),
                response_id=_printable_metadata(result.get("id")),
                token_counts=usage, cost_nanodollars=cost,
                estimated_cost_usd=cost / NANODOLLARS_PER_USD if cost is not None else None,
                elapsed_s=round(time.monotonic() - started, 4),
            )
            details = result.get("incomplete_details") or {}
            error = result.get("error") or {}
            attempt["reason"] = (_printable_metadata(details.get("reason"))
                                 if isinstance(details, dict) else None)
            attempt["error_code"] = _printable_metadata(error.get("code")) if isinstance(error, dict) else None
            receipt.save()

        client_config = {
            "timeout": self.timeout_s,
            "trust_env": False,
            "follow_redirects": False,
            "event_hooks": {"request": [on_request], "response": [on_response]},
        }
        try:
            async with AsyncOpenAI(base_url=_API_BASE, timeout=self.timeout_s, max_retries=0,
                                   http_client=self._http_client(**client_config)) as client:
                config = RunConfig(tracing_disabled=True, trace_include_sensitive_data=False)
                executor = self._agent("executor", turn, client, turn.advisor_choice if turn.advisor else None)
                if turn.advisor:
                    executor.tools = [self._advisor_tool(turn.advisor, specs["advisor"][1], receipt, client, config)]
                result = await Runner.run(executor, _message(turn.prompt, specs["executor"][1]),
                                          max_turns=2 if turn.advisor else 1, run_config=config)
                receipt.content["executor_output"] = _final_output(result, turn.output_type)
                if receipt.advice and receipt.advice[0]["status"] != "completed":
                    statuses = {call["status"] for call in receipt.calls if call["role"] == "advisor"}
                    status = "unresolved" if "pending" in statuses else "incomplete" if "incomplete" in statuses else "failed"
                    receipt.content.update(status=status, reason="advisor_output_unavailable")
                elif turn.advisor_choice == "required" and not receipt.advice:
                    receipt.content.update(status="failed", reason="required_advisor_not_called")
                else:
                    receipt.content.update(status="completed", output=receipt.content["executor_output"])
        except Exception as error:
            unresolved = any(call["status"] == "pending" for call in receipt.calls)
            incomplete = any(call["status"] == "incomplete" for call in receipt.calls)
            status = "unresolved" if unresolved else "incomplete" if incomplete else "failed"
            receipt.content.update(status=status, reason=type(error).__name__)
        finally:
            for attempt, started in attempts.values():
                if attempt["status"] == "pending":
                    attempt.update(status="unresolved", elapsed_s=round(time.monotonic() - started, 4))
            receipt.content["finished_at"] = _now()
            receipt.content["elapsed_s"] = round(time.monotonic() - time_started, 4)
            receipt.save()

    @staticmethod
    def _check_payload_images(items, allowed_images):
        if not isinstance(items, list):
            return False
        actual = []
        for message in items:
            if not isinstance(message, dict):
                return False
            for item in message.get("content") or []:
                if isinstance(item, dict) and item.get("type") == "input_image":
                    if message.get("role") != "user":
                        return False
                    actual.append(item)
        return len(actual) == len(allowed_images) and all(
            item.get("detail") == image.item["detail"] and item.get("image_url") == image.item["image_url"]
            and item.get("file_id") is None
            for item, image in zip(actual, allowed_images)
        )

    @staticmethod
    def _agent(role, spec, client, tool_choice=None):
        return Agent(
            name=spec.agent_name, instructions=spec.instructions, output_type=_output_schema(spec),
            model=_RoleModel(role, spec.model, client),
            model_settings=ModelSettings(
                reasoning=Reasoning(effort=spec.reasoning_effort), max_tokens=spec.max_output_tokens,
                store=False, truncation="disabled", parallel_tool_calls=False, tool_choice=tool_choice,
                response_include=["reasoning.encrypted_content"] if tool_choice else None,
                extra_args={"service_tier": "default"}, retry=ModelRetrySettings(max_retries=0),
                preserve_raw_usage=True,
            ),
        )

    def _advisor_tool(self, spec, images, receipt, client, config):
        advisor = self._agent("advisor", spec, client)

        def build_advisor_input(data):
            if spec.fixed_question is not None:
                evidence = f"{spec.prompt}\n\nStudy question\n{spec.fixed_question}"
            else:
                evidence = f"{spec.prompt}\n\nConsultation arguments\n{_json(data['params'])}"
            return _message(evidence, images)

        async def advisor_output(result):
            return _json(_final_output(result, spec.output_type))

        tool = advisor.as_tool(
            tool_name=spec.tool_name, tool_description=spec.tool_description,
            parameters=_ConsultArguments, input_builder=build_advisor_input,
            custom_output_extractor=advisor_output, max_turns=1, run_config=config,
            failure_error_function=None, is_enabled=lambda _context, _agent: not receipt.advice,
        )
        sdk_invoke = tool.on_invoke_tool

        async def invoke_once(context, arguments):
            if receipt.advice:
                return _json({"status": "unavailable", "code": "consultation_already_used"})
            entry = {"tool_name": spec.tool_name, "tool_call_id": _printable_metadata(context.tool_call_id),
                     "status": "pending", "arguments": None, "output": None, "tool_result": None}
            receipt.advice.append(entry)
            try:
                entry["arguments"] = _ConsultArguments.model_validate_json(arguments).model_dump()
                entry["question_sent"] = (spec.fixed_question if spec.fixed_question is not None
                                          else entry["arguments"]["question"])
                receipt.save()
                output = await sdk_invoke(context, arguments)
                entry.update(status="completed", output=json.loads(output), tool_result=output)
            except Exception as error:
                entry.update(status="failed", reason=type(error).__name__,
                             tool_result=_json({"status": "unavailable", "code": "advisor_failed"}))
            receipt.save()
            return entry["tool_result"]

        tool.on_invoke_tool = invoke_once
        return tool
