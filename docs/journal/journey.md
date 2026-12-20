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

## 2026-12-19 | E002 contour-depth local-build authorization to draft [Owner/Research]

Owner accepted alignment candidate 2 after requesting 70–100 points (proposed radius 0.04) and said "Sounds good let's begin auto research for this". Record authority to prepare the E002 specification and conduct research/implementation review. [E002 v001](../../experiments/E002-contour-depth/v001/spec.md) specifies the CPU-only preview stage, with future B/C conditional. Research discussion carried from 20e2f220c0e537f3656d9eebb4ecafde295c424b onto independent docs/e002-contour-pilot from verified develop 4bc115cf3dff7da42d8ff37d9456662481f0276f; old branch preserved. Prior research evidence was retained for provenance. Exact freeze digest and Stage A coding authority await owner confirmation following draft review; actual prompt/viewer acceptance, real-model calibration, scored matrix and paid work remain separate gates. No code executed by research.

## 2026-12-19 | E002 vocal reasoning preference [Owner]

Owner requested that the candidate be as vocal as possible about reasoning. Update the draft [E002 v001](../../experiments/E002-contour-depth/v001/spec.md) and [alignment candidate 3](../../research/agentic-layer-ablation/contour-experiment-alignment.md) with a general instruction to verbalize decisions and feedback interpretation, while allowing open-ended solution methods. Capture the actual emitted trace in the viewer, with no separate verbosity score or mandated reasoning format. Exact effective prompt approval remains pending. The coding session was informed via a-talk during draft review.

## 2026-12-19 | E002 v001 independent draft review [Research/Coding]

Coding author returned five blockers against f31f70e, with scratch-only probes, via a-talk topic e002-contour-preview (20261219T172135Z). Addressed port collision (dynamic port), E001 coexistence (independent packages/ workspace without root manifest/lock changes), exact terminal and budget semantics, rational radius/tolerance and binary boundary tests, and restricted pinned Deep Agents profile. Added deterministic Monty clock/entropy defense, exact prompt and bridge accounting, fixture comparator reproducibility, startup timing, resource measurement and runtime tests. Sources checked include exact Deep Agents 0.7.53 SDK source, Inspect Agent Bridge, Monty 1.7.0 distribution docs and uv workspace docs. Peer reported 120-package lock resolution and float-only packing estimates 74–95 with small witness margins, not certified counts. Local Docker server responded to read-only version check. No project execution by research. New prompt includes owner's vocal-reasoning request; preview and paid gates remain. Await coding re-review and exact Stage A freeze.

## 2026-12-19 | E002-D1 owner approval of exact Stage A specification, conditional

Owner selected "Approve this exact revision and Stage A (Recommended)" in the corrected Q1 explicitly naming E002 v001 at commit 25c9c7fdfc94f751d17fd8a4e1a6636db79f14b9, SHA-256 695f0767d2f155ce1c2ab62dfb4b712d78ab1682b57c5e512f966742c780252a, conditional on successful coding re-review. This corrected selection supersedes the earlier Q1 that contained a transcribed digest error. Verify the exact committed and on-disk spec bytes. Authorized only upon successful re-review: CPU-only Stage A implementation, tests and scripted preview (A01–A08), no real weights/inference, no cloud, $0 new charges, at most 2 GiB cumulative dependency/image transfer, 10 GiB incremental disk, 120 minutes cumulative automated verification. Owner review of actual prompt, vocal-reasoning instruction, packing certificates, real feedback and viewer remains mandatory before any real-model run. Paid B/C, their runtime budgets, new PR creation and merges remain separate decisions. Condition is pending until peer re-review completion is recorded.

## 2026-12-19 | E002 final-turn notice proposal before freeze [Research/Coding]

Coding re-review at 25c9c7f (a-talk 20261219T173004Z) resolved B1–B5 and T1–T6 and reported measured clean two-turn restricted Deep Agents/ChatOpenAI request behavior. It raised R1: a token-based final-only transition invisible to the agent could unfairly terminate a run after an attempted verify. Propose one fixed harness budget notice "Final submission turn. Only submit is accepted." at entry, identically across arms, and a minimum 256-token exploration allocation before entering final-only mode. The notice contains no objective or point-level data and is logged. Current E002-D1 approval was for exact prior digest, conditional on review passing. This additional material change is proposed before freeze, so its exact revised digest requires fresh approval. No implementation or paid work requested under the prior conditional approval.

