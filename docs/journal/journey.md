# Journey

## 2026-12-18 | Designing the experiment handoff [Proposed]

Reviewed local snapshots of hjepa_agent (30b9d92) and agent_world (26f813a). Evidence below comes from documents and source inspection. No experiments were rerun.

| Evidence in the reference repositories | Consequence for this design |
| --- | --- |
| agent_world docs/journal/world-spec.md and tests/test_floor.py connect a directional shortcut to checks for orientation, seed determinism and motion visibility. | Specify both the unwanted shortcut and the useful signal that must survive. Test both. |
| hjepa_agent docs/journal/stage1-plan.md lists reuse choices. stage1-spec.md adds a consensus snapshot and data contract after earlier proposals. | Keep the development rationale separate. Deliver one complete executable revision. |
| hjepa_agent scripts/train.py checks real training steps and checkpoint recovery. A missing resume checkpoint can start fresh. | Define explicit recovery behavior. Require proof of restored state before counting a resumed run. |
| hjepa_agent tests/test_gate.py exercises collapse, weak probes and missing baselines. | Test rejection paths. Missing evidence cannot pass a scientific criterion. |
| hjepa_agent docs/journal/intentions.md INT-99 through INT-103 and cloud-iterations.md document the map-floor campaign. | Pin upstream changes, keep old controls, compare seeds and specify continuation criteria before seeing outcomes. |
| The campaign reported flat probes and weak localization. world-model-gaps.md G11 proposes competing explanations and a discriminating test. | Separate successful completion from hypothesis support. Close with a testable follow-up. |
| agent_world docs/journal/principles.md pivots and hjepa_agent INT-101 supersede older publication guidance in dev-workflow.md. | Date decisions and name the superseded rule. Preserve private material separately. |

**C1.** Historical instructions disagree about branches and journal publication. Proposed default follows the later owner decisions for review and scanning.

**C2.** A separate code-only clone solved an existing publication-history problem. Start with one clean repository and excluded private artifacts.

**Q1.** Should implementation live alongside specifications? Proposed default is yes, with pinned external code when a study requires it.

The local target had no commits on main at inspection. Remote state was not verified. No Git setup was changed.

## 2026-12-18 | Evidence before experiment design [Owner]

The owner requested skeptical, proactive prior-work research across Codex sessions. Added project guidance, a reusable research record and evidence requirements for specifications. A review can close a question without opening an experiment. The wider development workflow remains proposed.

## 2026-12-18 | Mediated experiment development [Owner]

The research session checks current repository standards on every change, reviews returned evidence and proposes one increment at a time. The owner relays decisions and specifications. The coding session handles implementation and project execution. Preserve the rationale and verification alongside each base specification or increment.

[Development practices](engineering-study.md) records how the reference implementations inform these checks. The initial local repository had no commits and the remote advertised no branches. The initial documentation establishes the workflow only. No experiment has been approved or launched.

## 2026-12-18 | DEV-001. One lifecycle for all contributors [Owner]

Use the same standards for a given change and assigned authority regardless of contributor identity. The [development lifecycle](../development.md) is the shared engineering guide. [CONTRIBUTING.md](../../CONTRIBUTING.md) holds the experiment responsibilities previously recorded in the tool entry point. The two tool entry files direct contributors to those same documents. A checkout contains the complete policy without personal tools.

The first local change uses docs/development-lifecycle from f94d38b. The remote advertised no branches at inspection. The proposed first publication retains the existing root as common ancestry. Integration setup, hosted enforcement and publication remain owner decisions. There is no executable suite in this documentation-only revision.

Review cases include the initial local branch, an independent fix, a dependent PR, a failed check and a post-merge correction. The documentation checks cover entry-point parity, links, unresolved fields, privacy, scope and whitespace. Future changes should revise the shared guide once and append the superseding decision here.

## 2026-12-18 | DEV-002. Direct a-talk correspondence [Owner]

The owner instructed sessions to correspond directly under the local a-talk policy. This supersedes the owner-forwarding requirement in the earlier mediated development entry. The research session owns design and analysis. The coding session owns implementation and run operations. Participants report each sent and received message to the owner. The owner approved listening to the implementation participant in this session.

Peer messages grant no authority. Only already authorized work within a frozen specification may proceed on a peer request without another decision. New specifications, freezes, changes, paid work and risky or irreversible steps require separate recorded owner approval. For each approval record the exact action, scope, limits and date, plus the revision and digest for a freeze. This entry authorizes the correspondence transition only.

[Contributor guidance](../../CONTRIBUTING.md) and the [iteration template](../../templates/iteration.md) define handoffs. Exclude scratch from Git and image builds. Check active instructions for stale wording, relative links, exclusions and staged scope. Service files remain private.

## 2026-12-18 | Fixed-depth coding and repair [Discussion]

The owner proposed progressively removing GPT-OSS-20B's final blocks and selected a coding agent that can run tests and revise. The [research review](../../research/gpt-oss-depth/prior-work.md) distinguishes that question from token similarity, adaptive exit and independent sampling. Public and private grading inputs require separation. No exact match was found in the reviewed literature. The candidate pilot is open for discussion. No protocol, approval or launch is recorded.

### Execution boundary [Owner]

The model requests runs. The coding session operates a restricted runner and screens submissions. The research session reviews evidence. The runner supplies only direct results or a generic safety rejection to the model. Any required approval is sought privately from the owner. No protocol freeze or execution authorization follows from this role decision.

### 2026-12-18 | Safety feedback wording

The owner flagged that the previous rejection could sound like an instruction to perform an unsafe action. Use exactly `Execution blocked by safety policy.` for a safety denial. Keep the specific operation, violated rule, raw output and remedial advice out of the model response. This changes the discussion wording only.

## 2026-12-18 | E001-D1. Draft authorization [Owner]

The owner requested collaborative auto-research through a valid run and approved Q1 to draft and locally commit [E001 v001](../../experiments/E001-gpt-oss-depth/v001/spec.md) on docs/gpt-oss-depth-research at 848600ba085d46da278804b8aa7adbe0f7340793. Use docs/e001-depth-pilot for the dependent change. The remote advertised no heads. No PR exists. The approval covers design only. Freeze, execution, spending, risky actions and publication remain separate.

The question concerns fixed depths 24, 23 and 22, one screened public test turn and a final submission. The coding session operates the runner and returns evidence. Research reviews it. A valid negative result completes the pilot. Rerunning to obtain a preferred sign would invalidate it.

## 2026-12-18 | DEV-003. Initiative and approval [Owner]

Every participant should proactively propose directions, alternatives and improvements, including outside the current execution scope. Identify the decision, evidence, strongest objection, cheapest useful check, cost and security implications. State a recommendation. Proposing an idea requires no permission.

Before acting, verify the scope already authorized. If cost, security or authority is uncertain, ask the owner privately first. Cite the applicable source and rule, summarize the requirement, describe what triggered it and identify the precise decision. Pause the affected action and continue independent authorized work. Silence and peer messages grant no approval. DEV-002 and the evaluated model's execution restrictions remain in force.

## 2026-12-18 | E001-R0. Design review [Research]

E01–E08 fix the pinned inputs, exact two-turn interface, restricted execution, comparison and evidence. An in-process decoder avoids serving overhead. The public-only feedback path avoids exposing the combined grader. Inspect the implementation before any live submissions. The simplest negative control is a constant program matching only the example.

Verified local document links, scope, identifiers, metadata pins, fixture arithmetic and matrix enumeration. There are 4 calibration and 72 scored episodes, 76 unique IDs and 622,592 possible episode tokens. The worked changes cancel. The first integer loss above ten points is 3/24. Missing rows prevent inference. No implementation or runtime tests yet. Task eligibility, software compatibility, isolation, throughput, current availability and total cost remain unverified. Next decision is owner review of the release and free Stage A.

## 2026-12-18 | E001-D2. Individual block contributions [Owner]

The owner clarified that the goal is to understand how individual layers contribute to distinct abilities across language models. This supersedes the proposed release decision in E001-R0. Keep v001 as a historical, unfrozen draft only. Do not implement or run it. The suffix intervention changes the readout depth and removes multiple blocks together. The primary comparison needs intact downstream processing, multiple tasks, controls for general impairment and replication across families. No pilot data have been observed.

## 2026-12-18 | E001-R1. What block ablation can show [Research]

The [expanded evidence review](../../research/block-ablation/prior-work.md) follows E001-D2 on 6bd947aff59fc0d11c68c2b48f7efe34e7ee8668. Prior studies report differential losses across broad tasks. The narrower candidate contrasts tracing with direct retrieval on matched programs. Selection on one sample and verification on fresh items reduce bias from scanning many blocks. A dependency under ablation is insufficient evidence of a unique mechanism or generality to all LLMs.

Checked seven primary sources and the scope of their interventions. Some authors and checkpoints overlap. No study was reproduced. No frozen design, implementation, paid resource or run was authorized by this review.

## 2026-12-18 | E001-D3. Matched operation pilot [Owner direction and research proposal]

After E001-D2 and R1, the owner asked to continue with the recommended first controlled study. [E001 v002](../../experiments/E001-gpt-oss-depth/v002/spec.md) is the draft on 88a675fb050179e4683f906bd579de7f7a77b45f. It proposes direct lookup versus three-alias tracing on paired synthetic programs using Qwen2.5-1.5B and SmolLM2-1.7B. The coding session independently proposed baseline-margin matching and digit token checks. Use intact downstream computation and exact single-block bypass for 52 tested blocks. Select separately on discovery and verify on fresh groups. Preserve the original v001 as historical.

The owner directed research and draft continuation. Freeze, free local implementation and any download, model inference, paid resources, security-sensitive changes or publication still require the applicable approvals. B01–B07 specify staged verification. Reviewed input pins, model forward source, controls, counts (4,320 discovery and 640 maximum confirmation forwards), candidate rules and the worked contrast. Neither the baselines nor compatibility have been measured. Results concern the paired operation and selected models, with residual difficulty and position confounds. The remote head check returned no heads. Local documentation-only change. No runtime execution or spend.

## 2026-12-18 | DEV-004. Integrated branches and separate worktrees [Owner policy]

PROJECT_POLICY.md authority updates 20261219T0050Z and 20261219T0120Z designate separate contributor worktrees and the original checkout as a develop reference. Each participant may push only to the branch of its own open PR. The owner exclusively opens PRs, merges and changes main/develop. Publication section excludes sensitive identifiers and secrets, except the owner's personal Git commit email as explicitly approved 20261219T0110Z. Verify the scope and scan outgoing changes before publishing. The original checkout is on develop at f94d38b. Research branch docs/e001-depth-pilot moved to its separate worktree with history preserved. The published parent stack was reported by the coding session; local tracking refs and worktree list were verified. No research push in this change.

## 2026-12-18 | E001-R2. Peer design review [Research]

The owner replied "continue" to the freeze and local A/B decision for the preceding draft 68d4f73. The implementation participant subsequently returned concerns F1–F9 before handoff. With two literal values, chance among literals is 0.5. Balanced root order and a joint-success gate per root order constrain the first-literal shortcut. Clarified matched-margin units, no-candidate and capability gates, approval-record schema, local evidence copy, and per-attempt call caps. CUDA determinism and candidate digit probability are explicit. This is still draft v002. The content changed before freeze, so confirm the final digest and stage authority with the owner.

Rechecked the intended 4,320 discovery and 640 maximum confirmation forwards. Verified two equal root-order strata per split and fixture scores by arithmetic. Runtime verification and model feasibility remain pending. Local evidence copies protect against worktree loss, with same-disk failure still possible.

## 2026-12-18 | DEV-005. Merged PR heads [Owner policy]

PROJECT_POLICY.md authority (20261219T0125Z) permits automatic deletion of merged PR heads in both repositories. This limited exception supersedes the earlier never-delete rule for merged heads only. Verify the actual integration ancestry and PR target after the parent merges. Owner-only integration remains in force. The peer reported that landing PR #5 is pending. No PR retarget performed before verifying the landing.

