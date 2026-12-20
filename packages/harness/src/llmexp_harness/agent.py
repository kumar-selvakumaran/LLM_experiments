"""Deep Agents adapter with a single allowlisted tool, a submission budget and native context management (v002).

Generic: the orchestrator supplies the tool schema text and a `respond(kind, payload, used)` callback that
produces the tool feedback text. The adapter never executes LangChain tools itself. No token quota is set: the
native SummarizationMiddleware compacts the conversation with the same model, and a RoleRecorder callback tags every
model run as a task or a framework summary call from the framework's own `lc_source` metadata.
"""
import asyncio
import json
from dataclasses import dataclass, field

from deepagents import HarnessProfile, create_deep_agent, register_harness_profile
from deepagents.backends import StateBackend
from deepagents.backends.protocol import EditResult, WriteResult
from deepagents.middleware.summarization import DEEPAGENTS_DEFAULT_SUMMARY_PROMPT, _AGENT_PROMPT_SUMMARY_PREFIX
from deepagents.profiles import GeneralPurposeSubagentProfile
from langchain.agents.middleware import AgentMiddleware, hook_config
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI

PROFILE_KEY = "openai:inspect"
MODEL_ALIAS = "inspect"
BUILTIN_TOOLS = frozenset({"ls", "read_file", "write_file", "edit_file", "delete", "glob", "grep", "execute",
                           "task", "write_todos"})
EXCLUDED_MIDDLEWARE = frozenset({"PatchToolCallsMiddleware", "UnsupportedContentMiddleware", "ModelRefusalMiddleware",
                                 "AnthropicPromptCachingMiddleware"})  # v002: native SummarizationMiddleware enabled

# stop reasons
NORMAL_STOP = "normal_stop"
NO_SUBMISSION = "no_submission"
ATTEMPT_EXHAUSTION = "attempt_exhaustion"
PROVIDER_LENGTH = "provider_length"  # task reply cut at the provider's length limit, with no tool call
REFUSAL = "refusal"
CONTEXT_OVERFLOW = "context_overflow"  # provider rejected the input as too long (converted by Inspect)
PROVIDER_ERROR = "provider_error"
TIME_LIMIT = "operator_time_limit"

# model run roles (v002 8.1), from the framework's lc_source metadata
TASK, SUMMARY = "task", "summary"
SUMMARY_CONTINUATION_TEXT = _AGENT_PROMPT_SUMMARY_PREFIX + DEEPAGENTS_DEFAULT_SUMMARY_PROMPT.format(
    messages="Every message above this one.")  # last user message of a native continuation summary request
SUMMARY_STANDALONE_PREFIX = DEEPAGENTS_DEFAULT_SUMMARY_PROMPT.split("{messages}")[0].replace("{{", "{").replace("}}", "}")
HISTORY_OFFLOAD_DISABLED = "history offload disabled"
SUMMARY_FALLBACK_PREFIX = "Here is a summary of the conversation to date:\n\n"  # native text when offload is declined

CODE_SCHEMA = {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"],
               "additionalProperties": False}


def register_profile():
    register_harness_profile(PROFILE_KEY, HarnessProfile(
        base_system_prompt="", system_prompt_suffix="", excluded_tools=BUILTIN_TOOLS,
        excluded_middleware=EXCLUDED_MIDDLEWARE, general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False)))


class NoHistoryBackend(StateBackend):
    """Episode-local state backend that declines the native history offload (v002 8.1, S1): the native summary then
    reads "Here is a summary of the conversation to date:" with no inaccessible file pointer. Nothing else is enabled:
    every filesystem tool is excluded by the profile."""

    def write(self, file_path, content):
        return WriteResult(error=HISTORY_OFFLOAD_DISABLED)

    def edit(self, file_path, old_string, new_string, replace_all=False):
        return EditResult(error=HISTORY_OFFLOAD_DISABLED)


