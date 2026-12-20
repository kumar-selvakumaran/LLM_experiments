"""I008 (A05-R1-R4): the provider's raw tool calls are validated at Inspect's boundary (agent_bridge response_filter),
before the agent or the worker sees them. Inspect's own parser recovers YAML and stray quotes and drops
non-function calls; strict JSON validation turns those into charged invalid calls in raw emitted order, valid calls
pass unchanged, and ambiguous mappings charge every raw attempt and stop without execution."""
import asyncio
import json

import pytest
from inspect_ai.event import ModelEvent
from inspect_ai.model import ChatMessageAssistant, GenerateConfig, ModelCall, ModelOutput
from inspect_ai.model._call_tools import parse_tool_call
from inspect_ai.tool import ToolCall, ToolInfo, ToolParam, ToolParams

from llmexp_benchmarks import scorer as bs
from llmexp_harness import runner
from llmexp_experiments.e002 import audit
from llmexp_experiments.e002 import fixtures as fx
from llmexp_experiments.e002.episode import (EpisodeRun, EpisodeSpec, RawBoundaryError, raw_boundary, run_episode,
                                              strict_code_args)
from llmexp_experiments.e002.prompt import TOOL_NAME

GOOD = fx.GOOD
VALID = json.dumps({"code": GOOD})
VALID2 = json.dumps({"code": "[[0.5, 0], [0, 1]]"})
INVALID_ARGS = {
    "bare string (YAML scalar)": "print(1)",
    "YAML mapping": "code: '[[1, 0], [0, 1]]'",
    "duplicate key": '{"code": "[[9, 9]]", "code": "[[1, 0], [0, 1]]"}',
    "trailing quotes": VALID + '""',
    "trailing bytes": VALID + " x",
    "NaN": '{"code": NaN}',
    "-Infinity": '{"code": -Infinity}',
    "not an object": json.dumps([GOOD]),
    "extra key": json.dumps({"code": GOOD, "x": 1}),
    "non-string code": json.dumps({"code": 1}),
    "invalid JSON": "{not json",
    "empty": "",
}
TOOLS = [ToolInfo(name=TOOL_NAME, description="d",
                  parameters=ToolParams(properties={"code": ToolParam(type="string")}, required=["code"]))]


def fcall(cid, args=VALID, name=TOOL_NAME):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": args}}


def custom(cid, code=GOOD):
    return {"id": cid, "type": "custom", "custom": {"name": TOOL_NAME, "input": code}}


def inspect_parse(raw):
    """What Inspect 0.3.298's openai provider hands on (chat_tool_calls_from_openai): function calls only."""
    return [parse_tool_call(r["id"], r["function"]["name"], r["function"]["arguments"], TOOLS)
            for r in raw if r.get("type") == "function"]


def event(raw, candidate=None, choices=1, **extra):
    cand = inspect_parse(raw) if candidate is None else candidate
    out = ModelOutput.from_message(ChatMessageAssistant(content="", tool_calls=cand or None))
    msg = {"role": "assistant", "content": "", "tool_calls": raw, **extra}
    resp = {"choices": [{"index": i, "message": msg} for i in range(choices)]}
    return ModelEvent(model="m", input=[], tools=[], tool_choice="auto", config=GenerateConfig(), output=out,
                      call=ModelCall(request={}, response=resp)), cand


def test_strict_code_args():
    assert strict_code_args(VALID) == {"code": GOOD} and strict_code_args(" \n" + VALID + "\n") == {"code": GOOD}
    for name, text in INVALID_ARGS.items():
        assert strict_code_args(text) is None, name
    assert strict_code_args(None) is None


def test_mixed_raw_calls_mapped_in_emitted_order():
    """A05-R2: valid, every invalid variant, an unsupported type and valid again: one call per raw call in raw
    order; valid calls are the parsed objects unchanged; invalid and unsupported ones carry empty arguments (never
    corrected code) and keep their raw type, name and arguments in the record. Without I008 Inspect would have handed
    on executable code for the bare string, duplicate key and stray-quote calls and dropped the custom call."""
    raw = [fcall("v1"), *[fcall(f"i{k}", a) for k, a in enumerate(INVALID_ARGS.values())], custom("u1"),
           fcall("v2", VALID2)]
    ev, cand = event(raw)
    assert [c.id for c in cand if set(c.arguments) == {"code"} and isinstance(c.arguments["code"], str)] == \
        ["v1", "i0", "i2", "i3", "v2"] and "u1" not in [c.id for c in cand]
    calls, rec = raw_boundary(ev, cand, set())
    assert [c.id for c in calls] == [r["id"] for r in raw]
    assert calls[0] is cand[0] and calls[-1] is cand[-1]
    assert all(c.arguments == {} and c.type == "function" for c in calls[1:-1]) and calls[-2].function == TOOL_NAME
    assert [r["representation"] for r in rec] == \
        ["unchanged"] + ["invalid_arguments"] * len(INVALID_ARGS) + ["unsupported_type", "unchanged"]
    assert [r["raw_arguments"] for r in rec] == [VALID, *INVALID_ARGS.values(), GOOD, VALID2]
    assert [r["type"] for r in rec].count("custom") == 1 and rec[-2]["name"] == TOOL_NAME


