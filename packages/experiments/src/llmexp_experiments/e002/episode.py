"""One E002 episode: Inspect task + agent bridge + Deep Agents + scripted endpoint + Docker worker + verifier."""
import datetime
import json
import math
import shutil
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from .. import config  # noqa: F401  (environment first)
from inspect_ai import Task, eval as inspect_eval
from inspect_ai.agent import AgentState, agent, agent_bridge
from inspect_ai.dataset import Sample
from inspect_ai.event import ModelEvent
from inspect_ai.log import read_eval_log, transcript
from inspect_ai.log._condense import resolve_events_attachments
from inspect_ai.model import ContentText, get_model
from inspect_ai.scorer import Score, scorer
from inspect_ai.tool import ToolCall

from llmexp_benchmarks import scorer as bs
from llmexp_harness import agent as ag
from llmexp_harness import runner
from llmexp_harness.agent import Controller, Limits, build_agent
from llmexp_harness.mock_endpoint import ScriptedEndpoint

from .prompt import SYSTEM, TOOL_DESCRIPTION, TOOL_NAME

INFRASTRUCTURE_FAILURE = "infrastructure_failure"
GENERATIONS = ("model_call", "summary_call", "raw_boundary_failure", "provider_error")  # one provider request each
TERMINAL = {"context_overflow": ag.CONTEXT_OVERFLOW, "refusal": ag.REFUSAL, "provider_error": ag.PROVIDER_ERROR}


def utc() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds")


class EventLog:
    def __init__(self):
        self.events = []

    def add(self, type_: str, **kw) -> dict:
        n = len(self.events) + 1
        ev = {"id": f"E{n:04d}", "seq": n, "utc": utc(), "type": type_, **kw}
        self.events.append(ev)
        return ev


class GuardViolation(RuntimeError):
    pass


class ProviderStop(RuntimeError):
    """The provider rejected a generation (converted to output by Inspect): typed terminal stop, nothing generated."""


class RawBoundaryError(RuntimeError):
    """The provider's raw tool calls cannot be matched unambiguously to the parsed ones (raw None: count unknown)."""

    def __init__(self, reason: str, raw: list | None = None):
        super().__init__(reason)
        self.reason, self.raw = reason, raw


def _unique_keys(pairs):
    if len({k for k, _ in pairs}) != len(pairs):
        raise ValueError("duplicate key")
    return dict(pairs)


def _no_constant(name):
    raise ValueError(f"non-finite constant {name}")


def strict_code_args(text) -> dict | None:
    """I008 A05-R2: the arguments as a strict RFC 8259 JSON object whose only key is "code", holding a string; None
    for anything else (duplicate keys, NaN/Infinity, trailing bytes, YAML, other keys or types)."""
    try:
        v = json.loads(text, object_pairs_hook=_unique_keys, parse_constant=_no_constant)
    except (TypeError, ValueError, RecursionError):
        return None
    return v if isinstance(v, dict) and list(v) == ["code"] and isinstance(v["code"], str) else None


def fresh_event(event, seen: set):
    """The newest Inspect model event, completed and not yet consumed; marks it consumed."""
    if (not isinstance(event, ModelEvent) or event.uuid in seen or event.pending is not None or event.call is None
            or not isinstance(event.call.response, dict)):
        raise RawBoundaryError("no fresh completed model event")
    seen.add(event.uuid)
    return event


def usage_of(output) -> dict | None:
    u = output.usage
    return None if u is None else {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens}


