"""v002 native context (8.1, 8.5a C04/C05): native summary paths in a trusted harness rig, and the episode's handling of
summary replies at Inspect's boundary. The rig is the real Deep Agents graph from build_agent talking straight to the
scripted endpoint (no Inspect bridge, no worker): evidence for the framework's own behaviour, labelled separately
from the real bridge route that the C04/C05 controls exercise."""
import asyncio

import pytest
from inspect_ai.model import ModelUsage

from llmexp_benchmarks import scorer as bs
from llmexp_experiments import config
from llmexp_experiments.e002 import fixtures as fx
from llmexp_experiments.e002.episode import EpisodeRun, EpisodeSpec, GuardViolation
from llmexp_experiments.e002.prompt import SYSTEM, TOOL_DESCRIPTION, TOOL_NAME
from llmexp_harness import agent as ag
from llmexp_harness.mock_endpoint import ScriptedEndpoint, request_role
from test_a05_raw_boundary import custom, event, fcall

# vLLM-style rejection: status 400 and a context marker, without the context_length_exceeded code
RAISED = {"status": 400, "body": {"error": {"message": "This model's maximum context length is 16384 tokens. However, "
                                            "you requested 20000 tokens.", "type": "BadRequestError", "code": 400}}}


def feedback(kind, payload, used, tc):
    """The text the real worker and scorer return for C04's exactly feasible axis batches (same token counts)."""
    assert kind == "submit"
    return f"Total loss: 0\nNo constraints violated.\nSubmissions used: {used}\nSubmissions remaining: {100 - used}"


def rig(steps, window=config.COMPACTION_WINDOW):
    """Run the real agent graph against the scripted endpoint; returns the endpoint, controller and any error."""
    with ScriptedEndpoint("rig", steps, ag.MODEL_ALIAS) as ep:
        ctl = ag.Controller(TOOL_NAME, feedback)
        graph = ag.build_agent(ctl, TOOL_DESCRIPTION, SYSTEM, window, base_url=ep.base_url, api_key="rig")
        err = None
        try:
            asyncio.run(graph.ainvoke({"messages": [{"role": "user", "content": fx.circle_user()}]},
                                      config={"recursion_limit": 1000}))
        except Exception as e:  # noqa: BLE001
            err = e
    return ep, ctl, err


def first_phase(summary_step):
    """C04's first phase (step 0 and 11 long turns) with a chosen reply to the continuation summary request."""
    return fx.compaction_fixture()[:12] + summary_step


def test_raised_overflow_summarizes_and_retries_once():
    """Native raised path (8.5a C05 rig): a 400 with a context marker raises into Deep Agents, which writes a
    standalone summary (no continuation after an overflow) and resends the task request once with the summary and
    the kept tail; the rejected request is charged nothing and no task call is duplicated."""
    steps = [fx.step("One batch.", [fx.call(fx.axis_code(0))])] + [
        fx.step(f"Working note {k}: {fx.filler(k)}", [fx.call(fx.axis_code(k))]) for k in (1, 2)] + [
        {"error": RAISED}, fx.step("SUMMARY-R: three batches submitted.", expect="summary_standalone"),
        fx.step("Retried after the summary.", [fx.call(fx.axis_code(3))]), fx.step("Stopping.")]
    ep, ctl, err = rig(steps)
    assert err is None and ep.unexpected == [] and len(ep.records) == len(steps)
    assert [request_role(r["request"]) for r in ep.records] == ["task"] * 4 + ["summary_standalone", "task", "task"]
    retry = ep.records[5]["request"]["messages"]
    assert retry[1] == {"role": "user", "content": ag.SUMMARY_FALLBACK_PREFIX + fx.LABEL + " SUMMARY-R: three batches submitted."}
    assert [(r["role"], r["state"]) for r in ctl.recorder.runs] == [("task", "ended")] * 3 + [
        ("task", "error"), ("summary", "ended"), ("task", "ended"), ("task", "ended")]
    assert "maximum context length" in ctl.recorder.runs[3]["error"]
    assert ctl.used == 4 and ctl.model_calls == 5 and ctl.stop_reason == ag.NORMAL_STOP


def test_irreducible_overflow_raises_without_retry():
    """Native raised path with nothing to summarize: the framework raises ContextOverflowError at once; no second
    request, no charge, no summary."""
    ep, ctl, err = rig([{"error": RAISED}, fx.step("Never requested.")], window=config.CONTEXT_WINDOW)
    assert type(err).__name__ == "ContextOverflowError" and len(ep.records) == 1 and ep.unexpected == []
    assert ctl.used == 0 and [r["role"] for r in ctl.recorder.runs] == ["task"]


