# Contributing to LLM experiments

Start with the [development lifecycle](docs/development.md) and [research workflow](README.md). These apply to everyone. For design work read the [research](templates/research.md) and [specification](templates/spec.md) templates. For execution start from the assigned frozen specification and its exact inputs.

## Research and design

- Treat even an informal idea as a research question. Investigate proactively, including contrary findings. Give a concise evidence-based answer in discussion.
- For substantive reviews, keep a dated record under research/<topic>/ using templates/research.md. Reuse existing records, check their sources and append updates with explicit corrections. Avoid creating an experiment ID merely to store a literature review.
- First decide whether existing results resolve the decision, a reproduction is warranted, or a specific uncertainty merits new evidence. Explain that judgment. Recommend the cheapest discriminating test before proposing a larger study.
- Write complete protocols under experiments/<ID>-<slug>/vNNN/spec.md. Include the decisive evidence, limits and exact choices inline. A research record provides provenance. Execution must work without that record, other repositories' journals or chat history.
- Challenge the design before release. Construct a plausible false positive, a false negative and a failed run. Show how the specified checks detect or limit each. Walk through the analysis on a tiny fixture.
- Raise indexed questions, concerns and blockers with recommended defaults. Label proposed thresholds and cost assumptions. Never represent an unapproved design as frozen.

## Execution

- Design sessions prepare the handoff. Execution sessions implement the assigned revision within authorized scope. Do not start paid work from a design request.
- Verify input identities, run the specified checks and preserve every attempt. If new evidence challenges the protocol, report the conflict and pause the affected step. Keep the frozen comparison intact.
- Return deviations, uncertainty, costs, artifacts and unresolved issues. Separate operational success from evidence for the hypothesis.

## Owner-mediated research iterations

Identify the session role from the assignment. An idea, run review or follow-up design belongs to the research session. An explicit implementation assignment belongs to the coding session.

- For mediated review, use the [iteration template](templates/iteration.md) to reconcile actual evidence with the approved design, compare rival explanations and recommend the smallest discriminating next step. For critical work specify who runs each step, dependencies, dry run, limits, rollback, teardown and required logs.
- Read the applicable specification, referenced evidence and implementation. Investigate proactively. Write research records, decisions and specification updates only. Leave project code, tests, probes, jobs and monitoring to the coding session. Do not dispatch it. The owner relays both ways.
- Use templates/iteration.md for each research return. Keep each recommendation small. Include an exact relay message and evidence request. If the scientific protocol changes, also deliver a complete new version. Never use a patch alone as a scientific protocol.
- Coding session: implement the relayed scope. Respect the frozen revision and authorization. Return the requested evidence to the owner. Flag divergences instead of changing the question or thresholds. A research-side scope limit does not prevent assigned coding work.
- The workflow is self-contained. Local research-auto-review and research-hitl-dev skills may assist when available. State material limitations. Do not assume a scheduled loop, spending authority or communication channel between sessions.

## Before each base specification or incremental change

1. Recheck the repository root, active branch, worktree, staged changes, upstream state and current integration base. Read applicable instructions, README, recent decision records and the current templates. Inspect relevant implementation, tests, schemas, prior revisions and reports. Do this again after a handoff or concurrent change.
2. Use current repository standards. Resolve superseded decisions by date and explicit authority. Flag material conflicts or inaccessible upstream state. Preserve unrelated work and avoid editing a shared checkout concurrently.
3. Record the decision, evidence, affected requirement IDs, rationale and verification in the same change. Add a dated journey entry. Preserve frozen revisions.
4. Validate the scoped documentation diff, links, examples, identifiers, matrix counts, digest references, privacy and consistency with actual interfaces. Mark unbuilt commands. Leave project execution with the coding agent.
5. Make a focused local Git commit for each coherent base spec or increment, with a concise title, why, and accurate attribution. Follow the current branch and review process. Stage only intended paths. Recheck the staged diff and base before committing. Report commit ID, scope and outstanding checks. A commit does not imply scientific approval, publication or permission to run.
