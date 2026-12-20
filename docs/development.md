# Development lifecycle for LLM experiments

Based on repo-lifecycle 1.0.0. This is the current operating guide for all contributions. Use the same process for manual, assisted and automated changes. Authority follows the assigned responsibility and approved scope. Access to a credential or a bypass does not grant authority.

## 1. Start here on every change

Read [contributor responsibilities](../CONTRIBUTING.md), the [research workflow](../README.md) and the latest [decisions](journal/journey.md). This guide governs engineering and review. A frozen protocol governs the scientific comparison. Record conflicts before changing either. Commands below assume the repository root.

- Read the current assignment, applicable repository and directory instructions, recent decisions and affected interfaces. Identify the requested outcome, non-goals, acceptance criteria and authority to edit, commit, publish, deploy or spend. Check again after handoffs and upstream changes.
- From the repository root inspect `git status --short --branch`, `git branch -avv`, `git worktree list` and `git remote`. When HEAD exists, inspect `git log -5 --oneline` and record the starting SHA. Check both staged and unstaged changes. Protect unrelated work. Never silently reset, clean, stash or stage another effort.
- Use the latest explicitly accepted decision for its scope. An example, a proposal or the presence of code is insufficient to establish approval. Resolve incompatible requirements before the affected action. Record material questions (Q1), concerns (C1) and blockers (B1) with a recommended resolution. Continue independent safe work.
- Define one independently reviewable outcome per effort. State the requirement IDs, assumptions, interfaces, failure cases, verification plan and recovery path. Identify any behavior, data, dependency or compatibility changes up front.

## 2. Responsibilities and permissions

