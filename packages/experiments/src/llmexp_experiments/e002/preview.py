"""preview: 12 private certified manifests, 4 scripted demo episodes, synthetic controls, comparators, prompt, viewer."""
import json
import re
import subprocess
import time
from fractions import Fraction
from pathlib import Path

from .. import config
from llmexp_benchmarks import manifest as mf
from llmexp_benchmarks import scorer as bs
from llmexp_benchmarks.contour import EPS, R, Coeffs, Field
from llmexp_harness import agent as ag
from llmexp_harness import runner
from llmexp_harness.agent import CODE_SCHEMA

from . import comparators as cmp
from . import evidence as evd
from . import fixtures as fx
from . import viewer
from .episode import GENERATIONS, EpisodeSpec, run_episode
from .prompt import SYSTEM, TOOL_DESCRIPTION, TOOL_NAME, user_message

COMPARATOR_SEED = 35011


def prompt_record(d, demo_ids) -> dict:
    out = {"system_expected": SYSTEM, "tool_expected": {"name": TOOL_NAME, "description": TOOL_DESCRIPTION,
           "parameters": CODE_SCHEMA}, "model": config.MOCK_MODEL, "model_alias_in_agent": "inspect", "curves": {}}
    for cid in demo_ids:
        events = [json.loads(x) for x in (d / "private" / "episodes" / f"{cid}.events.jsonl").read_text(encoding="utf-8").splitlines()]
        calls = [e for e in events if e["type"] == "model_call"]
        first = calls[0]["request"]
        n = events[0]["n"]
        injected = []
        for a, b in zip(calls, calls[1:]):
            prev, cur = a["request"]["messages"], b["request"]["messages"]
            if cur[: len(prev)] != prev:
                injected.append({"event": b["id"], "issue": "earlier messages changed"})
            extra = cur[len(prev):]
            roles = [m["role"] for m in extra]
            if not roles or roles[0] != "assistant" or any(r != "tool" for r in roles[1:]):
                injected.append({"event": b["id"], "issue": f"unexpected appended roles {roles}"})
        msgs = first["messages"]
        out["curves"][cid] = {
            "first_request_event": calls[0]["id"], "first_request": first,
            "system_byte_identical": [m["role"] for m in msgs] == ["system", "user"] and msgs[0]["content"] == SYSTEM,
            "user_byte_identical": msgs[1]["content"].encode("utf-8") == user_message(n).encode("utf-8"),
            "tools_on_wire": first.get("tools"), "tool_choice": first.get("tool_choice"),
            "parallel_tool_calls": first.get("parallel_tool_calls"), "framework_injected_material": injected,
            "subsequent_requests_append_only": not injected,
            "usage": [{"event": c["id"], "usage": c["usage"], "finish_reason": c["finish_reason"]} for c in calls],
            "limits": events[0]["limits"], "model_profile": events[0]["model_profile"], "stop": events[-1],
            "transcript_event_ids": [e["id"] for e in events]}
    out["native_context"] = native_context_record(d)
    return out