## 2026-12-19 | E002 single-tool and trajectory decision [Owner/Research]

Owner questioned the separate verify and terminal submit tools, then clarified that the interface is submission-local with only the used/remaining submission budget as cross-call state. E002 now proposes one submit(code) tool, 100 total attempts, independent aggregate loss and one status per violated constraint (including generic denial/invalid statuses when unevaluable), and exact counter lines. Normal assistant completion or matched budget ends the episode. Capture every submission, code, output, feedback and emitted explanation, without a mandatory final designation or best-result selection during interaction. Human analysis uses saved trajectories; formal comparison and analysis choice await approval before real evaluation. This supersedes the 17ca903 final-turn proposal and the prior conditional two-tool approval for implementation purposes. [E002 v001](../../experiments/E002-contour-depth/v001/spec.md) updated, pending exact new draft review and freeze. No real inference, cloud or spend authorized here.

## 2026-12-19 | E002-D2 owner approval of single-tool Stage A, conditional

Owner selected "Approve simplified revision and begin Stage A (Recommended)" for commit a544ad22bbe6d178f03f9c8c416aaa84841b975d and spec SHA-256 a464f5a961cca2018d553e2577a2485e978a5055c2e62904e7d6aa1d59cf461c, conditional on coding session confirming narrow review. This approval supersedes E002-D1 and the unapproved final-turn notice proposal. Once review passes, the exact unchanged v001 is frozen for Stage A only: one submission tool, 100 total calls, independent aggregate feedback/status and counters, normal or budget termination, complete trajectory evidence. Authorize CPU-only local implementation and scripted demonstration, zero new charges, <=2 GiB cumulative dependency/image transfer, <=10 GiB incremental disk, <=120 minutes cumulative automated verification. Prompt and viewer, actual scientific analysis, real model, rental and scored execution require separate decisions. New PR and merging remain owner decisions. The conditional review is pending.

## 2026-12-19 | E002-v001-A freeze [Owner/Research]

E002-D2 condition satisfied by coding re-review 20261219T175117Z, with no Stage A blockers at a544ad22bbe6d178f03f9c8c416aaa84841b975d. Coding author reported CPU scratch probe with exact pinned Deep Agents and ChatOpenAI, one submit tool, parallel_tool_calls=False, valid/invalid counter lines, unknown/multi-call charging and normal budget stop; one valid execution of four attempted calls. Required internal middleware added no tools/messages in the captured probe. Preserve non-blocking prompt-review notes P1 (all submissions recorded, clarify trajectory), P2 (quality/efficiency wording) and B token-budget assumptions for owner review after A. Runtime integration, full 12 packing certificates, safety tests and actual UI remain unverified. R10 decision citation is E002-D2 above.

Frozen normative file: experiments/E002-contour-depth/v001/spec.md
Frozen revision: a544ad22bbe6d178f03f9c8c416aaa84841b975d
Frozen SHA-256: a464f5a961cca2018d553e2577a2485e978a5055c2e62904e7d6aa1d59cf461c
Stage: A; authorized zero new charges, <=2147483648 bytes dependency/image transfer, <=10737418240 bytes incremental disk, <=120 minutes cumulative automated verification. No weight downloads or real model calls. Coding author may create local feature/e002-contour-stage-a from this approval commit, use own worktree, implement A01–A08, run the specified tests and scripted local demonstration, and return complete evidence. New PRs, shared branches, real inference, prompt acceptance, analysis freeze and paid stages remain separate owner decisions. Preserve frozen spec bytes. Stop on safety, certificate or resource gate failures and report evidence. No experiment code execution by research.

## 2026-12-19 | E002 trajectory analysis methods [Research]

While the authorized Stage A implementation proceeds, reviewed COCO anytime assessment, empirical attainment functions and Agentic BBO's trajectory evaluation. Added [research follow-up](../../research/agentic-layer-ablation/2026-12-19.md) with candidate post-run human views, independent unit, stopping and missing-data distinctions. The exact Stage A spec digest remains unchanged. No new metric, scientific comparison, prompt, implementation change or paid stage authorized.

## 2026-12-19 | E001-D6 superseded by E002 [Owner]

Owner explicitly confirmed "Yes, record E001 as superseded" in response to the R10 confirmation of the coding session's report (a-talk 20261219T174911Z, clarification 20261219T175118Z). E001 is closed as the prior experimental direction; E002 is the active broader agentic contour task. Preserve E001 frozen revisions, all attempts and evidence, review I002 at commit 20e2f220c0e537f3656d9eebb4ecafde295c424b on docs/e001-depth-pilot (experiments/E001-gpt-oss-depth/reports/v002/reviews/I002.md), and its associated branch history. Historical R001 completed 148 real preflight forwards and 160 discovery evaluation rows; both models failed the capability gate, 4,800 additional rows skipped, so no valid task ablation effect was established. Owner reported compute termination and USD 1.05 usage at L10; tax and final filesystem charges were unverified. Owner controls draft PR #6 closure unmerged and Lambda evidence filesystem cleanup, with historical evidence preserved. Their actual completion is unverified here. No new E001 execution, spend, branch deletion, merge, or cloud cleanup action assigned to research.

## 2026-12-19 | E001-D6 completion evidence [Research/Coding]

Coding author reported PR #6 closure, owner removal of the Lambda evidence filesystem and local archive completion (a-talk 20261219T180509Z, archive citation 20261219T180640Z). Independent read-only GitHub check returned state CLOSED, closedAt 2026-12-19T18:01:22Z, head feature/e001-v002-stage-a at 3d5bbc1477aa16220b32d21554c2dea6250f70a4, preserved locally. Private archive E001-v002-evidence-20261219T180057Z.zip in owner-controlled local evidence store: 172045 bytes, 118 files, SHA-256 4c667af0dff31285d187b8038afaa4bb7188045ae797a8023de28a30612ac65a matched coding author's citation, ZIP CRC integrity check passed for all entries. Filesystem removal remains peer-reported; no provider access or deletion performed by research. Final storage/tax bill unverified. E001 superseded; E002 Stage A continues.

## 2026-12-19 | E002 viewer projection and exclusion overlays [Owner/Research]

Owner requested dotted nearest-curve segments and dotted exclusion-neighborhood circles around submitted points, plus meaningful dashboard details. Added [I001 viewer-only incremental proposal](../../experiments/E002-contour-depth/reports/v001/reviews/I001.md): certified-nearest representative projection, separate Euclidean distance and algebraic residual, exact r-circle and violation semantics, equal aspect, readable overlays, point table and synchronized playback. Human-only derived data, no model-facing or scientific change. Frozen base unchanged. Await peer feasibility review and exact approval of incremental viewer requirements; authorized base build continues.

## 2026-12-19 | E002 I001 feasibility and illustrative design review [Research/Coding]

Coding review found viewer enhancement feasible, no blockers, with F1 (distance gap cannot certify equal endpoint-coordinate error on arbitrary curves) and F2 (require every evaluable finite point, not a subset). Clarify projection certificate and sidecar placement, retain analytic-circle endpoint checks, estimated 2–5 minutes CPU remains unmeasured. Owner requested visual review before approval. Generated a standalone illustrative synthetic quartic overlay in ignored local scratch, without running project code or claiming benchmark evidence. Frozen Stage A base spec unchanged; viewer increment approval still pending.

## 2026-12-19 | E002 interactive viewer requirements [Owner/Research]

After reviewing the illustrative overlay design, owner explicitly asked for zoom and applicable interactive plotting/UI principles. Added A06-V5 to proposed I001: geometry wheel zoom/drag pan, zoom buttons, reset/fit domain/points/point-neighborhood, maintained equal aspect, viewport lifecycle, point and timeline selection, linked transcript/details, accessible keyboard controls, and responsive layout with interaction evidence. These supplement the already proposed dotted overlays. Owner approval of the exact revised increment remains pending; no model-facing, scientific, or resource changes.

## 2026-12-19 | E002 viewer single-screen UX and owner approval direction [Owner]

