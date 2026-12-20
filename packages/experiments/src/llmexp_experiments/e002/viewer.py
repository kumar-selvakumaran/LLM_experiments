"""Self-contained local replay viewer (built from saved evidence) and a read-only loopback server."""
import base64
import difflib
import hashlib
import html
import http.server
import ipaddress
import json
import math
import signal
import socket
import subprocess
import threading
from pathlib import Path

import numpy as np
from pygments.lexers import PythonLexer
from pygments.token import Token
from scipy.optimize import linear_sum_assignment

from . import evidence as evd

ASSETS = Path(__file__).parent / "viewer_assets"


def safe_json(obj) -> str:
    s = json.dumps(obj, sort_keys=True, allow_nan=False, default=str)
    for a, b in (("&", "\\u0026"), ("<", "\\u003c"), (">", "\\u003e"), ("\u2028", "\\u2028"), ("\u2029", "\\u2029")):
        s = s.replace(a, b)
    return s


def build_html(data: dict) -> str:
    js = (ASSETS / "viewer.js").read_text(encoding="utf-8")
    css = (ASSETS / "viewer.css").read_text(encoding="utf-8")
    body = (ASSETS / "viewer.html").read_text(encoding="utf-8")
    js_hash = base64.b64encode(hashlib.sha256(js.encode("utf-8")).digest()).decode()
    csp = (f"default-src 'none'; script-src 'sha256-{js_hash}'; style-src 'unsafe-inline'; img-src data:; "
           "connect-src 'none'; font-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'")
    return ("<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            f"<meta http-equiv=\"Content-Security-Policy\" content=\"{csp}\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            "<title>E002 replay</title>"
            f"<style>{css}</style></head><body>{body}"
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


def contour_polyline(rec: dict | None, per_quadrant: int = 512) -> list:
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


INCREMENTS = {"I001": {"revision": "329344ccd2c862bddf8da2402dc3746096f79370",
                        "sha256": "08d05ccf278ac3b07e41b9bfa84764e3fc57b6184a71fb4aa8e3a3afd01b5812",
                        "approval": "E002-I001-A06", "approval_commit": "52bb255d5d9fb6081b3fe448eae46349f38bbf43"},
              "I002": {"revision": "cce6598c92d467d819eaad147474255c5e01bd4f",
                        "sha256": "5d80ed11e79d3d33407e3290664cb69211317b2de97d6e6901beac8f8ca97950",
                        "approval": "E002-I002-A06", "approval_commit": "08d46f488916f104dc168b6f4a31f70cfb514880"},
              "I004": {"revision": "1abfb9de62e24cc1b2ae4dccb4172e59e11cb448",
                        "sha256": "9bb2e9799f1b88c660b949595bc2f8d7d2017c7ab1ec9d8845cb853286e6231c",
                        "approval": "E002-I004-A06", "approval_commit": "2c1b78bafe3619468a21ffa390d4b32e17a696a4"},
              "I005": {"revision": "4bc2121a6bcccde0eb1662572501f5ea272785f1",
                        "sha256": "40a4eadba79d286e5e2f16d377f1ecc01b81f97dfcc20f63363b4879a3893367",
                        "approval": "E002-I005-A05", "approval_commit": "2c1b78bafe3619468a21ffa390d4b32e17a696a4"},
              "I006": {"revision": "4e02ef38ea88d3ac9a1f93c95fb405da17bc84ed",
                        "sha256": "2dbe583ce86ba060fcdc7ae1c67dd4bd2f14826d6708af914d737ef9d26c9350",
                        "approval": "E002-I006-A05-A08", "approval_commit": "f71a2e8ee727ddd074717514be08c1b85ad32bfe"}}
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


def assign(a: list, b: list) -> list:
    """Minimum total squared-distance matching (scipy linear_sum_assignment, rectangular allowed): for each point of
    b, its partner index in a, or -1. Viewer-only display correspondence; the scorer never uses it."""
    if not a or not b:
        return [-1] * len(b)
    with np.errstate(over="ignore"):  # huge finite coordinates overflow to inf; keep the matrix feasible
        cost = np.nan_to_num(((np.asarray(b, float)[:, None, :] - np.asarray(a, float)[None, :, :]) ** 2).sum(axis=2),
                             posinf=1e300)
    res = [-1] * len(b)
    for j, i in zip(*linear_sum_assignment(cost)):
        res[int(j)] = int(i)
    return res


TOKEN_CLASSES = [(Token.Comment, "c"), (Token.Literal.String, "s"), (Token.Literal.Number, "n"), (Token.Keyword, "k"),
                 (Token.Name.Builtin, "b"), (Token.Name.Function, "f"), (Token.Operator.Word, "k"), (Token.Operator, "o")]


def code_lines(code: str) -> list:
    """Per-line highlighted, HTML-escaped code (spans never cross lines; trailing blank lines dropped)."""
    lines, cur = [], []
    for tok, val in PythonLexer().get_tokens(code):
        cls = next((c for t, c in TOKEN_CLASSES if tok in t), None)
        for k, piece in enumerate(val.split("\n")):
            if k:
                lines.append("".join(cur))
                cur = []
            if piece:
                e = html.escape(piece)
                cur.append(f'<span class="t{cls}">{e}</span>' if cls else e)
    if cur:
        lines.append("".join(cur))
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def diff_marks(prev: str | None, code: str) -> dict:
    """Lines of `code` new or changed versus the previous submitted code, and positions where lines were removed."""
    if prev is None:
        return {"changed": [], "removed_before": [], "first": True}
    a, b = prev.rstrip("\n").split("\n"), code.rstrip("\n").split("\n")
    changed, removed = [], []
    for tag, _, _, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag in ("replace", "insert"):
            changed += list(range(j1, j2))
        if tag == "delete":
            removed.append(j1)
    return {"changed": changed, "removed_before": removed, "first": False}


STOP_WORDS = {"normal_stop": "Finished on its own", "no_submission": "Stopped without submitting",
              "attempt_exhaustion": "Ran out of submissions", "context_overflow": "Stopped: input too long for the provider",
              "provider_length": "Reply cut off at the provider's length limit", "refusal": "Stopped: the provider refused",
              "provider_error": "Stopped by a provider error", "operator_time_limit": "Stopped by the operator time limit",
              "infrastructure_failure": "Stopped by an infrastructure error"}
SUMMARY_PATHS = {"continuation": "asked as a continuation of the task request (same tools)",
                 "standalone": "asked with the framework's standalone summary prompt (no tools)"}
NO_RESULT = {"invalid_submission": "Invalid tool call", "point_count": "Wrong number of points",
             "objective_unevaluable": "Points could not be scored", "execution_failed": "Code crashed",
             "safety_denied": "Blocked by safety policy", "budget_exhausted": "No submissions left"}


def label(eid: str, kind: str) -> str:
    parts = eid.split("-")
    if kind == "demo" and len(parts) == 3:
        return f"Demo · degree {parts[1][1:]} · curve {parts[2][1:]}"
    return "Control · " + eid.split("-", 1)[-1].replace("-", " ")


def episode_view(events: list, kind: str, contour: list, overlay: dict) -> dict:
    """One step per model call (its reasoning, text and tool calls, each with outcome, feedback, code and point cloud),
    plus a final step when the run ends without a tool call. Point coordinates are the submitted values, unrounded."""
    clouds, match, steps = [], [], []
    last_loss = best = prev_code = None
    for e in events:
        if e["type"] == "model_call":
            steps.append({"text": e.get("content") or "", "reasoning": e.get("reasoning") or "", "calls": [], "end": None})
        elif e["type"] == "summary_call":  # framework-initiated: never a submission, no score, no point cloud
            how = SUMMARY_PATHS.get(e.get("shape"), "asked by the framework")
            note = (f"Framework summary, {how}. The reply called a tool, so the framework discarded it; nothing ran or counted."
                    if e.get("discarded") else f"Framework summary, {how}. Not a submission.")
            steps.append({"text": e.get("content") or "", "reasoning": e.get("reasoning") or "", "calls": [], "end": None,
                          "summary": {"discarded": bool(e.get("discarded"))}, "note": note})
        elif e["type"] == "provider_error":  # provider text is kept out of the model's words
            code = ((e.get("error") or {}).get("code") or e.get("kind") or "error")
            steps.append({"text": "", "reasoning": "", "calls": [], "end": None,
                          "note": f"The provider rejected the request ({code}); nothing was generated."})
        elif e["type"] == "submission":
            if not steps:
                steps.append({"text": "", "reasoning": "", "calls": [], "end": None})
            st, loss = e["status"], e.get("objective")
            c = {"feedback": e.get("feedback") or "", "cloud": None}
            if st == "evaluated" and isinstance(loss, (int, float)) and math.isfinite(loss):
                c["loss"] = loss
            if e.get("phase") == "overflow":
                c["outcome"], c["why"] = "none", NO_RESULT["budget_exhausted"]
            elif st == "evaluated":
                if not e.get("feasible"):
                    rules = [w for w, m in (("outside the square", "Coordinate domain"), ("too close together", "Exclusion"))
                             if any(m in x for x in (e.get("constraints") or []))]
                    c["outcome"], c["why"] = "rule", "Broke a rule: " + " and ".join(rules or ["constraint"])
                elif last_loss is None:
                    c["outcome"], c["why"] = "first", "First scored result"
                elif loss < last_loss * (1 - 1e-9):
                    c["outcome"], c["why"] = "better", "Lower loss than the previous result"
                elif loss > last_loss * (1 + 1e-9):
                    c["outcome"], c["why"] = "worse", "Higher loss than the previous result"
                else:
                    c["outcome"], c["why"] = "same", "Same loss as the previous result"
                if e.get("feasible") and loss is not None:
                    c["best"] = best is None or loss < best * (1 - 1e-9)
                    best = loss if c["best"] else best
                    last_loss = loss
            else:
                c["outcome"], c["why"] = "none", NO_RESULT.get(st, st.replace("_", " "))
            code = e.get("code")
            if code is not None:
                c["code"], c["diff"], prev_code = code_lines(code), diff_marks(prev_code, code), code
            pts = e.get("points")
            if pts and all(math.isfinite(float(x)) and math.isfinite(float(y)) for x, y in pts):
                pp = [[float(x), float(y)] for x, y in pts]
                flags = [0] * len(pp)
                for rec in (overlay or {}).get(e["id"], {}).get("points", []):
                    flags[rec["i"]] = (0 if rec["domain_ok"] else 1) | (2 if rec["violates_with"] else 0)
                match.append(assign(clouds[-1]["p"], pp) if clouds else [-1] * len(pp))
                clouds.append({"p": pp, "f": flags})
                c["cloud"] = len(clouds) - 1
            steps[-1]["calls"].append(c)
        elif e["type"] == "stop":
            reason = e.get("reason") or ""
            if steps and not steps[-1]["calls"] and not steps[-1].get("summary"):
                steps[-1]["end"] = STOP_WORDS.get(reason, reason)
            else:
                steps.append({"text": "", "reasoning": "", "calls": [], "end": STOP_WORDS.get(reason, reason)})
    cur = -1
    for s in steps:
        for c in s["calls"]:
            if c["cloud"] is not None:
                cur = c["cloud"]
        s["cloud"] = cur
    eid = events[0]["episode_id"]
    return {"id": eid, "kind": kind, "label": label(eid, kind), "clouds": clouds, "match": match, "steps": steps,
            "contour": [[[round(x, 4), round(y, 4)] for x, y in line] for line in contour]}


def build_data(d: Path, overlay: dict) -> dict:
    eps = [episode_view(events, kind, contour_polyline(rec), overlay["episodes"][events[0]["episode_id"]]["submissions"])
           for _, events, kind, rec in _episodes(d)]
    return {"title": f"E002 v002 Stage A replay {d.name}", "scripted": True,  # Stage A replays trusted scripted fixtures only
            "episodes": eps, "overlay_meta": {k: v for k, v in overlay["meta"].items() if k != "created_utc"}}