def native_context_record(d, cid: str = "C04-native-compaction") -> dict:
    """v002 8.4: the framework-injected context material for owner review, from the C04 compaction control: the
    effective native policy, the literal summary instructions, each summary request and reply, and the task requests
    that carry a summary and the kept tail."""
    from deepagents.middleware.summarization import compute_summarization_defaults
    from langchain_openai import ChatOpenAI
    events = [json.loads(x) for x in (d / "private" / "controls" / f"{cid}.events.jsonl").read_text(encoding="utf-8").splitlines()]
    prof = events[0]["model_profile"]
    probe = ChatOpenAI(model=ag.MODEL_ALIAS, api_key="unused", base_url="http://127.0.0.1:9/v1", profile=prof)
    gens = [e for e in events if e["type"] in GENERATIONS]
    return {
        "episode": cid, "model_profile": prof, "effective_policy": compute_summarization_defaults(probe),
        "token_counter": "langchain_core count_tokens_approximately (characters / 4, 3 per message, tool schemas included)",
        "input_headroom": 0.95, "history_offload": "declined by the episode-local backend: native fallback text, no file pointer",
        "native_texts": {"continuation_instruction": ag.SUMMARY_CONTINUATION_TEXT,
                         "standalone_prompt_before_messages": ag.SUMMARY_STANDALONE_PREFIX,
                         "fallback_summary_prefix": ag.SUMMARY_FALLBACK_PREFIX},
        "role_sequence": [{"event": e["id"], "type": e["type"], "role": e.get("role"), "shape": e.get("shape")} for e in gens],
        "summary_calls": [{k: e.get(k) for k in ("id", "shape", "request", "content", "reasoning", "discarded",
                                                 "raw_tool_calls", "finish_reason", "truncated", "usage", "run_id")}
                          for e in events if e["type"] == "summary_call"],
        "post_summary_task_requests": [{"event": e["id"], "messages": e["request"]["messages"]} for e in events
                                       if e["type"] == "model_call" and len(e["request"]["messages"]) > 1
                                       and str(e["request"]["messages"][1].get("content", "")).startswith(ag.SUMMARY_FALLBACK_PREFIX)],
        "stop": events[-1]}


def _edge_dump(html, profile, window) -> dict:
    url = html.resolve().as_uri() + "#selftest"
    r = subprocess.run([str(config.EDGE), *viewer.EDGE_FLAGS, f"--user-data-dir={profile}", f"--window-size={window[0]},{window[1]}",
                        "--virtual-time-budget=6000", "--dump-dom", url],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    m = re.search(r'<pre id="selftest">(.*?)</pre>', r.stdout, re.S)
    if not m:
        return {"passed": False, "error": "no self-test output", "stderr_tail": r.stderr[-800:]}
    return json.loads(m.group(1).replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))


