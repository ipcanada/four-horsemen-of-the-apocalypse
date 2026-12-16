"""Small CLI: run the loop, or read a bearer token out of a serial log."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from horsemen.client import HttpClient, ScriptedClient
from horsemen.config import builtin_settings, load_settings, parse_bearer_token
from horsemen.loop import run_session


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="horsemen")
    sub = parser.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="collaborate until the critic approves, the round cap, or /stop")
    run.add_argument("--config", type=Path)
    run.add_argument("--task", required=True)
    run.add_argument("--mode", choices=("round-robin", "lead"))
    run.add_argument("--dry-run", action="store_true", help="scripted agents, no HTTP")
    run.add_argument("--max-rounds", type=int)
    run.add_argument("--runs-dir", type=Path, help="write this run here instead of runs/<timestamp>")

    token = sub.add_parser("token-from-log", help="print the latest NET: Bearer token")
    token.add_argument("path", type=Path)

    args = parser.parse_args(argv)
    if args.cmd == "token-from-log":
        found = parse_bearer_token(args.path.read_text(encoding="utf-8", errors="replace"))
        if not found:
            print("no NET: Bearer token in log", file=sys.stderr)
            return 1
        print(found)
        return 0

    if args.config:
        settings = load_settings(args.config)
    elif args.dry_run:
        settings = builtin_settings()
    else:
        print("error: --config is required unless --dry-run", file=sys.stderr)
        return 2
    if args.mode:
        settings.mode = args.mode
    if args.max_rounds is not None:
        settings.max_rounds = args.max_rounds
    if not args.dry_run and settings.max_request_bytes > 20000:
        print(
            "warning: max_request_bytes is above 20000; llm.asm rejects HTTP bodies over 24 KiB",
            file=sys.stderr,
        )
    client = ScriptedClient() if args.dry_run else HttpClient()
    result = run_session(settings, args.task, client, run_dir=args.runs_dir)
    print(f"stopped: {result.reason}")
    print(f"approved: {str(result.approved).lower()}")
    print(f"run: {result.run_dir}")
    return 0 if result.reason != "error" else 1
