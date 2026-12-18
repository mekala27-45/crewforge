"""Project scaffold generation for a multi agent team."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .policy import DEFAULT_POLICY, ROLES
from .router import ROLE_DUTIES

ROLE_CARDS = {
    "planner": (
        "Turn one goal into ordered steps. Name an owner and an acceptance "
        "check for every step. Flag cost, access, and deadline risks early."
    ),
    "researcher": (
        "Gather evidence before opinions. Compare at least two options, "
        "record source and date for each claim, and separate fact from guess."
    ),
    "builder": (
        "Ship the smallest complete slice. Run it end to end, keep changes "
        "reviewable, and write down how to reproduce the result."
    ),
    "reviewer": (
        "Try to break the work. Check correctness, security boundaries, "
        "failure modes, and whether every reported number was really run."
    ),
    "router": (
        "Assign each step to exactly one role. Record the reason for the "
        "assignment so later runs can audit the decision."
    ),
}

PLAYBOOKS = {
    "kickoff": (
        "# Kickoff\n\n"
        "1. Restate the goal in one sentence.\n"
        "2. List constraints: time, budget, data, and access.\n"
        "3. Route the task and record assignments.\n"
        "4. Define the acceptance check before building.\n"
    ),
    "tool-use": (
        "# Tool use\n\n"
        "1. Every tool call goes through the gateway first.\n"
        "2. Approval required actions need a scoped approval for the exact target.\n"
        "3. Secrets never travel inside tool arguments.\n"
        "4. Check the audit chain after each run.\n"
    ),
    "review": (
        "# Review\n\n"
        "1. Re-run the demo from a clean checkout.\n"
        "2. Read the trace and confirm each gateway decision.\n"
        "3. Record known limits next to the results they affect.\n"
    ),
}


def _slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    if not slug:
        raise ValueError("project name must contain a letter or digit")
    return slug


def init_project(path: Path, name: str, *, force: bool = False) -> list[Path]:
    """Create a team project scaffold. Returns created file paths."""
    slug = _slug(name)
    if path.exists() and any(path.iterdir()) and not force:
        raise FileExistsError(f"{path} already exists and is not empty, pass force to reuse it")
    created: list[Path] = []

    def write(relative: str, content: str) -> None:
        target = path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        created.append(target)

    config = {
        "name": slug,
        "version": 1,
        "roles": list(ROLES),
        "policy_file": "policy.json",
        "memory_dir": "memory",
        "trace_dir": "traces",
        "runtime": "local-mock",
    }
    write("crewforge.json", json.dumps(config, indent=2) + "\n")
    write("policy.json", json.dumps(DEFAULT_POLICY, indent=2) + "\n")
    for role in ROLES:
        write(
            f"agents/{role}.md",
            f"# {role}\n\nDuty: {ROLE_DUTIES[role]}\n\n{ROLE_CARDS[role]}\n",
        )
    for playbook, content in PLAYBOOKS.items():
        write(f"playbooks/{playbook}.md", content)
    write(
        "memory/README.md",
        "# Memory\n\nStore durable project notes here, one topic per file. "
        "Keep secrets and personal data out of this directory.\n",
    )
    write("traces/.gitkeep", "")
    write(
        "README.md",
        f"# {slug}\n\n"
        "A multi agent team project scaffolded with crewforge.\n\n"
        "Roles live in `agents/`, shared procedures in `playbooks/`, "
        "the tool permission policy in `policy.json`, durable notes in "
        "`memory/`, and run traces in `traces/`.\n",
    )
    return created
