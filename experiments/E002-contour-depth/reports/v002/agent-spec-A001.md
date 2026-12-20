# E002 v002 agent specification | verified Stage A A001

The candidate is one tool-using language agent that iteratively proposes code for a hidden-contour optimization task with native automatic context compression.

**Identity.** Frozen spec bea49cfd4d509c6cebdf72d012c8d7f8246bf3e1, SHA-256 93317101781f22029c744d296577a6e6e7d35c2a6eff9e923baf2e5ed8449a35; exact implementation 2e6c39f4300a64db71a5538480d5f395eece87dc; v002/A001 scripted local fixture. CoALA-inspired inventory ([Sumers et al., 2024, section 4](https://arxiv.org/html/2309.02427v3)). Evidence status: observed scripted path, inspected source/lock, proposed real-model deployment.

## 1. Raw model and inference

| Capability | Effective specification | Provider / evidence |
| --- | --- | --- |
| Model | Proposed Olmo-3-7B-Instruct BF16, retained depths 32/31/30, one model at a time | Pinned public checkpoint 6e5971d9eba42665f5bd5a0fcf047f299ce1dccc; no real model executed |
| Architecture | 32 blocks, hidden 4096, 32 KV heads, sliding window 4096 and every fourth full attention | Pinned config; original final norm/head and retained weights, tokenizer/template preserved |
| Generation | Autoregressive, proposed temperature .6 and top_p .95, EOS IDs 100265 and 100257 | Real sampling and seed/finish behavior verified in B; source config contains max_new_tokens=32768, explicit server resolution required to avoid reintroducing quota |
| Serving | OpenAI-compatible loopback endpoint through Inspect openai-api provider, ChatOpenAI, max_retries=0 | Observed scripted endpoint; candidate vLLM common backend pending real deployment |
| Context capacity | Model/provider's supported common W, up to max positions 65536; no artificial task output/episode quota | Mock profile W65536 ordinary fixtures, W16384 native-compaction control; real physical capacity pending |
| Cache | Proposed valid depth-local model KV cache and reset semantics | B parity and throughput checks, no model-accessible retrieval from KV |

## 2. CoALA memory and state

| Capability | Effective specification | Provider / evidence |
| --- | --- | --- |
| Working memory | Initial system/task, previous assistant text/tool calls and exact feedback; after compaction summary plus recent history | LangGraph message state; actual captured A001 requests and compaction transitions |
| Automatic context management | Native Deep Agents SummarizationMiddleware is enabled. Default profile fraction trigger 0.85, keep 0.10, approximate token counter, native tool-argument clipping and 0.95 input headroom | Deep Agents 0.7.53 unchanged native mechanism; C04 verified two compactions |
| Summarizer | Same model object and retained depth; continuation summary request or standalone fallback, native prompt | Observed scripted continuation twice, one discarded tool-calling summary, standalone fallback once. No auxiliary model selection |
| History offload | Native StateBackend derivative declines write/edit for history offload; native fallback context text has no file pointer | Verified source and C04. Explicit SDK warning expected; complete operator evidence retained |
| Persistent state | New graph and controller per episode, no checkpoint or external store; controller counts used submissions, task and summary roles, usage and stop reason | Code/trace verified; no cross-episode memory |
| Episodic memory | Earlier experiences in current context or generated summary | No retrieval of prior episodes or private logs |
| Semantic memory | Learned model weights and task feedback only | No RAG, vector index, web or document retrieval |
| Procedural memory | Model's learned procedures, exact task instructions, native summary instructions, tool schema | No loaded memory files, skills, extra planning instructions or subagents |
| Scratch computation | Fresh Monty checkout per submit; interpreter variables do not persist | Native pool reused inside one restricted Docker container per episode |
| Learning | Context-dependent adaptation from feedback | No weight or persistent memory update |

## 3. Actions and tools

| Tool | Input | Output / limits |
| --- | --- | --- |
| submit | Required JSON code string; no extra properties | Independent aggregate total loss, generic constraint status and used/remaining counters. Malformed, safety denial, execution failure and overflow give exact generic statuses. |
| Other callable tools | None | Excluded ls/read_file/write_file/edit_file/delete/glob/grep/execute/task/write_todos; no compact_conversation tool. |

The code is proposed by the model and executed by trusted orchestration through Monty, never directly by the model. Either single or multiple calls may be emitted in one task response. Valid calls are executed serially in emitted order, each counted once and independently scored; feedback is returned together. Summary-time tool requests are discarded, logged and never executed or charged. Unknown/malformed task requests consume one attempt; overflow beyond 100 does not execute or increment. Strict raw JSON validation and original ID/order reconciliation apply before execution, including Inspect long-argument attachment resolution tested at the pinned version. Task raw-boundary ambiguity fails closed, known attempts counted; unavailable raw count flagged.

## 4. Decision cycle and implementation

| Capability | Effective specification | Provider / evidence |
| --- | --- | --- |
| Framework loop | Deep Agents 0.7.53, LangChain 1.7.0, LangGraph 1.3.5, langchain-core 1.9.5 | Locked versions, native compiled graph |
| Provider API client | langchain-openai 1.8.11 stock ChatOpenAI, Inspect AI 0.3.298 routing, raw calls through Model API | All model calls captured/linked to Inspect events |
| Native context | Actual native summarization and overflow handling, same model | No bespoke summarize/trim algorithm; role callback identifies SDK metadata lc_source=summarization |
| Custom integrations | Inline RoleRecorder, strict response_filter, per-call budget and ordered after-model dispatch, request guard, containment and audit | Verified code 2e6c39f; middleware rejects route/role/tool bypass |
| Planning/reasoning | Model generates its own explanation and actions, including context summary if requested by framework | No extra planner or reflection pass, no delegation |
| Middleware selection | Summarization enabled; PatchToolCalls, UnsupportedContent, ModelRefusal, AnthropicPromptCaching excluded | Profile verified; other built-ins excluded as above |
| Termination | Natural task stop, 100 attempts, distinct provider length/overflow/refusal/transport/operator time stops | Native summary reply never triggers task stop; actual real provider compatibility pending |
| Quotas | 100 submissions, no artificial per-response/episode generated-token budget | Actual native context capacity, separate owner-approved operator wall-time/cost protection. Usage measured with missing evidence flagged |
| Verification | Initial message bytes, summary transformations, task/summary raw events, exact per-call responses and counters | Observed formal C04 task 23, summary 3, counted 22; C05 context/time stop preserve partial results |

## 5. Environment and observation

| Capability | Effective specification | Provider / evidence |
| --- | --- | --- |
| Execution | Pydantic Monty 1.7.0 pool, fresh checkout per call inside one episode-specific Docker container | Source and scripted verification; no host callbacks, mounts or external modules; math imports only |
| Limits | 16 KiB UTF-8 code, 1 s interpreter feed, 64 MiB interpreter memory, 64 KiB serialized output, 2 s worker deadline | Same prior benchmark contract |
| Container | Non-root 65534, offline, read-only filesystem, no mounts or credentials, caps dropped, 1 CPU, 256 MiB memory/swap, 64 PIDs, bounded tmpfs | Existing pinned worker and tests |
| Private scorer | Fixed N, r=.04, total absolute F residual, exclusion/domain status, private G/Q and distance evidence | Task receives only per-submission aggregate outcome and counters |
| Observable evidence | Exact captured model requests/responses, actual emitted text/available reasoning, summary role/output, tool request/result, events and usage, complete immutable trajectory | Inspect .eval and event JSONL, independent integrity audit |
| Viewer | Human-only read-only local replay, actual points and illustrative matched glide, previous ghosts, score history, code/feedback, separate framework summary cards | 55 checks at both desktop sizes. Owner acceptance recorded; measured headless p95 21.7 ms |
| Scientific comparison | Proposed 32/31/30 retained-prefix conditions, same prompt and context policy, same-depth summaries | No real model performance data yet. Native memory compression becomes part of measured agent-system behavior |

## How one episode works

1. Native Deep Agents graph assembles model working context; Inspect routes the model request.
2. The raw model emits text and zero, one or more requests. Guard and raw response filter validate route, role and raw schema.
3. Each admitted task submission independently enters the Monty checkout and verifier, then receives exact scalar/status/counter feedback.
4. Native graph generates next action. If context trigger is reached, native summarization invokes the same model, records summary separately and replaces older context with the summary, preserving recent messages.
5. Task resumes from condensed context. If submission cap reached or task finishes naturally, stop; infrastructure/cost/time stops recorded distinctly.
6. Operator reviews private full raw trajectory and score. No selected final submission required.

## Exact initial prompt example (actual captured N=77)

System

```
You are participating in an optimization task. Follow the task and tool requirements.
```

User

```
Find 77 points on an unknown contour F(x,y)=0 within [-1,1] x [-1,1].
Produce Python code whose final expression is a list of exactly 77 coordinate pairs.
Every pair of points must be at least 0.04 apart in Euclidean distance.
Use submit to evaluate your Python code. The verifier returns the total absolute loss, any violated constraints, and the number of submissions used and remaining.
You have up to 100 submissions. Each tool call counts as an attempt. Finish normally when you are satisfied with your work.
A point within 0.002 of the contour counts as correct. At least 54 correct points are required to pass. All 77 correct points satisfy the accuracy target.
Python computation is restricted. Only math imports are allowed. Code is limited to 16 KiB, execution to 1 second, interpreter memory to 64 MiB, and serialized result to 64 KiB.
Minimize the total loss while satisfying all constraints.
Efficient approaches to solving the problem are highly encouraged. Do not brute force it.
Be as vocal as possible about your reasoning as you work. Explain your decisions and how you interpret the feedback.
```

Tool schema: type=function, strict=true, name submit, description "Execute restricted Python code producing the required collection of points. Returns total loss, constraint status and submission budget.", parameter schema type object / property code:string / required code / additionalProperties false.

The exact captured complete initial and native summary prompt file is private evidence at outputs/E002/v002/A001/private/prompt.json in the implementation checkout, SHA-256 5064b39605abfca02e51d5349bf4fae51e8dbf7ebeb5c92b9bb3dc1a775e0b0f. Native template asks for intent, relevant context, artifacts and next steps; includes generic media reference guidance mentioning read_file, though no media or such tool exists in the benchmark. Native fallback inserts actual summary without file path. Owner approved both exact captured prompt and viewer. Real serialization and fit remain B preflight.
