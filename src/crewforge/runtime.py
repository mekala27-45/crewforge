"""Local mock runtime.

Executes a routed workflow without any network or model calls. Tool
effects are simulated, but every call still passes the real gateway, so
approval gates, policy denials, and the audit chain behave exactly as
they would in front of live tools.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .policy import ToolGateway, make_approval
from .router import route_task

# Deterministic simulated tool calls per role. Targets are fixed so a
# scoped approval can be minted for the exact call before the run.
ROLE_TOOL_CALLS: dict[str, list[tuple[str, dict[str, Any]]]] = {
    "planner": [],
    "router": [],
    "researcher": [("http_get", {"url": "https://example.com/research-notes"})],
    "builder": [
        ("read_file", {"path": "README.md"}),
        ("write_file", {"path": "output/result.md", "content": "workflow result\n"}),
    ],
    "reviewer": [("read_file", {"path": "output/result.md"})],
}


def load_policy(project: Path | None) -> dict[str, Any] | None:
    if project is None:
        return None
    policy_file = project / "policy.json"
    if policy_file.exists():
        return json.loads(policy_file.read_text(encoding="utf-8"))
    return None


def run_workflow(
    task: str,
    *,
    project: Path | None = None,
    approved_tools: list[str] | None = None,
) -> dict[str, Any]:
    approved_tools = approved_tools or []
    gateway = ToolGateway(load_policy(project))
    assignments = route_task(task)
    steps: list[dict[str, Any]] = []
    blocked = 0

    for assignment in assignments:
        calls: list[dict[str, Any]] = []
        for tool, arguments in ROLE_TOOL_CALLS.get(assignment.role, []):
            approvals = (
                [make_approval(assignment.role, tool, arguments)]
                if tool in approved_tools
                else []
            )
            decision = gateway.evaluate(
                assignment.role, tool, arguments, approvals=approvals
            )
            if not decision.allowed:
                blocked += 1
            calls.append(
                {
                    "tool": tool,
                    "arguments": {k: v for k, v in arguments.items() if k != "content"},
                    "decision": decision.to_dict(),
                    "simulated_effect": "executed" if decision.allowed else "not executed",
                }
            )
        steps.append(
            {
                "role": assignment.role,
                "duty": assignment.duty,
                "reasons": assignment.reasons,
                "tool_calls": calls,
                "output": f"{assignment.role} step complete for task: {task}",
            }
        )

    run_id = hashlib.sha256(
        json.dumps({"task": task, "steps": [s["role"] for s in steps]}, sort_keys=True).encode()
    ).hexdigest()[:12]
    trace = {
        "run_id": run_id,
        "task": task,
        "runtime": "local-mock",
        "steps": steps,
        "blocked_calls": blocked,
        "audit_entries": gateway.audit.entries,
        "audit_chain_valid": gateway.audit.verify(),
    }
    if project is not None:
        trace_dir = project / "traces"
        trace_dir.mkdir(parents=True, exist_ok=True)
        trace_path = trace_dir / f"run-{run_id}.json"
        trace_path.write_text(json.dumps(trace, indent=2) + "\n", encoding="utf-8")
        trace["trace_file"] = str(trace_path)
    return trace