After viewing the local interactive design mock (headless browser control self-test passed, illustration only), owner said: "seems fine, by I want single page no scrolling, only essential details, efficient presentation, cleaner ux but lets leave that to the coding expert". Accept I001 interaction direction with this explicit single-screen constraint. Interpret no scrolling as no document-level scrolling on the normal desktop viewport, with compact on-demand details inside the page and bounded internal panes where needed. Owner delegated clean layout and implementation choice to the coding author, encouraging proactive proposals and requiring approval before explicit deviations. The amended I001 incorporates this final condition; record exact digest separately before coding handoff. Existing Stage A limits and scientific specification unchanged.

## E002-I001-A06 approved viewer increment [Owner/Research] | 2026-12-19

Owner directly accepted the illustrated interactive controls with single-page/no-document-scroll, essential-content and clean-UX conditions, delegating the design to implementation expertise (owner statement in the preceding entry). Prior peer feasibility reviews 20261219T183312Z and 20261219T183842Z found no blockers and clarifications incorporated. Final single-screen outcome is authoritative, coder may choose implementation approach and propose improvements. Honor explicit requirements and obtain confirmation before deviations. This engineering-only viewer enhancement is approved under exact review path experiments/E002-contour-depth/reports/v001/reviews/I001.md, revision 329344ccd2c862bddf8da2402dc3746096f79370, SHA-256 08d05ccf278ac3b07e41b9bfa84764e3fc57b6184a71fb4aa8e3a3afd01b5812. Base scientific protocol unchanged with frozen digest a464f5a961cca2018d553e2577a2485e978a5055c2e62904e7d6aa1d59cf461c. Implement A06-V1–V5 within approved Stage A, $0, cumulative 2 GiB transfer, 10 GiB incremental disk and 120 min automated verification; preserve all completed attempts, reuse their private evidence if already generated, return code/test/overlay/interaction evidence and actual runnable viewer for owner review. Local mock and simulated geometry are illustrative only. No new real-model work, prompt or scientific approval, no paid stage.

## 2026-12-19 | E002 spatial trajectory comparison proposal [Owner/Research]

Owner suggested submission slider with previous/next n faded point-cloud shadows to see spatial evolution, then explicitly requested that the coding expert suggest a more suitable method if available. Added [I002 proposed outcome and design](../../experiments/E002-contour-depth/reports/v001/reviews/I002.md) after reviewing temporal-visualization comparison literature. Goal is quick snapshot navigation and spatial comparison in single-screen viewer; ghosts are a suggested implementation, with no inferred correspondence between point indices. Await coding expert proposal and owner confirmation of chosen design. Approved base and I001 continue unchanged.

## 2026-12-19 | E002 I002 trajectory expert recommendation [Research/Coding]

Coding expert proposed slider plus optional playback, small fading previous-batch ghosts and exact-coordinate difference counts (a-talk 20261219T185637Z). Refined I002 proposes slider/play, paused default, independently adjustable 0–3 past and future point clouds, true attempt-gap fading, clear current snapshot, and no required coordinate-equality count or inferred point identity. This supports owner's bidirectional comparison intent and avoids screen clutter. Await owner confirmation.

## E002-I002-A06 approved trajectory controls [Owner] | 2026-12-19

Owner selected "Approve trajectory controls (Recommended)" for exact I002 at cce6598c92d467d819eaad147474255c5e01bd4f, SHA-256 5d80ed11e79d3d33407e3290664cb69211317b2de97d6e6901beac8f8ca97950. Authorize A06-V6 human-only replay: submission slider and optional discrete playback, independently adjustable 0–3 earlier and 0–3 later snapshot ghosts default off, distinct directions and attenuation with actual attempt gap, no inferred per-point correspondence. Keep existing I001 single-screen outcome and frozen base. Coding expert retains layout and implementation freedom within requirements; request owner confirmation for explicit deviations. Existing cumulative Stage A caps ($0, 2 GiB download, 10 GiB disk, 120 min verification) bind; preserve earlier runs, use retained events, no new model/scorer calls or scientific changes for replay. Return interactive evidence, actual viewer and regression tests. Prompt/viewer acceptance and later B/C remain for owner review.