def edge_perf(html, profile, size) -> dict:
    """Frame cost (draw, panel sync and timeline) over every run, on the real clock: no virtual time, which would freeze it.
    Informational: depends on the machine and headless software rendering."""
    r = subprocess.run([str(config.EDGE), *viewer.EDGE_FLAGS, f"--user-data-dir={profile}", f"--window-size={size[0]},{size[1]}",
                        "--dump-dom", html.resolve().as_uri() + "#perf"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    m = re.search(r'<pre id="perf">(.*?)</pre>', r.stdout, re.S)
    if not m:
        return {"error": "no perf output", "stderr_tail": r.stderr[-800:]}
    return json.loads(m.group(1).replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))


def edge_selftest(html, profile, size) -> dict:
    """Run the in-page self-test with the window calibrated so the CSS viewport equals `size` exactly (headless Edge
    --dump-dom subtracts browser chrome from --window-size); pass only at the exact viewport."""
    window = tuple(size)
    for _ in range(3):
        st = _edge_dump(html, profile, window)
        st["window_size"] = list(window)
        vp = st.get("viewport")
        if not vp or vp == list(size):
            break
        window = (window[0] + size[0] - vp[0], window[1] + size[1] - vp[1])
    st["requested_viewport"] = list(size)
    st["passed"] = st.get("passed") is True and st.get("viewport") == list(size)
    return st


def run(attempt: str, log=print) -> int:
    d = evd.attempt_dir(attempt)
    evd.require_stage(d, "preview.json", needs=("preflight.json",))
    pre = json.loads((d / "preflight.json").read_text(encoding="utf-8"))
    if pre.get("status") != "ok":
        raise SystemExit("preflight did not pass for this attempt; use a new attempt ID")
    priv = d / "private"
    result = {"attempt": attempt, "stage": "preview", "started_utc": evd.utc(), "status": "failed", "timings_s": {}}
    with evd.Stage(d, "preview"):
        try:
            t = time.monotonic()
            man = mf.generate(log=log)
            evd.write_once(priv / "manifest.json", man)
            checks = {r["id"]: mf.exact_witness_check(r) for r in man["curves"]}
            result["manifest"] = {"digest": man["digest"], "records": len(man["curves"]), "exact_checks": checks,
                                  "all_exact_ok": all(c["brackets_ok"] and c["pairs_ok"] and c["n_le_lb"] and c["lb_le_ub"]
                                                      and c["n_ok"] for c in checks.values())}
            result["timings_s"]["manifest"] = round(time.monotonic() - t, 1)
            if not result["manifest"]["all_exact_ok"]:
                raise SystemExit("certificate exact check failed; evidence kept")
            recs = {r["id"]: r for r in man["curves"]}
            fixtures_meta, rows, worker_events = {}, [], []

            def episode(spec, sub):
                w = runner.Worker()  # one isolated container per episode, started lazily on its first submission
                try:
                    return run_episode(spec, priv / sub, w)
                finally:
                    w.close()
                    worker_events.extend(w.events)

            for cid in fx.DEMO_IDS:
                t = time.monotonic()
                rec = recs[cid]
                geom = bs.ContourGeometry(Field(Coeffs.from_json(rec["coefficients"])))
                f = fx.demo_fixture(rec, geom, rec["ordinal"] + 10 * rec["degree"])
                fixtures_meta[cid] = {"labels": f["labels"], "kind": "demo", "steps": f["steps"]}
                spec = EpisodeSpec(cid, "demo", geom, rec["N"], R * R, EPS, user_message(rec["N"]), f["steps"],
                                   curve_id=cid, labels=f["labels"])
                r = episode(spec, "episodes")
                r.update(elapsed_s=round(time.monotonic() - t, 1), steps=len(f["steps"]))
                rows.append(r)
                log(f"{cid}: stop={r['stop']} calls={r['model_calls']} submissions={r['submissions']} {r['elapsed_s']}s")
            for cid, cf in fx.control_fixtures().items():
                t = time.monotonic()
                expect = {k: cf[k] for k in ("expect_stop", "expect_unused_steps", "expect_summaries", "expect_measurement_valid",
                                             "max_input_tokens", "time_limit") if k in cf}
                fixtures_meta[cid] = {"labels": cf["labels"], "kind": "control", "steps": cf["steps"], **expect}
                spec = EpisodeSpec(cid, "control", bs.CircleGeometry(), fx.CIRCLE_N, fx.CIRCLE_R2, fx.CIRCLE_EPS,
                                   fx.circle_user(), cf["steps"], labels=cf["labels"],
                                   max_input_tokens=cf.get("max_input_tokens", config.CONTEXT_WINDOW), time_limit=cf.get("time_limit"))
                r = episode(spec, "controls")
                r.update(elapsed_s=round(time.monotonic() - t, 1), steps=len(cf["steps"]), **expect)
                rows.append(r)
                log(f"{cid}: stop={r['stop']} (expected {cf['expect_stop']}) calls={r['model_calls']} {r['elapsed_s']}s")
            result["episodes"] = rows
            result["worker_events"] = worker_events
            req = [e["elapsed_s"] for e in worker_events if e["event"] == "request"]
            result["worker_timing"] = {"starts": sum(e["event"] == "start" for e in worker_events), "requests": len(req),
                                       "all_containers_gone": all(e.get("container_gone", True) for e in worker_events),
                                       "median_s": sorted(req)[len(req) // 2] if req else None, "max_s": max(req) if req else None}
            evd.write_once(priv / "fixtures.json", fixtures_meta)
            comp = {}
            for kind in (cmp.NONADAPTIVE, cmp.ADAPTIVE):
                runs = [cmp.run(kind, bs.CircleGeometry(), fx.CIRCLE_N, fx.CIRCLE_R2, fx.CIRCLE_EPS, COMPARATOR_SEED) for _ in range(2)]
                comp[kind] = {"seed": COMPARATOR_SEED, "runs": runs, "identical": runs[0] == runs[1]}
            evd.write_once(priv / "comparators.json", {"fixture": "circle N=2 r=1/5 eps=1/500", "comparators": comp})
            evd.write_once(priv / "prompt.json", prompt_record(d, fx.DEMO_IDS))
            t = time.monotonic()
            vd = priv / "viewer"
            ov = viewer.build_overlay(d, log)
            ov["meta"]["created_utc"] = evd.utc()
            evd.write_once(vd / "overlay.json", ov)
            ov = json.loads((vd / "overlay.json").read_text(encoding="utf-8"))  # build from the saved file, as the audit does
            html = vd / "index.html"
            evd.write_once(html, viewer.build_html(viewer.build_data(d, ov)))
            profile = config.SCRATCH / "cache" / "edge-profile"
            shots = [viewer.screenshot(html, vd / name, frag, profile, config.EDGE, size) for name, frag, size, _ in screenshot_plan()]
            runs = {f"{w}x{h}": edge_selftest(html, profile, (w, h)) for w, h in VIEWPORTS}
            st = {"passed": all(r.get("passed") is True for r in runs.values()), "runs": runs,
                  "frame_ms_informational": edge_perf(html, profile, VIEWPORTS[-1])}
            evd.write_once(vd / "selftest.json", st)
            evd.write_once(vd / "README.md", OPERATOR_README.format(attempt=attempt, shots="\n".join(
                f"- {name} ({size[0]}x{size[1]}): {cap}" for name, _, size, cap in screenshot_plan())))
            evd.write_once(vd / "acceptance_checklist.md", CHECKLIST)
            unresolved = sum(o["projection"] != "certified" for e in ov["episodes"].values() for v in e["submissions"].values() for o in v["points"])
            result["viewer"] = {"index_sha256": evd.sha256_file(html), "overlay_sha256": evd.sha256_file(vd / "overlay.json"),
                                "unresolved_projections": unresolved, "screenshots": shots, "selftest_passed": st["passed"],
                                "selftest_checks": {k: len(r.get("checks", [])) for k, r in runs.items()},
                                "frame_ms_informational": st["frame_ms_informational"]}
            result["timings_s"]["viewer"] = round(time.monotonic() - t, 1)
            bad = [r for r in rows if episode_problems(r)]
            if bad:
                raise SystemExit(f"episode checks failed: {[r['episode_id'] for r in bad]}")
            if not st["passed"] or unresolved:
                raise SystemExit(f"viewer self-test passed={st['passed']}, unresolved projections={unresolved}")
            result["resources"], result["cumulative_verification_s"] = evd.check_caps("preview")
            result["status"] = "ok"
        finally:
            result["ended_utc"] = evd.utc()
            evd.write_once(d / "preview.json", result)
    log(f"preview {result['status']}: {d}")
    return 0


def episode_problems(r: dict) -> list:
    """Preview acceptance of one episode row against its fixture's expectations."""
    gens, una = r["generations"], r["unanswered_requests"]
    checks = {"infrastructure error": not r.get("infrastructure_error"), "unexpected requests": not r["unexpected_requests"],
              "endpoint records": r["endpoint_records"] == gens + una == r["steps"] - r.get("expect_unused_steps", 0),
              "Inspect model events": r["inspect_model_events"] in (gens, gens + una),
              "stop": r["stop"] == r.get("expect_stop", "normal_stop"),
              "summary calls": r["summary_calls"] == r.get("expect_summaries", 0),
              "measurement validity": r["measurement_valid"] == r.get("expect_measurement_valid", True)}
    return [k for k, ok in checks.items() if not ok]


VIEWPORTS = ((1280, 720), (1440, 900))


def screenshot_plan() -> list:
    """(file, URL fragment, viewport, caption). t is the position in the run: step k has settled at t = k."""
    return [("overview-1280x720.png", "ep=demo-d4-o1&t=2&theme=dark", (1280, 720), "step 2 settled: points on the curve, paths and earlier ghosts (no page scroll)"),
            ("overview-1440x900.png", "ep=demo-d4-o1&t=2&theme=dark", (1440, 900), "same state at the second desktop viewport"),
            ("glide.png", "ep=demo-d4-o1&t=1.38&theme=dark", (1440, 900), "mid-glide from step 1 to step 2: matched points moving"),
            ("rule-break.png", "ep=demo-d4-o1&t=4&theme=dark", (1440, 900), "step 4: outside-the-square and too-close marks"),
            ("no-new-points.png", "ep=demo-d4-o1&t=6&theme=dark", (1440, 900), "a step without new points: last points faded, notice shown"),
            ("code.png", "ep=demo-d4-o1&t=3&code=1&theme=dark", (1440, 900), "code panel: highlighted code, lines changed since the previous submission"),
            ("hover-path.png", "ep=demo-d4-o1&t=3&hover=10&theme=dark", (1440, 900), "hovered point: its whole path"),
            ("light-theme.png", "ep=demo-d6-o2&t=3&theme=light", (1440, 900), "light theme"),
            ("control-1280x720.png", "ep=C03-budget-overflow&t=8&theme=dark", (1280, 720), "99-step control: outcome timeline and loss line"),
            ("framework-summary.png", f"ep=C04-native-compaction&t={fx.C04_BIG[0] + 2}&theme=dark", (1440, 900),
             "native compaction control: the framework-initiated summary step (no submission, no new points)")]


OPERATOR_README = """# E002 Stage A replay, attempt {attempt}

Private, local and read-only. Scripted fixtures only; not model output.

## Open

    $env:UV_CACHE_DIR = Join-Path (Get-Location) 'scratch/cache/uv'
    uv run --project packages --locked python -m llmexp_experiments.e002 view --attempt {attempt} --host 127.0.0.1 --port 0

- Run from the repository root. The server binds IPv4 loopback only (127.0.0.1) and accepts only its own Host header.

- Open the printed URL. The page makes no network requests (Content-Security-Policy blocks them).
- Stop with Ctrl+C. The command then confirms the listener closed and no worker container is running.

## Controls

- Header: run selector; light or dark theme.
- Plot: points glide from each submission to the next (nearest-match pairing, display only; settled points are the exact submitted values). Paths show where each point came from. Earlier submissions appear as ghosts, fainter further back (Earlier: 0, 1, 2, 3, 5 or All; default 3).
- Plot: wheel zoom at the pointer, drag to pan, double-click or Reset view. Toggles: True curve, Paths. Hover a point to follow its path.
- Timeline: Play/Pause, previous and next step, speed. The bar is coloured by each step's outcome; the line above is the loss (log scale; hover for values). Click or drag to move.
- Steps: one card per model call with its outcome (symbol and word), action, all reasoning and text, and the feedback under "What the agent was told". A "Framework summary" card is a summary the framework asked the same model to write when the conversation neared its window: it is not a submission and adds no points.
- Code: Show code, View code or C slides the code in, with lines changed since the previous submission marked; Back to plot or Esc returns.
- Keyboard: Space play or pause, Left and Right step, Home and End, C code, Esc back.

## Files

- overlay.json: private projection and exclusion diagnostics derived from saved events and the manifest.
- selftest.json: automated control checks run in headless Edge at 1280x720 and 1440x900.
- acceptance_checklist.md: manual checklist for the owner walkthrough.

## Screenshots

{shots}
"""


CHECKLIST = """# Manual acceptance checklist (owner walkthrough)

Tick each item in the running viewer. Automated equivalents are in selftest.json.

- [ ] No page scroll at 1280x720 and 1440x900; plot, timeline and steps visible.
- [ ] Play moves smoothly through the run and stops at the end; Prev/Next, timeline, card click and keyboard select the same step.
- [ ] Points glide between submissions; paths and earlier ghosts make the trajectory readable; Earlier 0 and All work.
- [ ] Rule breaks: amber ring for too close, red square for outside the square; a step without new points shows the last points faded with a notice.
- [ ] Each card shows the outcome (symbol and word), the action and all reasoning and text; feedback under "What the agent was told".
- [ ] Control C04: "Framework summary" cards show the summary text and how it was asked; the discarded reply says nothing ran or counted; no new points.
- [ ] Show code, View code and C slide the code in with changed lines marked; Back to plot and Esc return.
- [ ] The loss line marks the current step; hovering the timeline shows step, outcome and loss.
- [ ] Wheel zoom at the pointer, drag to pan, Reset view and double-click; hovering a point follows its path.
- [ ] Changing the run resets the view; light and dark themes are readable.
"""
