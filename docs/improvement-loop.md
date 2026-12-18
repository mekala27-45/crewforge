# Improvement loop

Multi agent workflows fail in patterns. The improvement loop turns those
patterns into measured change instead of prompt tweaks nobody can verify.

## Flow

1. Failure intake. Each failure is normalized, secret shaped values are
   redacted before storage, and a deterministic classifier assigns a
   root cause bucket: timeout, tool policy, missing context, wrong tool,
   format, quality, or unknown.
2. Proposal. The dominant bucket gets a concrete draft change: a prompt
   rule, routing rule, policy rule, or checklist step. Duplicate
   proposals are rejected by content fingerprint.
3. Replay. Saved cases are scored under the baseline and the candidate.
   Promotion needs a minimum case count, a minimum mean gain, no
   regressions beyond the allowance, no safety failures, and a token
   increase inside the budget. A mean gain that hides a regressed case
   does not pass.
4. Promotion gate. The approver must differ from the proposer. High risk
   changes need an explicit risk acknowledgement. The record keeps the
   previous version, so rollback restores a known state with a reason.

## Run it

```bash
python -m crewforge improve
python -m crewforge improve --json
```

The demo ingests sample failures, drafts a proposal for the dominant
cause, replays saved cases, and prints the decision with the evaluation
scenarios. The evaluation covers the traps: hidden regression, token
blowup, safety failure, flat scores, and too few cases, plus benign
controls that must still promote.

## Forward validation

Replay uses saved cases. After promotion, `forward_validate` compares
the live window with the baseline window: failure rate with a Wilson
interval, and token cost per run. Too few live runs means watch. A live
interval sitting entirely above the baseline plus allowance means
rollback. A token blowup with no failure rate improvement also means
rollback. The recommendation is evidence for a person, who still makes
the rollback call through the gate.

## Limits

- Classification is keyword based triage. It groups failures for review;
  it does not prove the root cause.
- Replay scores come from the caller. The loop checks the arithmetic and
  the decision rules, not the quality of the scoring itself.
- Loop state persists as one versioned JSON document through
  `save_loop` and `load_loop`. Approval expiry and multi reviewer sign
  off are follow up work.
- Proposal drafts are templates per root cause. A person edits and owns
  the final wording before replay.

## Roadmap

- Persist failures, proposals, and decisions next to run traces.
- Import failures directly from gateway audit logs and run traces.
- Per role and per task type replay slices with confidence intervals.
- Scheduled forward validation reports wired to live run traces.