class RoleRecorder(BaseCallbackHandler):
    """Trusted role source (v002 8.1): every chat model run of the shared ChatOpenAI in start order, tagged summary when
    the framework marks it with lc_source=summarization, else task. Runs inline, before the request leaves LangChain."""
    run_inline = True

    def __init__(self):
        self.runs, self.claimed = [], 0

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kw):
        role = SUMMARY if (metadata or {}).get("lc_source") == "summarization" else TASK
        self.runs.append({"run_id": str(run_id), "role": role, "state": "started", "error": None})

    def _run(self, run_id):
        return next((r for r in reversed(self.runs) if r["run_id"] == str(run_id)), None)

    def on_llm_end(self, response, *, run_id, **kw):
        if r := self._run(run_id):
            r["state"] = "ended"

    def on_llm_error(self, error, *, run_id, **kw):
        if r := self._run(run_id):
            r["state"], r["error"] = "error", f"{type(error).__name__}: {error}"[:4000]

    def claim(self) -> dict | None:
        """The single started run not yet handed to the request boundary; None when missing or ambiguous."""
        new = self.runs[self.claimed:]
        if len(new) != 1 or new[0]["state"] != "started":
            return None
        self.claimed += 1
        return new[0]

    def last_role(self) -> str | None:
        return self.runs[-1]["role"] if self.runs else None


@dataclass
class Limits:
    max_calls: int = 100


@dataclass
class Controller:
    """Owns the submission budget, the task stop reason and the ordered call log for one episode."""
    tool_name: str
    respond: object  # callable(kind, payload, used) -> str ; kind in submit | invalid | overflow
    limits: Limits = field(default_factory=Limits)
    log: object = None  # callable(event dict)
    used: int = 0
    model_calls: int = 0
    stop_reason: str | None = None
    recorder: RoleRecorder = field(default_factory=RoleRecorder)

    def _log(self, **ev):
        if self.log:
            self.log(ev)

    def check_stop(self) -> str | None:
        if not self.stop_reason and self.used >= self.limits.max_calls:
            self.stop_reason = ATTEMPT_EXHAUSTION
        return self.stop_reason

    def on_response(self, msg: AIMessage):
        """A task reply (never a framework summary reply). No tool call ends the episode: normally, or at the provider's
        length limit or a refusal, which are distinct from a natural stop."""
        self.model_calls += 1
        finish = (msg.response_metadata or {}).get("finish_reason")
        self._log(event="model_response", call_index=self.model_calls, finish_reason=finish,
                  tool_calls=len(msg.tool_calls) + len(msg.invalid_tool_calls))
        if not msg.tool_calls and not msg.invalid_tool_calls:
            self.stop_reason = (PROVIDER_LENGTH if finish == "length" else REFUSAL if finish == "content_filter"
                                else NORMAL_STOP if self.used else NO_SUBMISSION)

    def handle_call(self, tc: dict, ambiguous: bool | str = False) -> str:
        if self.used >= self.limits.max_calls:
            kind, payload = "overflow", None
        else:
            self.used += 1
            args = tc.get("args")
            if ambiguous:
                kind, payload = "invalid", ambiguous if isinstance(ambiguous, str) else "missing or duplicate tool call id"
            elif tc.get("name") != self.tool_name:
                kind, payload = "invalid", f"unknown tool {tc.get('name')!r}"
            elif not (isinstance(args, dict) and set(args) == {"code"} and isinstance(args["code"], str)):
                kind, payload = "invalid", "malformed arguments"
            else:
                kind, payload = "submit", args["code"]
        text = self.respond(kind, payload, self.used, tc)
        self._log(event="tool_response", call_id=tc.get("id"), kind=kind, used=self.used)
        return text


