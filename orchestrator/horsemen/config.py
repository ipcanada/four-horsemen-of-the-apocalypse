"""Load agent endpoints. Tokens come from the environment or a serial log."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

_TOKEN = re.compile(r"NET:\s*Bearer\s+([0-9a-fA-F]{32})")

DEFAULT_ROLES: dict[str, str] = {
    "planner": "You are the planner. Produce a PLAN and, in lead mode, DISPATCH the others.",
    "coder": "You are the coder. Put the current program in a CODE section.",
    "critic": "You are the critic. File problems with ISSUE. Reply APPROVED on its own line when the draft is ready.",
    "tester": "You are the tester. Record observations with FINDING and gaps with QUESTION.",
}


@dataclass
class Agent:
    name: str
    role: str
    base_url: str
    model: str = "qwen4-35b-a3b"
    token: str = ""
    token_env: str = ""
    serial_log: str = ""
    allow_anonymous: bool = False
    timeout: float = 600.0
    max_tokens: int = 1024


@dataclass
class Settings:
    agents: list[Agent]
    roles: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_ROLES))
    mode: str = "round-robin"
    max_rounds: int = 4
    max_request_bytes: int = 12000
    recent_messages: int = 6
    max_tokens: int = 1024
    runs_dir: Path = field(default_factory=lambda: Path("runs"))


def parse_bearer_token(text: str) -> str | None:
    """Return the latest 128-bit token printed by llm.asm, if the log has one."""
    found = _TOKEN.findall(text)
    return found[-1] if found else None


def resolve_token(agent: Agent, environ: dict[str, str] | None = None) -> str:
    env = os.environ if environ is None else environ
    if agent.token:
        return agent.token
    if agent.token_env and env.get(agent.token_env):
        return env[agent.token_env]
    if agent.serial_log:
        path = Path(agent.serial_log)
        if path.is_file():
            found = parse_bearer_token(path.read_text(encoding="utf-8", errors="replace"))
            if found:
                return found
    return ""


def builtin_settings() -> Settings:
    roles = dict(DEFAULT_ROLES)
    agents = [
        Agent(name=f"gpu{i}", role=role, base_url=f"http://127.0.0.1:{8080 + i}/v1")
        for i, role in enumerate(("planner", "coder", "critic", "tester"))
    ]
    return Settings(agents=agents, roles=roles)


def load_settings(path: Path) -> Settings:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path} is not a mapping")
    mode = str(raw.get("mode", "round-robin"))
    if mode not in {"round-robin", "lead"}:
        raise ValueError(f"unsupported mode: {mode}")
    roles = dict(DEFAULT_ROLES)
    if raw.get("roles_file"):
        roles_path = Path(str(raw["roles_file"]))
        if not roles_path.is_absolute():
            roles_path = path.parent / roles_path
        loaded = yaml.safe_load(roles_path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ValueError(f"{roles_path} is not a role map")
        roles.update({str(k): str(v) for k, v in loaded.items()})
    max_tokens = int(raw.get("max_tokens", 1024))
    agents: list[Agent] = []
    for item in raw.get("agents") or []:
        agents.append(
            Agent(
                name=str(item["name"]),
                role=str(item["role"]),
                base_url=str(item["base_url"]),
                model=str(item.get("model", "qwen4-35b-a3b")),
                token=str(item.get("token", "")),
                token_env=str(item.get("token_env", "")),
                serial_log=str(item.get("serial_log", "")),
                allow_anonymous=bool(item.get("allow_anonymous", False)),
                timeout=float(item.get("timeout", 600)),
                max_tokens=int(item.get("max_tokens", max_tokens)),
            )
        )
    names = [agent.name for agent in agents]
    if len(names) != len(set(names)):
        raise ValueError("agent names must be unique")
    if not agents:
        raise ValueError("config has no agents")
    missing = [agent.role for agent in agents if agent.role not in roles]
    if missing:
        raise ValueError(f"no role prompt for: {', '.join(missing)}")
    runs = Path(str(raw.get("runs_dir", "runs")))
    return Settings(
        agents=agents,
        roles=roles,
        mode=mode,
        max_rounds=int(raw.get("max_rounds", 4)),
        max_request_bytes=int(raw.get("max_request_bytes", 12000)),
        recent_messages=int(raw.get("recent_messages", 6)),
        max_tokens=max_tokens,
        runs_dir=runs,
    )