def raw_boundary(event, candidate: list, seen: set) -> tuple[list, list]:
    """I008 A05-R1/R2: validate one response's tool calls against the provider's raw response in the fresh, completed
    Inspect model event (Inspect's parser recovers YAML and stray quotes and drops non-function calls). Returns the
    calls to hand to the agent in raw emitted order, plus a per-call record of raw type, name and arguments and the
    adapter representation. Valid calls stay exactly as parsed; invalid ones get empty arguments (never corrected
    code) and are charged as invalid by the controller. Raises RawBoundaryError when the mapping is ambiguous."""
    fresh_event(event, seen)
    choices = event.call.response.get("choices")
    if not isinstance(choices, list) or len(choices) != 1 or len(event.output.choices) != 1:
        raise RawBoundaryError("not exactly one generation")
    msg = choices[0].get("message") or {}
    raw = [dict(r) if isinstance(r, dict) else {} for r in msg.get("tool_calls") or []]
    ids = [r.get("id") for r in raw]
    if msg.get("function_call"):
        raise RawBoundaryError("legacy function_call outside tool_calls", raw)
    if not all(isinstance(i, str) and i for i in ids) or len(set(ids)) != len(ids):
        raise RawBoundaryError("missing or duplicate raw tool call id", raw)
    parsed = [(c.id, c.function, c.arguments) for c in candidate]
    fn = [r for r in raw if r.get("type") == "function"]
    if ([(r["id"], (r.get("function") or {}).get("name")) for r in fn] != [p[:2] for p in parsed]
            or [(c.id, c.function, c.arguments) for c in event.output.message.tool_calls or []] != parsed):
        raise RawBoundaryError("raw and parsed tool calls differ in id, name or order", raw)
    by_id = {c.id: c for c in candidate}
    calls, record = [], []
    for r in raw:
        t = r.get("type")
        body = r.get(t) if isinstance(r.get(t), dict) else {}
        name, args = body.get("name"), body.get("arguments" if t == "function" else "input")
        if t != "function":
            rep = "unsupported_type"
        elif (v := strict_code_args(args)) is None:
            rep = "invalid_arguments"
        elif by_id[r["id"]].arguments != v:
            raise RawBoundaryError("parsed arguments differ from the raw JSON", raw)
        else:
            rep = "unchanged"
        calls.append(by_id[r["id"]] if rep == "unchanged" else
                     ToolCall(id=r["id"], function=name if isinstance(name, str) and name else str(t), arguments={}))
        record.append({"id": r["id"], "type": t, "name": name, "raw_arguments": args, "representation": rep})
    return calls, record


@dataclass
class EpisodeSpec:
    episode_id: str
    fixture: str  # "demo" or "control"
    geometry: object
    n: int
    r2: Fraction
    eps: Fraction
    user: str
    steps: list
    curve_id: str | None = None
    limits: Limits = field(default_factory=Limits)
    labels: dict = field(default_factory=dict)
    max_input_tokens: int = config.CONTEXT_WINDOW  # synthetic model profile window (native summarization policy)
    time_limit: int | None = None  # Inspect Task time_limit (operator time stop), seconds