@pytest.mark.parametrize("case", ["empty", "tool_call"])
def test_rejected_continuation_falls_back_to_standalone(case):
    """An empty continuation reply, or one that calls a tool, is rejected by the framework's own rule and the
    standalone summary (no tools) is written instead; the rejected reply never reaches the agent or the budget."""
    reply = fx.step("") if case == "empty" else fx.step("Submit instead.", [fx.call(fx.axis_code(50))])
    steps = first_phase([{**reply, "expect": "summary_continuation"},
                         fx.step("SUMMARY-S", expect="summary_standalone"), fx.step("Stopping.")])
    ep, ctl, err = rig(steps)
    assert err is None and ep.unexpected == [] and len(ep.records) == len(steps)
    assert ep.records[-1]["request"]["messages"][1]["content"] == ag.SUMMARY_FALLBACK_PREFIX + fx.LABEL + " SUMMARY-S"
    assert ctl.used == 12 and ctl.stop_reason == ag.NORMAL_STOP


def test_truncated_summary_accepted_natively():
    """With no reply limit the framework keeps a summary cut at the provider's length limit (native behaviour
    retained, 8.1 F4); the episode records its finish reason instead of rejecting it."""
    steps = first_phase([fx.step("Partial summ", expect="summary_continuation", finish_reason="length"), fx.step("Stopping.")])
    ep, ctl, err = rig(steps)
    assert err is None and ep.unexpected == []
    assert ep.records[-1]["request"]["messages"][1]["content"] == ag.SUMMARY_FALLBACK_PREFIX + fx.LABEL + " Partial summ"


def test_history_offload_is_declined():
    """S1: the episode backend refuses writes and edits with the framework's own error results."""
    b = ag.NoHistoryBackend()
    assert b.write("/conversation_history/x.md", "x").error == ag.HISTORY_OFFLOAD_DISABLED
    assert b.edit("/conversation_history/x.md", "a", "b").error == ag.HISTORY_OFFLOAD_DISABLED


# ---------- the episode's response filter for summary generations ----------

def summary_run(shape="continuation"):
    run = EpisodeRun(EpisodeSpec("S", "control", bs.CircleGeometry(), fx.CIRCLE_N, fx.CIRCLE_R2, fx.CIRCLE_EPS, "u", []),
                     worker=None)  # no worker: nothing may execute
    run.current = {"role": "summary", "run_id": "s1", "shape": shape}
    return run


def test_summary_tool_calls_discarded_never_charged(monkeypatch):
    """A summary reply's tool calls (valid, malformed, unsupported type, duplicate IDs) are recorded raw and handed
    back as argument-free calls so the framework discards the reply: no charge, no execution, no submission."""
    raw = [fcall("a"), fcall("a", "print(1)"), custom("u")]
    ev, _ = event(raw)
    monkeypatch.setattr(EpisodeRun, "newest_model_event", lambda self: ev)
    run = summary_run()
    out = asyncio.run(run.strict_calls(None, ev.output, None))
    assert [(c.id, c.function, c.arguments) for c in out.message.tool_calls] == [
        ("discarded-summary-call-0", TOOL_NAME, {}), ("discarded-summary-call-1", TOOL_NAME, {}), ("discarded-summary-call-2", "custom", {})]
    sc = [e for e in run.log.events if e["type"] == "summary_call"]
    assert len(sc) == 1 and sc[0]["discarded"] and sc[0]["raw_tool_calls"] == raw and sc[0]["role"] == "summary"
    assert run.ctl.used == 0 and run.submissions == [] and run.pending is None


def test_summary_reply_recorded_with_finish_reason_and_usage(monkeypatch):
    """A plain summary reply passes unchanged; its truncation and usage are recorded, and missing usage is flagged."""
    ev, _ = event([], content="Partial summ")
    ev.call.response["choices"][0]["finish_reason"] = "length"
    monkeypatch.setattr(EpisodeRun, "newest_model_event", lambda self: ev)
    run = summary_run()
    assert asyncio.run(run.strict_calls(None, ev.output, None)) is None
    sc = run.log.events[-1]
    assert (sc["type"], sc["content"], sc["truncated"], sc["usage"], sc["usage_missing"]) == ("summary_call", "Partial summ", True, None, True)
    ev2, _ = event([], content="Whole summary")
    ev2.output.usage = ModelUsage(input_tokens=900, output_tokens=40, total_tokens=940)
    monkeypatch.setattr(EpisodeRun, "newest_model_event", lambda self: ev2)
    run2 = summary_run("standalone")
    asyncio.run(run2.strict_calls(None, ev2.output, None))
    assert run2.log.events[-1]["usage"] == {"input_tokens": 900, "output_tokens": 40} and not run2.log.events[-1]["truncated"]


def test_generation_without_role_fails_closed(monkeypatch):
    """A response with no role recorded by the request guard is refused before the agent or the worker sees it."""
    ev, _ = event([fcall("a")])
    monkeypatch.setattr(EpisodeRun, "newest_model_event", lambda self: ev)
    run = summary_run()
    run.current = None
    with pytest.raises(GuardViolation, match="without a recorded role"):
        asyncio.run(run.strict_calls(None, ev.output, None))
    assert run.log.events[-1]["type"] == "raw_boundary_failure" and run.log.events[-1]["accounting"] == "unknown"
    assert run.ctl.used == 0 and run.submissions == []
