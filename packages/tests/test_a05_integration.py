"""A05: Deep Agents / Inspect real integration with scripted controls (spec 3, 4, 8.1 agent adapter, 8.2, 8.5 A05)."""
import asyncio
import re

import pytest
from inspect_ai.model import ChatMessageSystem, ChatMessageUser, GenerateConfig, get_model
from inspect_ai.tool import ToolInfo, ToolParam, ToolParams

from llmexp_benchmarks import scorer as bs
from llmexp_experiments import config
from llmexp_experiments.e002 import audit, preview, prompt
from llmexp_experiments.e002 import fixtures as fx
from llmexp_experiments.e002.episode import EpisodeRun, EpisodeSpec, GuardViolation
from llmexp_harness import agent as ag
from llmexp_harness.agent import CODE_SCHEMA

CONTROLS = ["C01-zero-submission", "C02-exact-feedback", "C03-budget-overflow", "C04-native-compaction",
            "C05-context-overflow", "C05-time-limit"]
APPEND_ONLY = CONTROLS[:3]


def subs(c):
    return [e for e in c["events"] if e["type"] == "submission"]


def calls(c):
    return [e for e in c["events"] if e["type"] == "model_call"]


def test_prompt_text_matches_spec_section4():
    """A05 system/user text and tool description are the literal section 4 and section 3 spec text."""
    spec = config.SPEC.read_text(encoding="utf-8")
    assert re.search(r'Required draft system message for Stage A: "([^"]+)"', spec).group(1) == prompt.SYSTEM
    block = spec.split("Stage A user message template", 1)[1].split("\n\n", 1)[1].split("\n\n", 1)[0]
    assert "\n".join(line[4:] for line in block.split("\n")) == prompt.USER_TEMPLATE
    assert re.search(r'- submit\(code: string\): "([^"]+)"', spec).group(1) == prompt.TOOL_DESCRIPTION


@pytest.mark.parametrize("cid", CONTROLS)
def test_control_episode_reconciles(controls, cid):
    """A05 stop reasons, framework call capture and reconciliation: expected stop; every task and summary generation
    has one endpoint record and one Inspect ModelEvent; no unexpected or extra requests; summary count and usage
    validity as the fixture states; audit integrity, rescoring and Inspect/endpoint/counter reconciliation pass."""
    c = controls[cid]
    r, cf, events = c["result"], c["fixture"], c["events"]
    assert r["stop"] == cf["expect_stop"] == events[-1]["reason"] == audit.expected_stop(events)
    row = {**r, "steps": len(cf["steps"]), **{k: v for k, v in cf.items() if k.startswith("expect_")}}
    assert preview.episode_problems(row) == []
    assert audit.integrity_errors(events) == []
    assert audit.rescore_errors(events, bs.CircleGeometry(), fx.CIRCLE_N, fx.CIRCLE_R2, fx.CIRCLE_EPS, True) == []
    assert audit.reconcile_errors(events, c["eval"]) == []


@pytest.mark.parametrize("cid", APPEND_ONLY)
def test_requests_exact_prompt_single_tool(controls, cid):
    """A05 exact request: first request system/user UTF-8 byte-identical to section 4 (circle N=2, r=0.2), only
    submit with the exact schema, no parallel_tool_calls field (I006 A05-M4), no max_tokens (v002), append-only
    history (no injected prompt, tool or summarization below the 0.85 W trigger)."""
    reqs = [e["request"] for e in calls(controls[cid])]
    first = reqs[0]["messages"]
    assert [m["role"] for m in first] == ["system", "user"]
    assert first[0]["content"].encode("utf-8") == prompt.SYSTEM.encode("utf-8")
    assert first[1]["content"].encode("utf-8") == fx.circle_user().encode("utf-8")
    for req in reqs:
        assert req["model"] == config.MOCK_MODEL_NAME and "parallel_tool_calls" not in req and "max_tokens" not in req
        assert [t["type"] for t in req["tools"]] == ["function"]
        fn = req["tools"][0]["function"]
        assert (fn["name"], fn["description"], fn["parameters"]) == ("submit", prompt.TOOL_DESCRIPTION, CODE_SCHEMA)
        assert set(fn) <= {"name", "description", "parameters", "strict"}
    for prev, cur in zip(reqs, reqs[1:]):
        p, n = prev["messages"], cur["messages"]
        assert n[: len(p)] == p
        roles = [m["role"] for m in n[len(p):]]
        assert roles[0] == "assistant" and set(roles[1:]) == {"tool"}


