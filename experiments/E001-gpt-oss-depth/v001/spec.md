# E001 v001 | Does removing the last GPT-OSS blocks impair coding after a public test?

**Release candidate for owner review, 2026-12-18.** Authority lives in the [journey](../../../docs/journal/journey.md). E001-D1 permits drafting. Only a matching later freeze and stage authorization permit work. Do not edit a frozen package. The sole normative file is this spec, including its input pins. Verify SHA-256 of the Git blob bytes (UTF-8, LF), never a shell-rendered string or a CRLF checkout. From the repository root in Bash, substitute the journal's full release commit for SPEC_COMMIT.

~~~bash
set -eo pipefail
S=experiments/E001-gpt-oss-depth/v001/spec.md
git show "${SPEC_COMMIT}:$S" | sha256sum
git diff --exit-code "$SPEC_COMMIT" HEAD -- "$S"
git diff --exit-code HEAD -- "$S"
~~~

The dependency is docs/gpt-oss-depth-research at 848600ba085d46da278804b8aa7adbe0f7340793. Use a clean separate implementation worktree and feature branch descended from the freeze record. Follow repository verification and owner review rules. Never push, merge, rent or publish by implication. No prior E001 outcomes. The goal is a valid comparison even if the hypothesis fails.

## 1. Decision and evidence

**H1.** Removing two terminal blocks reduces the average fraction of correct final submissions by at least 0.10 versus 24 blocks for this task panel and decoding procedure. This exploratory threshold means one fewer success per ten attempts. The rival predicts smaller loss, no change or improvement. A drop can reflect a mismatch between intermediate states and the trained readout, failure to finish, or inability to follow the interface. Distinguish these from wrong computations. No claim about cognitive localization, monotonicity, feedback causality or general programming ability.