class BudgetMiddleware(AgentMiddleware):
    def __init__(self, ctl: Controller):
        super().__init__()
        self.ctl = ctl

    # -- before each task model call: stop when the episode has ended
    @hook_config(can_jump_to=["end"])
    def before_model(self, state, runtime):
        return {"jump_to": "end"} if self.ctl.check_stop() else None

    @hook_config(can_jump_to=["end"])
    async def abefore_model(self, state, runtime):
        return self.before_model(state, runtime)

    # -- model call: no quota is applied. The native summarization middleware is outside this one, so its continuation
    # summary call also passes through here; the recorder's role keeps it from ever counting as a task turn.
    def _finish(self, response):
        if self.ctl.recorder.last_role() == SUMMARY:
            return response
        for m in response.result if hasattr(response, "result") else [response]:
            if isinstance(m, AIMessage):
                self.ctl.on_response(m)
                if m.invalid_tool_calls:  # the raw boundary (I008) hands over JSON arguments only: fail closed
                    raise RuntimeError(f"unparsed tool calls {[c.get('id') for c in m.invalid_tool_calls]} bypassed "
                                       "raw validation: episode stopped without execution")
        return response

    def wrap_model_call(self, request, handler):
        return self._finish(handler(request))

    async def awrap_model_call(self, request, handler):
        return self._finish(await handler(request))

    # -- tool calls (I005/I006): each call of a response is an independent submission, answered right after the model
    # call one at a time in emitted order. Every call then has its ToolMessage, so the agent router never dispatches
    # it to the parallel tools node (langchain.agents.factory._pending_tool_call_sends: answered calls "are never
    # sent to the tools node") and the next model call sees all replies together.
    def _answer(self, state):
        msgs = state.get("messages", []) if isinstance(state, dict) else getattr(state, "messages", [])
        last = msgs[-1] if msgs else None
        if not isinstance(last, AIMessage) or not last.tool_calls:
            return None
        ids = [tc.get("id") for tc in last.tool_calls]
        if not all(ids) or len(set(ids)) != len(ids):  # replies cannot be associated: charge, never execute, stop
            for tc in last.tool_calls:
                self.ctl.handle_call(tc, ambiguous=True)
            raise RuntimeError(f"ambiguous tool call ids {ids}: episode stopped without execution")
        return {"messages": [ToolMessage(content=self.ctl.handle_call(tc), tool_call_id=tc["id"], name=tc.get("name") or "")
                             for tc in last.tool_calls]}

    def after_model(self, state, runtime):
        return self._answer(state)

    async def aafter_model(self, state, runtime):
        return await asyncio.to_thread(self._answer, state)

    def wrap_tool_call(self, request, handler):
        raise RuntimeError(f"tool call {request.tool_call.get('id')!r} reached tool dispatch; calls are answered after the model call")

    async def awrap_tool_call(self, request, handler):
        return self.wrap_tool_call(request, handler)


def _never_called(code: str) -> str:
    raise RuntimeError("tool body must not run; BudgetMiddleware answers every call")


def build_agent(ctl: Controller, tool_description: str, system_prompt: str, max_input_tokens: int,
                base_url: str | None = None, api_key: str = "inspect-bridge"):
    """Deep Agents graph exposing only the one tool. With the Inspect bridge active, model 'inspect' is redirected.
    `max_input_tokens` is the model profile's input window, from which the native summarization policy derives."""
    register_profile()
    tool = StructuredTool.from_function(_never_called, name=ctl.tool_name, description=tool_description,
                                        args_schema=CODE_SCHEMA)
    model = ChatOpenAI(model=MODEL_ALIAS, api_key=api_key, base_url=base_url, max_retries=0, callbacks=[ctl.recorder],
                       profile={"max_input_tokens": max_input_tokens})
    return create_deep_agent(model, [tool], system_prompt=system_prompt, middleware=[BudgetMiddleware(ctl)],
                             backend=NoHistoryBackend())


def tool_schema(agent_tool_name: str, description: str) -> dict:
    """The exact function schema the spec requires (used by request guards)."""
    return {"name": agent_tool_name, "description": description,
            "parameters": CODE_SCHEMA}


def dumps(obj) -> str:
    return json.dumps(obj, sort_keys=True, default=str)
