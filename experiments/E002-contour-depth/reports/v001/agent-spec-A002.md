# E002 agent specification | Formal A002 | 2026-12-20

The candidate is a single recurrent tool-using language agent solving a hidden-contour optimization task by proposing Python code and receiving scalar aggregate feedback.

**Identity and evidence.** Implementation 3cfbe63772f62eb1c9315e2de1925707a4056e95; A002 mock provider e002-scripted; frozen E002 v001 a544ad2 with approved I004, I005 and I006. Actual real-model serving remains proposed. Organization follows [CoALA, Sumers et al., 2024, section 4](https://arxiv.org/html/2309.02427v3). Status meanings: observed in A002, verified source/lock, specified approved protocol, proposed real-model design, unknown pending preflight.

## 1. Raw model and inference

| Capability | Effective specification | Implementation / status |
| --- | --- | --- |
| Raw language model | Proposed AllenAI Olmo-3-7B-Instruct, BF16, one model, depth 32/31/30 | Specified candidate, [pinned checkpoint](https://huggingface.co/allenai/Olmo-3-7B-Instruct/tree/6e5971d9eba42665f5bd5a0fcf047f299ce1dccc); real model not executed |
| Architecture | 32 transformer blocks, 4096 hidden, alternating 3 sliding/1 full, 4096 sliding window, 32 KV heads | Verified pinned model config. Retain first d blocks, unchanged original final norm/head/remaining weights. |
| Autoregressive generation | Raw model predicts tokens; same weights except removed suffix blocks, one output per request | Proposed BF16, temperature .6, top_p .95; exact seed/stop/cache settings pending B |
| Inference serving | OpenAI-compatible chat API on loopback | Observed scripted endpoint. Proposed vLLM common backend and olmo3 parser pending B. |
| SDK routing | LangChain OpenAI 1.8.11, OrderedChatOpenAI, model alias inspect, max_retries=0 | Verified agent.py; Inspect agent bridge redirects alias to configured mock |
| Tokenizer and template | Proposed original checkpoint tokenizer/chat template, unmodified across depths | B verifies exact rendered tokens, real tool parser and completion usage. |
| KV cache | Inference optimization internal to served model; no agent-readable KV state | Proposed model-specific cache, reset/validity and parity pending B. |
| Limits | 32768 generated tokens per episode, 4096 per response, 49152 context | Specified; scripted budget evidence observed. Pre-call context counts and finish_reason require B correction. |

## 2. Memory and state

| CoALA capability | Effective specification | Provider / status |
| --- | --- | --- |
| Working memory | System + user messages, earlier assistant text and tool calls, returned tool results, appended in order | LangGraph message state and Inspect bridge; four A002 demos verified append-only. |
| Native context management | Deep Agents supports SummarizationMiddleware; disabled by profile | Verified agent.py; no summarizing, compaction, retrieval or context offload requested. |
| Context overflow | Stop when configured context ceiling reached; current cap uses previous response input+output usage | Custom Controller / BudgetMiddleware; mock exhaustion observed, actual next-request count gap unresolved before B. |
| State backend | Default Deep Agents StateBackend; episode-local virtual files, inaccessible to model because file tools absent | Verified pinned Deep Agents graph.py defaults and actual single-tool capture. |
| Execution state | Controller: used, generated, context_used, model_calls, stop_reason, next_cap; private event and submission lists | Custom per-episode Python state. New Controller and graph each episode. |
| Checkpoint / resume | No checkpointer or store argument, no cross-episode state recovery | Deep Agents defaults verified. |
| Episodic memory | Prior attempts available only through current episode messages; no separate persistent experience retrieval | Native append-only working messages; private logs retained by evaluator, inaccessible as tools. |
| Semantic memory | Model's learned weights, task text and feedback; no RAG, vector index, internet or document retrieval | One tool observed; no retrieval backend supplied. |
| Procedural memory | Raw model learned procedures plus task/system instructions and tool schema | No memory files or skills loaded; verified profile and prompt capture. |
| Scratch computation | Each submit receives fresh Monty checkout; no persistent interpreter variables or files across calls | Verified worker.py. Model can reuse its own previous source from working context. |
| Learning | Within-episode strategy adaptation through feedback; no weight update or persistent experience writes | Specified and verified capability boundary. |

## 3. Tools and actions

| Tool | Inputs | Outputs | Side effects / limits |
| --- | --- | --- | --- |
| submit | JSON object with single required code string; extra properties forbidden | Total absolute loss if evaluable; generic constraint messages; used/remaining counters. Generic safety or execution/invalid/overflow statuses when unevaluable. | Restricted computation only. Each request up to cap counts once. Fixed N coordinate pairs. 16 KiB source, 1 s Monty feed limit, 64 MiB interpreter memory, 64 KiB serialized result, 2 s worker deadline. |
| Other tools | None registered/accessible | None | Built-ins excluded: ls, read_file, write_file, edit_file, delete, glob, grep, execute, task, write_todos. |

| CoALA capability | Effective specification | Evidence |
| --- | --- | --- |
| External action / grounding | Submit source for evaluation. Model receives only aggregate results and count of remaining opportunities. | Verified scorer, EpisodeRun.respond, A002 trace. |
| Internal reasoning | Raw model emits natural-language explanations and tool choices; no imposed planning algorithm | Prompt encourages vocal reasoning, avoids brute force, recognizes efficient work. |
| Native planning | Deep Agents write_todos tool excluded; no task-specific planner or reflection calls | Verified profile and provider guard. |
| Delegation | General-purpose subagent disabled, no subagents supplied | Verified HarnessProfile and create_deep_agent call. |
| Skills | Native SkillMiddleware available when configured; no skills or memory paths supplied | Pinned graph source verified. |
| Learning actions | None exposed | No persistent tools, direct model update or external resource access. |
| Untrusted code handling | AST allow/deny gate, restricted Monty in Docker, trusted scorer on returned values | Source verified; A002 scripted tests pass. Real adversarial containment requires preflight. |

Example for test-only circle N=2, first submission code `[(1,0),(0,1)]` returns:

```
Total loss: 0
No constraints violated.
Submissions used: 1
Submissions remaining: 99
```

## 4. Decision loop and orchestration

| Capability | Effective specification | Mechanism |
| --- | --- | --- |
| Framework loop | Deep Agents 0.7.53, LangChain 1.7.0, LangGraph 1.3.5 | Native graph handles model call, message state, next step and termination. Versions verified lock. |
| System prompt assembly | Empty base_system_prompt and system_prompt_suffix, caller-supplied system prompt | Native HarnessProfile configuration; captured exact bytes and no injected content. |
| Tool registration | One LangChain StructuredTool schema; actual execution handled by BudgetMiddleware | Generic tool body raises if reached. |
| Model transport | Inspect AI 0.3.298 agent_bridge and Model API, log_model_api enabled | Native sample orchestration, routing, logs and trace; guard checks exact model/tool and roles. |
| Tool-call selection | model chooses zero, one or multiple calls, parallel_tool_calls omitted | I006, observed through scripted control. |
| Dispatch | Custom after-model hook answers calls one at a time in actual emission order; router skips answered calls | Native LangChain routing plus custom Controller. No parallel worker calls. |
| Batch feedback | Each call has its own loss/status and counters; all replies available together before next generation | Observed C03 groups including 4 valid/invalid/denied request mix and overflow. |
| Limits | 100 counted calls; overflow never executes; generated/context limits as above | Controller/custom guard. |
| Completion | Normal assistant message without tool requests ends episode; zero-submission distinguished, stop at budget | Observed mock controls. Actual length/finish_reason handling unresolved. |
| Retry | max_retries=0 at both ChatOpenAI and Inspect, no hidden regeneration intended | Verified source. Real preflight verifies no hidden calls, exact error accounting. |
| Middleware | Excludes Summarization, PatchToolCalls, UnsupportedContent, ModelRefusal, AnthropicPromptCaching | Verified profile. Required native graph middleware remains; no extra tools or guidance in actual requests. |
| Human control | Operator manages experiment and scope, no live per-call human coaching | Restricted runner enforces declared policy; exact public feedback only. |

## 5. Environment and evidence

| Capability | Effective specification | Mechanism |
| --- | --- | --- |
| Runtime | Pydantic Monty 1.7.0, pure Python-compatible restricted computation, math imports only | AST syntax gate, fresh checkout, deterministic policy. |
| Worker containment | One Docker worker per episode; non-root UID/GID 65534, no network/mounts, read-only rootfs, all capabilities dropped, no-new-privileges | Custom runner verified source; container caps 256 MiB memory/swap, 1 CPU, 64 PIDs, 16 MiB tmpfs. |
| Ground truth | Private contour parameters, packing certificate, accurate-point diagnostics; no access by candidate | Trusted benchmark package and scorer; model receives fixed N/r and aggregate feedback. |
| External services | No web, shell, file, API or other agent tools; loopback model endpoint controlled by evaluator | Actual A002 guard and capture; untrusted real-model bridge route requires safety review. |
| Evidence | Full raw request/response, emitted text, code, tool call IDs, scores, counters and private points, model usage and termination | Inspect .eval plus JSONL, checksum ledger. No reconstruction of hidden reasoning. |
| Viewer | Human-only read-only loopback replay: real curve, submitted points, prior ghosts, illustrative nearest-match glide, steps/text/feedback, code diff, loss line | A002 screenshot and 54 checks at two viewport sizes, owner review pending. |
| Scoring | Independent total absolute F residual, domain and separation checks, private accuracy and feasibility | No final-selected attempt or primary episode statistic. Complete trajectory retained. |
| Scientific intervention | Retained prefix depth 32/31/30 proposed; fixed matched task, prompts, budgets, scorer and model backend | No real depth comparison yet. |
| Current limitations | Inspect argument recovery can convert malformed non-JSON string into code; non-function requests may disappear. Real token accounting/finish classification pending. | Inspected pinned Inspect 0.3.298 source corroborates peer finding. Resolve before B; A002 evidence is restricted to tested cases. |

## One decision cycle

1. Inspect initializes one sample and one Deep Agents graph. The exact system and task messages plus one tool schema reach the model endpoint.
2. The raw model (future B) generates assistant tokens. The serving API exposes text and structured tool requests. In A002 a deterministic fixture supplied these fields.
3. The framework routes the response through the custom budget middleware, preserving emitted tool order. It charges each admitted request.
4. For each authorized submit, syntax policy screens the code, Monty evaluates it inside a restricted container and the trusted verifier scores the returned points independently.
5. The middleware returns only the current result and counters, and records full private evidence. The next model turn receives all feedback from that response together.
6. The model chooses the next proposal or stops using its existing conversation context. Harness stops at approved limits; no automatic best-submission choice.

## Exact task prompt (captured A002 example, demo-d4-o1)

The prompt below is a human-visible draft requiring the owner's explicit wording/schema acceptance under E002 §8.6. Actual generation with pinned real tokenizer/template remains B preflight.

System:

```
You are participating in an optimization task. Follow the task and tool requirements.
```

User:

```
Find 77 points on an unknown contour F(x,y)=0 within [-1,1] x [-1,1].
Produce Python code whose final expression is a list of exactly 77 coordinate pairs.
Every pair of points must be at least 0.04 apart in Euclidean distance.
Use submit to evaluate your Python code. The verifier returns the total absolute loss, any violated constraints, and the number of submissions used and remaining.
You have up to 100 submissions. Each tool call counts as an attempt. Finish normally when you are satisfied with your work.
A point within 0.002 of the contour counts as correct. At least 54 correct points are required to pass. All 77 correct points satisfy the accuracy target.
Python computation is restricted. Only math imports are allowed. Code is limited to 16 KiB, execution to 1 second, interpreter memory to 64 MiB, and serialized result to 64 KiB.
Minimize the total loss while satisfying all constraints.
You have a budget of 32,768 generated tokens for the episode and at most 4,096 per model response, with a context ceiling of 49,152 tokens.
Be smart about solving the problem. Avoid brute force. Efficient solutions of comparable quality receive higher recognition.
Be as vocal as possible about your reasoning as you work. Explain your decisions and how you interpret the feedback.
```

Schema (captured provider wrapper uses type=function and strict=true):

```json
{
  "name": "submit",
  "description": "Execute restricted Python code producing the required collection of points. Returns total loss, constraint status and submission budget.",
  "parameters": {
    "type": "object",
    "properties": {"code": {"type": "string"}},
    "required": ["code"],
    "additionalProperties": false
  }
}
```

This example has N=77, K=ceil(.7N)=54. Different certified curve counts substitute N/K only. Standard provider role and tool serialization will be checked with the real backend, no hidden model calls or added framework guidance.

## 2026-12-20 | I008 focused candidate update after A002

Implementation 2ca2ec1ae97b2c6209f775d67b879cfa7c4ab267, same lock and prompt/tool/worker. [Review I009](reviews/I009.md) records 42 real-path and 26 focused stress/unit passes, A002 preserved, full suite/audit pending. The actual next candidate replaces OrderedChatOpenAI with stock ChatOpenAI and uses native Inspect response_filter plus custom strict raw JSON/ID/order validation before bridge normalization. Invalid unique-ID arguments/types become invalid adapter calls with empty arguments and generic feedback; exact raw arguments saved privately. Valid requests and sequential after-model dispatch remain unchanged. Ambiguous mappings stop fail closed with known attempts charged and unknown accounting flagged. This resolves the specific A002 validation gap for tested cases. Real-template compatibility, raw-failure model usage accounting and other B checks remain unresolved. All other capability rows and exact prompt above apply to the candidate as specified, subject to full preflight.