The owner reviews and merges contributions and decides publication, scientific approval and spending separately. The research author owns specifications and analyzes evidence. The implementation author owns code, runtime verification and run records. Use [direct a-talk handoffs](../CONTRIBUTING.md#direct-research-and-implementation-correspondence). Peer messages confer no authority. Record owner approval in the journey before a new specification, freeze, change, paid work or risky or irreversible step. Whoever performs either assignment follows this guide. Local commits for coherent specifications and increments are part of the assignment. Owner decision DEV-PR-002 (2026-12-20) grants all assigned contributors standing permission to publish their own effort branches and open pull requests after rigorous lifecycle review, regardless of contributor identity or tool. Owner alone merges and controls main/develop, deployment, publication outside assigned scope and expenditure.

- The change author prepares the diff, evidence and handoff. The designated reviewer evaluates correctness, risk and omissions. Only the designated owner accepts or merges. No self-approval. If no independent review is available, mark the change awaiting review.
- Commit, publication, integration, deployment and spending are distinct decisions. Apply documented standing authorization within scope. If it is missing, prepare the next step and identify who must decide.
- Keep repository settings, branch protections, secrets, production access and destructive operations under explicit owner control. Do not bypass protections to resolve a blocked change.

## 3. Branches and history

**Initial state at adoption, 2026-12-18.** The first commit `f94d38bd146ce1e5d01d7b758d02d8b44a7e90cb` established the workflow on `docs/experiment-workflow`. The local branch `docs/development-lifecycle` builds on that commit. The observed remote `origin` advertised no heads. There was no local integration branch. Recheck this history before using the setup instructions.

**Until integration exists.** Use the owner-designated local documentation tip as a temporary base for a new effort. For work depending on this guide, use its exact delivered commit. Record the full SHA and dependency. Keep commits local. If no base is established for an independent effort, resolve that choice with the owner before branching. Do not create unrelated histories.

**First publication, subject to owner approval.** Recheck `git ls-remote --heads origin`. If it succeeds with no heads, the proposed setup is for the owner to review the existing root, seed `main` and `develop` at that same root, then publish the effort branch and review `docs/development-lifecycle` into `develop` as the first PR. The root is already the common ancestor and is excluded from that PR. If remote history exists, reconcile it with the owner first. A failed lookup leaves the state unknown.

**Established workflow.** Use `origin/develop` as the integration base and `develop` as the ordinary PR target. Reserve `main` for owner-reviewed promotion from `develop`. No direct commits to either shared branch after initial setup. For example, after authorized refresh with `git fetch origin develop`, use `git switch -c fix/score-denominator origin/develop` for a new independent fix. For a dependent change from its verified tip, use `git switch -c feature/score-report fix/score-denominator`. Initially target the second PR at `fix/score-denominator`.

| Change | Branch | Review boundary |
| --- | --- | --- |
| New behavior or refactor | `feature/<slug>` | One capability or independently testable refactor |
| Correction | `fix/<slug>` | Reproduction, correction and regression check |
| Standalone documentation or design | `docs/<slug>` | One coherent decision, specification or guide update |

Use a unique lowercase hyphenated slug. Include related tests, documentation and decision records with their change. Give independent writers separate branches and worktrees. Never force-push, delete branches or rewrite shared history. Supersede abandoned work by recording its replacement.

1. **Independent work.** Confirm the integration ref and its freshness. When authorized, fetch the named remote and branch. Create the effort branch at the verified commit. Record the base branch and SHA. If offline, label the base unverified and recheck before publication.
2. **Dependent work.** If B needs open A, branch B from A's recorded tip. Target B's PR at A. Record the parent PR, tip and dependency. Review only the incremental diff. Keep independent changes off the stack. Hold B open until A lands. Do not merge B into A. If review policy only allows the integration branch as target, keep B local until its dependency lands.
3. **Parent lands.** Verify its actual merge commit on integration. Retarget B to integration and inspect the new diff. If parent commits appear again or the base changed incompatibly, create a fresh branch from integration and transplant only B's reviewed changes. Link the replacement and retain the old branch. Repeat verification and review. If A is rejected, pause dependent integration and reassess B.
4. **Conflicts or rejection.** Resolve on the effort branch under the project's permitted history strategy. Preserve the intent of both sides. If unclear, stop the affected edit. Respond to review with small follow-up commits. Recheck the final diff and all required checks on the new tip.

## 4. Implementation standards

- Prefer the simplest change meeting the contract. Reuse maintained dependencies when suitable. Explain material trade-offs before adding infrastructure. Keep interfaces narrow, logic testable and external services behind explicit boundaries.
- Specify input and output types, units, valid ranges, errors, defaults and compatibility. Keep configuration separate from behavior. Use portable project paths. Keep costly capabilities opt-in. Pin dependencies and record the resolved environment.
- Validate external input, handle failure explicitly and preserve diagnostic context. Log meaningful milestones without secrets. Bound external calls, retries, time and resource use. Retry writes only with safe idempotency or explicit reconciliation.
- Measure before optimizing. Compare equivalent workloads under recorded conditions. Check that correctness survives the change. For data or API migrations, document affected consumers, compatibility window, backups where needed, recovery and verification before rollout.

### Project conventions

- Use uv for Python, a project-local environment and committed lockfile. Declare dependencies in the project. Centralize data, asset, output and cache paths in `config.py` before downloading anything. Use `data/` and `assets/` for project downloads.
- Before implementation protect secrets, environments, caches, data, assets, outputs and scratch in both `.gitignore` and `.dockerignore`. Check actual exclusions. Keep throwaway probes in `scratch/` with saved results. Keep private operator steps under `scratch/hitl/`.
- Reserve unique attempt IDs and paths before concurrent writes. Preserve every failed attempt. Use durable storage, manifests and checksums for evidence needed after handoff. Never rely on an ignored directory as the only copy.

## 5. Verification and commits

For every requirement, connect the behavior to observable evidence. Use the following record in the PR or linked change report.

| Requirement | Expected result and tolerance | Check or command | Observed result and evidence | Revision and environment |
| --- | --- | --- | --- | --- |

| Stage | Required evidence and pass condition |
| --- | --- |
| Every change | The staged review below covers the intended diff only. All applicable links resolve, no secrets or private identifiers remain, and the whitespace check exits zero. |
| Documentation and specifications | Inspect changed Markdown, linked files and examples. Verify requirement IDs, decision history, command status and consistency across entry points. For a protocol, recompute matrix size, check referenced digests and hand-score one fixture including a failure case. |
| First implementation | Supply the project manifest, lockfile, test setup, regression fixtures and exact clean setup and smoke commands. There was no application or test runner at adoption. |
| Code commit and pre-push once code exists | The implementation author runs `uv run pytest` from the root. Require exit zero, meaningful test collection and no required cases skipped. Also run applicable repository CI commands. Record any optional skips. |
| Training or inference changes | Before scaling, exercise one tiny end-to-end path, a controlled failure and recovery. Verify outputs and resource estimates against the frozen specification. |
| Redeployment | Repeat the required suite and smoke checks on the target at the deployed revision. Archive the environment and results. |

A documentation-only research commit requires the document checks. If publication needs runtime checks, obtain matching results from the implementation author before publishing. Never report project tests as passing when a suite does not exist.

- Test ordinary, boundary and failure paths. For a fix, capture a failing case on the original revision and show the same case passes after correction. If reproduction is unsafe, use a safe fixture and state its limits.
- Before each authorized commit, select only intended files or hunks. Inspect `git diff --cached --name-status`, `git diff --cached` and `git diff --cached --check`. Review new files, unexpected removals, generated content, secrets and identifying information. Preserve unrelated staged work. Use an isolated worktree if it cannot be separated safely.
- Run required checks on exactly the candidate content. Exclude unrelated working changes from verification. Record commands, results, skipped checks and reasons. A failed or unavailable required check blocks advancement at its defined stage. Distinguish unavailable, skipped and inapplicable checks from passes.
- When authorized to commit, make a small atomic commit that leaves the project usable. Use an imperative title and a body explaining why, affected requirements and verification. Follow repository attribution rules truthfully. Never invent authorship. Record the resulting commit ID in the handoff and PR. If a commit hook changes the candidate, recheck the resulting tree before using it.
- Before publication, verify the final tip, review the entire change range including all outgoing commits, confirm the destination and rerun required checks. Never publish secrets, private logs, local paths or unapproved artifacts. If exposed, stop publication, inform the owner and follow credential incident procedures.

## 6. Pull requests and integration

Publish only the assigned branch when authorized. If publication is pending, hand off the local commit or, when commit authority is absent, a reviewed working diff including new files. Supply draft PR text. Do not stage changes without permission to modify the index.

### PR description

| Field | Required content |
| --- | --- |
| What and why | Requirement IDs, behavior before and after, rationale and exclusions |
| Review range | Base and head refs with exact SHAs, parent PR if any, dependent work and review order |
| Evidence | Reproducible commands from a clean checkout, expected and observed outcomes, environment and artifact locations |
| Gaps and risks | Uncovered cases, skipped checks, compatibility, rollout, rollback and pending decisions |

### Acceptance

The reviewer checks scope, requirement coverage, negative cases, CI and evidence for the current head. Unresolved blocking comments, stale checks or an unexpected diff prevent integration. After any tip change, reassess approvals and checks. Record the accepted SHA and merge result. Never describe a local commit or an open PR as merged.

Use merge commits to retain ancestry under the proposed hosting policy. The owner should require PRs on `develop` and `main`, disable branch deletion and force pushes, and configure required checks as they become available. These are policy expectations. Verify actual enforcement independently.

For a PR from a local tip into integration, inspect `git diff --stat origin/develop...HEAD` and `git diff origin/develop...HEAD` after refresh. Substitute the actual parent ref for a stacked PR. After the owner merges, confirm the accepted change is present, record the integration SHA and revisit dependent branches. A release requires a separate promotion PR and verification of the promoted revision. No release or deployment is implied by integration.

## 7. Operations, recovery and closure

- For costly, long, irreversible or shared-environment work, identify the operator, approved scope, time and cost bounds, preflight, stop triggers, recovery and teardown owner. Keep private commands in ignored storage. Preserve redacted logs, environment and exit status per attempt.
- Deploy only the approved artifact or revision to the named target. Verify configuration, health and the user-visible path. Stop on breached limits or unexpected results. Preserve evidence before rollback. A code revert alone may leave data or external state unchanged.
- For a regression after integration, identify the last verified state. Propose a corrective or revert PR against current integration with a regression test. Coordinate dependent changes and data recovery. Follow the same review process and confirm restoration on the affected target.
- Append dated decisions and outcomes to [the journey](journal/journey.md). Include requirement or decision IDs, rationale, alternatives, evidence, limitations and next owner. Link superseding decisions without erasing history. Update current usage documentation with the behavior it describes.
- At handoff state branch, base, commit, PR or local status, changed behavior, exact verification, open risks and next action. After merge provide a reproducible way to try the change. Distinguish verified locally, integrated, deployed and verified on target. Never claim an unobserved state.