class EpisodeRun:
    def __init__(self, spec: EpisodeSpec, worker: runner.Worker):
        self.spec, self.worker = spec, worker
        self.log = EventLog()
        self.ctl = Controller(TOOL_NAME, self.respond, spec.limits, log=self._ctl_log)
        self.infra_error = None
        self.submissions = []
        self.seen_events, self.pending = set(), None
        self.current = None  # the role record of the generation in flight (set by guard, consumed by strict_calls)

    def _ctl_log(self, ev):
        if ev.get("event") == "model_response":
            p, self.pending = self.pending or {}, None
            rec = {"finish_reason": ev["finish_reason"], **{k: v for k, v in p.items() if k != "role"}}  # provider's own if known
            self.log.add("model_call", call_index=ev["call_index"], tool_calls=ev["tool_calls"], role=ag.TASK,
                         agent_finish_reason=ev["finish_reason"], **rec)

    @staticmethod
    def request_shape(messages, tools) -> str | None:
        last = messages[-1] if messages else None
        text = last.text if last is not None and last.role == "user" else None
        if tools:
            return "continuation" if text == ag.SUMMARY_CONTINUATION_TEXT else "task"
        if len(messages) == 1 and isinstance(text, str) and text.startswith(ag.SUMMARY_STANDALONE_PREFIX):
            return "standalone"
        return None

    async def guard(self, model, messages, tools, tool_choice, cfg):
        """Inspect GenerateFilter before every provider request: exactly one LangChain run must be waiting for it (its
        role comes from the RoleRecorder), and the request must have that role's native shape. Fails closed."""
        problems = []
        run = self.ctl.recorder.claim()
        stale, self.current = self.current, None
        role = run["role"] if run else None
        shape = self.request_shape(messages, tools)
        if run is None:
            problems.append("missing or ambiguous model run role")
        if stale is not None:
            problems.append(f"previous generation {stale['run_id']} has no recorded response")
        if self.ctl.stop_reason:
            problems.append(f"episode already stopped ({self.ctl.stop_reason}): no further generation")
        if role == ag.TASK and shape != "task":
            problems.append(f"task role with {shape} request shape")
        if role == ag.SUMMARY and shape not in ("continuation", "standalone"):
            problems.append(f"summary role with {shape} request shape")
        base = str(getattr(model.api, "base_url", "") or "")
        if model.name != config.MOCK_MODEL.split("/", 1)[1] or not base.startswith("http://127.0.0.1:"):
            problems.append(f"model {model.name} at {base}")
        if shape == "standalone":
            pass  # native standalone summary: no tools
        elif [t.name for t in tools] != [TOOL_NAME]:
            problems.append(f"tools {[t.name for t in tools]}")
        else:
            p = tools[0].parameters.model_dump(exclude_none=True)
            if (tools[0].description != TOOL_DESCRIPTION or set(p.get("properties", {})) != {"code"}
                    or p["properties"]["code"].get("type") != "string" or p.get("required") != ["code"]):
                problems.append("tool schema")
        if cfg.parallel_tool_calls is not None:
            problems.append("parallel_tool_calls set (I006: omitted)")
        if cfg.max_tokens is not None:
            problems.append(f"max_tokens {cfg.max_tokens} set (v002: no artificial quota)")
        for m in messages:
            if m.role not in ("system", "user", "assistant", "tool"):
                problems.append(f"role {m.role}")
            if not isinstance(m.content, str) and not all(isinstance(c, ContentText) for c in m.content):
                problems.append(f"non-text content in {m.role}")
        if problems:
            self.log.add("guard_violation", problems=problems, role=role, run_id=run and run["run_id"], shape=shape)
            raise GuardViolation("; ".join(problems))
        self.current = {"role": role, "run_id": run["run_id"], "shape": shape}
        return None

    def newest_model_event(self):
        """The newest live ModelEvent with its provider call resolved: the transcript condenses long call strings (such
        as a long code argument) into attachment:// references in place, so they are swapped back with Inspect's own
        resolver (a copy; the logged event is untouched)."""
        t = transcript()
        ev = next((e for e in reversed(t.events) if isinstance(e, ModelEvent)), None)
        return ev and resolve_events_attachments([ev], t.attachments, "full")[0]

    async def strict_calls(self, model, output, generate_input):
        """Inspect response_filter: runs after each generation, before LangChain sees it. Records the generation with
        its role, usage and finish reason; provider errors stop the episode; summary replies never reach the budget;
        task replies pass the I008 raw boundary."""
        ev = self.newest_model_event()
        cur, self.current = self.current, None
        uuid = getattr(ev, "uuid", None)
        base = {"inspect_model_event": uuid, "usage": usage_of(output), "usage_missing": output.usage is None,
                "stop_reason": output.stop_reason, "finish_reason": None}
        if cur is None:  # no role recorded for this generation: fail closed before any worker
            self.log.add("raw_boundary_failure", reason="generation without a recorded role", raw_tool_calls=None,
                         accounting="unknown", role=None, **base)
            raise GuardViolation("generation without a recorded role")
        base.update(role=cur["role"], run_id=cur["run_id"], shape=cur["shape"])
        call = getattr(ev, "call", None)
        if call is not None and call.error:  # Inspect converted a provider error into output: typed terminal stop
            if isinstance(ev, ModelEvent) and ev.uuid not in self.seen_events:
                self.seen_events.add(ev.uuid)
            kind = ("context_overflow" if output.stop_reason == "model_length" else
                    "refusal" if output.stop_reason == "content_filter" else "provider_error")
            self.ctl.stop_reason = TERMINAL[kind]
            self.log.add("provider_error", kind=kind, error=call.response, **base)
            raise ProviderStop(f"{kind}: provider rejected the {cur['role']} request")
        try:
            raw_msg = (call.response.get("choices") or [{}])[0] if call is not None and isinstance(call.response, dict) else {}
            base["finish_reason"] = raw_msg.get("finish_reason") if isinstance(raw_msg, dict) else None
        except (AttributeError, IndexError, TypeError):
            pass
        if cur["role"] == ag.SUMMARY:
            return self.summary_response(ev, output, base)
        try:
            calls, raw_record = raw_boundary(ev, list(output.message.tool_calls or []), self.seen_events)
            self.pending = {**base, "raw_tool_calls": raw_record}
        except RawBoundaryError as e:  # fail closed: charge every raw attempt in emitted order, execute none, stop
            self.log.add("raw_boundary_failure", reason=e.reason, raw_tool_calls=e.raw,
                         accounting="unknown" if e.raw is None else "charged", **base)
            for r in e.raw or []:
                body = r.get(r.get("type")) if isinstance(r.get(r.get("type")), dict) else {}
                self.ctl.handle_call({"id": r.get("id"), "name": body.get("name"), "args": {}}, ambiguous=e.reason)
            raise
        if all(c is d for c, d in zip(calls, output.message.tool_calls or [])) and len(calls) == len(output.message.tool_calls or []):
            return None
        out = output.model_copy(deep=True)
        out.choices[0].message.tool_calls = calls
        return out

    def summary_response(self, ev, output, base):
        """A native summary reply: recorded with its exact raw message, never charged or executed. Any tool call in it
        (valid, malformed, unsupported or with duplicate IDs) is discarded output: it is handed back as an argument-free
        call so the framework's own rule rejects the reply and falls back to its standalone summary."""
        fresh_event(ev, self.seen_events)
        choices = ev.call.response.get("choices")
        if not isinstance(choices, list) or len(choices) != 1 or len(output.choices) != 1:
            self.log.add("raw_boundary_failure", reason="not exactly one generation", raw_tool_calls=None,
                         accounting="unknown", **base)
            raise RawBoundaryError("summary reply is not exactly one generation")
        msg = choices[0].get("message") or {}
        raw = [dict(r) if isinstance(r, dict) else {"raw": r} for r in msg.get("tool_calls") or []]
        if msg.get("function_call"):
            raw.append({"type": "function_call", "function_call": msg["function_call"]})
        discard = bool(raw or output.message.tool_calls)
        self.log.add("summary_call", content=msg.get("content"), reasoning=msg.get("reasoning_content"),
                     raw_tool_calls=raw or None, discarded=discard, truncated=base["finish_reason"] == "length", **base)
        if not discard:
            return None
        ids = [r.get("id") for r in raw]
        unique = all(isinstance(i, str) and i for i in ids) and len(set(ids)) == len(ids)
        calls = [ToolCall(id=ids[k] if unique else f"discarded-summary-call-{k}", arguments={},
                          function=str((r.get("function") or {}).get("name") or r.get("type") or "unknown"))
                 for k, r in enumerate(raw)] or [ToolCall(id=f"discarded-summary-call-{k}", function=c.function, arguments={})
                                                 for k, c in enumerate(output.message.tool_calls)]
        out = output.model_copy(deep=True)
        out.choices[0].message.tool_calls = calls
        return out

    terminal_error = None

    def add_stop(self, reason, **extra):
        summaries = [e for e in self.log.events if e["type"] == "summary_call"]
        usage = {role: {"calls": 0, "input_tokens": 0, "output_tokens": 0, "missing_usage": 0} for role in (ag.TASK, ag.SUMMARY)}
        for e in self.log.events:
            if e["type"] in GENERATIONS and e.get("role") in usage:
                u = usage[e["role"]]
                u["calls"] += 1
                if e.get("usage"):
                    u["input_tokens"] += e["usage"]["input_tokens"]
                    u["output_tokens"] += e["usage"]["output_tokens"]
                else:
                    u["missing_usage"] += 1
        self.log.add("stop", reason=reason, used=self.ctl.used, model_calls=self.ctl.model_calls,
                     summary_calls=len(summaries), usage=usage,  # an abandoned request's usage is unknown too
                     measurement_valid=not any(u["missing_usage"] for u in usage.values()) and not extra.get("unanswered_request"),
                     role_runs=[{k: r[k] for k in ("run_id", "role", "state", "error")} for r in self.ctl.recorder.runs],
                     infrastructure_error=self.infra_error, terminal_error=self.terminal_error, **extra)

    def respond(self, kind: str, payload, used: int, tc: dict) -> str:
        sp = self.spec
        execution, outcome = None, None
        if kind == "overflow":
            outcome = bs.Outcome(bs.BUDGET_EXHAUSTED)
        elif kind == "invalid":
            outcome = bs.Outcome(bs.INVALID)
        else:
            res = self.worker.run(payload)
            execution = {"status": res.status, "diagnostics": res.diagnostics, "elapsed_s": round(res.elapsed_s, 4),
                         "value": res.value}  # private raw output (bounded to 64 KiB by the worker)
            if res.status == runner.OK:
                outcome = bs.evaluate(sp.geometry, res.value, sp.n, sp.r2, sp.eps)
            elif res.status == runner.SAFETY_DENIED:
                outcome = bs.Outcome(bs.SAFETY_DENIED)
            elif res.status == runner.EXECUTION_FAILED:
                outcome = bs.Outcome(bs.EXECUTION_FAILED)
            elif res.status == runner.UNSUPPORTED_OUTPUT:
                outcome = bs.Outcome(bs.INVALID)
            else:
                self.log.add("infrastructure_error", call_id=tc.get("id"), execution=execution)
                raise RuntimeError(f"worker infrastructure error: {res.diagnostics}")
        text = bs.format_feedback(outcome, used, sp.limits.max_calls)
        overflow = kind == "overflow"
        ev = self.log.add(
            "submission", request_index=len(self.submissions) + 1, attempt=None if overflow else used,
            phase="overflow" if overflow else "submission",
            call_id=tc.get("id"), tool_name=tc.get("name"), raw_args=tc.get("args"), request_kind=kind,
            invalid_reason=payload if kind == "invalid" else None, code=payload if kind == "submit" else None,
            execution=execution, status=outcome.status,
            points=[list(p) for p in outcome.points] if outcome.points else None,
            objective=outcome.loss if outcome.loss is not None and math.isfinite(outcome.loss) else None,
            constraints=([bs.DOMAIN_MSG] if outcome.domain_violated else []) + ([bs.EXCLUSION_MSG] if outcome.exclusion_violated else [])
            if outcome.status == bs.EVALUATED else None,
            feedback=text, used=used, remaining=sp.limits.max_calls - used,
            g=outcome.g, q=outcome.q, feasible=outcome.feasible, passing=outcome.passing,
            private={"residuals": outcome.residuals, "dist_bounds": outcome.dist_bounds, "unresolved": outcome.unresolved})
        self.submissions.append(ev)
        transcript().info({"e002_event": ev["id"], "attempt": used, "status": outcome.status, "call_id": tc.get("id")},
                          source="e002")
        return text