def test_exact_feedback_through_full_path(controls):
    """A05/A03 actual submit tool round trip: section 3 fixture responses and generic statuses, with no traceback
    or stdout fed back."""
    fb = [e["feedback"] for e in subs(controls["C02-exact-feedback"])]
    assert fb[:3] == ["Total loss: 0\nNo constraints violated.\nSubmissions used: 1\nSubmissions remaining: 99",
                      "Total loss: 0\nExclusion neighborhood constraint violated.\nSubmissions used: 2\nSubmissions remaining: 98",
                      "Execution blocked by safety policy.\nSubmissions used: 3\nSubmissions remaining: 97"]
    assert [f.split("\n")[0] for f in fb[3:]] == ["Total loss: 6", "Point count constraint violated.", "Invalid submission.",
                                                   "Invalid submission.", "Execution failed.", "Total loss: 0"]
    assert fb[3].split("\n")[1:3] == [bs.DOMAIN_MSG, bs.EXCLUSION_MSG]
    assert not any("Error" in f or "Traceback" in f for f in fb)


def test_budget_overflow_and_invalid_calls(controls):
    """A05 budget with I006: unknown tool, malformed and extra-property arguments are invalid submissions charged
    without execution; a mixed four-call response (valid, malformed, valid, denied) is handled call by call in
    emitted order, each with its own status, loss and counters, and the next model request carries all four replies;
    at 98 used a four-call response evaluates attempts 99 and 100, then two overflow rows (attempt None, used 100);
    stop at attempt exhaustion without another model call."""
    run = controls["C03-budget-overflow"]
    s = subs(run)
    assert [e["used"] for e in s] == list(range(1, 101)) + [100, 100]
    for e in s[:3] + [s[4]]:
        assert e["request_kind"] == "invalid" and e["status"] == bs.INVALID and e["execution"] is None
        assert e["feedback"] == f"Invalid submission.\nSubmissions used: {e['used']}\nSubmissions remaining: {100 - e['used']}"
    assert s[0]["tool_name"] == "evaluate" and s[4]["invalid_reason"] == "malformed arguments"
    assert [e["status"] for e in s[3:7]] == [bs.EVALUATED, bs.INVALID, bs.EVALUATED, bs.SAFETY_DENIED]
    assert (s[3]["objective"], s[5]["objective"]) == (0.0, 0.75)
    mc = calls(run)
    k = next(i for i, c in enumerate(mc) if c["tool_call_ids"] == [e["call_id"] for e in s[3:7]])
    replies = [m for m in mc[k + 1]["request"]["messages"] if m["role"] == "tool"][-4:]
    assert [m["tool_call_id"] for m in replies] == [e["call_id"] for e in s[3:7]]
    assert [m["content"] for m in replies] == [e["feedback"] for e in s[3:7]]
    assert [e["status"] for e in s[98:100]] == [bs.EVALUATED, bs.EVALUATED] and s[99]["remaining"] == 0
    for e in s[100:]:
        assert (e["phase"], e["attempt"], e["used"], e["remaining"], e["execution"]) == ("overflow", None, 100, 0, None)
        assert e["feedback"] == "Submission budget exhausted.\nSubmissions used: 100\nSubmissions remaining: 0"
    assert all(e["status"] == bs.EVALUATED for e in s[7:98])
    assert len({e["call_id"] for e in s}) == len(s)
    assert run["events"][-1]["used"] == 100


