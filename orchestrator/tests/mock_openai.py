"""Tiny OpenAI-compatible SSE server for unit tests."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable


def encode_sse(text: str) -> bytes:
    chunks: list[bytes] = []
    role = {"choices": [{"index": 0, "delta": {"role": "assistant"}}]}
    chunks.append(b"data: " + json.dumps(role).encode() + b"\n\n")
    for start in range(0, len(text), 4):
        piece = text[start : start + 4]
        payload = {"choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}]}
        chunks.append(b"data: " + json.dumps(payload).encode() + b"\n\n")
    done = {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
    chunks.append(b"data: " + json.dumps(done).encode() + b"\n\n")
    chunks.append(b"data: [DONE]\n\n")
    return b"".join(chunks)


class MockOpenAI:
    def __init__(self, reply_fn: Callable[..., str], token: str = "test-token") -> None:
        self.reply_fn = reply_fn
        self.token = token
        self.requests: list[dict] = []
        self.hosts: list[str] = []
        self.types: list[str] = []
        self.lock = threading.Lock()
        self.go = threading.Event()
        self.inflight = 0
        self.peak = 0
        self.planner_calls = 0
        self.httpd: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.base_url = ""

    def start(self) -> str:
        handler = _handler_class()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.httpd.mock = self  # type: ignore[attr-defined]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.httpd.server_address[:2]
        self.base_url = f"http://{host}:{port}/v1"
        return self.base_url

    def stop(self) -> None:
        if self.httpd is not None:
            self.httpd.shutdown()
            self.httpd.server_close()


def _handler_class():
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args) -> None:
            return

        def do_POST(self) -> None:  # noqa: N802
            mock: MockOpenAI = self.server.mock  # type: ignore[attr-defined]
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            if not self.path.endswith("/chat/completions"):
                self._send(404, b'{"error":"not found"}', "application/json")
                return
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                self._send(415, b'{"error":"Content-Type must be application/json"}', "application/json")
                return
            if mock.token and self.headers.get("Authorization") != f"Bearer {mock.token}":
                self._send(401, b'{"error":"Bearer token required"}', "application/json")
                return
            payload = json.loads(raw.decode())
            with mock.lock:
                mock.requests.append(payload)
                mock.hosts.append(self.headers.get("Host", ""))
                mock.types.append(self.headers.get("Content-Type", ""))
            text = mock.reply_fn(payload, mock)
            self._send(200, encode_sse(text), "text/event-stream")

        def _send(self, code: int, body: bytes, content_type: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler
