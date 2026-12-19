"""A05 increments I005/I006: every tool call of a model response is an independent submission, charged, answered and
logged once in the model's emitted order, independent of scheduling (A05-D1/D2, A05-M1-M3, M6). The agent under test is the real build_agent graph
(Deep Agents on LangChain/LangGraph) with scripted chat completions served by httpx.MockTransport (no network)."""
import asyncio
import functools
import json
import sys
import time

import httpx
import pytest
from langchain.agents.factory import _pending_tool_call_sends
from langchain_core.messages import AIMessage, ToolMessage

from llmexp_benchmarks import scorer as bs
from llmexp_harness import agent as ag

TOOL = "submit"
GOOD = json.dumps({"code": "[[1, 0], [0, 1]]"})


def raw_call(cid, args=GOOD, name=TOOL):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": args}}


def completion(calls=None, text=""):
    msg = {"role": "assistant", "content": text}
    if calls:
        msg["tool_calls"] = calls
    return {"id": "r", "object": "chat.completion", "created": 0, "model": "inspect",
            "choices": [{"index": 0, "finish_reason": "tool_calls" if calls else "stop", "message": msg}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}


class Rig:
    """One real agent graph; each episode() resets the controller and scripts the model's replies."""

    def __init__(self, monkeypatch, delay=0.0):
        self.script, self.log, self.executed, self.delay = [], [], [], delay
        self.ctl = ag.Controller(TOOL, self.respond)
        transport = httpx.MockTransport(lambda req: httpx.Response(200, json=self.script.pop(0)))
        monkeypatch.setattr(ag, "OrderedChatOpenAI", functools.partial(
            ag.OrderedChatOpenAI, http_async_client=httpx.AsyncClient(transport=transport)))
        self.graph = ag.build_agent(self.ctl, "Submit code.", "System.", base_url="http://127.0.0.1:9/v1")

    def respond(self, kind, payload, used, tc):
        cid = str(tc.get("id"))
        if self.delay and cid[-1:].isdigit():  # adversarial: earlier emitted calls take longer
            time.sleep(self.delay * (4 - int(cid[-1])))
        self.log.append((tc.get("id"), kind, used, payload))
        if kind == "submit":
            self.executed.append(tc.get("id"))
        status = {"overflow": bs.BUDGET_EXHAUSTED, "invalid": bs.INVALID}.get(kind, bs.EVALUATED)
        return bs.format_feedback(bs.Outcome(status), used, 100) if status != bs.EVALUATED else f"ok {used}"

    def episode(self, start, *replies):
        self.ctl.used, self.ctl.stop_reason, self.ctl.generated, self.ctl.context_used = start, None, 0, 0
        self.log.clear(), self.executed.clear()
        self.script[:] = [*replies, completion(text="Done.")]
        return asyncio.run(self.graph.ainvoke({"messages": [{"role": "user", "content": "Go."}]}))


def expected(start, n):
    used = [min(100, start + k + 1) for k in range(n)]
    kinds = ["overflow" if start + k >= 100 else "submit" for k in range(n)]
    return used, kinds


@pytest.mark.parametrize("start", [0, 98, 99])
def test_four_call_response_in_emitted_order_despite_adversarial_timing(monkeypatch, start):
    """A05-M1/M3/M6: a four-call response at used=start through the real agent graph, with earlier calls made slower
    than later ones (parallel dispatch would finish them last): each call is charged, executed (until the cap),
    answered and logged in emitted order with its own counters; overflow calls never execute; no call reaches
    LangChain's parallel tools node. At 98: two evaluated (used 99, 100; remaining 1, 0), then two overflow."""
    rig = Rig(monkeypatch, delay=0.02)
    out = rig.episode(start, completion([raw_call(f"c{k}") for k in range(4)]))
    used, kinds = expected(start, 4)
    assert [x[0] for x in rig.log] == ["c0", "c1", "c2", "c3"]
    assert [x[1] for x in rig.log] == kinds and [x[2] for x in rig.log] == used
    assert rig.executed == [f"c{k}" for k in range(4) if kinds[k] == "submit"]
    replies = [m for m in out["messages"] if isinstance(m, ToolMessage)]
    assert [m.tool_call_id for m in replies] == ["c0", "c1", "c2", "c3"]
    for m, u, k in zip(replies, used, kinds):
        assert m.content == (f"ok {u}" if k == "submit" else
                             "Submission budget exhausted.\nSubmissions used: 100\nSubmissions remaining: 0")
    if start == 98:
        assert [100 - u for u in used] == [1, 0, 0, 0] and kinds == ["submit", "submit", "overflow", "overflow"]
    assert rig.ctl.used == min(100, start + 4)
    ai = next(m for m in out["messages"] if isinstance(m, AIMessage) and m.tool_calls)
    assert _pending_tool_call_sends(ai, replies, {}) == []


def test_at_cap_every_call_is_overflow_and_no_model_call(monkeypatch):
    """A05-D1 at used=100: the agent stops before another model call (attempt exhaustion); answering a four-call
    response directly at 100 gives four overflow replies, used 100 and remaining 0, none executed."""
    rig = Rig(monkeypatch)
    rig.episode(100, completion([raw_call(f"c{k}") for k in range(4)]))
    assert rig.log == [] and rig.ctl.stop_reason == ag.ATTEMPT_EXHAUSTION and len(rig.script) == 2
    mw = ag.BudgetMiddleware(rig.ctl)
    out = mw._answer({"messages": [AIMessage(content="", tool_calls=[
        {"name": TOOL, "args": {"code": "1"}, "id": f"c{k}", "type": "tool_call"} for k in range(4)])]})
    assert [(x[0], x[1], x[2]) for x in rig.log] == [(f"c{k}", "overflow", 100) for k in range(4)] and rig.executed == []
    assert all(m.content == "Submission budget exhausted.\nSubmissions used: 100\nSubmissions remaining: 0" for m in out["messages"])


@pytest.mark.parametrize("switch", [0.005, 1e-6])
def test_forced_switch_stress_no_duplicate_reorder_or_overshoot(monkeypatch, switch):
    """A05-D2/M6: 2000 four-call responses (half at used=0, half at used=98) through the real agent graph at the
    default and a 1 microsecond thread switch interval: 0 duplicate counters, 0 reordered calls, 0 overshoot and
    executions exactly for the admitted calls; the interpreter switch interval is restored afterwards."""
    rig = Rig(monkeypatch)
    old = sys.getswitchinterval()
    bad = {"duplicate": 0, "reorder": 0, "overshoot": 0, "counters": 0, "executed": 0}
    try:
        sys.setswitchinterval(switch)
        for t in range(2000):
            start = 98 if t % 2 else 0
            rig.episode(start, completion([raw_call(f"c{k}") for k in range(4)]))
            counted = [u for _, k, u, _ in rig.log if k != "overflow"]
            bad["duplicate"] += len(counted) != len(set(counted))
            bad["reorder"] += [x[0] for x in rig.log] != ["c0", "c1", "c2", "c3"]
            bad["overshoot"] += rig.ctl.used > 100
            bad["counters"] += [x[2] for x in rig.log] != expected(start, 4)[0]
            bad["executed"] += rig.executed != [f"c{k}" for k in range(4) if start + k < 100]
    finally:
        sys.setswitchinterval(old)
    assert sys.getswitchinterval() == old
    assert bad == {"duplicate": 0, "reorder": 0, "overshoot": 0, "counters": 0, "executed": 0}


def test_mixed_valid_and_malformed_keep_provider_order(monkeypatch):
    """A05-D1/M2: LangChain splits a response's valid and unparseable tool calls into two lists; OrderedChatOpenAI
    keeps the raw provider list, so a valid, malformed, valid response is charged and answered in that order: the
    valid calls execute, the malformed one is an invalid submission and never executes."""
    rig = Rig(monkeypatch)
    raw = [raw_call("a"), raw_call("b", "{not json"), raw_call("c")]
    out = rig.episode(0, completion(raw))
    assert [(x[0], x[1], x[2]) for x in rig.log] == [("a", "submit", 1), ("b", "invalid", 2), ("c", "submit", 3)]
    assert rig.log[1][3] == "malformed arguments" and rig.executed == ["a", "c"]
    ai = next(m for m in out["messages"] if isinstance(m, AIMessage) and m.tool_calls)
    assert [c["id"] for c in ai.tool_calls] == ["a", "b", "c"] and ai.tool_calls[1]["args"] == {"__unparseable__": "{not json"}
    assert ai.response_metadata[ag.RAW_TOOL_CALLS] == raw


def test_duplicate_and_missing_call_ids_fail_safe(monkeypatch):
    """A05-M2: replies that cannot be associated unambiguously fail closed: duplicate ids in one response, or a call
    without an id, are charged as invalid in emitted order (raw evidence kept), nothing executes, and the episode
    stops with an error instead of another model call."""
    rig = Rig(monkeypatch)
    with pytest.raises(RuntimeError, match="ambiguous tool call ids"):
        rig.episode(0, completion([raw_call("x", json.dumps({"code": "first"})), raw_call("x", json.dumps({"code": "second"}))]))
    assert [(x[0], x[1], x[2]) for x in rig.log] == [("x", "invalid", 1), ("x", "invalid", 2)] and rig.executed == []
    assert len(rig.script) == 1  # the scripted follow-up reply was never requested
    rig2 = Rig(monkeypatch)
    with pytest.raises(RuntimeError, match="ambiguous tool call ids"):
        rig2.episode(0, completion([{"type": "function", "function": {"name": TOOL, "arguments": GOOD}}]))
    assert [(x[0], x[1], x[2], x[3]) for x in rig2.log] == [(None, "invalid", 1, "missing or duplicate tool call id")]
    assert rig2.executed == []


def test_real_path_order_and_no_execution_for_rejected_calls(controls):
    """A05-D2 on the real path (Deep Agents, LangGraph, Inspect, worker): in C03 every model response's submissions are
    logged in the provider's emitted call order with consecutive request indices; unknown, malformed and overflow
    requests never reach the worker, nor does safety-denied code (refused by the host gate first): worker requests
    equal the submit-kind calls that passed the gate."""
    run = controls["C03-budget-overflow"]
    ev = run["events"]
    subs = [e for e in ev if e["type"] == "submission"]
    assert [e["request_index"] for e in subs] == list(range(1, len(subs) + 1))
    for mc in (e for e in ev if e["type"] == "model_call" and e.get("tool_call_ids")):
        assert [s["call_id"] for s in subs if s["call_id"] in mc["tool_call_ids"]] == mc["tool_call_ids"]
    requests = [w for w in run["worker_events"] if w["event"] == "request"]
    gated = [s for s in subs if s["request_kind"] == "submit" and "gate" in ((s["execution"] or {}).get("diagnostics") or {})]
    assert [s["status"] for s in gated] == [bs.SAFETY_DENIED]
    assert len(requests) == sum(s["request_kind"] == "submit" for s in subs) - len(gated) == 95