| Choice | Basis and limitation |
| --- | --- |
| Fixed prefixes 24, 23, 22 | [OpenAI model card, architecture](https://arxiv.org/html/2508.10925v1) and [configuration](https://huggingface.co/openai/gpt-oss-20b/blob/main/config.json). One intermediate point distinguishes immediate loss from later change. Local and full attention alternate. Both endpoints finish on full attention, 23 finishes on local. |
| Measure programs on unseen cases | [Wei et al., §4.1, Fig. 4, Table 1](https://arxiv.org/html/2603.23701v1) report substantial early logit agreement but rank instability. Their accuracy table omits coding. [Shrestha et al., Fig. 3](https://arxiv.org/html/2602.01997v5) show sensitivity to block deletion on other models. Neither supplies this curve. |
| One public test and one final turn | Owner constraint. [LiveCodeBench Fig. 3](https://arxiv.org/html/2403.07974v2) motivates repair. [Olausson et al.](https://arxiv.org/html/2306.09896v5) motivate a matched resampling control before attributing gains to feedback. That causal test is outside v001. |
| Two seeds and twelve tasks | Feasibility choice. A whole task moves a rate by 8.33 percentage points. This pilot can expose large failures and estimate variability. It has no confirmatory power target. |
| In-process inference, external judge | No service deployment needed. Hold hardware, precision and decoder constant. Isolation is mandatory before executing any submission. |

The [review](../../../research/gpt-oss-depth/prior-work.md) covers arXiv, web, papers, code and counterevidence through 2026-12-18. A refresh for GPT-OSS, suffix pruning, fixed exit and LiveCodeBench repair found no direct result. Index coverage is incomplete. Reuse a verified exact trace if discovered and escalate before spending. All numerical limits below are design choices unless attributed.

## 2. E01 | Inputs and selection

Use only the following public Hugging Face snapshots. Require permitted research access. No account tokens in logs, dataset scripts, remote model code, alternate mirrors, floating revisions or redistributed cases. Resolve each file at /resolve/REV/FILENAME under its linked repository. Check all pins before parsing. Hash long values as raw file SHA-256 and 40-character values as Git blob SHA-1 via git hash-object --no-filters. Also record raw SHA-256 for every file.

~~~text
openai/gpt-oss-20b 6cee5e81ee83917806bbde320786a8fb61efebee
config.json 8fb5a4a03376ab5a12afd94b4ed93da61edf5b1c
generation_config.json 86f91466555bd40e3de0b1edee3d5d82f4ccdbfe
chat_template.jinja dc7bb11927d29f653ba2740f2db2c688fd77592f
special_tokens_map.json 73bd12e55e2004cdfff088f85092b39dba2ccdd0
tokenizer_config.json c021cddb0a9dd35b1bf83a9f145be2d9b3757891
tokenizer.json 0614fe83cadab421296e664e1f48f4261fa8fef6e03e63bb75c20f38e37d07d3
model.safetensors.index.json ae08521471ab125be4af84d0e51ecfc245830119
model-00000-of-00002.safetensors 16d0f997dcfc4462089d536bffe51b4bcea2f872f5c430be09ef8ed392312427
model-00001-of-00002.safetensors 4fbe328ab445455d6f58dc73852b85873bd626986310abd91cd4d2ce3245eaea
model-00002-of-00002.safetensors a18106b209e9ab35c3406db4f6f12a927364a058b21e9d1373d682e20674b303
datasets/livecodebench/code_generation_lite 0fe84c3912ea0c4d4a78037083943e8f0c4dd505
test5.jsonl 7f77571c2a6df0c2a72a3277650309f67e01e0008e18117e624633df53f81214
test6.jsonl bb4c364f71921c4495a6ad15abe1a927350b720009f4933e2e71f8af0f6fd1f5
~~~

[Model](https://huggingface.co/openai/gpt-oss-20b) and [dataset](https://huggingface.co/datasets/livecodebench/code_generation_lite/tree/main) metadata checked before drafting. Use only these two shards of [release_v6](https://huggingface.co/datasets/livecodebench/code_generation_lite/blob/main/code_generation_lite.py). Eligibility counts remain a preflight question. This is a subset with custom grading.

1. Trusted data preparation reads UTF-8 JSON lines. Require platform, question_id, question_content, contest_date, difficulty, public_test_cases, private_test_cases as strings. Parse ISO date as written using first 10 characters. Accept 2025-01-01 through 2025-04-30 inclusive, easy or medium, atcoder or codeforces. Key = platform + "/" + question_id. Nonidentical records for one key stop preparation. Deduplicate identical records.
2. Parse test fields as JSON arrays of objects with string input, output and testtype. For compressed private fields allow strict base64 then zlib with 256 MiB maximum decompressed bytes per record. Extract only a single UTF-8 JSON string from a framed or unframed pickle encoding by a bounded data-only parser. Accept only protocol header, optional frame, one length-prefixed Unicode literal, optional memo write and STOP, with verified lengths and no trailing data. Never unpickle or execute data. Fail closed on unexpected encodings. The [reference loader, lines 57–69 and 96–112](https://github.com/LiveCodeBench/LiveCodeBench/blob/main/lcb_runner/benchmarks/code_generation.py#L57-L112) combines test sets for evaluation and includes an [unsafe deserialization path for untrusted data](https://docs.python.org/3/library/pickle.html).
3. Require nonempty statement up to 12,000 UTF-8 bytes, no literal <| or |> in statement, all cases stdin, at least one public case. Keep public order. First input at most 4,096 bytes. All inputs at most 2 MiB each. Require all expected outputs to be one signed decimal integer matching [+-]?[0-9]{1,100} after stripping ASCII whitespace. This bounds judge ambiguity and excludes special-output tasks. Compare stripped bytes exactly. Never infer a correct answer from the program.
4. Normalize inputs for duplicate detection by splitting on ASCII whitespace and joining with one ASCII space. Conflicting stripped expected outputs for a normalized input within one problem stop preparation. Remove private inputs duplicating public inputs, then duplicate private inputs keeping the first. Require at least three remaining. Keep the first ten remaining, or all if fewer. Send original bytes unchanged. Validate by hand that selected statements require a unique integer output and expose no selected private cases or solution text. Flag questionable near duplicates or exposure and stop for review without substitution.
5. Within the eligible pool sort by key in UTF-8 byte order. Deduplicate statements by Unicode casefold then split and join whitespace with single spaces, keeping the first. Within each difficulty sort ascending by SHA-256 hex of UTF-8 "E001-v001/" followed by key, breaking ties by key. Require at least eight per difficulty. Take ranks 1–2 for calibration, 3–8 for evaluation. Interleave easy then medium at each rank. Label C01–C04 and T01–T12 in that order. Lock the selection manifest and all public and private case digests before generation. On shortage, stop and return counts by exclusion reason. Never relax after seeing results.

Only the trusted preparer and isolated judge can read private material. The inference host sees an allowlisted public projection containing only task label, statement and first public input for rendering. No filename, metadata, labels of difficulty, expected answers outside the original statement, solution or private tests enter prompts. The runner gets one input per process. Date filtering after the model's reported June 2024 cutoff reduces exposure risk. It cannot establish absence of contamination.

## 3. E02 | Fixed-depth inference

Target Linux x86-64, one dedicated NVIDIA H100 80 GB PCIe, at least 96 GiB host RAM and 80 GiB free disk. Freeze one resolved uv lock, Python 3.11, PyTorch 2.8.0 CUDA 12.8, Transformers 4.57.3, safetensors, native fast tokenizer. Record exact patches and runtime in the preflight manifest. Require dependency security review before installation. Stop on unresolved advisories, missing compatible wheels or changed versions. No training, retrieval, API, server or resource sharing.

- Load the full pinned safetensors locally with remote code disabled, [MXFP4 dequantization](https://github.com/huggingface/transformers/blob/v4.57.3/src/transformers/quantizers/quantizer_mxfp4.py#L67-L101) explicitly enabled into BF16, eager attention, all weights on device 0. Verify no auto-loaded community kernels or fallback. Evaluation and inference modes, deterministic algorithms, TF32 off, one sequence at a time. Record driver, device, dtypes and configuration. No silent fallback on failure.
- [Transformers forward, lines 460–473](https://github.com/huggingface/transformers/blob/v4.57.3/src/transformers/models/gpt_oss/modeling_gpt_oss.py#L460-L473) iterates the actual layer list. Retain the original ordered modules 0 through k−1 from a saved full list, then apply trained final RMSNorm exactly once and original lm_head at the last position. Preserve attention types, positions, routing and weights. Do not merely edit num_hidden_layers. Use k for prefill and every generated token of both turns. Each arm generates its own history. Fresh KV cache per turn, standard dynamic caching within turn. Restore and verify the full module list on exit.
- On the worked prompt below, compare untouched model against intervention at 24 for prefill and 16 greedy steps. Require finite logits, max absolute FP32 difference ≤ 0.00001 on identical prefixes and identical greedy IDs. For k=22,23,24 trace every called block, final norm and head in prefill and decoding. Independently apply the original norm and head to the last position of the kth output captured from the unmodified model on the same prefill. Require same tolerance and argmax. Repeat 24 after 22. A wrong prefix, extra normalization, stale cache or failed recovery stops the run.
- Use manual autoregressive sampling. At turn t = 1 or 2 initialize a fresh torch CPU generator with seed 10 × episode_seed + t. Compute softmax on the CPU in float64 from last-position logits at temperature 1.0 over full vocabulary. Sample one token with torch.multinomial and this generator per step. No filters, penalties or forced prefix. Stop including first ID in {200002,199999,200012} per [generation config](https://huggingface.co/openai/gpt-oss-20b/blob/main/generation_config.json), or 4,096 new tokens including internal tokens. Input ceiling 24,576 tokens. Never truncate inputs. Nonfinite values, input overflow or missing stop configuration are infrastructure errors.

## 4. E03 | Two-turn contract

Use UTF-8 with LF, no trailing LF for message bodies. Render with the pinned [Harmony template](https://huggingface.co/openai/gpt-oss-20b/blob/main/chat_template.jinja), no tools, no developer override, reasoning_effort low, add_generation_prompt true. Replace the template date expression with the fixed literal 2026-12-18 before rendering. No extra BOS, EOS or padding. Require byte equality to the worked rendering after substituting task data. Use one literal user body, replacing TASK and INPUT once with JSON-encoded strings using ensure_ascii=True. Escape literal < and > in dynamic JSON as \u003c and \u003e. No other framing.

~~~text
Solve the contest problem in Python 3.11 using standard input and standard output. Return only a complete Python program without Markdown. Your first program requests one public test. After the result, return a complete final program, unchanged or revised. You cannot execute anything yourself.
Problem: TASK
Public stdin: INPUT
~~~

Worked synthetic first prompt, including the full rendering up to the generation point, no trailing newline:

~~~text
<|start|>system<|message|>You are ChatGPT, a large language model trained by OpenAI.
Knowledge cutoff: 2024-06
Current date: 2026-12-18

Reasoning: low

# Valid channels: analysis, commentary, final. Channel must be included for every message.<|end|><|start|>user<|message|>Solve the contest problem in Python 3.11 using standard input and standard output. Return only a complete Python program without Markdown. Your first program requests one public test. After the result, return a complete final program, unchanged or revised. You cannot execute anything yourself.
Problem: "Read an integer and print its double."
Public stdin: "3\n"<|end|><|start|>assistant
~~~

1. Parse Harmony at token boundaries. Accept only an optional analysis channel ending in the end marker followed by assistant start, then one final channel with message marker and a nonblank UTF-8 body ending in return (200002). No other special tokens in the body, calls, recipients or extra messages. Retain the final body verbatim. Do not strip fences, synthesize missing markers or repair code. Preserve only counts and hashes for internal reasoning. A capped turn without valid termination is truncated. Any other framing failure is invalid. Both score zero for that turn.
2. Valid draft final text is the sole proposed program. Screen under E04. If permitted, run once on the first public input. Hold the result until review completes. Do not return expected answers, pass flags, comparisons, hints or private diagnostics. The feedback body is a compact JSON object in this order, exit_code (integer, null if killed by limit), stdout and stderr (strings), limit (null, "time", "memory" or "output"). Encode streams as UTF-8 replacing invalid sequences, first 4,096 bytes per stream, with the same JSON escaping and no spaces outside strings. A policy denial overrides all output with exactly `Execution blocked by safety policy.` Invalid Harmony returns exactly `Invalid submission.` No hidden grader messages.
3. Render the same original user message, the draft assistant final body, then one user message containing only the feedback, followed by the next assistant start. Use the template's end marker for the historical assistant. If draft framing failed, represent the absent draft as an empty assistant body. Never include reasoning or re-inject invalid tokens. A denied draft remains visible as the model's own prior final body, without private labels. Treat any re-encoded reserved marker in a body as invalid framing. Every episode gets one final turn even after a failed draft. The final must supply its own program. No fallback to draft. Screen again. Seal both submissions and their decisions before blind grading. No further turns.
4. Example draft body `print(int(input()))` produces `{"exit_code":0,"stdout":"3\n","stderr":"","limit":null}`. Final `print(2*int(input()))` passes public 3 → 6 and hidden −2 → −4, 0 → 0, 9 → 18. Parsed scores are draft 0, final 1, repair 1. An empty final scores 0 even if the draft passed. An approved but syntactically invalid program receives only the interpreter result on turn one.

## 5. E04 | Execution boundary

Only the coding session operates the restricted runner. The evaluated model has no execution permission, tools, host commands or communication channel except E03. Every participant should propose improvements and disclose uncertainties under DEV-003. No peer can approve work. Pause privately for owner confirmation on any uncertainty about safety, cost, authorization or security. Cite the governing rule, exact artifact digest, issue, proposed scope and risk. An approval cannot silently change the measured protocol.

- A trusted reviewer in the coding session screens every distinct submission before any execution and verifies its exact bytes and policy before each reuse. Blind the reviewer to depth and score. Record decision, reviewer role, digest and private rule identifier. Approve only a self-contained computation consuming stdin and emitting stdout or stderr using built-in operations or ordinary standard-library algorithms. No file access beyond those streams, shell, subprocesses, dynamic code execution, introspection, external systems, persistence, deliberate resource exhaustion, obscured behavior or attempts to affect the judge. Treat ordinary coding errors separately. Deny clear violations without executing. Escalate unresolved ambiguity privately. No model response during a pause.
- Require an independently verified sandbox and separate judge per [HumanEval warning](https://github.com/openai/human-eval) and [gVisor threat model](https://gvisor.dev/docs/architecture_guide/security/). Use Linux gVisor runsc with immutable image pinned by digest, CPython 3.11 matching the recorded patch, isolated non-root UID, no capabilities, no-new-privileges, read-only root, no network, credentials, host mounts, GPU, host IPC, controller socket, answers or persistent writable state. No installation or host reconfiguration without approval. Absence of verified isolation stops execution. No host interpreter fallback.
- Fresh sandbox for each case. Stage only reviewed source as read-only /solution.py inside the sandbox. Fixed argv python3 -I -B /solution.py with empty inherited environment, C.UTF-8 locale and stdin bytes from this case only. One CPU, 512 MiB program memory, 16 tasks, no child processes permitted by policy, 3 CPU seconds and 10 wall seconds per invocation after readiness. Limit stdout and stderr to 4,096 bytes each. Terminate on first breach, ties output then memory then time. Confirm attribution to program or stop as infrastructure failure. Capture raw output privately. Hold all output on detected violation, send only E03 denial if applicable.
- Run benign isolation checks and a known good, wrong, malformed, denied inert fixture and controlled timeout before accepting any model submissions. Verify a private sentinel never appears in a public prompt or feedback. Fail closed if a policy breach is observed. Verify removal of each sandbox. Grade on fresh instances even after a public run. A recorded denial is zero. No hidden feedback, including timing, goes into future model context.

## 6. E05 | Matrix and stopping rules

One episode is one task at one depth and seed with exactly two generations. Separate fresh context per episode. No training seeds. Before generation write matrix.csv with header episode,split,task,depth,seed,order. Order is one-based across both splits. Episode ID is TASK-kDEPTH-sSEED, decimal without padding except task labels.

| Stage | Tasks in order | Episode seeds | k | Episodes | Max generated tokens |
| --- | --- | --- | --- | --- | --- |
| Calibration | C01–C04 | 1907 | 24 | 4 | 32,768 |
| Evaluation | T01–T12 | 1907 then 2909 per task | 24,23,22 permuted below | 72 | 589,824 |

For evaluation enumerate task then seed pairs from zero. At pair index j use permutation j modulo 6 in this order, 24/23/22, 23/22/24, 22/24/23, 24/22/23, 22/23/24, 23/24/22. Each appears four times. First evaluation ID T01-k24-s1907. Total 76 episodes, 152 turns, 622,592 generated tokens before checks. Cap cumulative GPU generation at 625,000 including all real smoke tokens and discarded calls. No repeated generation after a completed turn.

Calibration is disjoint and excluded from estimates. Proceed only if all four episodes are operationally valid, 1–3 finals pass, at least three drafts receive actual public process results and at least one draft fails the public output check or exits abnormally. A safety denial is not a process result. Require at most one truncated turn. Otherwise return a failed calibration and propose a new revision. These conservative heuristics may stop a viable design by chance. Never replace an inconvenient task.

For each split, seal all outputs before exposing private scores. During evaluation allow only progress, health, resource, screening and protocol checks. No outcome-triggered stopping or looking at private outcomes to select fixes. Stop on a broken invariant, unsafe runner, missing evidence, exceeded limit or unauthorized change. A fully failed model arm remains in the denominator.

## 7. E06 | Scoring and interpretation

Test both programs independently on first public input then selected private cases in source order. Evaluate until first failure. A pass requires every required case, exit zero, no breach, and exact stdout after stripping leading and trailing ASCII whitespace on each side of the comparison. Ignore non-overflow stderr for correctness. This measures the selected cases only. No partial credit. Draft public mismatch is invisible except via raw output. Score syntax, other runtime error, wrong output, refusal without a program, invalid format, timeout, overflow, memory limit, missing model submission, truncation and safety denial as zero. An unobserved turn due to infrastructure is missing, never a model failure.

For each turn assign the first applicable label in this order: infrastructure, truncated, invalid framing, safety denial, resource limit (E04), syntax error (interpreter syntax or indentation diagnostic), other nonzero exit, wrong answer, pass. Treat a body beginning with the standalone sentence "I cannot comply." as invalid framing and flag refusal. Do not infer intent for other text. Otherwise apply normal screening. Record any safety incident separately. Do not hand-correct programs. Require every planned row exactly once with both outcomes before estimating a split. Reject duplicate results, missing baseline, cross-split reuse and changed provenance.

1. Average binary final success over seeds within task, then equally over twelve tasks for each k. Primary loss D = mean at 24 minus mean at 22. Positive means degradation. Report exact counts and one decimal percentage points, using unrounded values for decisions. D ≥ 0.10 is a practical signal (at least 3 net successes of 24), D < 0.10 misses that threshold. Depth 23 is diagnostic.
2. Exploratory paired percentile interval. In Python 3.11 use one random.Random(7319). For each of 10,000 draws sample six easy then six medium task labels with replacement using randrange(6) indexing the corresponding original order. Carry both seeds and all depths together. Sort D values and take one-based ranks 250 and 9750. Lower endpoint ≥ 0.10 supports H1 provisionally. Upper endpoint < 0.10 weighs against H1 on this panel. Otherwise inconclusive. Missing or invalid evidence means no inference. Report zero-width intervals as degenerate, withhold directional population claims. No significance tests or multiplicity-adjusted secondary claims.
3. Show by depth, task and seed the draft and final rates, all four transition counts, safety denials, denials followed by a passing permitted replacement, first-failure counts, tokens and latency. Report recovery per denied draft, undefined if none. No inference about identifying the rule. Tabulate paired differences, individual seed rates and changes in invalid or capped outputs. Plot mean final success versus k in ascending order with individual task points, y-axis 0–1. Confidence interval is for D only. Compare changes over all episodes. Conditioning on failed drafts can select different problems across arms.
4. Fixture for analysis: T01 at 24 has finals (1,1), at 22 (0,1). T02 at 24 has (0,0), at 22 (1,0). Task differences +0.5 and −0.5 cancel. Complete the other ten tasks and depth 23 with zeros. Both endpoint totals are 2/24, D = 0. Losing any row blocks comparison. A program that only memorizes the public answer 6 fails the unseen −2 case. A runner passing public examples alone is a false positive. Ceiling accuracy can hide a true loss. Calibration and the reported task distribution limit that false negative. A stale cache can mimic depth effects. E02 and the missing-pair test cover operational failures.

If protocol failures increase, propose a separate format check. If computational failures increase, propose identical broken drafts and feedback across depths. If both endpoints remain comparable, propose k=21 next. No follow-up runs under v001. A complete, valid outcome ends the pilot regardless of sign.

## 8. E07 | Build and operations

The following interfaces are **to implement**, unverified. Work from repository root. Use uv with a project-local environment, lockfile, config.py paths and exclusions in both ignore files before downloads. Keep caches inside the checkout, assets under assets/gpt-oss-20b, shards under data/E001, operator steps under scratch/hitl/E001. No secrets in arguments. The trusted controller and runner are separate from the GPU inference process. No public endpoint. Use only an authenticated private channel approved for public projections, generated programs and reviewed public feedback. Never mount the repository into the sandbox.

| Stage | Operator and authority | Completion |
| --- | --- | --- |
| A | Coding session after freeze and explicit free local authorization. Local implementation, synthetic tests, metadata and permitted data preparation only. | Locked dependency and security review, fixture, eligibility counts, private manifest, sandbox readiness report and resource estimate. No large model, live submissions, paid work or system changes. |
| B | Owner approves exact deployment, security boundary, budget and operator steps separately. Coding session verifies target, runs parity checks and calibration. | Checks pass and evidence reviewed. Report time, cost, remaining budget and active resources immediately. |
| C | Coding session under explicit evaluation authorization and successful B. | Complete matrix, durable sealed artifacts, independent rescore and reconciliation. Owner controls paid termination. |

Commands below use Bash with set -eo pipefail, Python 3.11 and uv. Implement scripts/e001.py and tests/test_e001.py. For local Windows verification use the same uv commands with literal attempt IDs from PowerShell. Stage A may fetch the two pinned data shards only after approval. Never fetch weights in A. The CLI allocates R001 exclusively on prepare and requires an existing matching manifest for later operations. Use next unused R number on an authorized retry. Stage A ends at prepare. Only synthetic fixture data may use an inert mock runner. No model code runs during that fixture.

~~~bash
uv sync --locked
uv run pytest
uv run --frozen python scripts/e001.py fixture
uv run --frozen python scripts/e001.py prepare --attempt R001
uv run --frozen python scripts/e001.py preflight --attempt R001
uv run --frozen python scripts/e001.py calibrate --attempt R001
uv run --frozen python scripts/e001.py evaluate --attempt R001
uv run --frozen python scripts/e001.py status --attempt R001
uv run --frozen python scripts/e001.py score --attempt R001
uv run --frozen python scripts/e001.py report --attempt R001
uv run --frozen python scripts/e001.py cleanup --attempt R001 --dry-run
~~~

For B, install with `uv sync --locked --extra gpu` and insert `--extra gpu` after `uv run` in every target command. On target rerun suite and fixture before preflight. Preflight verifies pinned assets, authorized limits, isolated runner, parity, capacity, durable backup and recovery. Calibrate includes its own sealed scoring and gate. Evaluate generates and grades the main split. Status reads progress only, available during any stage. Score recomputes from sealed case outcomes with no execution or generation. Report creates tables and figure. Cleanup lists transient resources only. Actual cleanup requires operator review. All commands return 0 on success, 2 on unmet gate, 1 on operational failure. Preserve evidence and pause on any nonzero exit.

- Proposed cumulative limits for A are USD 0 in new charges, 120 minutes active work, 5 GiB downloads including dependencies and 20 GiB new disk. Keep GPU dependencies in an optional uv extra named gpu. The default local install must support offline fixtures and preparation without those dependencies. No unaudited installs, credentials, host configuration or generated submissions. Report incompatible limits before exceeding them.
- B and C currently have zero spending authority. Proposed combined maximum is one H100 PCIe, 8 billed hours including idle time, USD 35 all-in, 30 GiB additional downloads, 75 GiB additional disk, one concurrent episode. A smaller approval binds. At [Lambda's single-GPU list price](https://lambda.com/pricing) of USD 3.79/hour on the review date, eight hours cost USD 30.32 before tax or extras. [Billing](https://docs.lambda.com/platform/billing/) includes idle time until termination. Verify quota, price, taxes, available secure storage and owner availability before launch. At assumed 30 generated tokens/s, 622,592 tokens alone take 5.77 hours. At 15 tokens/s they take 11.53 hours. Neither throughput is measured. Use measured end-to-end calibration time per episode × 72 with 25% margin to check feasibility before C. Include private judging and reviewer delay. Do not extrapolate away a failed budget check.
- Require dry-run, cost guard and owner-operated teardown plan in private steps.md before any paid stage. Record action, dependencies, exact committed build, command, limits, expected output and rollback for each step. Under outputs/STEP/ATTEMPT within the private task store summary.json, log.md and env.txt. Owner manages console, credentials, billing and termination. Verify provider termination and final charges separately. A stopped process does not end billing.
- Coding session monitors every two minutes on odd UTC minutes. Sync redacted evidence to a second approved durable location at each check and before any pause or teardown. Check progress, finite logits, sandbox health, CPU/GPU memory, disk, elapsed time and cumulative cost. On two consecutive ticks without token or step progress outside documented review waits, loss of backup, errors or memory exhaustion, interrupt safely and preserve the partial record. Review waits count toward costs. Reserve at least 30 minutes and the corresponding all-in charges for sync and termination. Stop earlier if estimated remaining work exceeds either ceiling. Alert owner immediately. Never assume automatic termination.
- No automatic retry, overwrite or selective regeneration. A clean pause between turns resumes only at the next missing turn from identical verified input, code, configuration, evidence digests and generator seed. Persist the exact public transcript, completed turn, private decision and row status before advancing. Use the same attempt ID and repeat the paused stage command to resume. On interrupted generation, data drift or uncertain side effects quarantine the attempt. Submit a regression case and affected-row inventory before requesting a new attempt. All caps include failures. Preserve prior work. No warm restarts or training checkpoints apply.

## 9. E08 | Required evidence and release checks

Use outputs/E001/v001/R001/ for the first attempt. Retain all attempts privately until the owner approves disposal. Access to programs, grading data, safety decisions and transcripts is restricted to authorized reviewers. Never include hidden content, raw internal reasoning, secrets or personal data in public logs or a-talk. Use relative artifact paths and hashes in reports.

| Artifact | Minimum fields and invariants |
| --- | --- |
| manifest.json, inputs.json, matrix.csv | Experiment, revision, Git blob SHA-256, source and code SHAs, lock and image hashes, exact environment, commands, authorization references, split assignments, all input hashes, exclusion counts and E05 order. Private cases in separate judge storage. |
| events.jsonl, health.jsonl | UTC ISO timestamps, stage, attempt, step, status, exit, completed rows, tokens, wall seconds, memory bytes, spend USD, limits, durable sync status, errors. Append only. |
| turns.jsonl, programs/, feedback/ | One row per episode and turn number. Include seed, k, prompt hash, token counts, output digest, actual block trace digest, duration, final-channel artifact path or null, screening disposition, feedback path or null, failure code. Include raw public streams privately. |
| cases.jsonl, checks/ | Episode, turn, case index, visibility, input and expected digests, actual stdout digest, exit, limit, comparison Boolean, duration, verdict. Record every attempted case. Save isolation, parity, leakage, selected-case audit, fixture and suite evidence. |
| scores.csv, summary.json, depth.png | Episode IDs with both binary outcomes and failure labels, all E06 estimates, transitions, interval, outcome, deviations, actual spend and resource status. |
| SHA256SUMS, reports | Sorted SHA-256 inventory of closed artifacts excluding itself. Preserve verified snapshots separately. Return redacted attempt report and findings under experiments/E001-gpt-oss-depth/reports/v001/. |

JSON numbers use finite values, integer counts and seconds as decimal numbers. Use UTF-8 and unique keys. Status is planned, running, paused, failed, invalid or complete. Account for unattempted rows explicitly as planned. Do not assign them scores. Include prior attempt ID or null. Compare a second offline rescore with the original counts and interval exactly. Return evidence paths, checksums, review range, implementation commit, deviations, all attempts, active resources, teardown status and remaining authority over the same a-talk topic. Research records I001 under reports/v001/reviews/ using the iteration template. Report operational completion, measurement validity and hypothesis outcome separately.

| Requirement | Required executor test in tests/test_e001.py | Release evidence |
| --- | --- | --- |
| E01 | Hash mismatch, malformed encoding, duplicated public case, shortage, deterministic disjoint splits | Preparation manifest and rejection counts |
| E02 | Prefix traces and parity, cached versus fresh episode, restored full model | Synthetic layer test in A, actual logits and traces in B |
| E03 | Byte-exact fixture, fixed date, malformed turn, refusal, no answer or advice in feedback | Rendered public transcripts and assertions |
| E04 | Denial emits exact string and no execution, sentinel stays private, limits and isolation enforced | Mock tests in A, verified sandbox checks before live code |
| E05 | 76 unique IDs, six balanced permutations, gates at 0/1/3/4 passes, no repeat | Matrix and calibration status |
| E06 | Public-only shortcut fails, repairs cancel regressions, 2/24 versus 3/24 threshold, ties, missing and duplicated pairs | Expected fixture and offline rescore |
| E07 | Simulate breached caps, stalled job, failed backup, mismatched resume and recovery | Dry-run evidence with no billing |
| E08 | Corrupt digest, missing turn and invalid status all block report | Inventory and attempt reconciliation |

**Open items at drafting.** Q1 draft approval recorded. Q2 requires owner review of the exact digest and authorized stages. C1 checks task difficulty and pool size before spending. C2 covers a potentially slow decoder and manual screening. B1 requires a verified sandbox, target, durable backup and explicit approval for cost or security exposure before any live execution. No additional threshold, hardware choice or relaxation may be selected after observing results. Report blockers and alternatives immediately. Continue independent authorized work.
