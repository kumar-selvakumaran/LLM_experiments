"""Self-contained local replay viewer (built from saved evidence) and a read-only loopback server."""
import base64
import hashlib
import http.server
import ipaddress
import json
import signal
import socket
import subprocess
import threading
from pathlib import Path

from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import PythonLexer

from . import evidence as evd

ASSETS = Path(__file__).parent / "viewer_assets"


def code_html(code: str | None) -> str | None:
    if code is None:
        return None
    return highlight(code, PythonLexer(), HtmlFormatter(nowrap=True, noclasses=True, style="default"))


def safe_json(obj) -> str:
    s = json.dumps(obj, sort_keys=True, allow_nan=False, default=str)
    for a, b in (("&", "\\u0026"), ("<", "\\u003c"), (">", "\\u003e"), ("\u2028", "\\u2028"), ("\u2029", "\\u2029")):
        s = s.replace(a, b)
    return s


def build_html(data: dict) -> str:
    js = (ASSETS / "viewer.js").read_text(encoding="utf-8")
    css = (ASSETS / "viewer.css").read_text(encoding="utf-8")
    js_hash = base64.b64encode(hashlib.sha256(js.encode("utf-8")).digest()).decode()
    csp = (f"default-src 'none'; script-src 'sha256-{js_hash}'; style-src 'unsafe-inline'; img-src data:; "
           "connect-src 'none'; font-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'")
    return ("<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            f"<meta http-equiv=\"Content-Security-Policy\" content=\"{csp}\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            "<title>E002 Stage A replay (scripted fixtures)</title>"
            f"<style>{css}</style></head><body>"
            f"<script type=\"application/json\" id=\"data\">{safe_json(data)}</script>"
            f"<script>{js}</script></body></html>\n")


EDGE_FLAGS = ["--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
              "--disable-sync", "--disable-background-networking", "--disable-component-update", "--disable-domain-reliability",
              "--disable-features=msEdgeSidebar,Translate,OptimizationHints", "--disable-breakpad", "--no-pings",
              "--disable-client-side-phishing-detection", "--host-resolver-rules=MAP * ~NOTFOUND", "--proxy-server=127.0.0.1:9"]


def screenshot(html_path: Path, out_png: Path, fragment: str, profile_dir: Path, edge: Path, size=(1440, 900)):
    profile_dir.mkdir(parents=True, exist_ok=True)
    url = html_path.resolve().as_uri() + "#" + fragment
    out_png = out_png.resolve()
    args = [str(edge), *EDGE_FLAGS, "--hide-scrollbars", f"--user-data-dir={profile_dir}", f"--window-size={size[0]},{size[1]}",
            "--virtual-time-budget=4000", f"--screenshot={out_png}", url]
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    if not out_png.exists() or out_png.stat().st_size < 10_000:
        raise RuntimeError(f"screenshot failed ({r.returncode}): {r.stderr[-800:]}")
    return {"file": out_png.name, "fragment": fragment, "bytes": out_png.stat().st_size, "sha256": evd.sha256_file(out_png)}


class _Handler(http.server.SimpleHTTPRequestHandler):
    def do_POST(self):
        self.send_error(405)

    do_PUT = do_DELETE = do_PATCH = do_POST

    def _host_ok(self) -> bool:
        h, p = self.server.server_address[:2]
        if self.headers.get("Host") in (f"{h}:{p}", f"localhost:{p}"):
            return True
        self.send_error(403, "unexpected Host header")
        return False

    def do_GET(self):
        if self._host_ok():
            super().do_GET()

    def do_HEAD(self):
        if self._host_ok():
            super().do_HEAD()

    def list_directory(self, path):
        self.send_error(404)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()


class _Server(http.server.ThreadingHTTPServer):
    """Exclusive bind: never share a port with a running service (Windows SO_REUSEADDR would allow it)."""
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(root: Path, host: str, port: int) -> http.server.ThreadingHTTPServer:
    if not ipaddress.ip_address(host).is_loopback:
        raise SystemExit(f"viewer binds to loopback only; refused host {host}")
    handler = lambda *a, **k: _Handler(*a, directory=str(root), **k)  # noqa: E731
    try:
        return _Server((host, port), handler)
    except OSError as e:
        raise SystemExit(f"cannot listen on {host}:{port} ({e}); the occupying service was left untouched. "
                         "Use --port 0 for a free port.")


