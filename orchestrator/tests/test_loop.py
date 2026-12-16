from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from horsemen.client import HttpClient, ScriptedClient
from horsemen.config import builtin_settings
from horsemen.loop import fit_messages, run_session
from mock_openai import MockOpenAI

TOKEN = "0123456789abcdef0123456789abcdef"


def _role_line(payload: dict) -> str:
    return payload["messages"][0]["content"].splitlines()[0].lower()


class LoopTests(unittest.TestCase):
    def test_dry_run_round_robin_waits_for_the_tester(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run"
            result = run_session(
                builtin_settings(),
                "Draft a one-VM bring-up checklist",
                ScriptedClient(),
                run_dir=run_dir,
            )
            board = json.loads((run_dir / "board.json").read_text(encoding="utf-8"))
        self.assertEqual(result.reason, "critic-approved")
        self.assertGreaterEqual(result.rounds, 2)
        self.assertIn("print('hello from the coder')", board["code"])
        self.assertTrue(any("tester" in item for item in board["findings"]))

    def test_dry_run_lead_merges_parallel_roles(self) -> None:
        settings = builtin_settings()
        settings.mode = "lead"
        client = ScriptedClient()
        with tempfile.TemporaryDirectory() as tmp:
            result = run_session(settings, "Write a tiny checker", client, run_dir=Path(tmp) / "run")
            board = json.loads((Path(tmp) / "run" / "board.json").read_text(encoding="utf-8"))
        roles = [role for _name, role in client.calls]
        self.assertEqual(result.reason, "critic-approved")
        self.assertIn("coder", roles)
        self.assertIn("tester", roles)
        self.assertIn("merged", board["draft"])

    def test_injected_note_and_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run"
            inbox = run_dir / "inbox"
            seen: list[str] = []

            def on_call(agent, messages) -> None:
                if agent.role == "planner":
                    inbox.parent.mkdir(parents=True, exist_ok=True)
                    with inbox.open("a", encoding="utf-8") as handle:
                        handle.write("consider edge cases\n")
                if agent.role == "coder":
                    seen.append(messages[-1]["content"])
                    with inbox.open("a", encoding="utf-8") as handle:
                        handle.write("/stop\n")

            client = ScriptedClient()
            client.on_call = on_call
            result = run_session(builtin_settings(), "task", client, run_dir=run_dir, inbox_path=inbox)
        self.assertEqual(result.reason, "user-stop")
        self.assertTrue(seen)
        self.assertIn("consider edge cases", seen[0])
        self.assertNotIn("critic", [role for _name, role in client.calls])

    def test_prompt_stays_under_the_byte_cap(self) -> None:
        settings = builtin_settings()
        settings.recent_messages = 40
        settings.max_request_bytes = 8000
        from horsemen.board import Board
        from horsemen.loop import Note, _user_text

        board = Board(task="distinct-task-marker")
        history = [Note("coder", "X" * 4000) for _ in range(30)]
        user = _user_text(settings, board, history, "Take your turn.")
        messages = fit_messages("qwen", settings.roles["planner"], user, 128, 8000)
        body = json.dumps(
            {"model": "qwen", "messages": messages, "stream": True, "max_tokens": 128}
        ).encode()
        self.assertLessEqual(len(body), 8000)
        self.assertIn("distinct-task-marker", messages[1]["content"])
        self.assertEqual(messages[0]["role"], "system")

    def test_http_round_robin_stops_when_the_critic_approves(self) -> None:
        def reply(payload: dict, _mock: MockOpenAI) -> str:
            first = _role_line(payload)
            if first.startswith("you are the critic"):
                return "APPROVED"
            if first.startswith("you are the coder"):
                return "CODE: value = 1"
            return "PLAN: ship the small change"

        mock = MockOpenAI(reply, token=TOKEN)
        base = mock.start()
        self.addCleanup(mock.stop)
        settings = builtin_settings()
        for agent in settings.agents:
            agent.base_url = base
            agent.token = TOKEN
            agent.timeout = 5
        with tempfile.TemporaryDirectory() as tmp:
            result = run_session(settings, "change one value", HttpClient(), run_dir=Path(tmp) / "run")
            board = json.loads((Path(tmp) / "run" / "board.json").read_text(encoding="utf-8"))
        self.assertEqual(result.reason, "critic-approved")
        self.assertEqual(board["code"], "value = 1")
        roles = [_role_line(item) for item in mock.requests]
        self.assertTrue(any(role.startswith("you are the critic") for role in roles))
        self.assertFalse(any(role.startswith("you are the tester") for role in roles))

    def test_http_lead_overlaps_coder_and_tester(self) -> None:
        def reply(payload: dict, mock: MockOpenAI) -> str:
            first = _role_line(payload)
            if first.startswith("you are the critic"):
                return "APPROVED"
            if first.startswith("you are the planner"):
                with mock.lock:
                    mock.planner_calls += 1
                    number = mock.planner_calls
                if number == 1:
                    return (
                        "PLAN: split the work\n"
                        "DISPATCH: coder\n"
                        "write the program\n"
                        "DISPATCH: tester\n"
                        "check the program\n"
                    )
                return "DRAFT: combined answer"
            if first.startswith("you are the coder") or first.startswith("you are the tester"):
                with mock.lock:
                    mock.inflight += 1
                    mock.peak = max(mock.peak, mock.inflight)
                    if mock.inflight >= 2:
                        mock.go.set()
                mock.go.wait(3)
                with mock.lock:
                    mock.inflight -= 1
                if first.startswith("you are the coder"):
                    return "CODE: value = 1"
                return "FINDING: inspected the plan"
            return "FINDING: unexpected role"

        mock = MockOpenAI(reply, token=TOKEN)
        base = mock.start()
        self.addCleanup(mock.stop)
        settings = builtin_settings()
        settings.mode = "lead"
        for agent in settings.agents:
            agent.base_url = base
            agent.token = TOKEN
            agent.timeout = 5
        from horsemen.client import HttpClient

        with tempfile.TemporaryDirectory() as tmp:
            result = run_session(settings, "write a checker", HttpClient(), run_dir=Path(tmp) / "run")
            board = json.loads((Path(tmp) / "run" / "board.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(mock.peak, 2)
        self.assertEqual(result.reason, "critic-approved")
        self.assertIn("combined", board["draft"])
        self.assertEqual(board["code"], "value = 1")


if __name__ == "__main__":
    unittest.main()