def _stale(seen):
    ev, cand = event([fcall("a")])
    seen.add(ev.uuid)
    return ev, cand


@pytest.mark.parametrize("case,match,raw_known", [
    ("no event", "no fresh", False),
    ("stale event", "no fresh", False),
    ("pending event", "no fresh", False),
    ("no raw call", "no fresh", False),
    ("two generations", "exactly one generation", False),
    ("duplicate ids", "duplicate raw tool call id", True),
    ("missing id", "duplicate raw tool call id", True),
    ("legacy function_call", "legacy function_call", True),
    ("name mismatch", "differ in id, name or order", True),
    ("order mismatch", "differ in id, name or order", True),
    ("candidate not the event output", "differ in id, name or order", True),
    ("parsed arguments differ from raw", "parsed arguments differ", True),
])
def test_ambiguous_mappings_raise(case, match, raw_known):
    """A05-R1: every way the fresh raw response can fail to match the parsed calls raises, with the raw calls when
    they are known (to be charged) and None when the raw count is unknown."""
    seen = set()
    ev, cand = event([fcall("a"), fcall("b", VALID2)])
    if case == "no event":
        ev = None
    elif case == "stale event":
        ev, cand = _stale(seen)
    elif case == "pending event":
        ev.pending = True
    elif case == "no raw call":
        ev.call = None
    elif case == "two generations":
        ev, cand = event([fcall("a")], choices=2)
    elif case == "duplicate ids":
        ev, cand = event([fcall("d"), fcall("d", VALID2)])
    elif case == "missing id":
        ev, cand = event([{"type": "function", "function": {"name": TOOL_NAME, "arguments": VALID}}], candidate=[])
    elif case == "legacy function_call":
        ev, cand = event([fcall("a")], function_call={"name": TOOL_NAME, "arguments": VALID})
    elif case == "name mismatch":
        ev, cand = event([fcall("a")], candidate=[ToolCall(id="a", function="other", arguments={"code": GOOD})])
    elif case == "order mismatch":
        cand = list(reversed(cand))
    elif case == "candidate not the event output":
        cand = [cand[0], ToolCall(id="b", function=TOOL_NAME, arguments={"code": "[[7, 7]]"})]
    elif case == "parsed arguments differ from raw":
        ev, cand = event([fcall("a")], candidate=[ToolCall(id="a", function=TOOL_NAME, arguments={"code": "[[7, 7]]"})])
    with pytest.raises(RawBoundaryError, match=match) as e:
        raw_boundary(ev, cand, seen)
    assert (e.value.raw is not None) == raw_known


def task_filter(run, *args):
    """strict_calls for a generation the request guard admitted as a task call."""
    run.current = {"role": "task", "run_id": "unit", "shape": "task"}
    return run.strict_calls(*args)


def unit_run(used=0):
    spec = EpisodeSpec("U", "control", bs.CircleGeometry(), fx.CIRCLE_N, fx.CIRCLE_R2, fx.CIRCLE_EPS, "u", [])
    run = EpisodeRun(spec, worker=None)  # no worker: nothing in these tests may execute
    run.ctl.used = used
    return run


@pytest.mark.parametrize("start", [0, 98])
def test_ambiguous_response_charges_every_raw_attempt_then_stops(monkeypatch, start):
    """A05-R1: an ambiguous response is charged call by call in raw emitted order (invalid until the cap, overflow
    after it), nothing executes, the raw evidence is logged and the filter raises (episode stops)."""
    run = unit_run(start)
    raw = [fcall("d"), fcall("d", VALID2), fcall("e", "print(1)")]
    ev, _ = event(raw)
    monkeypatch.setattr(run, "newest_model_event", lambda: ev)
    with pytest.raises(RawBoundaryError, match="duplicate"):
        asyncio.run(task_filter(run, None, ev.output, None))
    kinds = ["invalid"] * 3 if start == 0 else ["invalid", "invalid", "overflow"]
    used = [1, 2, 3] if start == 0 else [99, 100, 100]
    assert [(s["call_id"], s["request_kind"], s["used"]) for s in run.submissions] == list(zip(["d", "d", "e"], kinds, used))
    assert all(s["execution"] is None for s in run.submissions)
    assert run.submissions[0]["invalid_reason"] == "missing or duplicate raw tool call id"
    fail = [e for e in run.log.events if e["type"] == "raw_boundary_failure"]
    assert len(fail) == 1 and fail[0]["accounting"] == "charged" and fail[0]["raw_tool_calls"] == raw