## 2026-12-18 | E001-D4. Hybrid execution split [Owner]

The owner selected hybrid local build and Lambda preflight/sweep, approving free local Stage A. Fixtures and implementation run on the laptop, USD 0 new charges, up to 120 minutes, 2 GiB additional dependency downloads and 10 GiB new disk. Checkpoint inference shall run on one Lambda A100 40 GB after separate paid approval. Proposed B/C ceiling three billed hours and USD 10 all-in, subject to availability, measured throughput, security, evidence sync and owner teardown. Lambda single A100 list rate on review was USD 1.99/hour, so three hours cost USD 5.97 before tax or extras. See https://lambda.com/pricing. Actual account quote and throughput remain unverified. Local resources support Stage A. B01–B05 scientific design is unchanged from 4ed4201. B06/B07 specify the selected device and cost boundary. Stage A authorized. B/C paid steps remain proposed. Record exact freeze and Stage A approval limits in the next entry after verifying this commit.

## E001-v002-A

2026-12-18 [Owner approval recorded by research author]. The owner selected "Hybrid: local build, Lambda preflight and sweep (Recommended)" in response to the question specifying free local Stage A authorization. This follows E001-D4. Freeze the exact E001 v002 file at the commit and SHA-256 below for implementation and free local verification only. B/C paid actions, checkpoint downloads and cloud operations require separate recorded approval. Implementation author may perform authorized fixes and tests within this frozen scope. Owner approval comes from the actual session reply, not a peer instruction.

```json
{
  "approval_id": "E001-v002-A",
  "stage": "A",
  "spec_commit": "1746cfe8199a57edd79e291aa3feb5457a9b5760",
  "spec_sha256": "a91e3d30688d0e622f4a938c187f49e463919d74b4435eed429005722aa7719d",
  "max_new_charges_usd": 0,
  "max_elapsed_minutes": 120,
  "max_download_bytes": 2147483648,
  "max_disk_bytes": 10737418240,
  "max_forwards": 0,
  "approved": true
}
```

## 2026-12-18 | E001-I001. Stage A return [Research]

[Review I001](../../experiments/E001-gpt-oss-depth/reports/v002/reviews/I001.md) reconciles implementation 992613c and R001 against frozen v002 (1746cfe) and Stage A approval a332297. Prepare and artifact hashes independently verified; 53 tests reported passed, exact suite output requested. 240 unique balanced prompts, zero real forward calls, zero new charges reported. No scientific result yet. Stage A evidence and local copy are preserved. Requested private paid-plan corrections and raw suite record through a-talk. Owner requested quote/availability; paid launch remains pending. No change to frozen spec.

## 2026-12-18 | E001-D5. Verified console choice and bounded paid authorization [Owner]

The owner supplied a console capture showing one A100 SXM4 40 GB, us-east-1, Lambda Stack 24.04, USD 1.99/hour base. Actual tax and NVIDIA driver were not displayed. A separate owner screenshot verified global inbound TCP 22 and ICMP only. Do not alter global firewall rules or expose an evaluation server. The owner confirmed availability of the configured matching private SSH key or SSH agent. Keep credentials, account identifiers, host addresses and fingerprints out of public artifacts. Require trusted host-key verification; any exception requires owner confirmation.

The owner created a dedicated experiment filesystem and explicitly approved attaching it for evidence only, at most 1 GiB added data. Keep checkpoint weights and runtime on the instance's temporary disk. Verify mount identity and capacity before writing. Verify local evidence copy and persistent snapshots; no unrelated filesystem access. Include incremental storage for up to 30 days in the total cap and report usage and retention decision to owner. Owner controls deletion and ongoing retention. Verify actual storage price before launch. If price is unavailable or the cost ceiling cannot be demonstrated, pause before launch.

