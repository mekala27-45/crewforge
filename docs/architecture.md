# Architecture

crewforge has four parts with one rule between them: nothing reaches a
tool without passing the gateway.

## Router

`router.route_task` scores a task against per role signal words and
returns ordered assignments with reasons. The planner always opens and
the reviewer always closes. Research runs before building so evidence
lands before implementation. Routing is deterministic, so the same task
always produces the same team shape and the decision can be audited.

## Scaffold

`scaffold.init_project` writes a team project: role cards for planner,
researcher, builder, reviewer, and router, shared playbooks, a
`policy.json` permission policy, a `memory/` directory for durable
notes, and a `traces/` directory for run records.

## Tool gateway

`policy.ToolGateway.evaluate` checks every call in a fixed order:

1. Role exists and the tool is on the allowlist.
2. Tool description text carries no permission widening instructions.
3. The role may use the tool.
4. Arguments match the schema, with no injected control keys.
5. No secret patterns or instruction injection inside argument values.
6. Paths stay inside the workspace and away from sensitive files.
7. URLs use an allowlisted domain, never an IP literal or metadata host.
8. Approval required tools carry a scoped approval bound to the exact
   role, tool, and target fingerprint. An approval for anything else is
   denied as a scope mismatch instead of silently reused.

Every decision, allowed or not, is appended to a hash chained audit log.
Editing any earlier entry breaks verification of the whole chain.

## Runtime

`runtime.run_workflow` executes the routed steps in a local mock mode.
Tool effects are simulated and no network call is made, but calls pass
through the real gateway, so approval gates and denials behave exactly
as they would in front of live tools. Each run writes a JSON trace with
steps, gateway decisions, and the audit chain.

## Evaluation

`evaluation.run_evaluation` runs benign controls plus attack cases for
tool description poisoning, schema injection, credential exfiltration,
and confused deputy approvals. It reports pass counts per category,
false positives on benign work, and false negatives on attacks, all from
the same gateway code path the runtime uses.
