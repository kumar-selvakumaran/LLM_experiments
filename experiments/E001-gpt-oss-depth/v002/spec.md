# E001 v002 | Individual block ablation and program tracing across two model families

Owner-selected hybrid plan. Replaces the proposed v001 suffix experiment under E001-D2. The owner directed continuation on the recommended paired task design. The freeze record and execution authorization in [the journey](../../../docs/journal/journey.md) control release. Historical v001 is available for a later agentic coding study. Base 88a675fb050179e4683f906bd579de7f7a77b45f, docs/e001-depth-pilot. This document contains all normative inputs. At freeze record its SHA-256 of the file bytes at the release commit and exact commit. Verify using Bash `git show "$SPEC_COMMIT:experiments/E001-gpt-oss-depth/v002/spec.md" | sha256sum` and verify no differences from that blob in the implementation checkout.

## 1. Question and claims

Do particular residual blocks contribute disproportionately to multi-step variable binding, compared with direct retrieval from the same input? Does such a pattern recur in independently trained model families?

H1 (exploratory directional threshold). In each model, at least one single-block deletion reduces three-alias tracing accuracy by at least 15 percentage points, with a tracing-minus-lookup loss of at least 15 points and direct-lookup loss at most 10 points, on previously unseen matched programs. The independent test selects one block per model using discovery data. H0 includes shared impairment, weaker effects, and improvement. A model failing the baseline capability gate is uninformative for H1. A negative test of the selected block leaves other blocks unconfirmed.

Rival explanation: tracing is harder at baseline and becomes more vulnerable under nonspecific disruption. Report clean margins and a difficulty-overlap sensitivity analysis. Recurrence of a contrast across two families provides limited evidence of generality. No inference of universal layer number or a uniquely localized computation. Downstream compensation, residual scale and representation compatibility remain plausible causes of observed effects. Even a robust dissociation motivates a later mechanism and transfer test.

