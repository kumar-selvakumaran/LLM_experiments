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
from llmexp_harness import runner
from llmexp_harness.agent import CODE_SCHEMA

from . import comparators as cmp
from . import evidence as evd
from . import fixtures as fx
from . import viewer
from .episode import EpisodeSpec, run_episode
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
            "counters": [{"event": c["id"], "max_tokens": c["max_tokens"], "usage": c["usage"],
                          "generated_total": c["generated_total"]} for c in calls],
            "limits": events[0]["limits"], "stop": events[-1],
            "transcript_event_ids": [e["id"] for e in events]}
    return out


def _edge_dump(html, profile, window) -> dict:
    url = html.resolve().as_uri() + "#selftest"
    r = subprocess.run([str(config.EDGE), *viewer.EDGE_FLAGS, f"--user-data-dir={profile}", f"--window-size={window[0]},{window[1]}",
                        "--virtual-time-budget=6000", "--dump-dom", url],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    m = re.search(r'<pre id="selftest">(.*?)</pre>', r.stdout, re.S)
    if not m:
        return {"passed": False, "error": "no self-test output", "stderr_tail": r.stderr[-800:]}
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
                r["elapsed_s"] = round(time.monotonic() - t, 1)
                rows.append(r)
                log(f"{cid}: stop={r['stop']} calls={r['model_calls']} submissions={r['submissions']} {r['elapsed_s']}s")
            for cid, cf in fx.control_fixtures().items():
                t = time.monotonic()
                fixtures_meta[cid] = {"labels": cf["labels"], "kind": "control", "steps": cf["steps"],
                                      "expect_stop": cf["expect_stop"], "expect_unused_steps": cf.get("expect_unused_steps", 0)}
                spec = EpisodeSpec(cid, "control", bs.CircleGeometry(), fx.CIRCLE_N, fx.CIRCLE_R2, fx.CIRCLE_EPS,
                                   fx.circle_user(), cf["steps"], labels=cf["labels"])
                r = episode(spec, "controls")
                r["elapsed_s"], r["expect_stop"] = round(time.monotonic() - t, 1), cf["expect_stop"]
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
            shots = [viewer.screenshot(html, vd / name, frag, profile, config.EDGE, size) for name, frag, size, _ in screenshot_plan(priv, ov)]
            runs = {f"{w}x{h}": edge_selftest(html, profile, (w, h)) for w, h in VIEWPORTS}
            st = {"passed": all(r.get("passed") is True for r in runs.values()), "runs": runs}
            evd.write_once(vd / "selftest.json", st)
            evd.write_once(vd / "README.md", OPERATOR_README.format(attempt=attempt, shots="\n".join(
                f"- {name} ({size[0]}x{size[1]}): {cap}" for name, _, size, cap in screenshot_plan(priv, ov))))
            evd.write_once(vd / "acceptance_checklist.md", CHECKLIST)
            unresolved = sum(o["projection"] != "certified" for e in ov["episodes"].values() for v in e["submissions"].values() for o in v["points"])
            result["viewer"] = {"index_sha256": evd.sha256_file(html), "overlay_sha256": evd.sha256_file(vd / "overlay.json"),
                                "unresolved_projections": unresolved, "screenshots": shots, "selftest_passed": st["passed"],
                                "selftest_checks": {k: len(r.get("checks", [])) for k, r in runs.items()}}
            result["timings_s"]["viewer"] = round(time.monotonic() - t, 1)
            bad = [r for r in rows if r.get("infrastructure_error") or r["unexpected_requests"]
                   or r["model_calls"] != r["endpoint_records"] or r["model_calls"] != r["inspect_model_events"]
                   or (r.get("expect_stop") and r["stop"] != r["expect_stop"])
                   or (not r.get("expect_stop") and r["stop"] != "normal_stop")]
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


VIEWPORTS = ((1280, 720), (1440, 900))


def screenshot_plan(priv: Path, ov: dict) -> list:
    """(file, URL fragment, viewport, caption) on demo-d4-o1. The zoom frame is the viewer's zoom-to-point frame for
    point 0 of the high-loss batch: its r-neighbourhood and nearest-curve segment, margin r."""
    ev = [json.loads(x) for x in (priv / "episodes" / "demo-d4-o1.events.jsonl").read_text(encoding="utf-8").splitlines()]
    n, r = ev[0]["n"], float(Fraction(ov["episodes"]["demo-d4-o1"]["r2"])) ** 0.5
    s1 = next(e for e in ev if e["type"] == "submission" and e["request_index"] == 1)
    o = ov["episodes"]["demo-d4-o1"]["submissions"][s1["id"]]["points"][0]
    xs, ys = [o["p"][0] - r, o["p"][0] + r, o["q"][0]], [o["p"][1] - r, o["p"][1] + r, o["q"][1]]
    w = max(max(xs) - min(xs), max(ys) - min(ys)) + 2 * r
    z = f"view={(max(xs) + min(xs)) / 2 - w / 2!r},{(max(ys) + min(ys)) / 2 - w / 2!r},{w!r}"
    return [("overview-1280x720.png", "ep=demo-d4-o1&a=2", (1280, 720), "witness batch, default view, overlays on (no page scroll)"),
            ("overview-1440x900.png", "ep=demo-d4-o1&a=2", (1440, 900), "same state at the second desktop viewport"),
            ("zoom-before.png", "ep=demo-d4-o1&a=1&pt=0", (1440, 900), "before zoom: high-loss random batch, point 0 selected"),
            ("zoom-after.png", f"ep=demo-d4-o1&a=1&pt=0&{z}", (1440, 900), "after zoom to point 0: r-circle and nearest-curve segment"),
            ("zoom-attempt-change.png", f"ep=demo-d4-o1&a=2&{z}", (1440, 900), "same frame after changing to the witness attempt (view kept, selection cleared)"),
            ("violation.png", f"ep=demo-d4-o1&a=4&view=-1.3,-1.3,2.6&pt={n - 2}", (1440, 900),
             f"out-of-domain duplicate: domain squares, violation rings, connector from point {n - 2}"),
            ("ghosts.png", "ep=demo-d4-o1&a=2&before=1&after=3", (1440, 900), "witness with earlier 1 (high-loss) and later 3 (incl. wrong-count, no evaluable points)"),
            ("transcript-1280x720.png", "ep=demo-d4-o1&a=6&tab=transcript", (1280, 720), "denied attempt: transcript tab synchronised, no invented values")]


OPERATOR_README = """# E002 Stage A replay, attempt {attempt}

Private, local and read-only. Scripted fixtures only; not model output.

## Open

    $env:UV_CACHE_DIR = Join-Path (Get-Location) 'scratch/cache/uv'
    uv run --project packages --locked python -m llmexp_experiments.e002 view --attempt {attempt} --host 127.0.0.1 --port 0

- Run from the repository root. The server binds IPv4 loopback only (127.0.0.1) and accepts only its own Host header.

- Open the printed URL. The page makes no network requests (Content-Security-Policy blocks them).
- Stop with Ctrl+C. The command then confirms the listener closed and no worker container is running.

## Controls

- Header: episode selector; attempt selector, Prev/Next, slider; Play/Pause (starts paused, stops at the final attempt) and speed.
- Snapshots: earlier 0-3 (hollow circles) and later 0-3 (hollow triangles) recorded point sets; default 0; evaluated batches only.
- Plot: wheel zoom at the pointer, drag to pan, +, -, Reset, Domain, Points (fit all finite points) and Point (zoom to selection).
- Keyboard on the plot: + and - zoom, arrows pan, 0 reset, f fit points, d fit domain.
- Toggles (default on): Segments, r-circles, Violations, Contour; Witness default off.
- History: click a marker to select its attempt; From/To restrict the request range, All resets.
- Tabs: Points (click or Enter on a row selects), Code (code and the public feedback), Transcript, Curve (certificate).

## Files

- overlay.json: private projection and exclusion diagnostics derived from saved events and the manifest.
- selftest.json: automated control checks run in headless Edge at 1280x720 and 1440x900.
- acceptance_checklist.md: manual checklist for the owner walkthrough.

## Screenshots

{shots}
"""


CHECKLIST = """# Manual acceptance checklist (owner walkthrough)

Tick each item in the running viewer. Automated equivalents are in selftest.json.

- [ ] No page scroll at 1280x720 and 1440x900; plot, status, attempt controls and tabs visible.
- [ ] Episode change resets the view; attempt change keeps the view and clears the selected point.
- [ ] Attempt selector, Prev/Next, slider and history-marker click select the same attempt everywhere.
- [ ] Play starts from the current attempt, advances one recorded attempt per step and stops at the final one.
- [ ] Wheel zoom centres on the pointer; drag pans; +, -, Reset, Domain, Points and Point work; circles stay circular.
- [ ] Keyboard on the plot: + - arrows 0 f d.
- [ ] Clicking a point selects its table row; Enter on a row selects the point; status line shows its details.
- [ ] Segments and r-circles toggle independently; Violations shows rings, squares and the selected connector.
- [ ] Duplicate attempt: both duplicated points ringed; out-of-domain attempt: squares outside the domain box.
- [ ] Wrong-count attempt: points only, no loss or projection claims; denied attempt: no points, "no loss".
- [ ] Earlier/later snapshots: counts match the legend; failed attempts listed without points; selection unaffected.
- [ ] History From/To range and All; Code, Transcript and Curve tabs scroll inside the panel.
"""