def test_native_compaction_control(controls):
    """C04 (8.5a): W=16384. The first compaction is the preferred continuation (same tools, native pause text) and
    its plain-text reply is accepted; at the second the continuation reply calls a tool, which is discarded (never
    charged or executed) and the native standalone summary (no tools) follows. Each next task request is the same
    system message, the native fallback text with the accepted summary (no file pointer) and the kept tail; only task
    calls move the counters; the episode ends normally on a task reply."""
    ev = controls["C04-native-compaction"]["events"]
    sums = [e for e in ev if e["type"] == "summary_call"]
    assert [(e["shape"], e["discarded"], e["role"]) for e in sums] == [("continuation", False, "summary"),
                                                                       ("continuation", True, "summary"), ("standalone", False, "summary")]
    assert sums[0]["request"]["messages"][-1] == {"role": "user", "content": ag.SUMMARY_CONTINUATION_TEXT}
    assert [t["function"]["name"] for t in sums[1]["request"]["tools"]] == ["submit"] and "tools" not in sums[2]["request"]
    assert sums[2]["request"]["messages"][0]["content"].startswith(ag.SUMMARY_STANDALONE_PREFIX)
    assert sums[1]["raw_tool_calls"][0]["function"]["name"] == "submit" and sums[1]["tool_call_ids"]
    errs, n = audit.context_transition_errors(ev)
    assert errs == [] and n == 2
    post = [e for e in calls(controls["C04-native-compaction"]) if audit.compacted(e["request"]["messages"])]
    assert [m["request"]["messages"][1]["content"] for m in (post[0], post[-1])] == [
        ag.SUMMARY_FALLBACK_PREFIX + sums[0]["content"].strip(), ag.SUMMARY_FALLBACK_PREFIX + sums[2]["content"].strip()]
    s = subs(controls["C04-native-compaction"])
    assert [e["used"] for e in s] == list(range(1, 23)) and all(e["status"] == bs.EVALUATED for e in s)
    assert not {e["call_id"] for e in s} & set(sums[1]["tool_call_ids"])
    assert ev[-1]["summary_calls"] == 3 and ev[-1]["usage"]["summary"]["calls"] == 3 and ev[-1]["measurement_valid"]
    assert [r["role"] for r in ev[-1]["role_runs"]].count("summary") == 3


def test_converted_overflow_control(controls):
    """C05 (8.5a, F1): the provider's 400 context_length_exceeded, converted by Inspect into a model_length output, is
    recorded as a provider error (error body kept apart, never model text), stops the episode as context_overflow
    with no charge, worker call or further generation, keeps the earlier evidence and flags the missing usage."""
    c = controls["C05-context-overflow"]
    ev = c["events"]
    pe = [e for e in ev if e["type"] == "provider_error"]
    assert len(pe) == 1 and pe[0]["kind"] == "context_overflow" and pe[0]["stop_reason"] == "model_length"
    assert pe[0]["error"]["code"] == "context_length_exceeded" and pe[0]["content"] is None and pe[0]["usage_missing"]
    assert [e["used"] for e in subs(c)] == [1] and len(calls(c)) == 1 and ev[-1]["reason"] == "context_overflow"
    assert ev[-1]["terminal_error"] and ev[-1]["infrastructure_error"] is None and not ev[-1]["measurement_valid"]
    assert len([w for w in c["worker_events"] if w["event"] == "request"]) == 1


def test_time_limit_control(controls):
    """C05 operator time stop (8.5a): Inspect's native Task time_limit cancels a deliberately slow reply; the stop is
    typed operator_time_limit (not natural, not infrastructure), the earlier submission and its events are kept,
    the abandoned request is counted and the episode's usage is flagged incomplete."""
    c = controls["C05-time-limit"]
    ev = c["events"]
    assert ev[0]["time_limit_s"] == fx.TIME_LIMIT_S and ev[-1]["reason"] == ag.TIME_LIMIT
    assert ev[-1]["inspect_limit"]["type"] == "time" and ev[-1]["unanswered_request"] == 1
    assert [e["used"] for e in subs(c)] == [1] and not ev[-1]["measurement_valid"] and ev[-1]["infrastructure_error"] is None


