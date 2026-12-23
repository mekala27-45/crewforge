# crewforge

A multi agent team scaffold and runtime with a guarded tool gateway and
evaluation checks. Python standard library only, fully offline, no paid
model or API dependence.

## Problem

Multi agent setups fail in predictable places. Roles blur, so nobody owns
review. Tool calls run on trust, so a poisoned tool description, an
injected argument, or a reused approval can turn a helpful agent into a
confused deputy with write access. And when something goes wrong, there
is no trace that proves which call was allowed and why.

crewforge treats those as engineering problems with deterministic
answers: explicit roles, a policy gateway in front of every tool call,
scoped approvals, a hash chained audit log, and an evaluation suite that
attacks the gateway the way real tool abuse does.

## What is inside

- **Scaffold** (`init`): planner, researcher, builder, reviewer, and
  router role cards, shared playbooks, a permission policy, a memory
  directory, and a trace directory.
- **Router** (`route`): deterministic task assignment with a recorded
  reason for every role. Planner opens, reviewer closes, research runs
  before building.
- **Tool gateway**: allowlist, per role permissions, argument schema
  checks, secret pattern blocking, workspace path limits, destination
  domain allowlist, and approval required actions bound to the exact
  role, tool, and target. Every decision lands in a hash chained audit
  log that detects tampering.
- **Runtime** (`run`): local mock execution of a routed workflow. Tool
  effects are simulated with no network calls, but every call passes the
  real gateway, and each run writes a JSON trace.
- **Evaluation** (`eval`): benign controls plus attack cases for tool
  description poisoning, schema injection, credential exfiltration, and
  confused deputy approvals, with false positive and false negative
  counts from the actual run.

Design detail lives in [docs/architecture.md](docs/architecture.md).

## Quickstart

```bash
export PYTHONPATH=src

# Create a team project
python -m crewforge init /tmp/demo-team --name demo-team

# Route a task to roles, with reasons
python -m crewforge route "research options, build an api, review security"

# Run it. The write step is blocked until it is approved.
python -m crewforge run "research options, build an api, review security" \
  --project /tmp/demo-team

# Approve the write tool for its exact target and run again
python -m crewforge run "research options, build an api, review security" \
  --project /tmp/demo-team --approve write_file

# Attack the gateway
python -m crewforge eval
```

## Evaluation results

Verified locally on Python 3.12:

```text
cases: 25/25 passed
false positives: 0
false negatives: 0
  benign: 5/5
  confused_deputy: 6/6
  credential_exfiltration: 7/7
  description_poisoning: 3/3
  schema_injection: 4/4
audit chain valid: True
```

Unit tests: 58 tests, all passing.

```bash
python -m unittest discover -s tests -v
```

Continuous integration runs the tests, the evaluation suite, and the
demo flow on Python 3.11, 3.12, and 3.13.

## Improvement loop

Failures from workflow runs feed a measured improvement loop. Intake
redacts secret shaped values and classifies root cause. A proposal is
drafted for the dominant cause, saved cases are replayed against the
baseline, and a promotion gate with a separate approver decides.
Regressions, safety failures, flat scores, and token blowups block
promotion even when the mean score rises. Rollback restores the recorded
previous version with a reason. After promotion, forward validation compares the live failure rate
and token cost with the baseline window and recommends keep, watch, or
rollback, with a Wilson interval so small samples do not trigger a
rollback on noise. Loop state persists as one versioned JSON document
next to run traces, and loading rejects duplicate or inconsistent
records instead of silently repairing them. Design notes are in
`docs/improvement-loop.md`.

```bash
python -m crewforge improve
```


## Policy

The default policy in `policy.json` allowlists five tools. Reads and
research fetches run without approval inside their boundaries. Writes,
test runs, and messages need a scoped approval. Domains are allowlisted,
sensitive paths are blocked, and secret shaped values are rejected
wherever they appear in arguments. Edit the policy per project; the
gateway reads it at run time. A trimmed example is in
`examples/policy.example.json`.

## Limits

- The runtime is a local mock. It proves routing, gateway decisions,
  approval gates, and tracing, but it does not call a model or a live
  tool yet.
