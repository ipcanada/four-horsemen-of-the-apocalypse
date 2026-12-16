from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from horsemen.board import Board


class BoardTests(unittest.TestCase):
    def test_tags_and_critic_only_approval(self) -> None:
        board = Board(task="ship it")
        dispatches = board.apply(
            "planner",
            "PLAN: split\nDISPATCH: coder\nwrite it\nmore\nDISPATCH: tester\ncheck it\nAPPROVED\n",
        )
        self.assertEqual(board.plan, "split")
        self.assertFalse(board.approved)
        self.assertEqual([item.role for item in dispatches], ["coder", "tester"])
        self.assertEqual(dispatches[0].task, "write it\nmore")
        board.apply("coder", "CODE: line1\nline2")
        self.assertEqual(board.code, "line1\nline2")
        board.apply("tester", "FINDING: ran\nQUESTION: which input?")
        self.assertEqual(board.findings, ["[tester] ran"])
        self.assertEqual(board.questions, ["[tester] which input?"])
        board.apply("critic", "ISSUE: missing a check\nAPPROVED")
        self.assertTrue(board.approved)
        self.assertEqual(board.issues, ["[critic] missing a check"])

    def test_round_trip(self) -> None:
        board = Board(task="t", plan="p", draft="d")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "board.json"
            board.save(path)
            loaded = Board.load(path)
            text = (Path(tmp) / "board.md").read_text(encoding="utf-8")
        self.assertEqual(loaded.plan, "p")
        self.assertIn("## Task", text)
        self.assertIn("t", text)


if __name__ == "__main__":
    unittest.main()
