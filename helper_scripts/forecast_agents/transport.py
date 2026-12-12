"""PROCEDURAL: Dispatch forecast requests and record token usage and costs."""

from datetime import datetime, timezone
from decimal import Decimal
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import tempfile
import uuid



HTTP_TIMEOUT_SECONDS = 90

MODEL = "gpt-6-luna"
MAX_CALLS = 12
MAX_OUTPUT_TOKENS = 2048
MAX_ARM_USD = 0.06
INPUT_TOKEN_MARGIN = 1000
SHORT_CONTEXT_LIMIT = 272_000
PRICING_URL = "https://developers.openai.com/api/docs/models/gpt-6-luna"
# Standard global pricing in nanodollars per token. Integer arithmetic keeps
# checks at the exact budget boundary independent of floating-point rounding.
RATES = {"input": 100, "cached_input": 10, "cache_write_30m": 125,
         "cache_write_12h": 250, "output": 500}
NANODOLLARS_PER_USD = 10**9
TOKEN_FIELDS = ("input_tokens", "output_tokens", "cached_input_tokens",
                "cache_write_tokens", "reasoning_tokens")
PAYLOAD_FIELDS = {"model", "instructions", "input", "store", "reasoning",
                  "max_output_tokens", "text", "tools", "tool_choice",
                  "parallel_tool_calls", "service_tier", "prompt_cache_options"}
SECRET_FIELDS = {"authorization", "api_key", "openai_api_key", "openai_org_id",
                 "openai-organization", "openai-project", "encrypted_content"}
KEY_PATTERN = re.compile(r"sk-[a-zA-Z0-9_-]{20,}")


class TransportError(RuntimeError):
    """No additional request should be attempted when this error is raised."""


def _now():
    return datetime.now(timezone.utc).isoformat()


def _clean(value, secrets):
    if isinstance(value, str):
        for secret in secrets:
            value = value.replace(secret, "[redacted]")
        return KEY_PATTERN.sub("[redacted]", value)
    if isinstance(value, dict):
        return {_clean(key, secrets): "[redacted]" if key.lower() in SECRET_FIELDS and item is not None
                else _clean(item, secrets) for key, item in value.items()}
    if isinstance(value, list):
        return [_clean(item, secrets) for item in value]
    return value