def test_unknown_raw_count_charges_nothing(monkeypatch):
    """A05-R1: without a fresh event the raw count is unknown: no invented charge, accounting reported unknown."""
    run = unit_run()
    ev, _ = event([fcall("a")])
    monkeypatch.setattr(run, "newest_model_event", lambda: None)
    with pytest.raises(RawBoundaryError, match="no fresh"):
        asyncio.run(task_filter(run, None, ev.output, None))
    fail = [e for e in run.log.events if e["type"] == "raw_boundary_failure"]
    assert run.submissions == [] and run.ctl.used == 0 and fail[0]["accounting"] == "unknown"


def test_filter_passes_valid_responses_through_and_replaces_invalid(monkeypatch):
    run = unit_run()
    ev, _ = event([fcall("a"), fcall("b", VALID2)])
    monkeypatch.setattr(run, "newest_model_event", lambda: ev)
    assert asyncio.run(task_filter(run, None, ev.output, None)) is None
    assert [r["representation"] for r in run.pending["raw_tool_calls"]] == ["unchanged", "unchanged"]
    ev2, _ = event([fcall("a"), custom("u"), fcall("c", "print(1)")])
    monkeypatch.setattr(run, "newest_model_event", lambda: ev2)
    out = asyncio.run(task_filter(run, None, ev2.output, None))
    assert [(c.id, c.arguments) for c in out.message.tool_calls] == [("a", {"code": GOOD}), ("u", {}), ("c", {})]
    assert ev2.output.message.tool_calls[1].arguments == {"code": "print(1)"}  # the logged model event stays raw
    assert run.ctl.used == 0  # the filter itself charges nothing on a valid mapping


# ---------- real path: scripted endpoint, Inspect, bridge, Deep Agents, worker ----------

def real_episode(tmp_path, eid, steps):
    spec = EpisodeSpec(eid, "control", bs.CircleGeometry(), fx.CIRCLE_N, fx.CIRCLE_R2, fx.CIRCLE_EPS, fx.circle_user(),
                       steps, labels={"fixture": "I008 focused regression; scripted; not model output"})
    w = runner.Worker()
    try:
        r = run_episode(spec, tmp_path, w)
    finally:
        w.close()
    return r, audit.load_events(tmp_path / r["events"]), [e for e in w.events if e["event"] == "request"]


def raw_step(text, raws, tokens=64):
    return {"content": f"{fx.LABEL} {text}", "tool_calls": [{"raw": r} for r in raws], "completion_tokens": tokens,
            "prompt_tokens": None}


MIXED = [fcall("v1"), fcall("bare", "print(1)"), fcall("yaml", INVALID_ARGS["YAML mapping"]),
         fcall("dupkey", INVALID_ARGS["duplicate key"]), fcall("quotes", INVALID_ARGS["trailing quotes"]),
         fcall("nan", INVALID_ARGS["NaN"]), custom("custom"), fcall("v2", VALID2)]


def test_real_path_long_arguments_resolved(docker_image, tmp_path):
    """A05-R2 on the real path with arguments long enough for Inspect's live transcript to condense the provider call
    into attachment:// references: the raw boundary reads the resolved raw text, so a valid long submission is
    evaluated, never charged as invalid."""
    code = "# padding " + "x" * 3000 + "\n" + GOOD
    r, ev, requests = real_episode(tmp_path, "I008-long", [raw_step("Long code.", [fcall("long", json.dumps({"code": code}))]),
                                                           fx.step("Stopping.")])
    subs = [e for e in ev if e["type"] == "submission"]
    assert r["stop"] == "normal_stop" and [(s["status"], s["objective"]) for s in subs] == [(bs.EVALUATED, 0.0)]
    assert subs[0]["code"] == code and len(requests) == 1
    assert [c["representation"] for c in ev[1]["raw_tool_calls"]] == ["unchanged"]


