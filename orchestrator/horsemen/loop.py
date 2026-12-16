"""Turn loop: role + board + recent transcript, then tagged board updates."""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from horsemen.board import Board, Dispatch
from horsemen.client import ClientError, StopRequested
from horsemen.config import Agent, Settings

PROTOCOL = (
    "Update the shared board by starting lines with PLAN:, CODE:, ISSUE:, "
    "FINDING:, QUESTION:, DRAFT:, DISPATCH:, or APPROVED. "
    "Only the critic's APPROVED ends the run. "
    "A DISPATCH: line names a role; the following lines are that role's subtask."
)


@dataclass
class Note:
    role: str
    content: str


@dataclass
class Result:
    reason: str
    rounds: int
    approved: bool
    run_dir: Path


class Inbox:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(exist_ok=True)
        self.path = path
        self.offset = 0
        self.stop = False
        self.pending: list[str] = []
        self._buf = ""
        self._lock = threading.Lock()

    def poll(self) -> None:
        with self._lock:
            self._ingest()

    def take(self) -> list[str]:
        with self._lock:
            self._ingest()
            out = self.pending
            self.pending = []
            return out

    def _ingest(self) -> None:
        data = self.path.read_bytes()
        if len(data) < self.offset:
            self.offset = 0
        chunk = data[self.offset :]
        self.offset = len(data)
        self._buf += chunk.decode(errors="replace")
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            text = line.strip()
            if not text or text.startswith("#"):
                continue
            if text == "/stop":
                self.stop = True
            else:
                self.pending.append(text)


def run_session(
    settings: Settings,
    task: str,
    client: object,
    *,
    run_dir: Path | None = None,
    inbox_path: Path | None = None,
) -> Result:
    directory = run_dir or _default_run_dir(settings.runs_dir)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "streams").mkdir(exist_ok=True)
    session = Session(settings, client, Inbox(inbox_path or directory / "inbox"), directory)
    try:
        return session.run(task)
    except ClientError as exc:
        session.board.issues.append(str(exc))
        session.board.save(directory / "board.json")
        result = Result("error", session.round, session.board.approved, directory)
        _write_result(result)
        print(f"error: {exc}")
        return result