The owner selected "Approve B and conditional C with these limits (Recommended)" in response to Q7. One instance, 180 billed minutes total including idle/setup/transfer/teardown, USD 10 all-in including tax and up to 30 days of incremental evidence storage. Allocate up to USD 9 for provider instance charges including tax and USD 1 for additional evidence storage. Reduce use or pause if any component would exceed its bound. Base three-hour compute cost USD 5.97. The owner retains console control and termination by deadline. No separate second rental in this approval. A successful preflight must complete within 60 minutes of launch and satisfy all B01–B07 requirements, security, target identity, tokenizer contract, parity, transfer, driver and remaining resources. Conditionally authorize C only when the measured projected end of work including sync is within 150 billed minutes, leaving 30 minutes reserved for teardown, and projected cumulative charges plus storage fit the cap. If any prerequisite fails, preserve evidence and request owner termination promptly. Corrected operator steps, approved deployment commit and verified quote/budget prerequisites are required before launch. The spec at 1746cfe remains frozen without edits. This entry records owner's actual choices and does not authorize a second attempt or new scientific comparison.

## E001-v002-B

2026-12-18 [Owner approval]. B scope is the exact selected instance and preflight only, subject to E001-D5. Limits below are the instance-charge allocation and cumulative remote bytes. Required prior Stage A completion at R001.

```json
{
  "approval_id": "E001-v002-B",
  "stage": "B",
  "spec_commit": "1746cfe8199a57edd79e291aa3feb5457a9b5760",
  "spec_sha256": "a91e3d30688d0e622f4a938c187f49e463919d74b4435eed429005722aa7719d",
  "max_new_charges_usd": 9,
  "max_elapsed_minutes": 60,
  "max_download_bytes": 12884901888,
  "max_disk_bytes": 26843545600,
  "max_forwards": 200,
  "approved": true
}
```

## E001-v002-C

2026-12-18 [Owner conditional approval]. C may execute the exact frozen discovery/confirmation matrix only after valid B and the measured feasibility, security, evidence and cost criteria of E001-D5. The 180-minute and 5,160-forward limits include B. No additional instance, changed scientific settings or new attempt is authorized.

```json
{
  "approval_id": "E001-v002-C",
  "stage": "C",
  "spec_commit": "1746cfe8199a57edd79e291aa3feb5457a9b5760",
  "spec_sha256": "a91e3d30688d0e622f4a938c187f49e463919d74b4435eed429005722aa7719d",
  "max_new_charges_usd": 9,
  "max_elapsed_minutes": 180,
  "max_download_bytes": 12884901888,
  "max_disk_bytes": 26843545600,
  "max_forwards": 5160,
  "approved": true
}
```

## 2026-12-18 | E001-P1. Owner-requested pause [Owner]

The owner explicitly asked to pause auto-research and will say when ready to resume. Suspend action on E001-v002-B/C and all new campaign implementation, inference, paid operations and checkpoint downloads until the owner resumes. Preserve approvals E001-D5/B/C as historical decisions, and preserve the frozen protocol at 1746cfe. No scientific changes. The pause request was sent directly through a-talk at 20261219T025350Z. At the checkpoint implementation worktree was clean at 992613c, with Stage A R001 verified and the paired evidence copy intact. The raw pytest log at the exact commit was independently inspected and its SHA-256 confirmed: 7ff5a64c6c6fa6be3b95b69f63e40051523e8936fa0865f6bf9a31d52435f668, 53 passed in 201.97 s and exit 0, clean before and after. This resolves the test evidence gap in I001.

No private rental session record or L01-L10 operator output was present; no instance launch or paid model forward was reported. Actual account state remains under owner control. The owner created an evidence filesystem; keep it intact and account for ongoing charges if it contains data. No project job or experiment-monitor schedule was started by research. Correspondence remains opted in.

Resume record: ignored scratch/auto-research/2026-12-18-e001-block-ablation/RESUME.md in the original checkout, SHA-256 d585e5b95db07980f686102ac3c84bf352dd9f886fe7ac5294f6d06d551dbcb8. It records exact revisions, evidence, roles, outstanding operator-plan fixes, price and security gates, and next steps. On resume verify current owner authority and actual code and plan status. Do not proceed until explicit resume.