def test_real_path_mixed_raw_calls(docker_image, tmp_path):
    """A05-R2/R3 on the real path: a representative mixed response is charged in raw order, only the two valid calls
    reach the worker, the next request carries every reply in raw order with replaced calls shown as empty
    arguments, and the existing Inspect/endpoint/counter reconciliation passes unchanged."""
    r, ev, requests = real_episode(tmp_path, "I008-mixed", [raw_step("Mixed raw calls.", MIXED),
                                                            fx.step("Stopping.")])
    subs = [e for e in ev if e["type"] == "submission"]
    ids = [c["id"] for c in MIXED]
    assert r["stop"] == "normal_stop" and r["infrastructure_error"] is None and r["unexpected_requests"] == []
    assert [s["call_id"] for s in subs] == ids and [s["used"] for s in subs] == list(range(1, 9))
    assert [s["status"] for s in subs] == [bs.EVALUATED] + [bs.INVALID] * 6 + [bs.EVALUATED]
    assert [s["objective"] for s in (subs[0], subs[-1])] == [0.0, 0.75] and len(requests) == 2
    assert all(s["execution"] is None for s in subs[1:-1])
    calls = [e for e in ev if e["type"] == "model_call"]
    assert [c["representation"] for c in calls[0]["raw_tool_calls"]] == \
        ["unchanged"] + ["invalid_arguments"] * 5 + ["unsupported_type", "unchanged"]
    assert [c["raw_arguments"] for c in calls[0]["raw_tool_calls"]][:2] == [VALID, "print(1)"]
    nxt = calls[1]["request"]["messages"]
    asst = [m for m in nxt if m["role"] == "assistant"][-1]
    assert [(c["id"], c["function"]["arguments"]) for c in asst["tool_calls"]] == \
        [("v1", VALID)] + [(i, "{}") for i in ids[1:-1]] + [("v2", VALID2)]
    assert [(m["tool_call_id"], m["content"]) for m in nxt if m["role"] == "tool"] == \
        [(s["call_id"], s["feedback"]) for s in subs]
    assert audit.reconcile_errors(ev, tmp_path / r["eval"]) == []


def test_real_path_mixed_raw_calls_at_98(docker_image, tmp_path):
    """A05-R3: with 98 prior counted submissions, a mixed response charges only its first two calls (invalid at 99,
    evaluated at 100); the other three overflow without execution and no further model call is made."""
    prior = raw_step("98 calls to an unknown tool.", [fcall(f"p{k}", name="evaluate") for k in range(98)])
    mixed = [fcall("bare", "print(1)"), fcall("v1"), fcall("dupkey", INVALID_ARGS["duplicate key"]), custom("custom"),
             fcall("v2", VALID2)]
    r, ev, requests = real_episode(tmp_path, "I008-at98", [prior, raw_step("Mixed at 98.", mixed),
                                                           fx.step("This response must never be requested.")])
    subs = [e for e in ev if e["type"] == "submission"][98:]
    assert r["stop"] == "attempt_exhaustion" and r["endpoint_records"] == 2 and len(requests) == 1
    assert [(s["call_id"], s["request_kind"], s["status"], s["used"], s["remaining"]) for s in subs] == [
        ("bare", "invalid", bs.INVALID, 99, 1), ("v1", "submit", bs.EVALUATED, 100, 0),
        ("dupkey", "overflow", bs.BUDGET_EXHAUSTED, 100, 0), ("custom", "overflow", bs.BUDGET_EXHAUSTED, 100, 0),
        ("v2", "overflow", bs.BUDGET_EXHAUSTED, 100, 0)]
    assert audit.reconcile_errors(ev, tmp_path / r["eval"]) == []


def test_real_path_ambiguous_ids_fail_closed(docker_image, tmp_path):
    """A05-R1 on the real path: duplicate raw ids are charged as invalid in raw order, nothing executes, the raw
    evidence is kept and the episode stops as an infrastructure failure without another model call."""
    raw = [fcall("d"), fcall("d", VALID2)]
    r, ev, requests = real_episode(tmp_path, "I008-ambiguous", [raw_step("Duplicate ids.", raw),
                                                                fx.step("This response must never be requested.")])
    subs = [e for e in ev if e["type"] == "submission"]
    fail = [e for e in ev if e["type"] == "raw_boundary_failure"]
    assert r["stop"] == "infrastructure_failure" and "duplicate raw tool call id" in r["infrastructure_error"]
    assert [(s["call_id"], s["status"], s["used"]) for s in subs] == [("d", bs.INVALID, 1), ("d", bs.INVALID, 2)]
    assert requests == [] and r["endpoint_records"] == 1
    assert len(fail) == 1 and fail[0]["raw_tool_calls"] == raw and fail[0]["inspect_model_event"]