def guard_inputs(role="task"):
    run = EpisodeRun(EpisodeSpec("guard-test", "control", bs.CircleGeometry(), 2, fx.CIRCLE_R2, fx.CIRCLE_EPS,
                                 fx.circle_user(), []), None)
    run.ctl.recorder.on_chat_model_start({}, [], run_id="r1", metadata={"lc_source": "summarization"} if role == "summary" else {})
    model = get_model(config.MOCK_MODEL, base_url="http://127.0.0.1:9/v1", api_key=config.MOCK_API_KEY)
    msgs = [ChatMessageSystem(content=prompt.SYSTEM), ChatMessageUser(content=fx.circle_user())]
    tool = ToolInfo(name="submit", description=prompt.TOOL_DESCRIPTION,
                    parameters=ToolParams(properties={"code": ToolParam(type="string")}, required=["code"]))
    return run, model, msgs, [tool], GenerateConfig()


def test_request_guard_accepts_contract():
    """A05 independent request guard: the exact contract passes (positive control for the bypass tests)."""
    run, model, msgs, tools, cfg = guard_inputs()
    assert asyncio.run(run.guard(model, msgs, tools, "auto", cfg)) is None
    assert run.current == {"role": "task", "run_id": "r1", "shape": "task"}
    for shape, (m, t) in {"continuation": (msgs + [ChatMessageUser(content=ag.SUMMARY_CONTINUATION_TEXT)], tools),
                          "standalone": ([ChatMessageUser(content=ag.SUMMARY_STANDALONE_PREFIX + "<human>x</human>")], [])}.items():
        run, model, _, _, cfg = guard_inputs("summary")
        assert asyncio.run(run.guard(model, m, t, "auto", cfg)) is None and run.current["shape"] == shape


@pytest.mark.parametrize("case", ["extra_tool", "renamed_tool", "non_loopback", "other_model", "parallel_calls", "max_tokens",
                                  "missing_role", "ambiguous_role", "summary_role_task_shape", "task_role_summary_shape",
                                  "stale_generation", "episode_stopped"])
def test_request_guard_negative_bypass(case):
    """A05 negative bypass test: an extra/renamed tool, a non-loopback endpoint, another model, an explicit
    parallel_tool_calls flag (I006 A05-M4: omitted) or max_tokens (v002: no quota), a missing, ambiguous or
    mismatched model-run role (v002 8.1), a generation still open, or a stopped episode raise GuardViolation before
    dispatch and are logged."""
    run, model, msgs, tools, cfg = guard_inputs("summary" if case == "summary_role_task_shape" else "task")
    if case == "extra_tool":
        tools = tools + [ToolInfo(name="ls", description="list files")]
    elif case == "renamed_tool":
        tools = [tools[0].model_copy(update={"name": "evaluate"})]
    elif case == "non_loopback":
        model = get_model(config.MOCK_MODEL, base_url="http://10.0.0.1:8000/v1", api_key=config.MOCK_API_KEY)
    elif case == "other_model":
        model = get_model("openai-api/mock/other-model", base_url="http://127.0.0.1:9/v1", api_key=config.MOCK_API_KEY)
    elif case == "parallel_calls":
        cfg = GenerateConfig(parallel_tool_calls=False)
    elif case == "max_tokens":
        cfg = GenerateConfig(max_tokens=4096)
    elif case == "missing_role":
        run.ctl.recorder.claimed = len(run.ctl.recorder.runs)
    elif case == "ambiguous_role":
        run.ctl.recorder.on_chat_model_start({}, [], run_id="r2", metadata={})
    elif case == "task_role_summary_shape":
        msgs = msgs + [ChatMessageUser(content=ag.SUMMARY_CONTINUATION_TEXT)]
    elif case == "stale_generation":
        run.current = {"role": "task", "run_id": "r0", "shape": "task"}
    elif case == "episode_stopped":
        run.ctl.stop_reason = ag.CONTEXT_OVERFLOW
    with pytest.raises(GuardViolation):
        asyncio.run(run.guard(model, msgs, tools, "auto", cfg))
    assert run.log.events[-1]["type"] == "guard_violation"
