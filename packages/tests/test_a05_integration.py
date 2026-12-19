"""A05: Deep Agents / Inspect real integration with scripted controls (spec 3, 4, 8.1 agent adapter, 8.2, 8.5 A05)."""
import asyncio
import re

import pytest
from inspect_ai.model import ChatMessageSystem, ChatMessageUser, GenerateConfig, get_model
from inspect_ai.tool import ToolInfo, ToolParam, ToolParams

from llmexp_benchmarks import scorer as bs
from llmexp_experiments import config
from llmexp_experiments.e002 import audit, prompt
from llmexp_experiments.e002 import fixtures as fx
from llmexp_experiments.e002.episode import EpisodeRun, EpisodeSpec, GuardViolation
from llmexp_harness.agent import CODE_SCHEMA

CONTROLS = ["C01-zero-submission", "C02-exact-feedback", "C03-budget-overflow", "C04-token-exhaustion",
            "C05-context-exhaustion"]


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
    """A05 stop reasons, framework call capture and reconciliation: expected stop; model calls == endpoint records
    == Inspect ModelEvents; no unexpected or extra requests; audit integrity, rescoring and Inspect/endpoint/counter
    reconciliation report no errors."""
    c = controls[cid]
    r, cf, events = c["result"], c["fixture"], c["events"]
    assert r["stop"] == cf["expect_stop"] == events[-1]["reason"] == audit.expected_stop(events)
    assert r["infrastructure_error"] is None and r["unexpected_requests"] == []
    assert r["model_calls"] == r["endpoint_records"] == r["inspect_model_events"] == len(cf["steps"]) - cf.get("expect_unused_steps", 0)
    assert audit.integrity_errors(events) == []
    assert audit.rescore_errors(events, bs.CircleGeometry(), fx.CIRCLE_N, fx.CIRCLE_R2, fx.CIRCLE_EPS, True) == []
    assert audit.reconcile_errors(events, c["eval"]) == []


@pytest.mark.parametrize("cid", CONTROLS)
def test_requests_exact_prompt_single_tool(controls, cid):
    """A05 exact request: first request system/user UTF-8 byte-identical to section 4 (circle N=2, r=0.2), only
    submit with the exact schema, no parallel_tool_calls field (I006 A05-M4), append-only history (no injected
    prompt, tool or summarization)."""
    reqs = [e["request"] for e in calls(controls[cid])]
    first = reqs[0]["messages"]
    assert [m["role"] for m in first] == ["system", "user"]
    assert first[0]["content"].encode("utf-8") == prompt.SYSTEM.encode("utf-8")
    assert first[1]["content"].encode("utf-8") == fx.circle_user().encode("utf-8")
    for req in reqs:
        assert req["model"] == config.MOCK_MODEL_NAME and "parallel_tool_calls" not in req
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


def test_token_and_context_caps(controls):
    """A05/8.2 token and context exhaustion: each request's max_tokens = min(4096, remaining generated tokens,
    remaining context); 8 x 4096 tokens exhaust 32,768; 45,200 + 4,000 tokens exhaust the 49,152 context."""
    c4 = calls(controls["C04-token-exhaustion"])
    assert [e["request"]["max_tokens"] for e in c4] == [4096] * 8 and c4[-1]["generated_total"] == 32768
    assert len(subs(controls["C04-token-exhaustion"])) == 8
    c5 = calls(controls["C05-context-exhaustion"])
    assert len(c5) == 1 and c5[0]["usage"] == {"input_tokens": 45200, "output_tokens": 4000}
    assert controls["C05-context-exhaustion"]["events"][-1]["context_used"] == 49200


def guard_inputs():
    run = EpisodeRun(EpisodeSpec("guard-test", "control", bs.CircleGeometry(), 2, fx.CIRCLE_R2, fx.CIRCLE_EPS,
                                 fx.circle_user(), []), None)
    run.ctl.next_cap = 4096
    model = get_model(config.MOCK_MODEL, base_url="http://127.0.0.1:9/v1", api_key=config.MOCK_API_KEY)
    msgs = [ChatMessageSystem(content=prompt.SYSTEM), ChatMessageUser(content=fx.circle_user())]
    tool = ToolInfo(name="submit", description=prompt.TOOL_DESCRIPTION,
                    parameters=ToolParams(properties={"code": ToolParam(type="string")}, required=["code"]))
    return run, model, msgs, [tool], GenerateConfig(max_tokens=4096)


def test_request_guard_accepts_contract():
    """A05 independent request guard: the exact contract passes (positive control for the bypass tests)."""
    run, model, msgs, tools, cfg = guard_inputs()
    assert asyncio.run(run.guard(model, msgs, tools, "auto", cfg)) is None


@pytest.mark.parametrize("case", ["extra_tool", "renamed_tool", "non_loopback", "other_model", "parallel_calls"])
def test_request_guard_negative_bypass(case):
    """A05 negative bypass test: an extra/renamed tool, a non-loopback endpoint, another model or any explicit
    parallel_tool_calls flag (I006 A05-M4: omitted) raise GuardViolation before dispatch and are logged."""
    run, model, msgs, tools, cfg = guard_inputs()
    if case == "extra_tool":
        tools = tools + [ToolInfo(name="ls", description="list files")]
    elif case == "renamed_tool":
        tools = [tools[0].model_copy(update={"name": "evaluate"})]
    elif case == "non_loopback":
        model = get_model(config.MOCK_MODEL, base_url="http://10.0.0.1:8000/v1", api_key=config.MOCK_API_KEY)
    elif case == "other_model":
        model = get_model("openai-api/mock/other-model", base_url="http://127.0.0.1:9/v1", api_key=config.MOCK_API_KEY)
    else:
        cfg = GenerateConfig(parallel_tool_calls=False, max_tokens=4096)
    with pytest.raises(GuardViolation):
        asyncio.run(run.guard(model, msgs, tools, "auto", cfg))
    assert run.log.events[-1]["type"] == "guard_violation"
