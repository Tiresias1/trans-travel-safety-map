#!/usr/bin/env python3
"""rater_v3 call execution: append-only log, cash cap, concurrent lanes, retries.

calls.jsonl is both the audit trail and the resume state. A call is retried only
after a transport or format failure, never because of the values it returned.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import rater_v3_prompts as P
import rater_v3_transports as T

DEFAULT_CONCURRENCY = {"nano": 3, "deepseek": 8, "muse": 6}
BREAKER_LIMIT = 8  # consecutive transport errors that stop one model's lane
BACKOFF_S = (10.0, 30.0)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Call:
    call_id: str
    model_key: str
    system: str
    user: str
    schema: dict

    @property
    def prompt_sha256(self) -> str:
        return sha256_text(self.system + "\0" + self.user)


def read_log(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n")
            if line.strip()]


class CallLog:
    """Append-only calls.jsonl: a `start` and an `end` record per attempt."""

    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.Lock()
        self.results: dict[str, dict] = {}   # call_id -> ok end record
        self.attempts: dict[str, int] = {}
        self.spent = Decimal(0)
        open_starts: dict[tuple, dict] = {}
        for record in read_log(path):
            key = (record["call_id"], record["attempt"])
            if record["event"] == "start":
                self.attempts[record["call_id"]] = record["attempt"]
                open_starts[key] = record
            else:
                open_starts.pop(key, None)
                self.spent += Decimal(record["charged_usd"])
                if record["status"] == "ok":
                    self.results[record["call_id"]] = record
        # Killed mid-call: the charge is unknown, so count the reservation.
        for record in open_starts.values():
            self.append({"event": "end", "call_id": record["call_id"],
                         "attempt": record["attempt"], "model": record["model"],
                         "status": "interrupted", "cost_usd": None,
                         "charged_usd": record["reserved_usd"], "latency_s": None,
                         "prompt_sha256": record["prompt_sha256"], "ts": utcnow()})
            self.spent += Decimal(record["reserved_usd"])

    def append(self, record: dict) -> None:
        with self.lock, self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


class Budget:
    """Hard cash cap over booked spend plus reservations of calls in flight."""

    def __init__(self, cap: Decimal, spent: Decimal):
        self.cap, self.spent, self.reserved = cap, spent, Decimal(0)
        self.lock = threading.Lock()

    def reserve(self, amount: Decimal) -> bool:
        with self.lock:
            if amount and self.spent + self.reserved + amount > self.cap:
                return False
            self.reserved += amount
            return True

    def settle(self, reserved: Decimal, charged: Decimal) -> None:
        with self.lock:
            self.reserved -= reserved
            self.spent += charged


class Runner:
    def __init__(self, log: CallLog, budget: Budget, transports: dict,
                 *, max_attempts: int = 3, concurrency: dict | None = None,
                 sleep=time.sleep):
        self.log, self.budget, self.transports = log, budget, transports
        self.max_attempts = max_attempts
        self.concurrency = {**DEFAULT_CONCURRENCY, **(concurrency or {})}
        self.sleep = sleep
        self.failures_in_a_row = {key: 0 for key in transports}
        self.stopped: dict[str, str] = {}  # model_key -> reason

    def run(self, calls: list[Call]) -> None:
        """Run every call that has no result yet; model lanes run side by side."""
        pending: dict[str, list[Call]] = {}
        for call in calls:
            done = self.log.results.get(call.call_id)
            if done:
                if done["prompt_sha256"] != call.prompt_sha256:
                    raise P.RaterError(f"{call.call_id}: logged result was made from "
                                       "a different prompt; use a fresh run directory")
                continue
            pending.setdefault(call.model_key, []).append(call)
        pools = []
        for model_key, lane_calls in pending.items():
            pool = ThreadPoolExecutor(self.concurrency[model_key])
            pools.append((pool, [pool.submit(self._run_one, c) for c in lane_calls]))
        try:
            for pool, futures in pools:
                for future in futures:
                    future.result()
                pool.shutdown()
        except BaseException:
            for pool, _ in pools:
                pool.shutdown(wait=False, cancel_futures=True)
            raise

    def _run_one(self, call: Call) -> None:
        transport = self.transports[call.model_key]
        attempt = self.log.attempts.get(call.call_id, 0)
        while attempt < self.max_attempts and call.model_key not in self.stopped:
            reservation = (transport.reservation(call.system, call.user)
                           if transport.cash else Decimal(0))
            if not self.budget.reserve(reservation):
                self.stopped[call.model_key] = "budget cap reached"
                return
            attempt += 1
            self.log.attempts[call.call_id] = attempt
            base = {"call_id": call.call_id, "attempt": attempt,
                    "model": call.model_key, "prompt_sha256": call.prompt_sha256}
            self.log.append({"event": "start", **base,
                             "reserved_usd": str(reservation), "ts": utcnow()})
            record, charged = self._attempt(transport, call, reservation)
            record = {"event": "end", **base, **record}
            self.log.append(record)
            self.budget.settle(reservation, charged)
            if record["status"] == "transport_error":
                self.failures_in_a_row[call.model_key] += 1
                if self.failures_in_a_row[call.model_key] >= BREAKER_LIMIT:
                    self.stopped[call.model_key] = (
                        f"{BREAKER_LIMIT} transport errors in a row, last: "
                        f"{record['error'][:200]}")
                elif attempt < self.max_attempts:
                    self.sleep(BACKOFF_S[min(attempt - 1, len(BACKOFF_S) - 1)])
                continue
            self.failures_in_a_row[call.model_key] = 0
            if record["status"] == "ok":
                self.log.results[call.call_id] = record
                return

    def _attempt(self, transport, call: Call,
                 reservation: Decimal) -> tuple[dict, Decimal]:
        """One transport call plus validation: (log fields, cash to book)."""
        record, reply, charged = {}, None, reservation
        started = time.monotonic()
        try:
            reply = transport.call(call.system, call.user, call.schema)
            record["parsed"] = P.validate_reply(reply.text, call.schema)
            record["status"] = "ok"
        except T.FormatError as exc:
            reply = reply or exc.reply
            record.update(status="format_error", error=str(exc))
        except T.TransportError as exc:
            record.update(status="transport_error", error=str(exc),
                          cost_usd=(None if exc.cost_usd is None
                                    else str(exc.cost_usd)))
            if exc.cost_usd is not None:
                charged = exc.cost_usd
            elif not exc.billed:
                charged = Decimal(0)
        except Exception as exc:  # unexpected: log it, keep the run alive
            record.update(status="transport_error",
                          error=f"{type(exc).__name__}: {exc}")
        if reply is not None:
            charged = reservation if reply.cost_usd is None else reply.cost_usd
            record.update(
                text=reply.text, input_tokens=reply.input_tokens,
                output_tokens=reply.output_tokens, provider=reply.provider,
                cost_usd=None if reply.cost_usd is None else str(reply.cost_usd),
                extra=reply.extra)
        record.update(charged_usd=str(charged),
                      latency_s=round(time.monotonic() - started, 2), ts=utcnow())
        return record, charged