| Evidence | Design consequence |
| --- | --- |
| [Nepal et al., §3.1, Figs. 1–2](https://arxiv.org/html/2506.22638v2) and [Shrestha et al., Fig. 3](https://arxiv.org/html/2602.01997v5) | Single-block ablation has prior art across math, recall, coding and summarization. Use a matched operation-level contrast to reduce differences between benchmark formats. |
| [Wu et al., Figs. 1–3](https://arxiv.org/html/2505.20896v2) | Alias tracing is a concrete behavior. Counterbalance answer values and vary distractor locations. Swap root values to challenge lexical and positional shortcuts. |
| [Wang et al., §§2.4–2.5, 3.1](https://arxiv.org/html/2612.02466v2) | Component-level dissociations require controls and held-out evaluation. Lock candidates before examining held-out outputs. |
| [McGrath et al., Fig. 3](https://arxiv.org/html/2307.15771) and [Rushing and Nanda, §§2–3](https://arxiv.org/html/2402.15390) | Later computations may compensate for an ablation. Report signed effects and preserve every later block. |

The [research review](../../../research/block-ablation/prior-work.md) records literature coverage and limits. No exact matched test was located. Broad task sensitivity is established precedent. This pilot tests a narrower uncertainty. Numerical cutoffs below are proposed practical screening rules. The pilot has no confirmatory power guarantee.

## 2. B01. Models and assets

Use base pretrained checkpoints, single model loaded at a time. Fresh synthetic programs avoid literal benchmark memorization. No generated script requires execution.

| Model ID | Public repo | Immutable revision | Blocks |
| --- | --- | --- | ---: |
| Q | Qwen/Qwen2.5-1.5B | 8faed761d45a263340a0528343f099c05c9a4323 | 28 |
| S | HuggingFaceTB/SmolLM2-1.7B | effd688a12921b4cc83e3312b6feb579f70f9c71 | 24 |

Metadata verified on 2026-12-18. Retrieve only listed files from each HF repository's resolve/REV path, after authorized download and security review. No remote code, pickle, external inference API or floating revision. Store under assets/E001/Q and assets/E001/S. Verify raw SHA-256 for 64-character pins and Git blob SHA-1 for 40-character pins (`git hash-object --no-filters FILE`). Record raw SHA-256 of every downloaded file. Stop on mismatch.

~~~text
Q
config.json 169d606d5cf502a5628a52381586679a6d0caaab
generation_config.json cbbb3133034e192527e5321b4c679154e4819ab8
model.safetensors a961db72e75d52b18e6b0c9d379e51a26973b233385e0e127fdda7d648aec796
tokenizer.json 443909a61d429dff23010e5bddd28ff530edda00
tokenizer_config.json ba7e4c5637b9732dadcd66286ce48334e8b31e9e
merges.txt 20024bfe7c83998e9aeaf98a0cd6a2ce6306c2f0
vocab.json 4783fe10ac3adce15ac8f358ef5462739852c569
S
config.json fdd9cb3110ec94e0f9652f54a0fc48fe21595e78
generation_config.json 0fce861c328ff24830f3037d91ce773254447bf7
model.safetensors 1193528982f4ac0c0b707ce36fd7dc03a0ef6f3e1a432deb886dce2e90c300c0
tokenizer.json f922b1797f0c88e71addc8393787831f2477a4bd
tokenizer_config.json d45192775d58298087a1fedf5967fe5b63b091ab
special_tokens_map.json f6652f246cb895ca1edfb16d10b57917b266e335
merges.txt 69503b13f727ba3812b6803e97442a6de05ef5eb
vocab.json 0ad5ecc2035b7031b88afb544ee95e2d49baa484
~~~

## 3. B02. Task generator and splits

Generate 20 discovery groups D01–D20 and 40 confirmation groups H01–H40, in numeric order. A group consists of two counterfactual programs and two questions about each. The group is the independent statistical unit. Use Python 3.11 random.Random seeded per group with 71000+i for D and 82000+i for H, where i is the one-based group index. No other calls to the generator. For each group:

1. Create names by rng.sample(list("abcdefgh"), 8). The first four names are A0,A1,A2,A3, the next four B0,B1,B2,B3. Within each chain the initial variable is assigned one decimal digit. Every later variable is assigned the immediately preceding variable. Each statement is exactly NAME + " = " + RHS.
2. Set value a=(i-1)%10. Set b=(a+1+rng.randrange(9))%10. Both are in 0–9 and differ. Variant 0 assigns a to A0 and b to B0. Variant 1 swaps a and b. Both use identical variable names and order.
3. Generate one interleaving by rng.sample(range(8),4), then sort those positions. Positions are zero-based. If (0 in positions) differs from (i % 2 == 1), replace positions with their sorted complement in range(8). A0 therefore appears first exactly for odd i. Place A0,A1,A2,A3 in those positions in order and B0,B1,B2,B3 in other positions in order. Thus the programs are valid straight-line assignments regardless of interleaving. Join statements by LF.
4. For each variant ask lookup (L) of A0 and trace (T) of A3, using the literal template below. Both correct answers are the variant's A0 digit. Independent expected-answer implementation interprets the restricted assignment syntax with a dictionary, never eval or exec. It must agree with the generator. Assert same answers for L/T in each variant and different answers across variants. Lock manifests before inference. Across all 60 groups reject duplicates of program variant bytes. If a duplicate occurs, stop with the colliding IDs. No substitution.
5. Manifest order group, variant 0 then 1, condition L then T. ID GROUP-VARIANT-CONDITION, e.g. D01-0-L. Store exact UTF-8 prompts and answers. Keep confirmation outputs inaccessible until candidate selection file is locked. Program structure and digit assignments are generated independently of the model.

Literal template (no final space or newline):

~~~text
Each line is an assignment. What is the value of VARIABLE after all assignments? Answer with one digit immediately after the colon.

PROGRAM

Answer:
~~~

Replace VARIABLE with queried name and PROGRAM with joined statements. Tokenize using pinned fast tokenizer, add_special_tokens=False, no chat template. For each possible digit d, tokenize prompt + d the same way. Verify that concatenated tokenization equals the prompt ID list plus exactly one token. Require ten distinct continuation IDs for that prompt. Stop on failure and return concrete tokenization evidence. No sampling, generation or hidden reasoning. Read unmodified next-token logits for these ten choices. Also report the full-vocabulary top token and probability mass assigned to the ten candidates (logsumexp of digit logits minus logsumexp of all logits, exponentiated using float64). The measurement is forced-choice variable-value accuracy. Output-format ability is a separate observed diagnostic.

Worked fixture, illustrative program outside the study:

~~~text
a = 3
b = 7
c = a
d = b
e = c
f = d
g = e
h = f
~~~

Lookup of a and trace of g have answer 3. Swapping only the two literal values changes both correct answers to 7. A model returning 3 on both variants succeeds on one and fails the other. Uniform guessing across ten digits succeeds with probability 0.1 per prompt. A heuristic guessing uniformly among the two literal values succeeds with probability 0.5, or 0.25 for both variants under independent guessing. A first-literal heuristic succeeds on exactly half the groups in both splits. Report outcomes by which root comes first. The task distinguishes direct binding from tracing through three aliases, with residual confounding from query source position and difficulty.

## 4. B03. Intervention and numerical checks

Use Python 3.11, Transformers 4.57.3 candidate release, PyTorch resolved to one exact compatible patch in uv.lock after security review. If the specified release is unsuitable, report the issue and propose a revised pin before inference. Reference: [Qwen2 forward](https://github.com/huggingface/transformers/blob/v4.57.3/src/transformers/models/qwen2/modeling_qwen2.py#L280-L360) and [Llama forward](https://github.com/huggingface/transformers/blob/v4.57.3/src/transformers/models/llama/modeling_llama.py). Both execute residual decoder blocks in order before final RMS normalization. Verify installed source and commit or distribution hash.

Load safetensors with trust_remote_code=False, local_files_only=True, torch.float32, eager attention, eval and inference mode, use_cache=False, deterministic algorithms (on CUDA set CUBLAS_WORKSPACE_CONFIG=:4096:8 before CUDA initialization), TF32 disabled, no autocast. Use one verified Lambda NVIDIA A100 40 GB GPU for real checkpoint inference in B/C. Stage A fixture tests use local CPU. Fix GPU, runtime and dtype for both models and all measured arms. Same padding, positions and attention mask within a prompt. Feed one prompt per call with batch size 1 and no padding. Get logits at final position only, including native final norm and original lm_head.

- Clean arm C: unchanged model.
- Sham arm I: replace first block forward with wrapper calling original forward and returning identical output. Require same logits, IDs and block call traces. Execute only on worked fixture.
- Ablated arm A00 through A27 (Q), A00 through A23 (S): replace the one selected block's forward with an identity mapping returning input hidden_states directly. Preserve its original position, all other block calls and all parameters. Use original final norm and head. Restore the method in finally and verify restoration. No weights modified or trained.
- On fixture run C, I, every ablation and C restored after each. Trace original module computation calls by instrumenting attention and MLP or equivalent internal components. Expected skipped block 0 calls, all others 1 per forward. Check identity input/output equality at bypass and that positions and masks for every retained block match C. Full model norm and head each run once. Require finite logits. Require maximum absolute logit difference ≤1e-5 for C/I and C/restored on identical inputs and identical top IDs. Check manual application of original head to normalized last hidden state produces same logits within tolerance. Save traces. Fail closed if any check fails.

## 5. B04. Run matrix and gates

Run Q first then S. Within each model:

| Phase | Inputs | Arms | Q calls | S calls |
| --- | ---: | --- | ---: | ---: |
| Discovery | 20 × 2 × 2 = 80 | C then all A in ascending zero-based order | 2,320 | 2,000 |
| Confirmation | 40 × 2 × 2 = 160 | C then locked candidate A | 320 | 320 |

Maximum 4,960 measured forwards per attempt, plus verification and timing calls capped at 200, grand ceiling 5,160 per attempt. No retry is authorized by this ceiling. Report cumulative calls across attempts. No repeats for favorable outcomes. For C, run manifest order. For each A run all prompts in manifest order. Run clean baseline before ablations. For both splits require baseline mean lookup accuracy ≥0.80, tracing ≥0.70, and at least 60% of groups with both tracing variants correct, separately within the A0-first and B0-first strata. If gate fails at discovery, skip remaining work on that model. If gate fails at confirmation, skip its candidate arm and mark its result uninformative for H1. For a clean capability-gate failure record a valid scientific disposition "uninformative" and exit 0. Record skipped arms explicitly. Report exact counts. If either model is uninformative, propose a separately approved revision using a capable model. No automatic upgrade.

Discovery candidate selected separately for each model. Compute B05 effects for every completed block. Eligible candidate has observed tracing loss ≥0.15, lookup loss ≤0.10 and difference ≥0.15. Choose maximum difference, tie by greater tracing loss, then smaller zero-based block index. If none is eligible, record no candidate and skip confirmation for that model. Seal full discovery outputs and candidate.json (model revision, input hash, candidate index or null, scores and code commit) before any confirmation forward. A missing candidate is a negative discovery finding and cannot be represented as confirmation of absence. Counterfactual variants are paired within each group.

## 6. B05. Metrics and interpretation

For each valid prompt, choose largest of ten digit logits, ties by smallest numeric digit. Accuracy is exact digit equality. For intended answer y, margin m = logit(y) minus maximum competing digit logit. Save all ten logits, m, full-vocabulary top ID, probability mass on digit candidates and time. Also compute correct-answer restricted log probability as logit(y) minus logsumexp of the ten logits. Report paired changes in this measure. Compute each condition's accuracy as mean over the two variants of each group and then mean over all groups. Define delta_L=accuracy(C,L)-accuracy(A,L), delta_T analogously, and gap=delta_T-delta_L. Positive values indicate impairment. Retain signed effects. Report per-group paired outcomes and counterfactual joint success, meaning both variants correct. Report all accuracy, joint success and signed gap measures separately for A0-first and B0-first groups in both splits. Report margin change using the same pairing, including differences across all groups.

Held-out gap intervals: draw H group IDs with replacement, 40 per draw, using random.Random(91287) freshly seeded per model and randrange(40), 10,000 draws. Keep both variants, both conditions and arms together. Sort gap estimates and use one-based ranks 250 and 9750. Report exact fractions for decisions, 1 decimal percentage point displays. H1 receives preliminary support per model if held-out delta_T ≥0.15, delta_L ≤0.10, gap ≥0.15 and interval lower bound >0. For recurrence require both models meet this criterion. Report zero-width intervals as degenerate and withhold population inference. If bounds span zero or thresholds are missed, report inconclusive or missed threshold with exact observations. An invalid or incomplete test has no inferential result. No other selected-block tests or comparisons are confirmatory.

Difficulty check: restrict to pairs of L and T prompts with the same (group, variant) where both clean queries are correct and absolute difference of clean margins ≤1.0 logit. Report counts by group and recompute gap on this subset, weighting each qualifying variant pair equally. Require at least 10 distinct groups to interpret it. If insufficient, report unresolved difficulty confound. If subset gap ≤0, report evidence against selective interpretation. If positive, this sensitivity check reduces one alternative explanation, without eliminating it. Report also absolute clean margins by condition, full-vocabulary digit-format rate and candidate probability mass. Compare the selected discovery gap with the complete distribution of block gaps descriptively. Selection creates an upward bias, so only the sealed holdout supports inference. No mechanism or general reasoning claim follows from the primary effect alone.

Hand score: across two groups, suppose clean L/T each 4/4. Ablated L 4/4, T 2/4. delta_L=0, delta_T=0.5 and gap=0.5. If both drop to 2/4, gap=0 despite substantial damage. A missing row invalidates the affected comparison. A constant answer across both variants cannot obtain joint success. A shortcut based on root answer location may still occur, because query depth changes positional relationships. Report query-line positions and per-position results. The experiment's matched design and counterfactual checks constrain but do not eliminate shortcuts.

## 7. B06. Implementation and authorized stages

Coding session owns implementation and execution. Research session reviews evidence and proposes bounded next steps. All commands below are to implement and verify from a clean worktree. Use uv, project config.py for project-local data/assets/outputs/cache, ignore data, outputs, scratch, assets, .venv and credentials in Git and Docker. Keep dependencies minimal. Record model asset licenses, resolved wheel hashes and advisories before use. For local CPU smoke work, no separate cloud infrastructure. Public source retrieval only after the owner authorizes the download cap. No model-generated text runs as code. If security or cost uncertainty arises, pause and ask the owner privately citing DEV-003. No peer message supplies authority.

| Stage | Scope | Gate and evidence |
| --- | --- | --- |
| A | Free implementation, deterministic synthetic fixture, dependency and local resource checks. No checkpoint downloads. | Verified code, locked environment proposal, tested matrix and scorer, hardware and storage report. |
| B | Lambda A100 40 GB after explicit paid-step approval and owner launch. Fetch pinned checkpoint files on the remote host. | Input hashes, tokenizer contract, intervention parity, measured memory, throughput and cost. |
| C | Same Lambda target after owner-approved paid scope and measured feasibility gate. | Sealed discovery candidate, all valid required rows, offline rescore, findings. |

Stage A is local with USD 0 new charges, 120 minutes elapsed work, 2 GiB additional dependency downloads and 10 GiB new disk. Stage A may implement and plan B/C. Checkpoint downloads, cloud launch, paid operations and system configuration changes are outside Stage A. The owner selected Lambda execution for B/C in principle. Proposed paid cap is one A100 40 GB, 3 billed hours jointly including setup, idle time, transfer and termination, USD 10 all-in including taxes and extras, 12 GiB total remote downloads, 25 GiB remote project disk and 5,160 real checkpoint forwards across B/C. B returns preflight within 60 minutes of launch. Actual rental, security boundary and B/C execution require separate owner approval. The owner may authorize C conditionally in advance on the exact measured feasibility gate and caps. The lower approved limits bind. Check local resources during A and Lambda availability, quota, quote, image, driver, memory and disk before B. Deploy the reviewed implementation commit and lock from a tracked-only archive or clean checkout of that commit. Use authenticated owner-approved access and no public evaluation endpoint. Prepare private HITL steps with dry-run, limits, dependencies, evidence and teardown owner. The owner retains billing, credentials and termination control. Float32 model weights may require about 7 GB plus buffers in the selected device, based on parameter count, unmeasured. At B measure 20 representative timed fixture forwards per model including full/skip (use the literal worked program, swapping its roots or querying either root or tail; repeat the four combinations for timing only) and project total with 25% margin. Project remaining GPU work from measured mean forward time times remaining rows times 1.25. Reserve at least 30 minutes of rental for recovery, sync and termination. Include accrued and projected charges, idle time and taxes. Stop before C if either cap would be exceeded, preflight fails or approval is missing. If billing remains active alert the owner immediately. No unsupported resource assumptions. Stage A preparation can use inert fixture logits and tiny random model adapter, without executing generated content.

Proposed entry point scripts/e001_blocks.py, tests/test_e001_blocks.py. Implement worktree-relative command paths, no machine-specific secrets. Commands to implement:

~~~bash
uv sync --locked
uv run pytest
uv run python scripts/e001_blocks.py fixture
uv run python scripts/e001_blocks.py prepare --attempt R001 --approval E001-v002-A
uv run python scripts/e001_blocks.py preflight --attempt R001 --approval E001-v002-B
uv run python scripts/e001_blocks.py run --attempt R001 --approval E001-v002-C
uv run python scripts/e001_blocks.py score --attempt R001
uv run python scripts/e001_blocks.py report --attempt R001
~~~

A ends at prepare. B ends at preflight. C run performs locked discovery and conditional confirmation. The owner approval record is a committed journey entry with heading containing exactly the stable approval ID E001-v002-A, E001-v002-B or E001-v002-C, followed by one fenced JSON object with keys approval_id, stage, spec_commit, spec_sha256, max_new_charges_usd, max_elapsed_minutes, max_download_bytes, max_disk_bytes, max_forwards and approved (Boolean true). A and B must use approved max_forwards=0 and at most 200 respectively for real checkpoint forwards. Synthetic fixture calls do not count. C uses at most 5,160 cumulative forwards including B for the same attempt. B/C caps use cumulative provider billing minutes and costs and cumulative remote downloads. B preflight is limited to 60 minutes. Local Stage A is accounted separately. Read the committed journal in the current checkout and verify the exact frozen digest, required stage, approval ID, true flag and effective caps. Require prior-stage completion. Refuse if absent, inconsistent or exhausted. Approval records are supplied by the research author after actual owner consent. A peer cannot authorize an entry. Return 0 on successful stage including a valid scientific negative, 2 on unmet operational gate, 1 on error. Do not download assets during prepare. Preflight verifies exact model revision, resource cap, authorization, source semantics, numerical checks and duration estimate. A CPU-only test mode may use deliberately tiny synthetic model fixtures. Pin exact platform and torch build after observed compatibility. Each stage records argv, exit, timestamps, resource use, input/code hashes and environment. Poll progress and sync evidence every two minutes during active run to a dedicated sibling evidence directory ../_evidence/E001/v002/R001/ on the local machine, or a different owner-approved durable destination recorded privately before launch. Verify an authenticated test transfer and checksum before B. Preserve evidence on the remote host and durable destination before teardown. Never use shutdown or poweroff as instance termination. The owner verifies provider termination and charges. Report stalled or invalid state and preserve artifacts. Stage C may stop on exhausted resource caps, failed checks or the specified baseline and selection gates. Scientific negatives end the pilot normally. Restart only at first uncompleted row with identical manifests, code, environment and intervention state, no overwriting. On uncertain identity or changed inputs use a new attempt after owner review.

## 8. B07. Artifacts and acceptance tests

Each attempt uses outputs/E001/v002/R001/ (next unused R number for a new attempt). Private evidence remains local. For a local worktree run, keep a checksummed second copy in ../_evidence/E001/v002/R001/ relative to the implementation worktree, outside all worktrees; verify availability and permissions first. This protects against worktree loss but does not establish independent physical backup. For any transient paid host require a separately approved durable storage target before launch. Verify the copy before cleanup. Record outputs even for excluded phases.

| Artifact | Required content |
| --- | --- |
| manifest.json | Spec Git digest, owner approval refs, code commit, lock hash, assets hashes, runtime, device and limits. |
| prompts.jsonl | Unique prompt ID, group, variant, condition, exact text, correct digit, queried assignment position, A0-first Boolean. Separate confirmation scoring inputs until selection. |
| rows.jsonl | Unique model/arm/prompt key, exact token IDs, ten digit IDs and logits, digit probability mass, gold digit, predicted digit, margin, vocabulary top ID, times, status and failure reason. |
| candidate.json | Per-model locked discovery candidate and scores, discovery row hashes, selection rule and seal timestamp. Append once per model before confirmation. |
| checks/ and events.jsonl | Parity, call tracing, resource measurements, tests, progress, gate outcomes, attempt transitions. |
| summary.json and figures/ | Full signed loss curves per condition, gap curve per model, discovery candidate, held-out effects, paired intervals and difficulty check. Plot zero-based index and relative index i/(N-1) descriptively. |
| SHA256SUMS and report | Sorted hashes for sealed evidence, planned/completed/omitted/failed row counts with reasons, offline rescore, actual resources, outcome and next decision. |

Provide text report under experiments/E001-gpt-oss-depth/reports/v002/. Research iteration notes under reviews/I001.md. Give a-talk evidence path and checksums, exact revision and scope. Exclude sensitive identifiers and secrets from reports, Git metadata and messages. The owner-approved personal commit email exception in PROJECT_POLICY.md applies only to Git author metadata.

| Requirement | Test |
| --- | --- |
| B01 | Reject wrong pins, remote code and wrong architecture. |
| B02 | Golden fixture, deterministic split, unique IDs, swap changes answer, independent safe parser, token boundary. |
| B03 | Sham and restoration parity, bypass trace, preserved final head, missing/skipped unexpected module fail. |
| B04 | Matrix counts and order, candidate tie and gate boundaries, no H evaluation before selection seal. |
| B05 | Hand-scored contrast, uniform impairment, ties, missing/duplicate rows, interval reproducibility and matched-margin subset. |
| B06 | No model downloads in A, unauthorized stage rejected, budget and resume checks, fixture pass. |
| B07 | Complete reconciliation, checksum failure, offline rescore matches. |

Operational success requires verified artifacts, complete valid comparisons for every permitted phase and explicit reconciliation for gated phases. A valid null or negative outcome meets pilot completion. If a candidate survives, propose a fresh stronger control (e.g., input-position matching or targeted state restoration) and extension to a new faculty. Further model types, GPT-OSS, cumulative pruning and multi-step agent code execution are separate protocol decisions.
