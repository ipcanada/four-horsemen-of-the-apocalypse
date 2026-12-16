from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from horsemen.config import Agent, load_settings, parse_bearer_token, resolve_token

ROOT = Path(__file__).resolve().parents[2]


class ConfigTests(unittest.TestCase):
    def test_token_is_the_latest_boot_line(self) -> None:
        text = "\n".join(
            [
                "NET: Bearer aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                "NET: Hardware entropy unavailable; protected routes disabled",
                "noise Bearer bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
                "NET: Bearer 0123456789abcdef0123456789abcdef",
            ]
        )
        self.assertEqual(parse_bearer_token(text), "0123456789abcdef0123456789abcdef")
        self.assertIsNone(parse_bearer_token("NET: no token here"))

    def test_resolve_prefers_env_then_serial(self) -> None:
        agent = Agent(name="gpu0", role="planner", base_url="http://x/v1", token_env="GPU0_TOKEN")
        self.assertEqual(resolve_token(agent, {"GPU0_TOKEN": "from-env"}), "from-env")
        agent.token_env = ""
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "serial.log"
            log.write_text("NET: Bearer fedcba9876543210fedcba9876543210\n", encoding="utf-8")
            agent.serial_log = str(log)
            self.assertEqual(resolve_token(agent, {}), "fedcba9876543210fedcba9876543210")

    def test_example_and_baseline_load_without_tokens(self) -> None:
        example = ROOT / "orchestrator" / "config" / "example.yaml"
        text = example.read_text(encoding="utf-8")
        self.assertNotIn("\ntoken:", "\n" + text)
        settings = load_settings(example)
        self.assertEqual([agent.role for agent in settings.agents], ["planner", "coder", "critic", "tester"])
        self.assertTrue(all(agent.token == "" for agent in settings.agents))
        self.assertIn("planner", settings.roles)
        baseline = load_settings(ROOT / "baseline" / "endpoints.example.yaml")
        self.assertEqual(baseline.agents[0].base_url, "http://127.0.0.1:8081/v1")
        self.assertTrue(baseline.agents[0].allow_anonymous)
        saved = os.environ.pop("GPU0_TOKEN", None)
        try:
            self.assertEqual(resolve_token(settings.agents[0]), "")
        finally:
            if saved is not None:
                os.environ["GPU0_TOKEN"] = saved


if __name__ == "__main__":
    unittest.main()
