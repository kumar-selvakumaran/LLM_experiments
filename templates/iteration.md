# Iteration review | Experiment, base revision, iteration ID and date

Fill in the review from evidence. End with a short message the owner can relay unchanged. Mark missing evidence explicitly.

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

## Message for the owner to relay

> Review [ID and path]. Use [spec path, revision and digest] with [code commit]. Your authorized task is [one bounded action]. Keep [controls] fixed. Verify [tests and expected outputs]. Stop at [limits, deviations or decision]. Return [attempt IDs, paths, hashes, command and environment record, results, costs and job status] to the owner. [List any pending approval explicitly.]

For closure without further work, replace the message with the decision and resume conditions.
