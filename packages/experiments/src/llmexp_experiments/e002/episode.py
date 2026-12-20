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
from inspect_ai.model import ContentText, get_model
from inspect_ai.scorer import Score, scorer
from inspect_ai.tool import ToolCall

from llmexp_benchmarks import scorer as bs
from llmexp_harness import runner
from llmexp_harness.agent import CODE_SCHEMA, Controller, Limits, build_agent
from llmexp_harness.mock_endpoint import ScriptedEndpoint

from .prompt import SYSTEM, TOOL_DESCRIPTION, TOOL_NAME

INFRASTRUCTURE_FAILURE = "infrastructure_failure"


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


def raw_boundary(event, candidate: list, seen: set) -> tuple[list, list]:
    """I008 A05-R1/R2: validate one response's tool calls against the provider's raw response in the fresh, completed
    Inspect model event (Inspect's parser recovers YAML and stray quotes and drops non-function calls). Returns the
    calls to hand to the agent in raw emitted order, plus a per-call record of raw type, name and arguments and the
    adapter representation. Valid calls stay exactly as parsed; invalid ones get empty arguments (never corrected
    code) and are charged as invalid by the controller. Raises RawBoundaryError when the mapping is ambiguous."""
    if (not isinstance(event, ModelEvent) or event.uuid in seen or event.pending is not None or event.call is None
            or not isinstance(event.call.response, dict)):
        raise RawBoundaryError("no fresh completed model event")
    seen.add(event.uuid)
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


class EpisodeRun:
    def __init__(self, spec: EpisodeSpec, worker: runner.Worker):
        self.spec, self.worker = spec, worker
        self.log = EventLog()
        self.ctl = Controller(TOOL_NAME, self.respond, spec.limits, log=self._ctl_log)
        self.infra_error = None
        self.submissions = []
        self.seen_events, self.raw_record = set(), None

    def _ctl_log(self, ev):
        if ev.get("event") == "model_response":
            self.log.add("model_call", call_index=ev["call_index"], usage={"input_tokens": ev["input_tokens"],
                         "output_tokens": ev["output_tokens"]}, generated_total=ev["generated_total"],
                         max_tokens=self.ctl.next_cap, tool_calls=ev["tool_calls"], raw_tool_calls=self.raw_record)
            self.raw_record = None

    async def guard(self, model, messages, tools, tool_choice, cfg):
        problems = []
        base = str(getattr(model.api, "base_url", "") or "")
        if model.name != config.MOCK_MODEL.split("/", 1)[1] or not base.startswith("http://127.0.0.1:"):
            problems.append(f"model {model.name} at {base}")
        if [t.name for t in tools] != [TOOL_NAME]:
            problems.append(f"tools {[t.name for t in tools]}")
        else:
            p = tools[0].parameters.model_dump(exclude_none=True)
            if (tools[0].description != TOOL_DESCRIPTION or set(p.get("properties", {})) != {"code"}
                    or p["properties"]["code"].get("type") != "string" or p.get("required") != ["code"]):
                problems.append("tool schema")
        if cfg.parallel_tool_calls is not None:
            problems.append("parallel_tool_calls set (I006: omitted)")
        if cfg.max_tokens != self.ctl.next_cap:
            problems.append(f"max_tokens {cfg.max_tokens} != cap {self.ctl.next_cap}")
        for m in messages:
            if m.role not in ("system", "user", "assistant", "tool"):
                problems.append(f"role {m.role}")
            if not isinstance(m.content, str) and not all(isinstance(c, ContentText) for c in m.content):
                problems.append(f"non-text content in {m.role}")
        if problems:
            self.log.add("guard_violation", problems=problems)
            raise GuardViolation("; ".join(problems))
        return None

    def newest_model_event(self):
        return next((e for e in reversed(transcript().events) if isinstance(e, ModelEvent)), None)

    async def strict_calls(self, model, output, generate_input):
        """Inspect response_filter (I008): runs after each generation, before the agent sees the calls."""
        ev = self.newest_model_event()
        try:
            calls, self.raw_record = raw_boundary(ev, list(output.message.tool_calls or []), self.seen_events)
        except RawBoundaryError as e:  # fail closed: charge every raw attempt in emitted order, execute none, stop
            self.log.add("raw_boundary_failure", reason=e.reason, inspect_model_event=getattr(ev, "uuid", None),
                         raw_tool_calls=e.raw, accounting="unknown" if e.raw is None else "charged")
            for r in e.raw or []:
                body = r.get(r.get("type")) if isinstance(r.get(r.get("type")), dict) else {}
                self.ctl.handle_call({"id": r.get("id"), "name": body.get("name"), "args": {}}, ambiguous=e.reason)
            raise
        if all(c is d for c, d in zip(calls, output.message.tool_calls or [])) and len(calls) == len(output.message.tool_calls or []):
            return None
        out = output.model_copy(deep=True)
        out.choices[0].message.tool_calls = calls
        return out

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
                graph = build_agent(run.ctl, TOOL_DESCRIPTION, SYSTEM)
                await graph.ainvoke({"messages": [{"role": "user", "content": run.spec.user}]},
                                    config={"recursion_limit": 10_000})
                state = bridge.state
        except Exception as e:  # infrastructure: keep partial evidence, never retry
            run.infra_error = f"{type(e).__name__}: {e}"
        reason = INFRASTRUCTURE_FAILURE if run.infra_error else run.ctl.stop_reason
        run.log.add("stop", reason=reason, used=run.ctl.used, generated=run.ctl.generated,
                    context_used=run.ctl.context_used, model_calls=run.ctl.model_calls, infrastructure_error=run.infra_error)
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
                sample_id=spec.episode_id)
    tmp_logs = out_dir / f".inspect-{spec.episode_id}"
    with ScriptedEndpoint(spec.episode_id, spec.steps, config.MOCK_MODEL_NAME) as ep:
        model = get_model(config.MOCK_MODEL, base_url=ep.base_url, api_key=config.MOCK_API_KEY)
        task = Task(dataset=[Sample(id=spec.episode_id, input=spec.user)], solver=e002_agent(run),
                    scorer=trajectory_record(run), name=f"e002_{spec.fixture}")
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
    calls = [e for e in run.log.events if e["type"] == "model_call"]
    for i, ev in enumerate(calls):
        rec = records[i] if i < len(records) else None
        ev["request"] = rec["request"] if rec else None
        ev["response"] = rec["response"] if rec else None
        msg = rec["response"]["choices"][0]["message"] if rec else {}
        ev["content"] = msg.get("content")
        ev["reasoning"] = msg.get("reasoning_content")
        ev["tool_call_ids"] = [c["id"] for c in msg.get("tool_calls", [])]
        ev["inspect_model_event"] = model_events[i].uuid if i < len(model_events) else None
    for ev in run.log.events:
        ev["inspect_sample_id"] = sample.id if sample else None
        ev["inspect_sample_uuid"] = getattr(sample, "uuid", None) if sample else None
    path = out_dir / f"{spec.episode_id}.events.jsonl"
    with open(path, "x", encoding="utf-8", newline="\n") as f:
        for ev in run.log.events:
            f.write(json.dumps(ev, sort_keys=True) + "\n")
    return {"episode_id": spec.episode_id, "eval": eval_path.name, "events": path.name, "status": log.status,
            "stop": run.log.events[-1]["reason"], "model_calls": len(calls), "endpoint_records": len(records),
            "inspect_model_events": len(model_events), "unexpected_requests": unexpected,
            "submissions": len(run.submissions), "infrastructure_error": run.infra_error}
