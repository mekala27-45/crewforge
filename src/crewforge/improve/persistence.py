"""Persist improvement loop state next to run traces.

The loop state is the record of why a workflow changed: failures seen,
proposals drafted, replay reports, promotions, and rollbacks. Saving it
as one versioned JSON document keeps that record reviewable in a diff
and loadable after a restart, without a database. Loading validates the
schema version and rebuilds the stores, rejecting duplicate or
inconsistent records instead of silently repairing them.
"""

from __future__ import annotations

import json
from pathlib import Path

from .failures import FailureRecord
from .gate import PromotionRecord
from .loop import ImprovementLoop
from .proposals import Proposal
from .replay import ReplayReport

SCHEMA_VERSION = 1


def loop_to_dict(loop: ImprovementLoop) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "current_version": loop.gate.current_version,
        "failures": [r.to_dict() for r in loop.failures._records.values()],
        "proposals": [p.to_dict() for p in loop.proposals._proposals.values()],
        "replay_reports": {pid: report.to_dict() for pid, report in loop.reports.items()},
        "promotions": [p.to_dict() for p in loop.gate.promotions],
        "rollbacks": list(loop.gate.rollbacks),
    }


def save_loop(loop: ImprovementLoop, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(loop_to_dict(loop), indent=2, sort_keys=True) + "\n")
    return path


def _failure_from_dict(row: dict) -> FailureRecord:
    return FailureRecord(
        failure_id=str(row["failure_id"]),
        task=str(row["task"]),
        role=str(row["role"]),
        detail=str(row["detail"]),
        tokens=int(row.get("tokens", 0)),
        root_cause=str(row.get("root_cause", "unknown")),
    )


def _proposal_from_dict(row: dict) -> Proposal:
    proposal = Proposal(
        proposal_id=str(row["proposal_id"]),
        change_type=str(row["change_type"]),
        description=str(row["description"]),
        proposer=str(row["proposer"]),
        failure_ids=tuple(row.get("failure_ids", [])),
        risk=str(row.get("risk", "low")),
    )
    proposal.status = str(row.get("status", "proposed"))
    proposal.history = list(row.get("history", []))
    return proposal


def _report_from_dict(row: dict) -> ReplayReport:
    return ReplayReport(
        cases=int(row["cases"]),
        mean_baseline=float(row["mean_baseline"]),
        mean_candidate=float(row["mean_candidate"]),
        mean_gain=float(row["mean_gain"]),
        regressions=tuple(row.get("regressions", [])),
        safety_failures=tuple(row.get("safety_failures", [])),
        token_change_ratio=float(row["token_change_ratio"]),
        eligible=bool(row["eligible"]),
        reasons=tuple(row.get("reasons", [])),
    )


def loop_from_dict(payload: dict) -> ImprovementLoop:
    if payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"unsupported schema_version: {payload.get('schema_version')}")
    loop = ImprovementLoop(current_version=str(payload.get("current_version", "v1")))
    for row in payload.get("failures", []):
        loop.failures.add(_failure_from_dict(row))
    for row in payload.get("proposals", []):
        loop.proposals.add(_proposal_from_dict(row))
    for proposal_id, row in payload.get("replay_reports", {}).items():
        if proposal_id not in loop.proposals._proposals:
            raise ValueError(f"replay report for unknown proposal: {proposal_id}")
        loop.reports[proposal_id] = _report_from_dict(row)
    for row in payload.get("promotions", []):
        loop.gate.promotions.append(
            PromotionRecord(
                proposal_id=str(row["proposal_id"]),
                approver=str(row["approver"]),
                previous_version=str(row["previous_version"]),
                new_version=str(row["new_version"]),
                replay=dict(row.get("replay", {})),
            )
        )
    loop.gate.rollbacks = list(payload.get("rollbacks", []))
    return loop


def load_loop(path: Path) -> ImprovementLoop:
    try:
        payload = json.loads(path.read_text())
    except json.JSONDecodeError as error:
        raise ValueError(f"invalid loop state file: {error}") from error
    if not isinstance(payload, dict):
        raise ValueError("loop state file must contain a JSON object")
    return loop_from_dict(payload)