def _write_ledger(path, ledger):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".usage-", delete=False) as handle:
        temp = Path(handle.name)
        try:
            json.dump(ledger, handle, ensure_ascii=False, allow_nan=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
            os.replace(temp, path)
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            temp.unlink(missing_ok=True)


def _payload(body):
    if set(body) - PAYLOAD_FIELDS or body.get("model") != MODEL:
        raise TransportError(f"Only self-contained {MODEL} forecast requests are supported.")
    if "prompt_cache_options" in body and body["prompt_cache_options"] != {"mode": "explicit"}:
        raise TransportError("Only explicit mode without provider cache breakpoints is allowed for this workload.")
    maximum = body.get("max_output_tokens")
    if type(maximum) is not int or not 1 <= maximum <= MAX_OUTPUT_TOKENS:
        raise TransportError(f"An output limit of at most {MAX_OUTPUT_TOKENS} tokens is required.")
    if (not isinstance(body.get("input"), str) or body.get("store", False) is not False
            or body.get("service_tier", "default") != "default"):
        raise TransportError("Forecast requests require text input and standard, non-stored processing.")
    tools = body.get("tools", [])
    if not isinstance(tools, list) or any(
        not isinstance(tool, dict) or tool.get("type") != "function" for tool in tools
    ):
        raise TransportError("Forecast requests only support locally implemented function tools.")
    body = {**body, "store": False, "service_tier": "default"}
    try:
        payload = json.dumps(body, ensure_ascii=False, allow_nan=False,
                             separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError) as err:
        raise TransportError("The forecast payload is not valid UTF-8 JSON.") from err
    # Each byte of the self-contained text payload can account for a token.
    # The extra allowance covers the model's message and tool-schema framing.
    input_bound = len(payload) + INPUT_TOKEN_MARGIN
    if input_bound > SHORT_CONTEXT_LIMIT:
        raise TransportError("The forecast request exceeds its short-context pricing limit.")
    # The payload cannot opt in to extended caching. Default writes cost $0.125 per million.
    ceiling = input_bound * RATES["cache_write_30m"] + maximum * RATES["output"]
    return json.loads(payload), payload, input_bound, ceiling


def _token_count(data, field, default=None):
    value = data.get(field, default)
    if type(value) is not int or value < 0:
        raise ValueError(field)
    return value


def _usage_cost(result):
    if not isinstance(result, dict):
        raise ValueError("response")
    usage = result.get("usage")
    if not isinstance(usage, dict):
        raise ValueError("usage")
    input_tokens = _token_count(usage, "input_tokens")
    output_tokens = _token_count(usage, "output_tokens")
    input_details = usage.get("input_tokens_details", {})
    output_details = usage.get("output_tokens_details", {})
    if not isinstance(input_details, dict) or not isinstance(output_details, dict):
        raise ValueError("usage_details")
    cached = _token_count(input_details, "cached_tokens", 0)
    writes = _token_count(input_details, "cache_write_tokens", 0)
    write_details = input_details.get("cache_write_tokens_details", {})
    if not isinstance(write_details, dict):
        raise ValueError("cache_write_tokens_details")
    extended_writes = _token_count(write_details, "ttl_12h_tokens", 0)
    default_writes = _token_count(write_details, "ttl_30m_tokens", writes - extended_writes)
    reasoning = _token_count(output_details, "reasoning_tokens", 0)
    if (extended_writes + default_writes != writes or cached + writes > input_tokens
            or reasoning > output_tokens
            or _token_count(usage, "total_tokens", input_tokens + output_tokens)
            != input_tokens + output_tokens):
        raise ValueError("inconsistent_usage")
    counts = dict(zip(TOKEN_FIELDS, (input_tokens, output_tokens, cached, writes, reasoning)))
    cost = ((input_tokens - cached - writes) * RATES["input"] + cached * RATES["cached_input"]
            + default_writes * RATES["cache_write_30m"] + extended_writes * RATES["cache_write_12h"]
            + output_tokens * RATES["output"])
    tier = result.get("service_tier") or "default"
    if tier in ("fast", "priority"):
        cost *= 2
    elif tier == "flex":
        cost = (cost + 1) // 2
    elif tier != "default":
        raise ValueError("service_tier")
    return counts, cost


def _post(payload, api_key, organization, client_request_id):
    # HTTPSConnection sends precisely one POST to this host and follows no redirects.
    connection = http.client.HTTPSConnection("api.openai.com", timeout=HTTP_TIMEOUT_SECONDS)
    try:
        connection.request("POST", "/v1/responses", body=payload, headers={
            "Authorization": "Bearer " + api_key,
            "Content-Type": "application/json",
            "OpenAI-Organization": organization,
            "X-Client-Request-Id": client_request_id,
        })
        response = connection.getresponse()
        response_id = response.getheader("x-request-id")
        return response.status, response_id, json.load(response)
    finally:
        connection.close()


class Transport:
    """One persisted, single-writer budget for one comparison arm and profile."""

    def __init__(self, run_dir: Path, cap_usd: float = MAX_ARM_USD):
        self.run_dir = Path(run_dir)
        cap = Decimal(str(cap_usd))
        if not cap.is_finite() or not 0 < cap <= Decimal(str(MAX_ARM_USD)):
            raise TransportError(f"The arm budget must be positive and at most ${MAX_ARM_USD:.2f}.")
        self._cap = int(cap * NANODOLLARS_PER_USD)
        if self._cap == 0:
            raise TransportError("The arm budget must be at least one nanodollar.")
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.ledger_path = self.run_dir / "usage.json"

    def _ledger(self):
        metadata = {"version": 1, "model": MODEL, "max_calls": MAX_CALLS,
                    "cap_usd": self._cap / NANODOLLARS_PER_USD,
                    "pricing_url": PRICING_URL, "pricing_nanodollars_per_token": RATES}
        if not self.ledger_path.exists():
            return {**metadata, "attempts": []}
        ledger = json.loads(self.ledger_path.read_text(encoding="utf-8"))
        if any(ledger.get(key) != value for key, value in metadata.items()):
            raise TransportError("The saved budget and current forecast settings differ.")
        return ledger

    def _save(self, ledger):
        attempts = ledger["attempts"]
        estimated = sum(attempt.get("cost_nanodollars", 0) for attempt in attempts)
        reserved = sum(attempt["ceiling_nanodollars"] for attempt in attempts
                       if "cost_nanodollars" not in attempt)
        ledger.update(calls=len(attempts), estimated_cost_usd=estimated / NANODOLLARS_PER_USD,
                      reserved_usd=reserved / NANODOLLARS_PER_USD,
                      committed_usd=(estimated + reserved) / NANODOLLARS_PER_USD)
        for field in TOKEN_FIELDS:
            ledger[field] = sum(attempt.get("token_counts", {}).get(field, 0) for attempt in attempts)
        _write_ledger(self.ledger_path, ledger)

    def request(self, role: str, body: dict) -> dict:
        """Return a parsed Responses result or stop the arm with its cost recorded."""
        if not isinstance(role, str) or not role.strip() or not isinstance(body, dict):
            raise TransportError("A role and a forecast payload are required.")
        body, payload, input_bound, ceiling = _payload(body)
        signature = hashlib.sha256(role.encode("utf-8") + b"\0" + payload).hexdigest()
        with (self.run_dir / ".usage.lock").open("a", encoding="utf-8") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise TransportError("Another process already holds this arm's budget.") from None
            ledger = self._ledger()
            attempts = ledger["attempts"]
            if any(attempt["state"] != "accounted" for attempt in attempts):
                raise TransportError("The arm stopped at a previously interrupted or failed request.")
            for attempt in attempts:
                if attempt["request_sha256"] == signature:
                    return attempt["response"]
            if len(attempts) >= MAX_CALLS:
                raise TransportError(f"The arm already used its {MAX_CALLS} requests.")
            spent = sum(attempt["cost_nanodollars"] for attempt in attempts)
            if spent + ceiling > self._cap:
                raise TransportError("The next request would exceed the arm's spending ceiling.")
            return self._dispatch(ledger, role, body, payload, signature, input_bound, ceiling)

    def _dispatch(self, ledger, role, body, payload, signature, input_bound, ceiling):
        api_key = os.environ.get("OPENAI_API_KEY")
        organization = os.environ.get("OPENAI_ORG_ID")
        if not api_key or not organization:
            raise TransportError("The forecast requires OpenAI credentials and a billing organization.")
        secrets = (api_key, organization)
        # Credential fields belong in headers. A contaminated payload should never be sent.
        if _clean(body, secrets) != body:
            raise TransportError("A credential or credential field was found in the forecast payload.")
        attempt = {"number": len(ledger["attempts"]) + 1, "role": _clean(role, secrets),
                   "state": "reserved", "started_at": _now(), "request_sha256": signature,
                   "client_request_id": str(uuid.uuid4()), "request": body,
                   "request_bytes": len(payload), "input_token_bound": input_bound,
                   "max_output_tokens": body["max_output_tokens"],
                   "ceiling_nanodollars": ceiling, "ceiling_usd": ceiling / NANODOLLARS_PER_USD}
        ledger["attempts"].append(attempt)
        self._save(ledger)
        # The durable reservation remains on disk if the process is interrupted before settlement.
        try:
            status, request_id, result = _post(payload, api_key, organization, attempt["client_request_id"])
        except (OSError, http.client.HTTPException, ValueError) as err:
            attempt.update(state="transport_error", finished_at=_now(), error_type=type(err).__name__)
            self._save(ledger)
            raise TransportError("The API request ended without a usable response. Its cost is reserved.") from None
        result = _clean(result, secrets)
        attempt.update(finished_at=_now(), http_status=status, request_id=_clean(request_id, secrets),
                       response=result)
        try:
            counts, cost = _usage_cost(result)
        except ValueError as err:
            attempt["state"] = "usage_unavailable"
            attempt["usage_error"] = str(err)
            self._save(ledger)
            raise TransportError(f"OpenAI returned HTTP {status} without usable token counts. Its cost is reserved.") from None
        attempt.update(token_counts=counts, cost_nanodollars=cost,
                       estimated_cost_usd=cost / NANODOLLARS_PER_USD)
        in_budget = (counts["input_tokens"] <= input_bound and cost <= ceiling
                     and counts["output_tokens"] <= body["max_output_tokens"])
        standard = result.get("service_tier") in (None, "default")
        attempt["state"] = "accounted" if in_budget and standard and 200 <= status < 300 else "stopped"
        self._save(ledger)
        if attempt["state"] == "stopped":
            raise TransportError(f"OpenAI returned HTTP {status} outside the arm's dispatch conditions.")
        return result