@agent
def e002_agent(run: EpisodeRun):
    async def execute(state: AgentState) -> AgentState:
        try:
            async with agent_bridge(state, filter=run.guard, forward_generation_config=True,
                                    response_filter=run.strict_calls) as bridge:
                graph = build_agent(run.ctl, TOOL_DESCRIPTION, SYSTEM, run.spec.max_input_tokens)
                await graph.ainvoke({"messages": [{"role": "user", "content": run.spec.user}]},
                                    config={"recursion_limit": 10_000})
                state = bridge.state
        except Exception as e:  # keep partial evidence, never retry; a provider-typed stop is not an infrastructure error
            if run.ctl.stop_reason in TERMINAL.values():
                run.terminal_error = f"{type(e).__name__}: {e}"
            else:
                run.infra_error = f"{type(e).__name__}: {e}"
        run.add_stop(INFRASTRUCTURE_FAILURE if run.infra_error else run.ctl.stop_reason)
        return state
    return execute


@scorer(metrics=[])
def trajectory_record(run: EpisodeRun):
    async def score(state, target):
        subs = [e for e in run.submissions if e["phase"] == "submission"]
        return Score(value=len(subs), explanation="descriptive count of counted submissions; no primary statistic",
                     metadata={"stop": run.log.events[-1]["reason"] if run.log.events else None,
                               "statuses": [e["status"] for e in subs]})
    return score