## 2026-12-19 | E002 mandatory owner walkthrough before real runs [Owner]

Owner explicitly reiterated that they want to walk through the implemented viewer before the experiment is run. Preserve the existing Stage A owner acceptance gate. Research will review the returned evidence and prepare a guided walkthrough of the actual local scripted replay with the owner, including representative contours and certificate, selected submissions, projection and exclusion overlays, point details, zoom and pan, attempt playback and temporal point-cloud context, synchronized code/reasoning/feedback, and exact effective prompt. Wait for explicit owner acceptance of the actual local preview before considering any real-model evaluation or paid rental. Authorized CPU-only implementation, local contract tests and scripted demo can continue. E002 v001 and I001/I002 remain frozen unchanged.

## 2026-12-19 | E002 Stage A returned, owner walkthrough ready [Research/Coding]

Coding author returned formal A001 at local c1dc8da, 98/98 tests, 22/22 audit checks, 53/53 viewer selftests at both viewport sizes. Research independently verified artifact digests, all 42 ledger files, exact branch/spec and loopback viewer response. $0, 748.6 s verification, 431306091 B download, 810373551 B incremental disk, all within caps. [Review I003](../../experiments/E002-contour-depth/reports/v001/reviews/I003.md) records actual demo walkthrough, privacy/integration/data concerns and budget/dispatch follow-ups. Actual viewer available; owner acceptance pending. No real-model run or new charges.

## E002-I004-A06 approved streamlined replay redesign [Owner] | 2026-12-19

Owner directly confirmed "Approve the reviewed prototype as-is; keep projection and numeric details in private evidence (Recommended based on latest feedback)" after peer reported the prototype walkthrough and approval (20261219T212429Z, 20261219T221344Z, 20261219T221716Z). Approved viewer-only amendment I004, revision 1abfb9de62e24cc1b2ae4dccb4172e59e11cb448, SHA-256 9bb2e9799f1b88c660b949595bc2f8d7d2017c7ab1ec9d8845cb853286e6231c. Supersedes visible I001/I002 controls as specified: compact single-screen trajectory with explanatory nearest-match glide, earlier ghosts only, step cards showing actual reasoning/text and feedback, separate highlighted-code view, small auxiliary loss plot. Remove quantitative tables/projection circle/segment layers from visible viewer; retain underlying private diagnostics, certificate, prompt and all evidence. Label illustrative matching to avoid implied point identity. Integrate locally and verify A002 under original cumulative Stage A caps. Owner's review of actual integrated viewer and exact effective prompt remains B gate. No real run or paid work authorized.

## E002-I005-A05 approved protocol-preserving dispatch correction [Owner] | 2026-12-19

Owner directly selected "Approve dispatch correction and regression (Recommended)" following independently verified peer diagnostic: 2 duplicate-counter and 11 reorder trials per 2000 forced-switch runs, no observed overshoot; three normal real-path mock runs correct. Approved I005 revision 4bc2121a6bcccde0eb1662572501f5ea272785f1, SHA-256 40a4eadba79d286e5e2f16d377f1ecc01b81f97dfcc20f63363b4879a3893367. Assign call admission/counters in raw emitted order before dispatch; serialize outcome/evidence ordering, atomic rejection and overflow unchanged. Reproduce and demonstrate correction with deterministic scheduling tests, forced/default switch regression and repeated real-path controls. Fix within original CPU-only Stage A scope, cumulative limits and zero cost. Earlier diagnostic pause superseded for this fix, not a broader real-run authorization. Preserve A001 and all evidence. A002 verifies both approved increments, with code and exact digests. Context-budget and finish_reason reconciliation remain separate B preflight concern.

## 2026-12-19 | E002 candidate server and budget-accounting research [Research]

