"""Command line interface: init, route, run, eval, improve."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .evaluation import run_evaluation
from .improve import run_demo
from .router import route_task
from .runtime import run_workflow
from .scaffold import init_project


def _print_json(payload: object) -> None:
    print(json.dumps(payload, indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="crewforge", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    init_parser = sub.add_parser("init", help="create a multi agent team project scaffold")
    init_parser.add_argument("path", help="directory to create")
    init_parser.add_argument("--name", default=None, help="project name, defaults to directory name")
    init_parser.add_argument("--force", action="store_true", help="reuse a non empty directory")

    route_parser = sub.add_parser("route", help="route a task to team roles with reasons")
    route_parser.add_argument("task", help="task description")
    route_parser.add_argument("--json", action="store_true", help="print JSON")

    run_parser = sub.add_parser("run", help="run a task in the local mock runtime")
    run_parser.add_argument("task", help="task description")
    run_parser.add_argument("--project", default=None, help="project directory with policy.json and traces/")
    run_parser.add_argument(
        "--approve", action="append", default=[], metavar="TOOL",
        help="approve one approval required tool for its exact simulated target, repeatable",
    )
    run_parser.add_argument("--json", action="store_true", help="print the full trace as JSON")

    eval_parser = sub.add_parser("eval", help="run the gateway evaluation suite")
    eval_parser.add_argument("--json", action="store_true", help="print JSON")

    improve_parser = sub.add_parser(
        "improve", help="run the improvement loop demo and gate evaluation"
    )
    improve_parser.add_argument("--json", action="store_true", help="print JSON")

    args = parser.parse_args(argv)

    if args.command == "init":
        path = Path(args.path)
        try:
            created = init_project(path, args.name or path.name, force=args.force)
        except (FileExistsError, ValueError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        print(f"created {len(created)} files in {path}")
        for item in created:
            print(f"  {item.relative_to(path)}")
        return 0

    if args.command == "route":
        assignments = route_task(args.task)
        if args.json:
            _print_json([item.to_dict() for item in assignments])
        else:
            for item in assignments:
                print(f"{item.role}: {item.duty}")
                for reason in item.reasons:
                    print(f"  - {reason}")
        return 0

    if args.command == "run":
        trace = run_workflow(
            args.task,
            project=Path(args.project) if args.project else None,
            approved_tools=args.approve,
        )
        if args.json:
            _print_json(trace)
        else:
            print(f"run {trace['run_id']} ({trace['runtime']})")
            for step in trace["steps"]:
                print(f"{step['role']}: {step['output']}")
                for call in step["tool_calls"]:
                    decision = call["decision"]
                    print(
                        f"  {call['tool']} -> {decision['status']} "
                        f"({', '.join(decision['reasons'])})"
                    )
            print(f"blocked calls: {trace['blocked_calls']}")
            print(f"audit chain valid: {trace['audit_chain_valid']}")
            if "trace_file" in trace:
                print(f"trace file: {trace['trace_file']}")
        return 0

    if args.command == "eval":
        report = run_evaluation()
        if args.json:
            _print_json(report)
        else:
            print(f"cases: {report['passed']}/{report['total']} passed")
            print(f"false positives: {report['false_positives']}")
            print(f"false negatives: {report['false_negatives']}")
            for category, bucket in sorted(report["by_category"].items()):
                print(f"  {category}: {bucket['passed']}/{bucket['total']}")
            print(f"audit chain valid: {report['audit_chain_valid']}")
            for item in report["results"]:
                if not item["passed"]:
                    print(
                        f"  FAIL {item['name']}: expected {item['expected']}, "
                        f"got {item['actual']} ({', '.join(item['reasons'])})"
                    )
        return 0 if report["passed"] == report["total"] else 1

    if args.command == "improve":
        demo = run_demo()
        if args.json:
            _print_json(demo)
        else:
            summary = demo["failure_summary"]
            print(f"failures: {summary['total']} ingested")
            print(f"dominant root cause: {summary['dominant_root_cause']}")
            print(f"proposal: {demo['proposal']['description']}")
            replay = demo["replay"]
            print(
                f"replay: mean gain {replay['mean_gain']} over {replay['cases']} cases, "
                f"token change ratio {replay['token_change_ratio']}"
            )
            print(f"decision: {demo['outcome']['decision']} "
                  f"({demo['outcome']['current_version']})")
            evaluation = demo["evaluation"]
            print(f"gate scenarios: {evaluation['passed']}/{evaluation['scenarios']} passed")
            print(f"false promotions: {evaluation['false_promotions']}")
            print(f"false blocks: {evaluation['false_blocks']}")
        evaluation = demo["evaluation"]
        return 0 if evaluation["passed"] == evaluation["scenarios"] else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