Pause readback received at 20261219T025453Z; coding session completed the requested checkpoint at 20261219T025454Z. Verified its worktree is clean at 992613c. No deployment commit, merge, rental or filesystem write was reported. Remaining driver fixes and owner decision on integration are retained in the private resume document. The final resume file SHA-256 is 6a45579ba63eea79dcf9fb933d4b2fdbbcc1e8cd4ed850eda8f92e1f9c37007f, superseding the earlier checkpoint digest. Campaign paused; do not proceed.

## 2026-12-19 | E001-R3. Owner-requested resume [Owner]

The owner instructed "Resume auto-research for E001." This ends E001-P1's suspension and restores the previously approved, gated E001-D5/B/C scope. The frozen v002 remains unchanged at 1746cfe8199a57edd79e291aa3feb5457a9b5760 with SHA-256 a91e3d30688d0e622f4a938c187f49e463919d74b4435eed429005722aa7719d. No new rental or retry is authorized. Verify current account resources, corrected private operator plan, current quote, storage rate and host security before launch. Stage C remains conditional on B, the 150-minute projected work/sync boundary and 30-minute teardown reserve.

The owner explicitly authorized documentation-only cherry-picks of the reviewed documentation and approval commits from docs/e001-depth-pilot onto feature/e001-v002-stage-a, verification of identical behavior hashes to 992613c780131388790f1219d708fe4ac3233621, and a normal push only to that branch's existing draft PR #6. No integration merge, new PR or behavior change follows from this decision. Resolve approval incorporation and private driver fixes before the exact deploy commit and L01/L02 readiness handoff.

Recovery verification: the checkpoint and three returned R001 artifact checksums matched. Both contributor worktrees were clean. No private rental session record existed; current remote instance and financial state await owner confirmation. The peer reported its coding session closed during the pause; the owner was asked to reopen it. Recovered a-talk identity and resumed the required correspondence watcher. Public PR #5 is merged at 4bc115cf3dff7da42d8ff37d9456662481f0276f on develop and contains former parent tip 848600ba085d46da278804b8aa7adbe0f7340793. Draft PR #4 still targets that former parent; retarget its existing PR to develop after verifying the scoped review diff. PR #6 remains draft on the research branch. No integration or execution is implied.

## 2026-12-19 | E001-R4. L01 input and storage estimate [Owner]

The owner reported Docker Desktop started. Coding participant returned 25/25 passing tests for the revised remote helper in the networkless Ubuntu container; L01/L02 remain the launch prerequisites. A local L01 attempt 20261219T121517Z exited 2 before recording an approved quote, because pasted descriptions were provided to numeric price fields. No rental was reported. The input evidence shows zero running instances, two existing filesystems, an A100 base rate USD 1.99/hour and another same-region filesystem at 80.6 GB with displayed USD 3.70/week estimated charges. The latter implies about USD 0.197/GB per 30 days, an estimate rather than a verified standalone unit tariff.

The owner explicitly selected "Use $0.25/GB-month as a conservative budgeting estimate for the dedicated evidence filesystem, with the existing $1 storage cap and 1 GiB limit (Recommended)". This supersedes only the E001-D5 requirement to pause when the actual storage unit price is unavailable. Use USD 0.25/GB-month for L01 and the dedicated evidence filesystem, with actual charge uncertainty reported. At 1 GiB = 1.073741824 GB this estimates USD 0.269 for 30 days before tax. The existing USD 1 storage allocation and 1 GiB limit bind. Tax remains unverified; the driver uses its documented 10% compute allowance if tax is not shown. USD 1.99 x 1.10 x 3 h = USD 6.567. Keep all other approved B/C limits, mount-identity and trusted-host-key checks, L02 dry run, 30-minute reserve and owner termination. No additional rental or scientific change is authorized. Preserve the failed L01 attempt; repeat the free preflight with the numeric inputs. Incorporate this owner decision on the existing deployment branch under the documentation-only cherry-pick authorization in E001-R3 before paid launch.
