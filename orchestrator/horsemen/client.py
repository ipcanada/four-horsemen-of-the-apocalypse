"""OpenAI-compatible streaming client, plus a scripted client for --dry-run."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from horsemen.config import Agent, resolve_token

_DONE = object()


class ClientError(RuntimeError):
    pass


class StopRequested(Exception):
    """Raised from a stream callback when the inbox receives /stop."""


class HttpClient:
    """POST /v1/chat/completions and concatenate SSE delta.content chunks.

    Sends one system message plus one user message. llm.asm treats a caller
    system message as tools-disabled, which is what we want.
    """

    def complete(self, agent: Agent, messages: list[dict[str, str]], on_delta: Callable[[str], None]) -> str:
        token = resolve_token(agent)
        if not token and not agent.allow_anonymous:
            where = agent.token_env or agent.serial_log or "the config"
            raise ClientError(f"{agent.name}: no bearer token in {where}")
        url = agent.base_url.rstrip("/") + "/chat/completions"
        body = json.dumps(
            {
                "model": agent.model,
                "messages": messages,
                "stream": True,
                "max_tokens": agent.max_tokens,
            }
        ).encode()
        headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        parts: list[str] = []
        try:
            with urllib.request.urlopen(request, timeout=agent.timeout) as response:
                while True:
                    raw = response.readline()
                    if not raw:
                        break
                    piece = _delta(raw)
                    if piece is None:
                        continue
                    if piece is _DONE:
                        break
                    parts.append(piece)
                    on_delta(piece)
        except StopRequested:
            return "".join(parts)
        except urllib.error.HTTPError as exc:
            detail = exc.read(2048).decode(errors="replace")
            raise ClientError(f"{agent.name}: HTTP {exc.code} {detail[:240]}") from exc
        except urllib.error.URLError as exc:
            raise ClientError(f"{agent.name}: {exc.reason}") from exc
        return "".join(parts)


def _delta(raw: bytes) -> Any:
    line = raw.decode(errors="replace").strip()
    if not line.startswith("data:"):
        return None
    data = line[5:].strip()
    if data == "[DONE]":
        return _DONE
    try:
        payload = json.loads(data)
    except json.JSONDecodeError as exc:
        raise ClientError(f"bad SSE chunk: {data[:120]}") from exc
    if "error" in payload and "choices" not in payload:
        raise ClientError(str(payload["error"])[:240])
    choices = payload.get("choices") or []
    if not choices:
        return None
    delta = choices[0].get("delta") or {}
    if delta.get("content"):
        return str(delta["content"])
    message = choices[0].get("message") or {}
    if message.get("content"):
        return str(message["content"])
    return None


class ScriptedClient:
    """Deterministic replies so --dry-run exercises the loop with no GPU and no server."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self._lock = threading.Lock()
        self.on_call: Callable[[Agent, list[dict[str, str]]], None] | None = None

    def complete(self, agent: Agent, messages: list[dict[str, str]], on_delta: Callable[[str], None]) -> str:
        with self._lock:
            index = sum(1 for name, _role in self.calls if name == agent.name)
            self.calls.append((agent.name, agent.role))
        if self.on_call:
            self.on_call(agent, messages)
        text = scripted_reply(agent.role, index, messages)
        try:
            on_delta(text)
        except StopRequested:
            return text
        return text


def scripted_reply(role: str, index: int, messages: list[dict[str, str]]) -> str:
    user = messages[-1]["content"] if messages else ""
    lead = "Mode: lead" in user
    if role == "planner" and lead and index == 0:
        return (
            "PLAN: split the work\n"
            "DISPATCH: coder\n"
            "Write the smallest program that satisfies the task.\n"
            "DISPATCH: tester\n"
            "Say what a passing check would look like.\n"
        )
    if role == "planner" and lead:
        return "DRAFT: merged the coder and tester notes into one answer."
    if role == "planner" and index == 0:
        return "PLAN: outline the work, then let the coder and tester speak before the critic signs off."
    if role == "planner":
        return "PLAN: fold in the tester finding and the critic issue."
    if role == "coder":
        return "CODE: print('hello from the coder')"
    if role == "tester":
        return "FINDING: dry-run only; nothing was executed\nQUESTION: what should the assertion be?"
    if role == "critic" and not lead and index == 0:
        return "ISSUE: the tester has not spoken yet"
    if role == "critic":
        return "APPROVED"
    return "FINDING: no script for this role"
