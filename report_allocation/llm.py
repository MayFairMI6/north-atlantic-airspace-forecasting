"""PROCEDURAL: OpenAI Responses calls under a hard cumulative spending cap.

Before a request is sent its worst-case price is reserved; a request that could
take the total past the cap is never sent.  Every reservation and receipt is
appended to ``calls.jsonl``, so a rerun resumes, repeats no finished request
and counts earlier spend (including requests whose cost is unknown) toward the
same cap.  The key is read from OPENAI_API_KEY and is never written.
"""
import hashlib
import http.client
import json
import os
from pathlib import Path
import threading
import time

# USD per million tokens, standard tier, prompts up to 272K tokens, from
# https://developers.openai.com/api/docs/pricing (read 2026-12-23).
RATES = {"gpt-6-luna": {"input": 0.10, "cached": 0.01, "write": 0.125, "output": 0.50},
         "gpt-6.2-astra": {"input": 8.00, "cached": 0.40, "write": 10.00, "output": 40.00}}
INPUT_TOKEN_MARGIN = 1000  # message and schema framing on top of one token per byte


class CapReached(RuntimeError):
    pass


class FatalAPIError(RuntimeError):
    pass


def ceiling_usd(model, payload_bytes, max_output_tokens):
    """No request can cost more: at most one input token per byte, all written to cache."""
    r = RATES[model]
    return ((payload_bytes + INPUT_TOKEN_MARGIN) * r["write"] + max_output_tokens * r["output"]) / 1e6


def cost_usd(model, usage):
    r = RATES[model]
    details = usage.get("input_tokens_details") or {}
    cached = details.get("cached_tokens", 0)
    written = details.get("cache_write_tokens", 0)
    return ((usage["input_tokens"] - cached - written) * r["input"] + cached * r["cached"]
            + written * r["write"] + usage["output_tokens"] * r["output"]) / 1e6


def post(payload, key):
    connection = http.client.HTTPSConnection("api.openai.com", timeout=180)
    try:
        connection.request("POST", "/v1/responses", body=payload, headers={
            "Authorization": "Bearer " + key, "Content-Type": "application/json"})
        response = connection.getresponse()
        return response.status, json.loads(response.read().decode("utf-8") or "{}")
    finally:
        connection.close()


class Client:
    def __init__(self, ledger, cap_usd, *, send=post):
        self.path, self.cap, self.send = Path(ledger), float(cap_usd), send
        self.lock = threading.Lock()
        self.done, open_reservations, self.spent = {}, {}, 0.0
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                row = json.loads(line)
                if row["state"] == "reserved":
                    open_reservations[row["id"]] = row["ceiling_usd"]
                    continue
                open_reservations.pop(row["id"], None)
                self.spent += row.get("cost_usd", 0.0)
                if row["state"] == "done":
                    self.done[row["signature"]] = row
        # A reservation with no receipt may have been billed; count its ceiling.
        self.spent += sum(open_reservations.values())
        self.reserved, self.sequence = 0.0, 0

    def _append(self, row):
        with self.path.open("a") as handle:
            handle.write(json.dumps(row) + "\n")

    def request(self, label, body):
        """Return the receipt for this exact request, sending it at most once."""
        payload = json.dumps(body, separators=(",", ":"), sort_keys=True).encode()
        signature = hashlib.sha256(payload).hexdigest()
        if signature in self.done:
            return self.done[signature]
        ceiling = ceiling_usd(body["model"], len(payload), body["max_output_tokens"])
        for attempt in range(6):
            with self.lock:
                if self.spent + self.reserved + ceiling > self.cap:
                    raise CapReached(f"next request could take spend past ${self.cap:.2f}")
                self.reserved += ceiling
                self.sequence += 1
                number = f"{os.getpid()}-{time.time_ns()}-{self.sequence}"
                self._append({"id": number, "state": "reserved", "label": label, "ceiling_usd": ceiling})
            started = time.time()
            status, result, cost = None, {}, ceiling  # unknown outcomes keep the ceiling
            try:
                status, result = self.send(payload, os.environ.get("OPENAI_API_KEY", ""))
                if status == 200 and result.get("usage"):
                    cost = cost_usd(body["model"], result["usage"])
                elif status is not None and 400 <= status < 500:
                    cost = 0.0  # rejected before any generation
            except (OSError, http.client.HTTPException, ValueError):
                pass
            row = {"id": number, "label": label, "signature": signature, "cost_usd": cost,
                   "seconds": round(time.time() - started, 2), "http_status": status}
            if status == 200:
                row.update(state="done", model=result.get("model"), status=result.get("status"),
                           response_id=result.get("id"), usage=result.get("usage"), request=body,
                           output=[item for item in result.get("output", []) if item.get("type") != "reasoning"])
            else:
                row.update(state="failed", error=str((result.get("error") or {}).get("code")
                                                     or (result.get("error") or {}).get("type")))
            with self.lock:
                self.reserved -= ceiling
                self.spent += cost
                self._append(row)
                if row["state"] == "done":
                    self.done[signature] = row
                    return row
            if status in (400, 401, 403, 404) or row.get("error") == "insufficient_quota":
                raise FatalAPIError(f"HTTP {status}: {(result.get('error') or {}).get('message', '')[:300]}")
            time.sleep(min(60, 2 ** attempt * 2))
        raise FatalAPIError("request failed six times")
