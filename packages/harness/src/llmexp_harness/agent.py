"""Deep Agents adapter with a single allowlisted tool, a submission budget and token/context caps.

Generic: the orchestrator supplies the tool schema text and a `respond(kind, payload, used)` callback that
produces the tool feedback text. The adapter never executes LangChain tools itself.
"""
import asyncio
import json
from dataclasses import dataclass, field

from deepagents import HarnessProfile, create_deep_agent, register_harness_profile
from deepagents.profiles import GeneralPurposeSubagentProfile
from langchain.agents.middleware import AgentMiddleware, hook_config
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.output_parsers.openai_tools import parse_tool_call
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI

PROFILE_KEY = "openai:inspect"
MODEL_ALIAS = "inspect"
BUILTIN_TOOLS = frozenset({"ls", "read_file", "write_file", "edit_file", "delete", "glob", "grep", "execute",
                           "task", "write_todos"})
EXCLUDED_MIDDLEWARE = frozenset({"SummarizationMiddleware", "PatchToolCallsMiddleware", "UnsupportedContentMiddleware",
                                 "ModelRefusalMiddleware", "AnthropicPromptCachingMiddleware"})

# stop reasons
NORMAL_STOP = "normal_stop"
NO_SUBMISSION = "no_submission"
ATTEMPT_EXHAUSTION = "attempt_exhaustion"
TOKEN_EXHAUSTION = "generated_token_exhaustion"
CONTEXT_EXHAUSTION = "context_exhaustion"


RAW_TOOL_CALLS = "e002_raw_tool_calls"  # provider tool calls in emitted order (response metadata, never sent to the model)

CODE_SCHEMA = {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"],
               "additionalProperties": False}


def register_profile():
    register_harness_profile(PROFILE_KEY, HarnessProfile(
        base_system_prompt="", system_prompt_suffix="", excluded_tools=BUILTIN_TOOLS,
        excluded_middleware=EXCLUDED_MIDDLEWARE, general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False)))


@dataclass
class Limits:
    max_calls: int = 100
    generated_tokens: int = 32768
    per_call_max: int = 4096
    context_max: int = 49152


@dataclass
class Controller:
    """Owns budget, token accounting, stop reason and the ordered call log for one episode."""
    tool_name: str
    respond: object  # callable(kind, payload, used) -> str ; kind in submit | invalid | overflow
    limits: Limits = field(default_factory=Limits)
    log: object = None  # callable(event dict)
    used: int = 0
    generated: int = 0
    context_used: int = 0
    model_calls: int = 0
    stop_reason: str | None = None
    next_cap: int | None = None

    def _log(self, **ev):
        if self.log:
            self.log(ev)

    def cap(self) -> int:
        remaining = self.limits.generated_tokens - self.generated
        return min(self.limits.per_call_max, remaining, self.limits.context_max - self.context_used)

    def check_stop(self) -> str | None:
        if self.stop_reason:
            return self.stop_reason
        if self.used >= self.limits.max_calls:
            self.stop_reason = ATTEMPT_EXHAUSTION
        elif self.limits.generated_tokens - self.generated <= 0:
            self.stop_reason = TOKEN_EXHAUSTION
        elif self.limits.context_max - self.context_used <= 0:
            self.stop_reason = CONTEXT_EXHAUSTION
        return self.stop_reason

    def on_response(self, msg: AIMessage):
        self.model_calls += 1
        u = msg.usage_metadata or {}
        out_t, in_t = int(u.get("output_tokens", 0)), int(u.get("input_tokens", 0))
        self.generated += out_t
        self.context_used = in_t + out_t
        self._log(event="model_response", call_index=self.model_calls, input_tokens=in_t, output_tokens=out_t,
                  generated_total=self.generated, tool_calls=len(msg.tool_calls) + len(msg.invalid_tool_calls))
        if not msg.tool_calls and not msg.invalid_tool_calls:
            self.stop_reason = NORMAL_STOP if self.used else NO_SUBMISSION

    def handle_call(self, tc: dict, ambiguous: bool = False) -> str:
        if self.used >= self.limits.max_calls:
            kind, payload = "overflow", None
        else:
            self.used += 1
            args = tc.get("args")
            if ambiguous:
                kind, payload = "invalid", "missing or duplicate tool call id"
            elif tc.get("name") != self.tool_name:
                kind, payload = "invalid", f"unknown tool {tc.get('name')!r}"
            elif not (isinstance(args, dict) and set(args) == {"code"} and isinstance(args["code"], str)):
                kind, payload = "invalid", "malformed arguments"
            else:
                kind, payload = "submit", args["code"]
        text = self.respond(kind, payload, self.used, tc)
        self._log(event="tool_response", call_id=tc.get("id"), kind=kind, used=self.used)
        return text