def run_episode(spec: EpisodeSpec, out_dir: Path, worker: runner.Worker) -> dict:
    """Run one scripted episode. Writes <id>.eval and <id>.events.jsonl under out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    run = EpisodeRun(spec, worker)
    run.log.add("episode_start", episode_id=spec.episode_id, fixture=spec.fixture, curve_id=spec.curve_id, n=spec.n,
                r2=str(spec.r2), eps=str(spec.eps), limits=spec.limits.__dict__, labels=spec.labels,
                sample_id=spec.episode_id, model_profile={"max_input_tokens": spec.max_input_tokens},
                time_limit_s=spec.time_limit)
    tmp_logs = out_dir / f".inspect-{spec.episode_id}"
    with ScriptedEndpoint(spec.episode_id, spec.steps, config.MOCK_MODEL_NAME) as ep:
        model = get_model(config.MOCK_MODEL, base_url=ep.base_url, api_key=config.MOCK_API_KEY)
        task = Task(dataset=[Sample(id=spec.episode_id, input=spec.user)], solver=e002_agent(run),
                    scorer=trajectory_record(run), name=f"e002_{spec.fixture}", time_limit=spec.time_limit)
        logs = inspect_eval(task, model=model, log_dir=str(tmp_logs), display="none", log_model_api=True,
                            max_retries=0, fail_on_error=False, log_realtime=False)  # no live-view sample buffer DB
        records, unexpected = ep.records, ep.unexpected
    log = logs[0]
    eval_path = out_dir / f"{spec.episode_id}.eval"
    if eval_path.exists():
        raise FileExistsError(f"refusing to overwrite evidence: {eval_path.name}")
    shutil.move(log.location, eval_path)
    shutil.rmtree(tmp_logs, ignore_errors=True)
    full = read_eval_log(str(eval_path))
    sample = full.samples[0] if full.samples else None
    model_events = [e for e in (sample.events if sample else []) if type(e).__name__ == "ModelEvent"]
    if run.log.events[-1]["type"] != "stop":  # the sample was cancelled (Inspect time limit): typed operator stop
        lim = getattr(sample, "limit", None) if sample else None
        pending = [r for r in run.ctl.recorder.runs if r["state"] == "started"]
        run.add_stop(ag.TIME_LIMIT if lim is not None and lim.type == "time" else INFRASTRUCTURE_FAILURE,
                     inspect_limit=lim.model_dump() if lim is not None else None,
                     unanswered_request=len(records) - len([e for e in run.log.events if e["type"] in GENERATIONS]),
                     pending_runs=[r["run_id"] for r in pending])
    gens = [e for e in run.log.events if e["type"] in GENERATIONS]
    calls = [e for e in gens if e["type"] == "model_call"]
    for i, ev in enumerate(gens):  # one provider request (endpoint record) and one Inspect model event per generation
        rec = records[i] if i < len(records) else None
        ev["request"] = rec["request"] if rec else None
        ev["response"] = rec["response"] if rec else None
        ev["provider_error_reply"] = rec.get("error") if rec else None
        msg = rec["response"]["choices"][0]["message"] if rec and rec["response"] else {}
        ev["content"] = msg.get("content")
        ev["reasoning"] = msg.get("reasoning_content")
        ev["tool_call_ids"] = [c.get("id") for c in msg.get("tool_calls", []) if isinstance(c, dict)]
        ev["inspect_model_event_order"] = model_events[i].uuid if i < len(model_events) else None
    for ev in run.log.events:
        ev["inspect_sample_id"] = sample.id if sample else None
        ev["inspect_sample_uuid"] = getattr(sample, "uuid", None) if sample else None
    path = out_dir / f"{spec.episode_id}.events.jsonl"
    with open(path, "x", encoding="utf-8", newline="\n") as f:
        for ev in run.log.events:
            f.write(json.dumps(ev, sort_keys=True) + "\n")
    stop = run.log.events[-1]
    return {"episode_id": spec.episode_id, "eval": eval_path.name, "events": path.name, "status": log.status,
            "stop": stop["reason"], "model_calls": len(calls), "summary_calls": stop["summary_calls"],
            "generations": len(gens), "endpoint_records": len(records), "unanswered_requests": stop.get("unanswered_request", 0),
            "inspect_model_events": len(model_events), "unexpected_requests": unexpected,
            "submissions": len(run.submissions), "infrastructure_error": run.infra_error,
            "measurement_valid": stop["measurement_valid"]}
