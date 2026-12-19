# Iteration review | Experiment, base revision, iteration ID and date

Fill in the review from evidence. End with the next direct a-talk message or a closure decision. Mark missing evidence explicitly.

## What happened

- Identify the question, frozen spec path and digest, attempt IDs, code commit, actual configuration and evidence locations.
- State authorized scope, time and cost ceilings, cumulative use, remaining resources and outstanding billing or monitoring.
- Report status independently for execution, measurement validity and scientific outcome. Include row counts, failures, per-seed estimates and uncertainty.
- Compare the promised implementation with code at the deployed revision. Cite files, symbols, line ranges, relevant tests and logs. Flag unverified deployment identity.
- Document contamination, confounding, model or data drift, metric changes and selection effects. State exactly which conclusions survive.

## Why and what next

| Explanation | Evidence for and against | Distinct prediction | Cheapest distinguishing observation | Decision by outcome |
| --- | --- | --- | --- | --- |

Cite external sources at the point of use. Explain how versions and experimental conditions match. Prefer checking saved evidence before spending. State what could overturn the recommendation.

Choose one disposition and explain why it beats alternatives.

- **Close or checkpoint.** List outstanding gaps, durable evidence, live jobs, schedules, costs, teardown owner and resume conditions.
- **Request evidence.** Name the minimum missing files or observations. State what can already be concluded.
- **Reanalyze.** Name the saved inputs, exact calculation, checks and output. Preserve original metrics. Label post hoc analyses.
- **Correct implementation.** Identify the violated requirement, affected attempts, minimal fix, failing regression case and expected result. Preserve the frozen protocol. Assign new attempt IDs for affected rows.
- **Change design.** Provide a complete proposed successor spec, explicit differences, preserved controls, comparability limits and confirmation plan. Record approval separately.

## Incremental specification

| Requirement ID | Before | Required change or diagnostic | Unchanged controls | Acceptance test and tolerance | Evidence to return |
| --- | --- | --- | --- | --- | --- |

Specify exact inputs, units, numerical boundaries including ties, permitted matrix rows, invalidation rules, caps and stop decisions. Name the required preflight, rollback, recovery and cleanup where applicable. For a scientific change, reference the complete successor as authoritative.

## Direct a-talk handoff

Use the [correspondence rules](../CONTRIBUTING.md#direct-research-and-implementation-correspondence). Record the review path, exact inputs, frozen revision and digest, implementation commit, controls, checks, stop conditions, evidence request and approval citation in the review. Only request work within verified scope. Escalate missing approvals separately.

For a bounded action, post a REQUEST naming the input, action and completion criterion. For example, after substituting verified values and checking the word limit, use the following body.

> Check [requirement] against [revision] using [artifact]. Return [measurement] and [evidence-path] under [review-path]. Stop at [limit].

Record the tagged readback or reason for declining. Return completion with tagged INFO. For closure, document the decision and resume conditions. Only the opener may CLOSE. Summarize every message separately for the owner.