def emitted_order(m: AIMessage) -> list:
    """The response's tool calls in the provider's emitted order, unparseable ones as counted invalid calls. Uses the
    raw provider list recorded by OrderedChatOpenAI when present (LangChain splits valid and invalid calls apart)."""
    raw = (m.response_metadata or {}).get(RAW_TOOL_CALLS)
    if raw is None:
        raw_calls = list(m.tool_calls) + [{"name": c.get("name") or "", "args": {"__unparseable__": c.get("args")},
                                           "id": c.get("id"), "type": "tool_call"} for c in m.invalid_tool_calls]
        return raw_calls
    out = []
    for r in raw:
        try:
            out.append(parse_tool_call(r, return_id=True))
        except Exception:  # same rule LangChain applies when it builds invalid_tool_calls
            f = r.get("function") or {}
            out.append({"name": f.get("name") or "", "args": {"__unparseable__": f.get("arguments")}, "id": r.get("id"),
                        "type": "tool_call"})
    return out


class OrderedChatOpenAI(ChatOpenAI):
    """ChatOpenAI that also keeps each response's raw tool calls, in emitted order, in response metadata."""

    def _create_chat_result(self, response, generation_info=None):
        result = super()._create_chat_result(response, generation_info)
        rd = response if isinstance(response, dict) else response.model_dump(exclude={"choices": {"__all__": {"message": {"parsed"}}}}, warnings=False)
        for gen, choice in zip(result.generations, rd.get("choices") or []):
            raw = (choice.get("message") or {}).get("tool_calls")
            if raw and isinstance(gen.message, AIMessage):
                gen.message.response_metadata[RAW_TOOL_CALLS] = [dict(r) for r in raw]
        return result


class BudgetMiddleware(AgentMiddleware):
    def __init__(self, ctl: Controller):
        super().__init__()
        self.ctl = ctl

    # -- before each model call: stop or set the generation cap
    @hook_config(can_jump_to=["end"])
    def before_model(self, state, runtime):
        if self.ctl.check_stop():
            return {"jump_to": "end"}
        self.ctl.next_cap = self.ctl.cap()
        return None

    @hook_config(can_jump_to=["end"])
    async def abefore_model(self, state, runtime):
        return self.before_model(state, runtime)

    # -- model call: apply cap, account usage, turn unparseable tool calls into counted invalid calls
    def _prepare(self, request):
        settings = dict(request.model_settings or {})
        settings["max_tokens"] = self.ctl.next_cap
        return request.override(model_settings=settings)

    def _finish(self, response):
        msgs = response.result if hasattr(response, "result") else [response]
        for i, m in enumerate(msgs):
            if isinstance(m, AIMessage):
                self.ctl.on_response(m)
                calls = emitted_order(m)
                if calls != list(m.tool_calls) or m.invalid_tool_calls:
                    msgs[i] = m.model_copy(update={"tool_calls": calls, "invalid_tool_calls": []})
        return response

    def wrap_model_call(self, request, handler):
        return self._finish(handler(self._prepare(request)))

    async def awrap_model_call(self, request, handler):
        return self._finish(await handler(self._prepare(request)))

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


def build_agent(ctl: Controller, tool_description: str, system_prompt: str, base_url: str | None = None,
                api_key: str = "inspect-bridge"):
    """Deep Agents graph exposing only the one tool. With the Inspect bridge active, model 'inspect' is redirected."""
    register_profile()
    tool = StructuredTool.from_function(_never_called, name=ctl.tool_name, description=tool_description,
                                        args_schema=CODE_SCHEMA)
    model = OrderedChatOpenAI(model=MODEL_ALIAS, api_key=api_key, base_url=base_url, max_retries=0)
    return create_deep_agent(model, [tool], system_prompt=system_prompt, middleware=[BudgetMiddleware(ctl)])


def tool_schema(agent_tool_name: str, description: str) -> dict:
    """The exact function schema the spec requires (used by request guards)."""
    return {"name": agent_tool_name, "description": description,
            "parameters": CODE_SCHEMA}


def dumps(obj) -> str:
    return json.dumps(obj, sort_keys=True, default=str)
