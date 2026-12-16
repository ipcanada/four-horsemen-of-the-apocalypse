"""Shared board and the tag protocol that updates it."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

_TAGS = "PLAN|CODE|ISSUE|FINDING|QUESTION|DRAFT|DISPATCH|APPROVED"
_TAG = re.compile(rf"^({_TAGS})\s*:?\s*(.*)$", re.IGNORECASE)


@dataclass
class Dispatch:
    role: str
    task: str


@dataclass
class Board:
    task: str
    plan: str = ""
    code: str = ""
    draft: str = ""
    findings: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    approved: bool = False

    def apply(self, role: str, text: str) -> list[Dispatch]:
        dispatches: list[Dispatch] = []
        for tag, body in _sections(text):
            body = body.strip()
            if tag == "PLAN" and body:
                self.plan = body
            elif tag == "CODE" and body:
                self.code = body
            elif tag == "DRAFT" and body:
                self.draft = body
            elif tag == "FINDING" and body:
                self.findings.append(f"[{role}] {body}")
            elif tag == "QUESTION" and body:
                self.questions.append(f"[{role}] {body}")
            elif tag == "ISSUE" and body:
                self.issues.append(f"[{role}] {body}")
            elif tag == "APPROVED" and role == "critic":
                self.approved = True
            elif tag == "DISPATCH":
                dispatches.append(_dispatch(body))
        return dispatches

    def markdown(self) -> str:
        def bullets(items: list[str]) -> str:
            return "\n".join(f"- {item}" for item in items) if items else "- (none)"

        return "\n".join(
            [
                "# Board",
                "",
                "## Task",
                self.task or "(empty)",
                "",
                "## Plan",
                self.plan or "(none)",
                "",
                "## Findings",
                bullets(self.findings),
                "",
                "## Open questions",
                bullets(self.questions),
                "",
                "## Issues",
                bullets(self.issues),
                "",
                "## Code",
                self.code or "(none)",
                "",
                "## Draft answer",
                self.draft or "(none)",
                "",
                f"Approved: {str(self.approved).lower()}",
                "",
            ]
        )

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "task": self.task,
            "plan": self.plan,
            "code": self.code,
            "draft": self.draft,
            "findings": self.findings,
            "questions": self.questions,
            "issues": self.issues,
            "approved": self.approved,
        }
        _atomic(path, json.dumps(payload, indent=2) + "\n")
        _atomic(path.with_name("board.md"), self.markdown())

    @classmethod
    def load(cls, path: Path) -> Board:
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            task=str(data.get("task", "")),
            plan=str(data.get("plan", "")),
            code=str(data.get("code", "")),
            draft=str(data.get("draft", "")),
            findings=list(data.get("findings", [])),
            questions=list(data.get("questions", [])),
            issues=list(data.get("issues", [])),
            approved=bool(data.get("approved", False)),
        )


def _atomic(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _sections(text: str) -> list[tuple[str, str]]:
    current: str | None = None
    buf: list[str] = []
    out: list[tuple[str, str]] = []

    def flush() -> None:
        nonlocal buf
        if current is not None:
            out.append((current, "\n".join(buf)))
        buf = []

    for line in text.splitlines():
        match = _TAG.match(line.strip())
        if match:
            flush()
            current = match.group(1).upper()
            buf = [match.group(2)] if match.group(2) else []
        elif current is not None:
            buf.append(line)
    flush()
    return out


def _dispatch(body: str) -> Dispatch:
    lines = body.splitlines() or [""]
    head = lines[0].strip().split()
    role = head[0].lower() if head else ""
    rest = " ".join(head[1:])
    tail = "\n".join(lines[1:]).strip()
    task = "\n".join(part for part in (rest, tail) if part)
    return Dispatch(role=role, task=task)
