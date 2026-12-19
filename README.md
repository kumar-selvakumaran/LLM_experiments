# LLM experiments

Each experiment gets one versioned specification that a fresh coding session can implement, test and evaluate without chat history.

## Before opening an experiment

Read [CONTRIBUTING.md](CONTRIBUTING.md) and the [development lifecycle](docs/development.md) before changing the repository. Use the [research record](templates/research.md) to document prior work and unresolved questions under `research/<topic>/`. If earlier evidence settles the decision, report it and stop there. Otherwise explain why the proposed test is the smallest one that can resolve the uncertainty.

## Where things belong

Create experiment directories on first use. The tree below illustrates one study.

```text
README.md                               Workflow and reading order
docs/journal/
  journey.md                            Dated decisions, evidence and unresolved gaps
  intentions.md                         Owner decisions with stable INT numbers
templates/spec.md                       Authoring checklist
experiments/
  E001-short-name/
    v001/
      spec.md                           Complete instructions for this revision
      inputs/                           Exact prompts, fixtures and small manifests
      matrix.csv                        Optional explicit list of planned runs
    reports/v001/
      R001.md                           One attempt, including failures
      findings.md                       Comparison, limitations and decision
src/                                    Shared implementation when needed
tests/                                  Shared tests and experiment-specific cases
scripts/                                Thin executable entry points
outputs/E001/v001/R001/                 Local evidence, exclude before use
scratch/                                Probes and private human-run steps
```

Start at the named specification. Read its referenced inputs at the same revision. The journal explains decisions and never silently overrides a frozen protocol.

- The research author owns experiment design, ambiguity resolution and the [specification](templates/spec.md).
- Implementation authors own implementation, verification, run records and reports within the specified scope.
- The owner resolves scientific pivots, reviews changes and decides whether to authorize paid work.
- Use one repository initially. Pin external implementations by full commit and include their interface contracts.
- Keep one source for each value. If a matrix exists, the specification defines its schema and references its rows.
- Add a generated index when needed. Keep status in dated records, avoiding manually synchronized summaries.

## From question to decision

1. **Design.** Assign a permanent experiment ID. Record intent, competing explanations and which result changes the decision.
2. **Review.** Resolve material Q, C and B items. Walk through one example manually, including its score and failure path.
3. **Freeze.** Record approval, revision and content digest in the journal. Include all normative input hashes. Never edit frozen inputs.
4. **Build.** Give the executor the spec path, revision and authorized scope. Require a mapping from each requirement to a test.
5. **Verify.** Run unit tests, a tiny end-to-end fixture and a failure case. Repeat on the target after redeployment.
6. **Run.** Record the implementation commit and resolved configuration. Enforce the authorized matrix, caps and stopping rules.
7. **Report.** Reconcile every planned row against attempts. Separate observations, interpretation, limitations and proposed follow-ups.
8. **Close.** Append the decision and evidence links. Record negative or inconclusive outcomes. Preserve earlier revisions and failed attempts.

A corrected implementation gets a new attempt and a documented impact assessment. A changed scientific choice gets a new complete revision before further runs. Mark post-result changes exploratory and specify fresh confirmation data where required.

## Reference notes

See the [initial study](docs/journal/journey.md). The [development lifecycle](docs/development.md) defines the working rules. Hosted protections and remote setup require separate verification.

## Direct iterations

Registered research and implementation sessions exchange requests and evidence directly through [a-talk](CONTRIBUTING.md#direct-research-and-implementation-correspondence). The research session compares the evidence and actual implementation against the frozen design, investigates alternative explanations, and returns one bounded recommendation. Use the [iteration handoff](templates/iteration.md) and [reference study](docs/journal/engineering-study.md).

Store research reviews at `experiments/<ID>-<slug>/reports/<base-version>/reviews/I001.md`. Give the coding session the review path and the exact specification it references. The executor returns evidence under a unique attempt ID. A review can end in closure or an evidence request without another run.