def port_closed(host: str, port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex((host, port)) != 0


def serve(attempt: str, host: str, port: int) -> int:
    d = evd.attempt_dir(attempt)
    root = d / "private" / "viewer"
    if not (root / "index.html").exists():
        raise SystemExit(f"{root / 'index.html'} missing; run preview first")
    srv = make_server(root, host, port)
    actual = srv.server_address[1]
    stop = threading.Event()
    for sig in (signal.SIGINT, getattr(signal, "SIGBREAK", None)):
        if sig is not None:
            signal.signal(sig, lambda *_: stop.set())
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    print(f"E002 replay (read-only, loopback): http://{host}:{actual}/index.html", flush=True)
    print("Press Ctrl+C to stop.", flush=True)
    try:
        while not stop.wait(0.5):
            pass
    finally:
        srv.shutdown()
        srv.server_close()
        t.join(timeout=5)
        closed = port_closed(host, actual)
        r = subprocess.run(["docker", "ps", "-q", "--filter", "name=e002w-"], capture_output=True, text=True)
        workers = r.stdout.split()
        print(f"viewer stopped: listener closed={closed}; e002 worker containers running={len(workers)}", flush=True)
    return 0 if closed and not workers else 1


# ---------- data built only from saved evidence ----------
BANNER = "Scripted fixtures: trusted operator scripts, not model output. No model-quality claim."
FIELD_TEXT = "F = u^2 + v^2 + a u^3 + b v^3 + c u^4 + d v^4 + e u^2 v^2 + p u^6 + q v^6 - 1, (u, v) = diag(1/sx, 1/sy) R(-theta) (x, y)"


def contour_polyline(rec: dict | None, per_quadrant: int = 512) -> list:
    import math
    from fractions import Fraction
    from llmexp_benchmarks.contour import Coeffs, Field, _rot, _unit, ray_root_float
    if rec is None:
        return [[[math.cos(2 * math.pi * k / 2048), math.sin(2 * math.pi * k / 2048)] for k in range(2048)]]
    fld = Field(Coeffs.from_json(rec["coefficients"]))
    pts = []
    for q in range(4):
        for i in range(per_quadrant):
            c, s = _rot(*_unit(Fraction(i, per_quadrant)), q)
            rho = ray_root_float(fld, float(c), float(s))
            pts.append([rho * float(c), rho * float(s)])
    return [pts]


def certificate_rows(rec: dict | None, labels: dict) -> list:
    if rec is None:
        return [["field", "F = x^2 + y^2 - 1 (test-only circle)"], ["N", "2"], ["r", "1/5"], ["eps", "1/500"],
                ["fixture", labels.get("fixture", "")]]
    co = rec["coefficients"]
    coef = ", ".join(f"{k}={co[k][0]}/{co[k][1]}" for k in ("a", "b", "c", "d", "e", "p", "q", "sx", "sy", "t")) + f", k={co['k']}"
    return [["curve", rec["id"]], ["degree / ordinal / trial", f"{rec['degree']} / {rec['ordinal']} / {rec['trial']}"],
            ["generator seed", rec["seed"]], ["field", FIELD_TEXT], ["exact coefficients", coef],
            ["theta", "theta0 + k pi/2 with cos theta0 = (1-t^2)/(1+t^2), sin theta0 = 2t/(1+t^2)"],
            ["r / eps", f"{rec['radius'][0]}/{rec['radius'][1]} / {rec['eps'][0]}/{rec['eps'][1]}"],
            ["certified N (= ceil(0.95 Ub))", str(rec["N"])], ["K (= ceil(0.70 N))", str(rec["K"])],
            ["Lb (certified witness packing)", str(rec["Lb"])], ["Ub (= floor(length upper / r))", str(rec["Ub"])],
            ["length upper bound", f"{rec['length_upper_decimal']} (level {rec['length_level']})"],
            ["rejected trials", str(len(rec["rejected_trials"]))], ["manifest record digest", rec["digest"]],
            ["fixture", labels.get("fixture", "")]]


INCREMENTS = {"I001": {"revision": "329344ccd2c862bddf8da2402dc3746096f79370",
                        "sha256": "08d05ccf278ac3b07e41b9bfa84764e3fc57b6184a71fb4aa8e3a3afd01b5812",
                        "approval": "E002-I001-A06", "approval_commit": "52bb255d5d9fb6081b3fe448eae46349f38bbf43"},
              "I002": {"revision": "cce6598c92d467d819eaad147474255c5e01bd4f",
                        "sha256": "5d80ed11e79d3d33407e3290664cb69211317b2de97d6e6901beac8f8ca97950",
                        "approval": "E002-I002-A06", "approval_commit": "08d46f488916f104dc168b6f4a31f70cfb514880"}}
INCREMENT_PATH = "experiments/E002-contour-depth/reports/v001/reviews/{}.md"


def _episodes(d: Path):
    """(events path, events, kind, manifest record or None) for every saved episode, in a stable order."""
    man = json.loads((d / "private" / "manifest.json").read_text(encoding="utf-8"))
    recs = {r["id"]: r for r in man["curves"]}
    for sub, kind in (("episodes", "demo"), ("controls", "control")):
        for p in sorted((d / "private" / sub).glob("*.events.jsonl")):
            events = [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()]
            yield p, events, kind, recs.get(events[0]["episode_id"]) if kind == "demo" else None


def overlay_for(events: list, geom, r2, eps) -> dict:
    """Viewer-only private projection and exclusion diagnostics for every evaluable finite point."""
    import math
    from fractions import Fraction
    from llmexp_benchmarks import scorer as bs
    cache, out = {}, {}
    for e in events:
        if e["type"] != "submission" or e["status"] != bs.EVALUATED or not e["points"]:
            continue
        pts, priv = e["points"], e["private"]
        pairs = bs.violating_pairs(pts, r2)
        partners = {}
        for a, b in pairs:
            partners.setdefault(a, []).append(b)
            partners.setdefault(b, []).append(a)
        recs = []
        for i, (x, y) in enumerate(pts):
            key = (float(x), float(y))
            if key not in cache:
                cache[key] = geom.project(*key)
            pr = cache[key]
            lo, hi = priv["dist_bounds"][i]
            acc = "within" if Fraction(hi) <= eps else ("not within" if Fraction(lo) > eps else "unresolved")
            recs.append({"i": i, "p": [x, y], "q": pr["q"], "q_box": pr["q_box"], "d_lo": pr["d_lo"], "d_hi": pr["d_hi"],
                         "seg": math.hypot(pr["q"][0] - key[0], pr["q"][1] - key[1]), "residual": priv["residuals"][i],
                         "accuracy": acc, "domain_ok": -1 <= x <= 1 and -1 <= y <= 1, "violates_with": sorted(partners.get(i, [])),
                         "projection": pr["status"], "root": {k: pr[k] for k in ("quadrant", "t", "ra", "rb") if k in pr}})
        out[e["id"]] = {"points": recs, "pairs": pairs}
    return out


def build_overlay(d: Path, log=print) -> dict:
    """Derived only from saved events and the private manifest (no model, scorer feedback or episode reruns)."""
    import subprocess as sp
    import time
    from fractions import Fraction
    from llmexp_benchmarks import scorer as bs
    from llmexp_benchmarks.contour import R, Coeffs, Field
    from .. import config
    from llmexp_benchmarks.scorer import PROJECTION_TOL
    head = sp.run(["git", "-C", str(config.REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = bool(sp.run(["git", "-C", str(config.REPO), "status", "--porcelain", "--", "packages"], capture_output=True, text=True).stdout.strip())
    meta = {"manifest_sha256": evd.sha256_file(d / "private" / "manifest.json"), "code_sha": head, "code_dirty": dirty,
            "increments": INCREMENTS, "projection_tol": PROJECTION_TOL, "events_sha256": {}}
    episodes = {}
    for p, events, kind, rec in _episodes(d):
        t = time.monotonic()
        eid = events[0]["episode_id"]
        meta["events_sha256"][eid] = evd.sha256_file(p)
        if rec is None:
            geom, r2 = bs.CircleGeometry(), Fraction(events[0]["r2"])
        else:
            geom, r2 = bs.ContourGeometry(Field(Coeffs.from_json(rec["coefficients"]))), R * R
        subs = overlay_for(events, geom, r2, Fraction(events[0]["eps"]))
        episodes[eid] = {"r2": str(r2), "eps": events[0]["eps"], "submissions": subs}
        log(f"overlay {eid}: {sum(len(v['points']) for v in subs.values())} point records {time.monotonic() - t:.1f}s")
    return {"meta": meta, "episodes": episodes}


def episode_view(events: list, rec: dict | None, labels: dict, kind: str, overlay: dict) -> dict:
    from fractions import Fraction
    from llmexp_benchmarks import scorer as bs
    from .fixtures import witness_points
    start = events[0]
    eps = Fraction(start["eps"])
    subs = [e for e in events if e["type"] == "submission"]
    calls = [e for e in events if e["type"] == "model_call"]
    attempts = []
    for e in subs:
        raw = None if e["code"] is not None else json.dumps({"tool": e["tool_name"], "arguments": e["raw_args"],
                                                             "reason": e["invalid_reason"]}, indent=1)
        attempts.append({"event_id": e["id"], "request_index": e["request_index"], "attempt": e["attempt"],
                         "phase": e["phase"], "status": e["status"], "request_kind": e["request_kind"],
                         "points": e["points"], "loss": e["objective"], "constraints": e["constraints"],
                         "feedback": e["feedback"], "g": e["g"], "q": e["q"],
                         "feasible": e["feasible"] if e["status"] == bs.EVALUATED else None, "used": e["used"],
                         "remaining": e["remaining"], "overlay": overlay.get(e["id"]),
                         "execution": (e.get("execution") or {}).get("status"),
                         "code_html": code_html(e["code"]), "raw_args_text": raw})
    by_call = {}
    for e in subs:
        by_call.setdefault(e["call_id"], []).append(e)
    tr = []
    if calls and calls[0].get("request"):
        for m in calls[0]["request"]["messages"]:
            tr.append({"kind": m["role"], "meta": f"{m['role']} message (first request, event {calls[0]['id']})",
                       "text": m["content"] if isinstance(m["content"], str) else json.dumps(m["content"])})
    for c in calls:
        tr.append({"kind": "assistant", "meta": f"assistant, model call {c['call_index']}, event {c['id']}; scripted fixture text; "
                   f"tokens in {c['usage']['input_tokens']} out {c['usage']['output_tokens']}, max_tokens {c['max_tokens']}",
                   "text": c.get("content") if c.get("content") is not None else "(no text content)"})
        if c.get("reasoning"):
            tr.append({"kind": "reasoning", "meta": f"native reasoning field, model call {c['call_index']}", "text": c["reasoning"]})
        for cid in c.get("tool_call_ids") or []:
            for e in by_call.get(cid, []):
                tr.append({"kind": "tool", "request_index": e["request_index"],
                           "meta": f"tool call {e['tool_name']!s} id {cid}, request {e['request_index']}, event {e['id']}",
                           "text": None if e["code"] is not None else json.dumps(e["raw_args"]), "code_html": code_html(e["code"])})
                tr.append({"kind": "tool", "request_index": e["request_index"], "meta": f"tool response, event {e['id']}",
                           "text": e["feedback"]})
    stop = events[-1] if events[-1]["type"] == "stop" else {"reason": "missing"}
    tr.append({"kind": "system", "meta": f"episode stop, event {stop.get('id')}", "text": f"stop reason: {stop['reason']}"})
    if not any(c.get("reasoning") for c in calls):
        tr.append({"kind": "system", "meta": "native reasoning", "text": "No native reasoning field was emitted (unobserved)."})
    r = rec["radius"][0] / rec["radius"][1] if rec else float(Fraction(start["r2"])) ** 0.5
    return {"id": start["episode_id"], "kind": kind, "n": start["n"], "r": r, "eps": float(eps), "stop": stop, "attempts": attempts,
            "transcript": tr, "certificate": certificate_rows(rec, labels),
            "geometry": {"contour": contour_polyline(rec), "witness": witness_points(rec, all_points=True) if rec else []}}


def build_data(d: Path, overlay: dict) -> dict:
    fixtures = json.loads((d / "private" / "fixtures.json").read_text(encoding="utf-8"))
    eps_out = [episode_view(events, rec, fixtures[events[0]["episode_id"]]["labels"], kind,
                            overlay["episodes"][events[0]["episode_id"]]["submissions"]) for _, events, kind, rec in _episodes(d)]
    return {"title": f"E002 v001 Stage A replay {d.name}", "banner": BANNER, "episodes": eps_out,
            "overlay_meta": {k: v for k, v in overlay["meta"].items() if k != "created_utc"}}