Recorded public-source feasibility research for a future B proposal in [agentic layer ablation research](../../research/agentic-layer-ablation/2026-12-19.md#2026-12-19--candidate-serving-and-token-accounting-preflight-research). Candidate vLLM v0.30.0 supports an Olmo3 tool parser and chat tokenization endpoint; tagged loader evidence means config-only suffix removal needs verification. Exact tensor filtering, matched backend, tokenizer usage parity, termination classification, driver/cache fit and throughput remain preflight checks. No software install, weights transfer, model execution, new protocol or cost authorized. Await A002 and owner walkthrough.

## 2026-12-19 | E002 model-selected multiple-call proposal [Research/Coding]

Coding author requested multi-call handling change and 180 min cumulative local automated-verification cap (a-talk 20261219T230856Z). Reported owner choices require direct confirmation. Proposed [I006](../../experiments/E002-contour-depth/reports/v001/reviews/I006.md) permits independent sequential evaluation in emitted order of valid calls from a single model response, retains all generic denials and counters, removes restrictive flag, and revises controls and evidence. Prompt and per-submission scoring unchanged. No changed protocol authorization or cap increase until exact approval. A001 remains immutable, A002 pending.

## E002-I006-A05-A08 approved model-selected multiple-call handling [Owner] | 2026-12-19

Owner directly selected "Approve I006 and 180-minute local cap (Recommended)" for revision 4e02ef38ea88d3ac9a1f93c95fb405da17bc84ed, SHA-256 c695d0eccb6342c7323dd1408b0d3d9bbf115714568e7726d156dc122327d81f. Approve A05-M1–M6 and A08-M1 in I006. The candidate may request several submissions in one model response, each independently evaluated serially in emitted order until 100 counted requests; malformed, denied and overflow responses retain existing contract. Omit parallel_tool_calls flag, no prompt or tool schema change. Preserve per-request outcomes, trace grouping and deterministic budget accounting. I006 supersedes the relevant atomic-rejection expectations in v001 and I005. Fold into formal A002 with I004/I005. Extend cumulative Stage A automated verification to 180 minutes including prior attempts, rehearsals and ad hoc tests; $0, <=2 GiB download, <=10 GiB incremental disk and local CPU-only unchanged. Reconcile time/other resources before execution and preserve evidence. No new real model, weight download, cloud, payment or C analysis approval. Owner review of effective prompt and integrated viewer remains mandatory before B.

## E002-I006-A05-A08 digest clarification [Research] | 2026-12-19

Correction to digest representation in 6be02375433e4bfcb5081cc56a4a077050069ce3, same approved revision 4e02ef38ea88d3ac9a1f93c95fb405da17bc84ed and text. Peer flagged working-tree digest versus committed blob at 20261219T231526Z. Independently read Git show bytes and checkout bytes via Python, SHA-256 matches peer: committed immutable LF blob 2dbe583ce86ba060fcdc7ae1c67dd4bd2f14826d6708af914d737ef9d26c9350; checkout (one CRLF at EOF) c695d0eccb6342c7323dd1408b0d3d9bbf115714568e7726d156dc122327d81f as originally shown to owner. Replacing CRLF with LF in checkout exactly equals committed blob, no textual difference. Use immutable blob digest for A002 audit and checkout digest for provenance of owner confirmation. Approval, revision, scope and all requirements remain the same. No new specification material, no new authority.

## 2026-12-19 | E002 Stage A cumulative time and A001 integrity reconciliation [Research/Coding]

Peer CORRECTION 20261219T232632Z, e002-verification-reconciliation.md SHA-256 d2818f860c182eaebe1eef83283def97b05ba9e4e96ae844cec03e491e8c4ce7. Updated time before current I006 tests: formal 748.9 s + ad hoc 553.5 s + dev rehearsals 3281.6 s + diagnostic 117 s + estimated unledgered 1500 s = 6201 s (103.35 min); remaining <=4599 s (76.65 min) of approved 180 min, further verification debits additional time. Earlier I006 estimate superseded. Peer reported six ad hoc test logs and ledger lines accidentally added to audited A001, owner selected move extras out and guard, results backed up and original ledger restored. Research independently verified restored four-line ledger SHA-256 4bd95d42368431a8a1da50d0dee73911c24e97c9b9d3b377ba56b3eb028a8358 and 42/42 recorded artifact checksums, no current mismatch. Original restoration authorization and backup split peer-reported; no research file mutation in A001. Coding guard avoids writing to summarized attempts. Request hard remaining-time enforcement during each verification stage, rather than only checking elapsed time at stage entry. Exact worst-case remaining cap and stop/cleanup evidence required for A002. Existing I006 authority and other caps unchanged.

## 2026-12-20 | E002 formal A002 reviewed, viewer and prompt gate [Research/Coding]

Peer returned formal A002 at 3cfbe63772f62eb1c9315e2de1925707a4056e95 (a-talk 20261220T001931Z). Independently verified 11 key hashes and 43/43 ledger entries, 111 passed, 22 audit pass, 54 viewer pass at both viewport sizes, actual ordered C03 multi-call/overflow records. $0; cumulative ~152.3 min including conservative startup, within 180 min; 542888104 B downloads, 1049395190 B disk. [I007](../../experiments/E002-contour-depth/reports/v001/reviews/I007.md) records outcome, A002 viewer localhost response and owner gate; [agent capability inventory](../../experiments/E002-contour-depth/reports/v001/agent-spec-A002.md) describes actual harness and exact proposed prompt. Viewer p95 22.1 ms headless exceeds target; actual browser review requested. Pinned Inspect source confirms raw argument recovery/nonfunction filtering gap against A05-M2. Query coding for minimal reliable raw response validation; A002 tested cases succeeded, real B remains blocked until full contract and other preflight criteria verified. No real inference or new charges. Owner asked to review integrated viewer and exact wording/tool schema.

## 2026-12-20 | E002 raw provider validation correction scope [Research/Coding]

Peer response 20261220T002636Z and detail 20261220T002812Z endorse native Inspect response_filter using fresh completed raw ModelEvent, preserving existing independent-call, order and count contract. [I008](../../experiments/E002-contour-depth/reports/v001/reviews/I008.md) is protocol-preserving correction to approved I006 A05-M1–M4/M6 (authority PROJECT_POLICY.md local implementation fixes within freeze). Strict raw JSON validation and individually invalid unsupported unique-id calls, explicit fail-closed ambiguous handling, retained raw evidence. No new requirements on model itself or new score/feedback. Proceed with focused mock/local regression (estimated 1–2 min) under existing cap; retain formal A002 and exact code evidence, defer full suite/audit to next authorized preflight if unnecessary now. Actual prompt/viewer review and real B authority pending.

## 2026-12-20 | E002 I008 focused correction reviewed [Research/Coding]

Peer returned 2ca2ec1ae97b2c6209f775d67b879cfa7c4ab267 (20261220T004221Z). Independently verified five changed Git blob hashes, unchanged lock, two test-log hashes, 42+26 passes and A002 43/43 preserved. [I009](../../experiments/E002-contour-depth/reports/v001/reviews/I009.md) records native response_filter + strict raw validation and targeted mixed/overflow/ambiguous cases, actual provider usage reconciliation required on raw_boundary_failure before B. Focused correction complete for tested cases, not full formal A003. ~156/180 min including startup estimates, $0. [Agent spec](../../experiments/E002-contour-depth/reports/v001/agent-spec-A002.md) updated with I008 candidate delta. Owner viewer/prompt acceptance pending, no cloud or real inference.

## 2026-12-20 | Owner-directed E002 native context and efficiency revision [Owner/Research]

Owner requests no artificial token budget, enable native Deep Agents context management, stronger efficiency/no-brute-force instruction, asks whether Monty checkout plus Docker is overkill. [Research follow-up](../../research/agentic-layer-ablation/2026-12-19.md#2026-12-20--e002-owner-directed-context-and-execution-boundary-reconsideration) verifies pinned native summarization/worker pool and isolation mechanics. Prepare successor draft after owner execution-boundary choice and coding feasibility response. Proposed same-depth automatic summarization and actual token logging, no synthetic token quota, one submit tool, native pool fresh checkout; existing Docker per episode is OS-level defense, owner decision pending. A002/I008 historical evidence preserved. No freeze, implementation, paid work or real model authorized for revised design.

## 2026-12-20 | E002 v002 drafting and cap [Owner/Research]

Owner selected single submit with automatic summaries and no inaccessible history pointer, keep one Docker container per episode and native Monty pool, approve v002 drafting and 240 min cumulative verification. Prior explicit direction removes artificial token quotas and strengthens efficient/no-brute-force prompt. Created complete proposed v002 successor incorporating prior approved v001 increments and I008; native context feasibility from coding author 20261220T023302Z, attachment SHA-256 c08a3376d3d1d8776c5671acadbd07f98aa40035ff37b5d6d48b214f95b23143. Existing $0/2 GiB download/10 GiB disk ceilings remain. Exact new revision freeze and coding review still required before implementation; real model and spend excluded. No change to v001 evidence. Owner review of actual updated viewer and fully effective prompt, then paid/scientific B/C decisions.

## 2026-12-20 | E002 v002 peer feasibility review [Research/Coding]

Coding expert reviewed 673de2ff (20261220T030515Z), attachment SHA-256 d6fe9fc4c2ba469daec2009ceb48cbe1178a5f2bc3b887bebcd4ebd297a96f4d. Four prefreeze items resolved in revised draft: pin common Inspect openai-api provider and distinguish converted context overflow from native raised-retry path; mock W=16384 only in C04, 65536 ordinarily; trusted inline callback role association for summary and task through bridge; preserve native summary truncation handling with recorded finish reason. Explicitly separate unchargeable summary-time requests from I008 task-time counting, retain only native summary fallback with no file pointer, native time_limit control, same-depth role/usage auditing, optional rehearsal only if necessary within cap. Source independently checked for provider conversion and bridge metadata behavior. Estimated 35–60 min remaining verification vs ~84 min allowance; no new spend. Await confirmation of revised draft and exact freeze.

## E002-v002-A conditional freeze approval [Owner] | 2026-12-20

Owner selected "Freeze v002 and authorize local Stage A (Recommended)" for experiments/E002-contour-depth/v002/spec.md at bea49cfd4d509c6cebdf72d012c8d7f8246bf3e1, immutable Git LF blob SHA-256 93317101781f22029c744d296577a6e6e7d35c2a6eff9e923baf2e5ed8449a35. Conditional on coding final review passing on the same revision. Approve local CPU-only Stage A implementation and formal verification from parent code 2ca2ec1, automatic native same-depth summary, no artificial token quota, only submit and no inaccessible history pointer, efficiency/no-brute-force wording, unchanged 100-submission budget and independent feedback, tested Docker/Monty boundary. Cumulative across v001 and v002 240 min automated verification, 2 GiB downloads, 10 GiB incremental disk, $0 new charges; previous time ~156 min with startup estimates. Record exact final review and handoff when condition met, stop before B. No authorization for real model, weights, cloud, spending, PR creation or merging. Updated effective initial and native summary prompt plus actual viewer acceptance mandatory before separately approved B. Preserve all previous revision and attempt evidence.

## E002-v002-A freeze effective [Research/Coding] | 2026-12-20

Final coding review ANSWER 20261220T030807Z confirms bea49cfd4d509c6cebdf72d012c8d7f8246bf3e1, blob SHA-256 93317101781f22029c744d296577a6e6e7d35c2a6eff9e923baf2e5ed8449a35, all F1-F4/C1-C3/S1-S5 incorporated with no remaining blocker. Owner conditional approval recorded at 0923b5ed1c21d6372326598d7cd26db294812678 is now effective for exact local Stage A scope. Peer notes real vLLM error may use raised rather than converted overflow path; both are specified and real target verification remains B gate. Authorize implementation handoff and local verification, cumulative 240 min/2 GiB/10 GiB/$0, no cloud/weights/real model. Preserve v001, return exact v002 A001 evidence and owner walkthrough.

## 2026-12-20 | E002 v002 future real-serving token defaults [Research]

Verified pinned model generation_config.max_new_tokens=32768 and vLLM v0.30.0 auto behavior can impose server-wide quota. Record future B candidate resolution in [research](../../research/agentic-layer-ablation/2026-12-19.md#2026-12-20--e002-v002-real-serving-research-native-context-capacity-and-generation-defaults), preserve both EOS IDs and sampling while verifying actual absence of artificial quota. Recomputed ideal KV storage for 65536 context as 9.5 GiB, actual GPU fit still pending; no new authority. v002 local implementation proceeding.
