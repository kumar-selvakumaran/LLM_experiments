"""A06: local replay and viewer, Python side (spec 8.1 viewer, 8.4 view, 8.5 row A06; increments I001 A06-V1..V3, viewer redesign)."""
import html
import http.client
import itertools
import json
import math
import random
import re
import socket
import threading
from fractions import Fraction

import numpy as np
import pytest

from llmexp_benchmarks import scorer as bs
from llmexp_benchmarks.contour import Coeffs, Field, _rot, _unit, ray_root_float
from llmexp_experiments.e002 import fixtures as fx
from llmexp_experiments.e002 import viewer

PAYLOAD = "</script><script>alert(1)</script>"
XML_NAMESPACES = {"http://www.w3.org/2000/svg", "http://www.w3.org/1999/xhtml", "http://www.w3.org/1999/xlink"}


def serve(root, port=0):
    srv = viewer.make_server(root, "127.0.0.1", port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_safe_json_escapes_html_breakers():
    """A06 escaped payload cannot run JS: <, >, & and U+2028/U+2029 are escaped; the JSON still round-trips."""
    obj = {"code": PAYLOAD + " & \u2028\u2029", "k": [1, 2.5, None]}
    s = viewer.safe_json(obj)
    assert not set(s) & {"<", ">", "&", "\u2028", "\u2029"}
    assert json.loads(s) == obj


def test_build_html_csp_and_no_external_urls():
    """A06 no external network requests: CSP meta with default-src/connect-src 'none'; injected payload never
    appears raw; the only http(s) strings outside the CSP are XML namespace identifiers (never fetched)."""
    data = {"title": PAYLOAD, "episodes": [{"id": "x", "transcript": [{"text": PAYLOAD + "\u2028"}]}]}
    html = viewer.build_html(data)
    assert PAYLOAD not in html and "\u2028" not in html
    m = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">', html)
    assert m and "connect-src 'none'" in m.group(1) and "default-src 'none'" in m.group(1)
    assert "http" not in m.group(1)
    raw = html.split('<script type="application/json" id="data">', 1)[1].split("</script>", 1)[0]
    assert json.loads(raw) == data
    rest = html.replace(m.group(0), "")
    assert set(re.findall(r"https?://[^\s\"'<>)`]+", rest)) <= XML_NAMESPACES
    assert not re.search(r"""(src|href)\s*=\s*["']?\s*(https?:)?//""", rest, re.I)
    assert "@import" not in rest and "url(http" not in rest


def test_make_server_port0_serves_and_closes(tmp_path):
    """A06 port 0 dynamic binding: binds a free loopback port, serves a file read-only (POST refused), and the
    listener is closed after shutdown."""
    (tmp_path / "index.html").write_text("<p>ok</p>", encoding="utf-8")
    srv = serve(tmp_path)
    host, port = srv.server_address[:2]
    try:
        assert host == "127.0.0.1" and port > 0
        conn = http.client.HTTPConnection(host, port, timeout=5)
        conn.request("GET", "/index.html")
        resp = conn.getresponse()
        assert resp.status == 200 and resp.read() == b"<p>ok</p>" and resp.getheader("X-Content-Type-Options") == "nosniff"
        conn.request("POST", "/index.html", body=b"x")
        assert conn.getresponse().status == 405
        conn.close()
    finally:
        srv.shutdown()
        srv.server_close()
    assert viewer.port_closed(host, port)


@pytest.mark.parametrize("occupant", ["plain_socket", "viewer_server"])
def test_occupied_port_fails_without_disturbing_occupant(tmp_path, occupant):
    """A06/8.4 occupied-port failure test: a nonzero port already in use (by any service, including another
    viewer) fails clearly with SystemExit and the occupying service keeps listening."""
    if occupant == "plain_socket":
        occ = socket.socket()
        occ.bind(("127.0.0.1", 0))
        occ.listen()
        port, close = occ.getsockname()[1], occ.close
    else:
        srv = serve(tmp_path)
        port = srv.server_address[1]

        def close():
            srv.shutdown()
            srv.server_close()
    try:
        with pytest.raises(SystemExit) as e:
            viewer.make_server(tmp_path, "127.0.0.1", port).server_close()
        assert "untouched" in str(e.value)
        with socket.create_connection(("127.0.0.1", port), timeout=5):
            pass
    finally:
        close()


def test_non_loopback_host_refused(tmp_path):
    """A06/8.1 viewer listens on loopback only: other hosts are refused before binding."""
    for host in ("0.0.0.0", "192.168.1.10", "::"):
        with pytest.raises(SystemExit):
            viewer.make_server(tmp_path, host, 0)


def test_circle_projection_increment_checks():
    """I001 A06-V2 analytic circle: (0.8,0) and (1.2,0) project to (1,0) with d=0.2, bracket width <= 1e-5,
    endpoint error <= 1e-5, |F| 0.36 / 0.44; the tied centre gives the deterministic witness (1,0), d=1."""
    g = bs.CircleGeometry()
    for p, res in (((0.8, 0.0), 0.36), ((1.2, 0.0), 0.44)):
        pr = g.project(*p)
        assert pr["status"] == "certified" and pr["d_lo"] <= 0.2 <= pr["d_hi"] and pr["d_hi"] - pr["d_lo"] <= 1e-5
        assert abs(pr["q"][0] - 1) <= 1e-5 and abs(pr["q"][1]) <= 1e-5
        assert abs(abs(g.value_float(*p)) - res) <= 1e-12
    a, b = g.project(0.0, 0.0), g.project(0.0, 0.0)
    assert a == b and a["q"] == [1.0, 0.0] and a["tied"] and a["d_lo"] <= 1 <= a["d_hi"]


def test_violating_pairs_increment_checks():
    """I001 A06-V3 r=0.04: centres (0,0),(0.06,0) overlap as circles but pass; (0,0),(0.03,0) violate."""
    assert bs.violating_pairs([[0, 0], [0.06, 0]], Fraction(1, 625)) == []
    assert bs.violating_pairs([[0, 0], [0.03, 0]], Fraction(1, 625)) == [[0, 1]]


def test_overlay_records_for_saved_events(controls):
    """I001 A06-V1/V3 overlay from saved events: exactly N projection records per evaluable batch at the recorded
    coordinates, segment length equal to d_hi, violating pairs and domain flags from the certified comparisons."""
    events = controls["C02-exact-feedback"]["events"]
    ov = viewer.overlay_for(events, bs.CircleGeometry(), fx.CIRCLE_R2, fx.CIRCLE_EPS)
    evaluated = [e for e in events if e["type"] == "submission" and e["status"] == bs.EVALUATED]
    assert set(ov) == {e["id"] for e in evaluated} and len(evaluated) == 4
    for e in evaluated:
        recs = ov[e["id"]]["points"]
        assert [r["i"] for r in recs] == [0, 1] and [r["p"] for r in recs] == e["points"]
        assert all(abs(r["seg"] - r["d_hi"]) <= 1e-8 and r["projection"] == "certified" for r in recs)
    good, dup, both = ov[evaluated[0]["id"]], ov[evaluated[1]["id"]], ov[evaluated[2]["id"]]
    assert good["pairs"] == [] and all(r["accuracy"] == "within" and r["d_hi"] <= 1e-5 for r in good["points"])
    assert dup["pairs"] == [[0, 1]] and [r["violates_with"] for r in dup["points"]] == [[1], [0]]
    assert both["pairs"] == [[0, 1]] and not any(r["domain_ok"] for r in both["points"])
    assert all(r["d_lo"] <= 1 <= r["d_hi"] and r["accuracy"] == "not within" for r in both["points"])


def test_contour_projection_certified(manifest):
    """I001 A06-V2 contour projection on a demo curve: 2 witness and 3 random points are certified with
    d_hi-d_lo <= 1e-5, q box width <= 1e-10, |p-q| within 1e-8 of d_hi, and d_lo at most the distance to a
    dense float sample of the curve."""
    rec = next(r for r in manifest["curves"] if r["id"] == "demo-d4-o1")
    fld = Field(Coeffs.from_json(rec["coefficients"]))
    geom = bs.ContourGeometry(fld)
    rng = random.Random(2026)
    pts = fx.witness_points(rec)[:2] + [[rng.uniform(-1, 1), rng.uniform(-1, 1)] for _ in range(3)]
    sample = []
    for q in range(4):
        for i in range(2048):
            c, s = (float(v) for v in _rot(*_unit(Fraction(i, 2048)), q))
            rho = ray_root_float(fld, c, s)
            sample.append((rho * c, rho * s))
    sample = np.array(sample)
    for x, y in pts:
        pr = geom.project(x, y)
        assert pr["status"] == "certified" and pr["d_lo"] <= pr["d_hi"] and pr["d_hi"] - pr["d_lo"] <= 1e-5
        assert max(hi - lo for lo, hi in pr["q_box"]) <= 1e-10 * (1 + 1e-9)
        assert abs(math.hypot(pr["q"][0] - x, pr["q"][1] - y) - pr["d_hi"]) <= 1e-8
        dmin = float(np.min(np.hypot(sample[:, 0] - x, sample[:, 1] - y)))
        assert pr["d_lo"] <= dmin + 1e-12 and pr["d_hi"] <= dmin + 1e-5


def test_assign_minimum_cost_one_to_one():
    """Viewer redesign: the display pairing between consecutive submissions is a minimum total squared-distance
    one-to-one matching (checked against brute force), pairing min(n, m) points; the rest are -1."""
    rng = random.Random(7)
    for _ in range(300):
        a = [[rng.uniform(-1, 1), rng.uniform(-1, 1)] for _ in range(rng.randint(0, 5))]
        b = [[rng.uniform(-1, 1), rng.uniform(-1, 1)] for _ in range(rng.randint(0, 5))]
        r = viewer.assign(a, b)
        got = [i for i in r if i >= 0]
        k = min(len(a), len(b))
        assert len(r) == len(b) and len(got) == k and len(set(got)) == k
        cost = lambda pairs: sum((a[i][0] - b[j][0]) ** 2 + (a[i][1] - b[j][1]) ** 2 for j, i in pairs)
        best = min((cost(zip(js, ia)) for ia in itertools.permutations(range(len(a)), k)
                    for js in itertools.combinations(range(len(b)), k)), default=0)
        assert abs(cost((j, i) for j, i in enumerate(r) if i >= 0) - best) <= 1e-12
    assert viewer.assign([[0, 0]], [[1e200, 0], [0, 1]]) == [-1, 0]  # huge finite coordinates: no overflow crash


def test_code_lines_and_diff_marks():
    """Viewer redesign code panel: highlighted lines are escaped and reproduce the code line by line; changed lines and
    removal positions come from a line diff against the previous submission."""
    code = 'import numpy as np\n# a < b & c\npoints = [[0.5, "x"]]\n\n'
    lines = viewer.code_lines(code)
    assert [html.unescape(re.sub(r"<[^>]+>", "", x)) for x in lines] == code.rstrip("\n").split("\n")
    assert "<span" in lines[0] and "&lt;" in lines[1] and "<b" not in lines[1]
    assert viewer.diff_marks(None, "a") == {"changed": [], "removed_before": [], "first": True}
    assert viewer.diff_marks("a\nb\nc", "a\nB\nc\nd") == {"changed": [1, 3], "removed_before": [], "first": False}
    assert viewer.diff_marks("a\nb\nc", "a\nc") == {"changed": [], "removed_before": [1], "first": False}


def test_episode_view_follows_the_trajectory(controls):
    """Viewer redesign data: one step per model call (plus an end step when the last model call made tool calls); every
    submission appears once, in order; clouds hold the exact submitted coordinates; outcomes follow the scorer status;
    rule flags match the overlay; no experiment details (seeds, certificates) are embedded."""
    for cid in ("C02-exact-feedback", "C03-budget-overflow"):
        events = controls[cid]["events"]
        ov = viewer.overlay_for(events, bs.CircleGeometry(), fx.CIRCLE_R2, fx.CIRCLE_EPS)
        v = viewer.episode_view(events, "control", [[[1.0, 0.0], [0.0, 1.0]]], ov)
        calls = [e for e in events if e["type"] == "model_call"]
        subs = [e for e in events if e["type"] == "submission"]
        steps = v["steps"]
        assert len(steps) == len(calls) + (1 if steps[len(calls) - 1]["calls"] else 0)  # a final reply without a tool call is the end step
        assert [s["text"] for s in steps[:len(calls)]] == [c.get("content") or "" for c in calls]
        flat = [c for s in steps for c in s["calls"]]
        assert len(flat) == len(subs) and [c["feedback"] for c in flat] == [e["feedback"] or "" for e in subs]
        assert steps[-1]["end"] == viewer.STOP_WORDS[events[-1]["reason"]]
        with_pts = [e for e in subs if e["points"]]
        assert [c["p"] for c in v["clouds"]] == [[[float(x), float(y)] for x, y in e["points"]] for e in with_pts]
        assert [c["cloud"] for c in flat if c["cloud"] is not None] == list(range(len(with_pts)))
        for c, e in zip(flat, subs):
            assert (c["outcome"] == "rule") == (e["status"] == bs.EVALUATED and not e["feasible"] and e["phase"] != "overflow")
            assert (c["outcome"] == "none") == (e["status"] != bs.EVALUATED or e["phase"] == "overflow")
            assert ("loss" in c) == (e["status"] == bs.EVALUATED)
            if c["cloud"] is not None and e["id"] in ov:
                want = [(0 if r["domain_ok"] else 1) | (2 if r["violates_with"] else 0) for r in ov[e["id"]]["points"]]
                assert v["clouds"][c["cloud"]]["f"] == want
        assert len(v["match"]) == len(v["clouds"]) and all(len(m) == len(c["p"]) for m, c in zip(v["match"], v["clouds"]))
        blob = json.dumps(v).lower()
        assert "seed" not in blob and "certificate" not in blob


def test_episode_view_framework_summary_and_provider_steps(controls):
    """v002 viewer: each native summary call is one "Framework summary" step with its exact text and how it was asked,
    with no submission, score or new point cloud; the discarded reply says nothing ran or counted; the run still ends
    on the task reply. A provider rejection is its own step without model text; the time stop ends the run typed."""
    unit = [[[1.0, 0.0], [0.0, 1.0]]]
    events = controls["C04-native-compaction"]["events"]
    v = viewer.episode_view(events, "control", unit, viewer.overlay_for(events, bs.CircleGeometry(), fx.CIRCLE_R2, fx.CIRCLE_EPS))
    sums = [e for e in events if e["type"] == "summary_call"]
    ss = [s for s in v["steps"] if s.get("summary")]
    assert [s["text"] for s in ss] == [e["content"] for e in sums] and all(not s["calls"] and not s["reasoning"] for s in ss)
    assert [s["summary"]["discarded"] for s in ss] == [False, True, False]
    assert "continuation" in ss[0]["note"] and "discarded" in ss[1]["note"] and "standalone" in ss[2]["note"]
    for s in ss:
        k = v["steps"].index(s)
        assert s["cloud"] == v["steps"][k - 1]["cloud"] and s["end"] is None
    assert v["steps"][-1]["end"] == viewer.STOP_WORDS["normal_stop"] and len(v["clouds"]) == 22
    for cid, reason in (("C05-context-overflow", "context_overflow"), ("C05-time-limit", "operator_time_limit")):
        ev = controls[cid]["events"]
        vv = viewer.episode_view(ev, "control", unit, viewer.overlay_for(ev, bs.CircleGeometry(), fx.CIRCLE_R2, fx.CIRCLE_EPS))
        assert vv["steps"][-1]["end"] == viewer.STOP_WORDS[reason] and vv["steps"][-1]["text"] == ""
    last = viewer.episode_view(controls["C05-context-overflow"]["events"], "control", unit, {})["steps"][-1]
    assert "context_length_exceeded" in last["note"] and not last["calls"]