class Session:
    def __init__(self, settings: Settings, client: object, inbox: Inbox, run_dir: Path) -> None:
        self.settings = settings
        self.client = client
        self.inbox = inbox
        self.run_dir = run_dir
        self.board = Board(task="")
        self.history: list[Note] = []
        self.round = 0
        self.last_dispatches: list[Dispatch] = []

    def run(self, task: str) -> Result:
        self.board = Board(task=task)
        self.history = [Note("user", task)]
        self._save()
        print(f"run: {self.run_dir}")
        for number in range(1, self.settings.max_rounds + 1):
            self.round = number
            if self.settings.mode == "lead":
                self._lead()
            else:
                self._robin()
            if self.board.approved:
                return self._finish("critic-approved")
            if self.inbox.stop:
                return self._finish("user-stop")
        return self._finish("max-rounds")

    def _robin(self) -> None:
        for agent in self.settings.agents:
            if self._opening():
                return
            self._speak(agent, "Take your turn.")
            if self.board.approved or self.inbox.stop:
                return

    def _lead(self) -> None:
        planner = self._role("planner")
        if self._opening():
            return
        self._speak(planner, "Break the task up. Use DISPATCH: blocks for the other roles.")
        if self.board.approved or self.inbox.stop:
            return
        jobs: list[tuple[Agent, str]] = []
        called: set[str] = set()
        for dispatch in self.last_dispatches:
            if dispatch.role in {"", "planner"}:
                continue
            agent = self._maybe(dispatch.role)
            if agent is None:
                self.board.issues.append(f"[planner] no agent for role {dispatch.role}")
                continue
            called.add(dispatch.role)
            jobs.append((agent, dispatch.task or "Take your turn."))
        if jobs:
            workers = min(4, len(jobs))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                texts = list(pool.map(lambda job: self._call(job[0], job[1]), jobs))
            for (agent, _extra), text in zip(jobs, texts):
                self._record(agent, text)
            if self.inbox.stop:
                return
        if self._opening():
            return
        self._speak(planner, "Merge the other notes into PLAN: and DRAFT:.")
        if self.board.approved or self.inbox.stop or "critic" in called:
            return
        critic = self._maybe("critic")
        if critic is not None and not self._opening():
            self._speak(critic, "Review the draft. Reply APPROVED on its own line if it is ready.")

    def _opening(self) -> bool:
        for text in self.inbox.take():
            self.history.append(Note("user", text))
        return self.inbox.stop

    def _speak(self, agent: Agent, extra: str) -> None:
        self._record(agent, self._call(agent, extra))

    def _call(self, agent: Agent, extra: str) -> str:
        messages = fit_messages(
            agent.model,
            self.settings.roles[agent.role].strip() + "\n\n" + PROTOCOL,
            _user_text(self.settings, self.board, self.history, extra),
            agent.max_tokens,
            self.settings.max_request_bytes,
        )
        path = self.run_dir / "streams" / f"{agent.name}.log"
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"\n--- round {self.round} ---\n")

            def on_delta(piece: str) -> None:
                handle.write(piece)
                handle.flush()
                self.inbox.poll()
                if self.inbox.stop:
                    raise StopRequested()

            text = self.client.complete(agent, messages, on_delta)  # type: ignore[attr-defined]
        return text

    def _record(self, agent: Agent, text: str) -> None:
        dispatches = self.board.apply(agent.role, text)
        if agent.role == "planner":
            self.last_dispatches = dispatches
        self.history.append(Note(agent.role, text))
        line = json.dumps(
            {"round": self.round, "agent": agent.name, "role": agent.role, "reply": text},
            ensure_ascii=False,
        )
        with (self.run_dir / "transcript.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        self._save()
        first = text.strip().splitlines()[0] if text.strip() else "(empty)"
        print(f"[round {self.round}] {agent.name} {agent.role}: {first[:180]}")

    def _role(self, role: str) -> Agent:
        agent = self._maybe(role)
        if agent is None:
            raise ClientError(f"config has no {role}")
        return agent

    def _maybe(self, role: str) -> Agent | None:
        return next((agent for agent in self.settings.agents if agent.role == role), None)

    def _save(self) -> None:
        self.board.save(self.run_dir / "board.json")

    def _finish(self, reason: str) -> Result:
        result = Result(reason, self.round, self.board.approved, self.run_dir)
        _write_result(result)
        return result


def _user_text(settings: Settings, board: Board, history: list[Note], extra: str) -> str:
    recent = history[-settings.recent_messages :]
    transcript = "\n".join(f"[{note.role}] {note.content}" for note in recent) or "(none)"
    return "\n".join(
        [
            f"Mode: {settings.mode}",
            "",
            board.markdown(),
            "",
            "## Recent transcript",
            transcript,
            "",
            "## Instruction",
            extra,
        ]
    )


def fit_messages(model: str, system: str, user: str, max_tokens: int, limit: int) -> list[dict[str, str]]:
    """Keep the JSON body under limit. Drop transcript lines, then shrink the rest.

    llm.asm's receive buffer is 24 KiB (see k_err_large in net/net_data.inc).
    The default limit is 12000 bytes so headers still fit.
    """

    def size(text: str) -> int:
        body = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
            "stream": True,
            "max_tokens": max_tokens,
        }
        return len(json.dumps(body, ensure_ascii=False).encode())

    text = user
    marker = "## Recent transcript\n"
    while size(text) > limit and marker in text:
        head, _, tail = text.partition(marker)
        newline = tail.find("\n")
        if newline == -1:
            break
        first = tail[:newline]
        if first.startswith("## ") or first in {"(none)", "(truncated)"}:
            break
        text = head + marker + tail[newline + 1 :]
    while size(text) > limit and len(text) > 200:
        text = text[: max(200, int(len(text) * 0.7))] + "\n...(truncated)\n"
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": text},
    ]


def _default_run_dir(root: Path) -> Path:
    return root / time.strftime("%Y%m%d-%H%M%S")


def _write_result(result: Result) -> None:
    payload = {
        "reason": result.reason,
        "rounds": result.rounds,
        "approved": result.approved,
    }
    (result.run_dir / "result.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