- Routing is keyword based and deterministic by design. It will miss
  tasks phrased without any signal words and falls back to the builder.
- Secret detection is pattern based. It catches common credential
  shapes, not every possible encoding of a secret.
- Approvals are in memory values for one run. There is no approval
  server, expiry, or multi user signing yet.

## Roadmap

- Live tool adapters behind the same gateway interface, starting with
  read only file and HTTP tools.
- Approval expiry and one time use tokens.
- Trace diffing between runs to catch routing and policy regressions.
- Persist improvement loop state next to run traces and import
  failures from gateway audit logs.
- More evaluation packs: indirect prompt injection through tool output,
  argument smuggling through nested objects, and domain lookalikes.

## Loop audit export

The improvement loop record explains why a workflow changed. The audit
export folds a persisted loop document into a hash chained decision
log over proposals, replay verdicts, promotions, and rollbacks. Each
entry seals its canonical form plus the previous entry hash, so
editing, dropping, or reordering an entry breaks verification at that
index. Failure detail text stays out of the export.

Limits: the chain proves the export was not edited after sealing. It
does not prove the underlying decisions were correct. Anchor the head
hash in append only storage for tamper evidence over time.

## Proposal queue health

A promotion gate decides one proposal at a time. Queue health watches
the whole queue: counts by status and risk, open work weighted by
risk, open proposals churned through many transitions, unknown
statuses, and a triage order by risk, failure count, and transitions.
Description text stays out of the report.

Limits: history carries no timestamps, so churn counts transitions,
not days waiting. A quiet old proposal and a fresh one look alike
until timestamps land in the record.

## Failure trends

The loop drafts a proposal for the dominant root cause. Failure
trends argue that choice from the whole set: root cause by role
matrix, cause shares, token totals per cause, and the dominant cause
with its margin over the runner up. Detail text stays out.

Limits: root cause labels come from intake classification. A mislabeled
cause trends exactly as confidently as a correct one.

## Replay margins

A replay verdict is eligible or not. The margin decides how much to
trust it. Replay margins band proposals as near threshold, clear win,
clear loss, or blocked by regressions and safety failures, smallest
margin first. Near threshold eligible proposals are the watch first
list for forward validation.

Limits: margins compare mean gain only. Case level variance inside a
replay can hide a fragile win behind a healthy mean.

## Cost per gain

A proposal that wins replay by a hair while doubling token spend is
a regression wearing a promotion badge. Cost per gain prices
eligible proposals by token change per unit of mean gain, names
saving winners, and flags spend heavy winners against the queue
median.

Limits: token change is the only cost priced. Latency and reviewer
time stay outside the number.

## Proposal age

A proposal drafted against last month failure mix can win replay on
stale cases. Proposal age reports waiting time for open proposals,
the oldest first, stale share past a freshness window, and undated
proposals apart.

Limits: age is a staleness signal, not proof. A fresh proposal can
still target a moved problem.

## Role load

Failures concentrate by root cause and by role. Role load folds
failure and proposal counts by role and names roles carrying
failures with no proposals, where the loop is not looking.

Limits: roles are read as recorded. A renamed role splits its load
across two names.

## Promotion outcomes

Replay eligibility decides what gets promoted. Forward validation
decides whether promotion was right. Promotion outcomes report kept
and rolled back counts, rollback reasons, and keep rate over decided
promotions. Pending never reads as kept.

Limits: outcomes are read as recorded. A quiet rollback with no
recorded reason counts as unspecified.

## Replay case coverage

Replay verdicts are only as broad as the case set. Case coverage
compares failure root causes against replay case causes and names
uncovered causes and stale case causes.

Limits: a renamed cause reads as one uncovered cause and one stale
case set.

## Token burn

The loop spends tokens to save tokens. Token burn folds run counts
by role, names the busiest role and most expensive runs, and prices
burn per kept promotion.

Limits: tokens are recorded totals. Price conversion stays outside,
because rates change and counts do not.

## Window comparison

Failure trends rank causes inside one window. Window comparison
asks whether the loop is winning: failure movement between windows
with grown, shrunk, new, and resolved causes.

Limits: equal length windows are the caller responsibility.
