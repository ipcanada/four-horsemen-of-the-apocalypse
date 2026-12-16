from __future__ import annotations

import unittest

from horsemen.client import HttpClient
from horsemen.config import Agent
from mock_openai import MockOpenAI

TOKEN = "0123456789abcdef0123456789abcdef"


class ClientTests(unittest.TestCase):
    def test_streams_sse_and_sends_system_and_bearer(self) -> None:
        mock = MockOpenAI(lambda payload, _server: "CODE: from the wire", token=TOKEN)
        base = mock.start()
        self.addCleanup(mock.stop)
        agent = Agent(name="gpu1", role="coder", base_url=base, token=TOKEN, timeout=5, max_tokens=64)
        seen: list[str] = []
        text = HttpClient().complete(
            agent,
            [
                {"role": "system", "content": "You are the coder."},
                {"role": "user", "content": "go"},
            ],
            seen.append,
        )
        self.assertEqual(text, "CODE: from the wire")
        self.assertEqual("".join(seen), text)
        self.assertEqual(mock.requests[0]["messages"][0]["role"], "system")
        self.assertEqual(mock.types[0].split(";")[0], "application/json")
        self.assertTrue(mock.hosts[0].startswith("127.0.0.1:"))
        self.assertTrue(mock.requests[0]["stream"])

    def test_missing_token_is_rejected_locally(self) -> None:
        agent = Agent(name="gpu0", role="planner", base_url="http://127.0.0.1:9/v1", token_env="MISSING_TOKEN")
        with self.assertRaises(Exception) as caught:
            HttpClient().complete(agent, [{"role": "user", "content": "hi"}], lambda _piece: None)
        self.assertIn("no bearer token", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
