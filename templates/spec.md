# Experiment specification | ID, title and revision

Replace every instruction with a concrete decision. Explain inapplicable fields. Any unresolved choice affecting results, cost or permissions blocks the affected step.

## 1. Assignment

- State the question, decision this informs, scope, exclusions and authorized actions.
- Identify the parent study, revision, changes and evidence already seen. Label exploratory and confirmatory analyses.
- Give the repository root, base commit, required files and digest verification procedure. Include every required input or a reproducible retrieval method.
- List numbered requirements, their acceptance tests and required evidence. Name the exact deliverables and return location.
- Mark owner decisions, assumptions and verified facts separately. List Q1, C1, B1 as needed with defaults and resolution status.

## 1.1 Evidence and rationale

- Include the review date, search scope, material gaps and dated research record reference. Summarize the decisive evidence here.
- Cite primary sources with links and exact locations. Explain the closest match, strongest counterevidence and remaining uncertainty.
- Map each consequential choice to a source, measurement, owner constraint or explicit assumption. Explain departures from earlier methods.

| Choice | Exact value or rule | Evidence and location | Applicability or assumption | Risk if wrong and check |
| --- | --- | --- | --- | --- |

- Explain why reuse or reanalysis alone is insufficient. Identify the smallest discriminating comparison and justify any additional arms.
- Give one plausible false positive, false negative and operational failure. Specify how each is detected or limits interpretation.

## 2. Scientific design

- State the primary hypothesis, alternative explanations, directional predictions and a result that would disconfirm each.
- Define population, sampling unit, independent unit, treatment, control, ablations and fixed variables.
- Specify assignment, pairing, ordering, randomization and separate seeds for sampling, training and generation.
- Specify sample counts and rationale, repeats, precision or power target, comparison budget and limits on generalization.
- Enumerate every run ID, condition, seed, split, repeat and expected count. Give a formula and checked total.
- Identify shortcuts and leakage. Specify a negative control and a positive check for preserved signal.

## 3. Data and model contract

- Pin dataset release, access conditions, checksums, schemas, units, normalization, filtering, deduplication and split membership.
- Define contamination checks and forbidden overlaps. Specify when held-out labels become accessible and to whom.
- Pin model, tokenizer, adapter, provider, endpoint version and dependencies. State behavior if exact versions are unavailable.
- Include literal messages by role, rendering rules, whitespace, examples, tool schemas, context reset and retrieval corpus.
- Fix token budgets, truncation side, decoding, stop sequences, batching, concurrency, cache policy and retry semantics.
- For training, define initialization, objective, mask, reduction, optimizer, schedule, precision, accumulation, clipping and checkpoint selection.
- Give one exact input, rendered request, representative response, parsed record and hand-calculated score. Include a malformed case.

## 4. Analysis fixed before execution

- Define each metric mathematically, with direction, numerator, denominator, units, aggregation order and rounding.
- Distinguish primary outcomes from diagnostics. Define how timeouts, refusals, invalid outputs, missing pairs and ties count.
- Specify evaluator code or rubric, blinding, judge revision, order balancing, agreement checks and adjudication.
- Define the comparison, uncertainty method, resampling unit, seed, repetitions, confidence level and multiplicity adjustment.
- State the minimum meaningful effect and exact inequalities for support, rejection and inconclusive results. Cover boundary cases.
- Define invalidation, early stopping, continuation and retesting rules. Specify which metrics can be viewed during execution.
- List required tables and plots with axes, grouping and uncertainty. Keep individual seeds visible.

## 5. Implementation and runbook

- Map each requirement to a file, interface, test, expected value and tolerance. Identify reusable components and prohibited changes.
- Specify OS, shell, hardware minimums, package lock, local cache paths, environment variable names and access prerequisites.
- Give copyable commands from a stated directory for setup, validation, smoke test, launch, monitoring, scoring, reporting and cleanup.
- Mark commands to implement versus commands already verified. State expected exit codes, files and failure actions for each.
- Run a tiny offline fixture through the full pipeline. Test leakage, denominator errors, duplicate rows and missing baselines.
- Define resource estimates and hard caps for elapsed time, tokens, requests, storage and spend across retries. Define shutdown responsibility.
- Set monitoring intervals, alerts, maximum retries, backoff and terminal failures. State which operations are idempotent.
- Specify checkpoint identity and restored state. Distinguish resume from warm restart. Stop on a missing required checkpoint.
- Define a unique attempt directory. Never overwrite earlier evidence. Document the exact procedure for auditing incomplete runs.

## 6. Evidence and handback

- Define artifact paths, formats, field types, keys, allowed values, validation rules, retention, redaction and access.
- Capture experiment revision, input hashes, code commit, lockfile hash, environment, resolved config, seeds, commands and timestamps.
- Save per-example predictions and scores where permitted. Record token usage, latency, costs, failures and exclusion reasons.
- Reconcile planned rows with completed, failed, excluded and unattempted rows. Link retries to original attempts and prevent double counting.
- Provide a scoring command that reproduces the summary from saved evidence without new model calls.
- Return test results, deviations, evidence links and hashes, actual cost, primary comparison, uncertainty, decision and remaining gaps.
- Report engineering completion, scientific validity and hypothesis outcome separately. Identify any claims the evidence cannot establish.

## 7. Release check

A fresh agent must be able to enumerate runs, score the worked example, identify stop conditions and locate every dependency using only this package. Record the review result. If a material choice remains, return its ID and affected step to the author before proceeding.
