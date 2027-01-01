#!/usr/bin/env python3
"""Model transports for rater_v3: one prompt in, one raw reply out.

Both make exactly one attempt per call; retry policy, validation and accounting
live in the callers.

  PiVibeTransport     Mistral (Vibe credits) through `pi -p --mode json`; the
                      prompt goes in on stdin and must be echoed byte-for-byte.
  OpenRouterTransport chat/completions with a strict json_schema response_format;
                      the key comes from the OPENROUTER_KEY env variable only.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_KEY_ENV = "OPENROUTER_KEY"


@dataclass
class Reply:
    text: str
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: Decimal | None  # cash charged; None = unknown
    latency_s: float
    provider: str = ""
    extra: dict = field(default_factory=dict)


class TransportError(Exception):
    """No usable reply. `billed` False means certainly free."""

    def __init__(self, message: str, *, billed: bool = True,
                 cost_usd: Decimal | None = None):
        super().__init__(message)
        self.billed = billed
        self.cost_usd = cost_usd


class FormatError(Exception):
    """A reply arrived but does not have the required shape."""

    def __init__(self, message: str, reply: Reply | None = None):
        super().__init__(message)
        self.reply = reply


class PiVibeTransport:
    """One `pi` subprocess per call, with an isolated agent directory.

    That directory loads only the Vibe provider extension, so no global
    AGENTS.md, other extension, skill or context file reaches the rater. The
    subprocess runs in an empty neutral cwd because the model is told its
    working directory. `--no-extensions` must not be passed: the provider is an
    extension.
    """

    cash = False

    def __init__(self, model: str, *, timeout_s: float = 600.0,
                 pi_binary: str = "pi", source_agent_dir: Path | None = None):
        self.model = model
        self.timeout_s = timeout_s
        self.pi_binary = pi_binary
        self.source_agent_dir = source_agent_dir or Path.home() / ".pi" / "agent"
        self.root = Path(tempfile.mkdtemp(prefix="k-"))
        self._local = threading.local()
        self._system_files: dict[str, Path] = {}
        self._lock = threading.Lock()

    def close(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def _worker_dirs(self) -> tuple[Path, Path]:
        """(agent dir, cwd) private to the calling thread."""
        dirs = getattr(self._local, "dirs", None)
        if dirs is None:
            base = Path(tempfile.mkdtemp(dir=self.root))
            agent, cwd = base / "a", base / "w"
            agent.mkdir()
            cwd.mkdir()
            package = (self.source_agent_dir / "npm" / "node_modules"
                       / "pi-mistral-vibe-tether")
            (agent / "settings.json").write_text(json.dumps({
                "defaultProjectTrust": "never",
                "retry": {"enabled": False, "provider": {"maxRetries": 0}},
                "compaction": {"enabled": False},
                "packages": [str(package)],
            }))
            store = json.loads(
                (self.source_agent_dir / "models-store.json").read_text())
            (agent / "models-store.json").write_text(
                json.dumps({"mistral-vibe": store["mistral-vibe"]}))
            dirs = self._local.dirs = (agent, cwd)
        return dirs

    def _system_file(self, system: str) -> Path:
        with self._lock:
            path = self._system_files.get(system)
            if path is None:
                path = self.root / f"s{len(self._system_files)}.txt"
                path.write_text(system, encoding="utf-8")
                self._system_files[system] = path
            return path

    def command(self, agent_dir: Path, system_file: Path) -> list[str]:
        return [self.pi_binary, "--agent-dir", str(agent_dir), "-p",
                "--mode", "json", "--no-session", "--no-tools", "--no-skills",
                "--no-context-files", "--system-prompt", str(system_file),
                "--model", self.model]

    def call(self, system: str, user: str, schema: dict) -> Reply:
        agent_dir, cwd = self._worker_dirs()
        command = self.command(agent_dir, self._system_file(system))
        env = {k: v for k, v in os.environ.items() if k != OPENROUTER_KEY_ENV}
        started = time.monotonic()
        process = subprocess.Popen(
            command, cwd=cwd, env=env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=True)
        try:
            out, err = process.communicate(user.encode("utf-8"),
                                           timeout=self.timeout_s)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            raise TransportError(f"pi timed out after {self.timeout_s}s")
        latency = time.monotonic() - started
        if process.returncode != 0:
            raise TransportError(
                f"pi exited {process.returncode}: "
                f"{err.decode('utf-8', 'replace')[-500:]}")
        return parse_pi_events(out.decode("utf-8", "replace"), user, latency)


def _message_text(message: dict) -> str:
    content = message.get("content")
    if isinstance(content, str):
        return content
    return "".join(block.get("text", "") for block in content or []
                   if block.get("type") == "text")


def parse_pi_events(stdout: str, user: str, latency_s: float) -> Reply:
    """Extract the single assistant message_end from `pi --mode json` output."""
    users, assistants = [], []
    for line in stdout.split("\n"):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            raise TransportError("pi emitted a non-JSON event line")
        if event.get("type") != "message_end":
            continue
        role = event.get("message", {}).get("role")
        if role == "user":
            users.append(event["message"])
        elif role == "assistant":
            assistants.append(event["message"])
    # pi strips surrounding whitespace from piped stdin.
    if len(users) != 1 or _message_text(users[0]).strip() != user.strip():
        raise TransportError("prompt did not arrive intact at pi")
    if len(assistants) != 1:
        raise TransportError(f"expected 1 assistant message, got {len(assistants)}")
    message = assistants[0]
    usage = message.get("usage") or {}
    if message.get("errorMessage") or message.get("stopReason") in ("error", "aborted"):
        raise TransportError(
            f"model error: {str(message.get('errorMessage'))[:500]}")
    reply = Reply(
        text=_message_text(message), input_tokens=usage.get("input"),
        output_tokens=usage.get("output"), cost_usd=Decimal(0),
        latency_s=latency_s, provider="mistral-vibe",
        extra={"list_price_usd": (usage.get("cost") or {}).get("total"),
               "cache_read_tokens": usage.get("cacheRead"),
               "stop_reason": message.get("stopReason")})
    if any(block.get("type") == "toolCall" for block in message.get("content") or []):
        raise FormatError("reply contains a tool call", reply)
    # The tether reports stopReason "none" for a normal end of turn.
    if message.get("stopReason") not in ("stop", "none"):
        raise FormatError(f"stopReason {message.get('stopReason')!r}", reply)
    return reply


class OpenRouterTransport:
    """chat/completions with strict structured output.

    `max_price` ($ per million tokens) is sent as provider.max_price, so the
    per-call reservation computed from it bounds the charge.
    """

    cash = True

    def __init__(self, model: str, *, max_price_prompt: Decimal,
                 max_price_completion: Decimal, effort: str = "high",
                 max_tokens: int = 16000, timeout_s: float = 600.0):
        self.model = model
        self.max_price_prompt = max_price_prompt
        self.max_price_completion = max_price_completion
        self.effort = effort
        self.max_tokens = max_tokens
        self.timeout_s = timeout_s
        if not os.environ.get(OPENROUTER_KEY_ENV):
            raise RuntimeError(f"{OPENROUTER_KEY_ENV} is not set")

    def close(self) -> None:
        pass

    def reservation(self, system: str, user: str) -> Decimal:
        prompt_tokens = (len(system) + len(user)) // 2  # generous over-estimate
        return (prompt_tokens * self.max_price_prompt
                + self.max_tokens * self.max_price_completion) / Decimal(1_000_000)

    def body(self, system: str, user: str, schema: dict) -> dict:
        return {
            "model": self.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "max_tokens": self.max_tokens,
            "reasoning": {"effort": self.effort},
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "rating", "strict": True, "schema": schema}},
            "provider": {"require_parameters": True, "max_price": {
                "prompt": float(self.max_price_prompt),
                "completion": float(self.max_price_completion)}},
            "usage": {"include": True},
        }

    def call(self, system: str, user: str, schema: dict) -> Reply:
        request = urllib.request.Request(
            OPENROUTER_URL, method="POST",
            data=json.dumps(self.body(system, user, schema)).encode("utf-8"),
            headers={"Authorization": "Bearer " + os.environ[OPENROUTER_KEY_ENV],
                     "Content-Type": "application/json"})
        started = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
                raw = response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            # 4xx: rejected before generation, so not billed.
            raise TransportError(f"HTTP {exc.code}: {detail}",
                                 billed=not 400 <= exc.code < 500)
        except (OSError, TimeoutError) as exc:
            raise TransportError(f"{type(exc).__name__}: {exc}")
        return parse_openrouter_reply(raw, time.monotonic() - started)


def parse_openrouter_reply(raw: str, latency_s: float) -> Reply:
    try:
        document = json.loads(raw)
    except json.JSONDecodeError:
        raise TransportError("OpenRouter response is not JSON")
    usage = document.get("usage") or {}
    cost = (Decimal(str(usage["cost"]))
            if isinstance(usage.get("cost"), (int, float)) else None)
    if document.get("error") or not document.get("choices"):
        raise TransportError(f"API error: {str(document.get('error'))[:500]}",
                             cost_usd=cost)
    choice = document["choices"][0]
    details = usage.get("completion_tokens_details") or {}
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
    reply = Reply(
        text=(choice.get("message") or {}).get("content") or "",
        input_tokens=usage.get("prompt_tokens"),
        output_tokens=usage.get("completion_tokens"), cost_usd=cost,
        latency_s=latency_s, provider=str(document.get("provider") or ""),
        extra={"reasoning_tokens": details.get("reasoning_tokens"),
               "cache_read_tokens": cached})
    if choice.get("error"):
        raise TransportError(f"provider error: {str(choice['error'])[:500]}",
                             cost_usd=cost)
    if choice.get("finish_reason") != "stop":
        raise FormatError(f"finish_reason {choice.get('finish_reason')!r}", reply)
    return reply
