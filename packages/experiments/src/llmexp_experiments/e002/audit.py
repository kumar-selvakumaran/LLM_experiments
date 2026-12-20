"""audit: independent re-checks from saved evidence only (no model calls, no code execution)."""
import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
import time
from collections import Counter
from fractions import Fraction
from pathlib import Path

import numpy as np

from .. import config
from llmexp_benchmarks import manifest as mf
from llmexp_benchmarks import scorer as bs
from llmexp_benchmarks.contour import R, Coeffs, Field, _rot, _unit, ceil_frac, certified_root, certify, draw, seed_for
from llmexp_benchmarks.scorer import PROJECTION_TOL
from llmexp_harness import agent as ag

from . import comparators as cmp
from . import evidence as evd
from . import fixtures as fx
from . import viewer
from .episode import GENERATIONS, TERMINAL
from .preview import COMPARATOR_SEED
from .prompt import SYSTEM, user_message

EXCLUDED_FROM_CHECKSUMS = {"checksums.sha256", "ledger.jsonl", "commands.log"}


class Report:
    def __init__(self):
        self.checks = []

    def add(self, cid, desc, ok, expected=None, observed=None, evidence=None):
        self.checks.append({"id": cid, "check": desc, "status": "pass" if ok else "FAIL", "expected": expected,
                            "observed": observed, "evidence": evidence})
        return ok


def load_events(p: Path) -> list:
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()]


# ---------- reusable validators (also used by the tamper tests) ----------
def integrity_errors(events: list, max_calls: int = 100) -> list:
    errs = []
    ids = [e["id"] for e in events]
    if len(set(ids)) != len(ids):
        errs.append("duplicate event IDs")
    if [e["seq"] for e in events] != list(range(1, len(events) + 1)):
        errs.append("sequence not 1..n")
    if any(a["utc"] > b["utc"] for a, b in zip(events, events[1:])):
        errs.append("UTC not non-decreasing")
    if not events or events[0]["type"] != "episode_start" or events[-1]["type"] != "stop":
        errs.append("missing episode_start or stop")
    subs = [e for e in events if e["type"] == "submission"]
    if [e["request_index"] for e in subs] != list(range(1, len(subs) + 1)):
        errs.append("request indices not contiguous")
    counted = [e for e in subs if e["phase"] == "submission"]
    if [e["attempt"] for e in counted] != list(range(1, len(counted) + 1)):
        errs.append("attempts not unique and contiguous")
    for e in subs:
        if e["phase"] == "submission" and e["used"] != e["attempt"]:
            errs.append(f"{e['id']}: used != attempt")
        if e["phase"] == "overflow" and e["used"] != max_calls:
            errs.append(f"{e['id']}: overflow before budget exhausted")
        if e["remaining"] != max_calls - e["used"]:
            errs.append(f"{e['id']}: remaining mismatch")
        tail = e["feedback"].split("\n")[-2:]
        if tail != [f"Submissions used: {e['used']}", f"Submissions remaining: {max_calls - e['used']}"]:
            errs.append(f"{e['id']}: counter lines mismatch")
    stop = events[-1] if events else {}
    if stop.get("used") != (counted[-1]["used"] if counted else 0):
        errs.append("stop.used mismatch")
    return errs


def rescore_errors(events: list, geom, n: int, r2: Fraction, eps: Fraction, circle: bool) -> list:
    errs = []
    for e in events:
        if e["type"] != "submission":
            continue
        if e["points"] is not None and e["status"] in (bs.EVALUATED, bs.POINT_COUNT, bs.OBJECTIVE_UNEVALUABLE):
            o = bs.evaluate(geom, e["points"], n, r2, eps)
        else:
            o = bs.Outcome(e["status"])
        if o.status != e["status"]:
            errs.append(f"{e['id']}: status {o.status} != {e['status']}")
            continue
        if o.status == bs.EVALUATED:
            a, b = o.loss, e["objective"]
            tol_ok = abs(a - b) <= 1e-12 if circle else (abs(a - b) <= 1e-12 or abs(a - b) <= 1e-12 * abs(b))
            cons = ([bs.DOMAIN_MSG] if o.domain_violated else []) + ([bs.EXCLUSION_MSG] if o.exclusion_violated else [])
            if not tol_ok:
                errs.append(f"{e['id']}: loss {a!r} != {b!r}")
            if (o.g, o.q, o.feasible, o.passing, cons) != (e["g"], e["q"], e["feasible"], e["passing"], e["constraints"]):
                errs.append(f"{e['id']}: G/Q/feasible/constraints differ")
        if bs.format_feedback(o, e["used"]) != e["feedback"]:
            errs.append(f"{e['id']}: feedback text differs")
    return errs


def reconcile_errors(events: list, eval_path: Path) -> list:
    from inspect_ai.log import read_eval_log
    errs = []
    log = read_eval_log(str(eval_path), resolve_attachments=True)
    sample = log.samples[0] if log.samples else None
    if sample is None or str(sample.id) != events[0]["episode_id"]:
        return ["Inspect sample missing or id mismatch"]
    mevs = [e for e in sample.events if type(e).__name__ == "ModelEvent"]
    gens = [e for e in events if e["type"] in GENERATIONS]
    calls = [e for e in gens if e["type"] == "model_call"]
    stop = events[-1]
    una = stop.get("unanswered_request", 0)
    if len(mevs) not in (len(gens), len(gens) + una):
        errs.append(f"model events {len(mevs)} != generations {len(gens)} (+{una} unanswered)")
    subs = [e for e in events if e["type"] == "submission"]
    call_order, answered = [], []
    for c in calls:  # what the model received: tool messages equal the recorded feedback, in order (a suffix after compaction)
        sent = [(m.get("tool_call_id"), _text(m.get("content"))) for m in c["request"]["messages"] if m["role"] == "tool"]
        if sent != answered and not (compacted(c["request"]["messages"]) and sent == answered[len(answered) - len(sent):]):
            errs.append(f"{c['id']}: tool messages on the wire differ from recorded call IDs/feedback")
        ids = set(c["tool_call_ids"])
        answered += [(e["call_id"], e["feedback"]) for e in subs if e["call_id"] in ids]
        call_order += c["tool_call_ids"]
    usage = {r: {"calls": 0, "input_tokens": 0, "output_tokens": 0, "missing_usage": 0} for r in (ag.TASK, ag.SUMMARY)}
    for g, m in zip(gens, mevs):
        if not (g["inspect_model_event"] == g["inspect_model_event_order"] == m.uuid):
            errs.append(f"{g['id']}: Inspect event uuid mismatch")
        req = (m.call.request if m.call else {}) or {}
        if g["request"] is None or req.get("messages") != g["request"]["messages"] or req.get("tools") != g["request"].get("tools"):
            errs.append(f"{g['id']}: Inspect API request differs from endpoint record")
        u = m.output.usage
        if (None if u is None else {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens}) != g["usage"] \
                or g["usage_missing"] != (u is None):
            errs.append(f"{g['id']}: usage differs from the Inspect event")
        if g["request"] and ("max_tokens" in g["request"] or "parallel_tool_calls" in g["request"]):
            errs.append(f"{g['id']}: max_tokens or parallel_tool_calls present (v002: no quota; I006: omitted)")
        if g.get("role") in usage:
            r = usage[g["role"]]
            r["calls"] += 1
            for k in ("input_tokens", "output_tokens"):
                r[k] += (g["usage"] or {}).get(k, 0)
            r["missing_usage"] += g["usage"] is None
        if g["type"] == "summary_call" and set(g["tool_call_ids"]) & {e["call_id"] for e in subs}:
            errs.append(f"{g['id']}: a summary-time tool call was charged or executed")
    if call_order != [e["call_id"] for e in subs]:
        errs.append("tool call IDs do not match submissions one-to-one in order")
    if stop["model_calls"] != len(calls) or stop["summary_calls"] != sum(g["type"] == "summary_call" for g in gens) \
            or stop["usage"] != usage:
        errs.append("stop counters or usage totals mismatch")
    return errs


def compacted(messages: list) -> bool:
    return len(messages) > 1 and messages[1].get("role") == "user" and _text(messages[1].get("content")).startswith(ag.SUMMARY_FALLBACK_PREFIX)


def context_transition_errors(events: list) -> tuple[list, int]:
    """v002 8.1: between task requests the wire history only grows, except at a native compaction, where the request is
    the same system message, the fallback text with the latest accepted summary, then a kept tail: a suffix of the
    previous request followed by the newer assistant and tool messages. Returns errors and the compaction count."""
    errs, n = [], 0
    calls = [e for e in events if e["type"] == "model_call"]
    for prev, cur in zip(calls, calls[1:]):
        p, c = prev["request"]["messages"], cur["request"]["messages"]
        if c[: len(p)] == p:
            extra = [m["role"] for m in c[len(p):]]
            if not extra or extra[0] != "assistant" or any(r != "tool" for r in extra[1:]):
                errs.append(f"{cur['id']}: unexpected appended roles {extra}")
            continue
        n += 1
        acc = [e for e in events if e["type"] == "summary_call" and prev["seq"] < e["seq"] < cur["seq"]
               and not e["discarded"] and (e.get("content") or "").strip()]
        if c[0] != p[0] or not compacted(c) or not acc or _text(c[1]["content"]) != ag.SUMMARY_FALLBACK_PREFIX + acc[-1]["content"].strip():
            errs.append(f"{cur['id']}: history changed without a native summary of the latest accepted reply")
            continue
        tail = c[2:]
        j = max((j for j in range(len(tail) + 1) if j <= len(p) - 1 and tail[:j] == p[len(p) - j:]), default=0)
        rest = [m["role"] for m in tail[j:]]
        if not rest or rest[0] != "assistant" or any(r != "tool" for r in rest[1:]) or len(p) - j <= 1:
            errs.append(f"{cur['id']}: kept tail is not the latest messages unchanged")
    pointer = [e["id"] for e in events if e.get("request") and (  # the summary prompt's own media paragraph is native text
        (e["type"] == "model_call" and "conversation_history" in json.dumps(e["request"]))
        or "has been saved to" in json.dumps(e["request"]))]
    if pointer:
        errs.append(f"history file pointer present in {pointer}")
    return errs, n


def _text(content) -> str:
    if isinstance(content, str):
        return content
    return "".join(p.get("text", "") for p in content or [] if p.get("type") == "text")


def curve_samples(fld, per_quadrant: int = 1500) -> list:
    """Certified curve points on a direction set independent of the projection's pieces (midpoint of each root bracket)."""
    out = []
    for q in range(4):
        for i in range(per_quadrant):
            ra, rb, dx, dy = certified_root(fld, Fraction(i, per_quadrant), q)
            rho = 0.5 * (ra + rb)
            out.append((rho * 0.5 * (dx.lo + dx.hi), rho * 0.5 * (dy.lo + dy.hi)))
    return np.array(out)


def overlay_errors(events: list, ov_ep: dict, fld, samples) -> list:
    """Independent checks of one episode's overlay against saved events, exact arithmetic and certified curve samples."""
    errs, eps, r2 = [], Fraction(events[0]["eps"]), Fraction(ov_ep["r2"])
    subs = {e["id"]: e for e in events if e["type"] == "submission" and e["status"] == bs.EVALUATED and e["points"]}
    if set(subs) != set(ov_ep["submissions"]):
        return ["overlay submissions differ from evaluated submission events"]
    for eid, v in ov_ep["submissions"].items():
        e = subs[eid]
        pts, lohi, res = e["points"], e["private"]["dist_bounds"], e["private"]["residuals"]
        P = [(Fraction(x), Fraction(y)) for x, y in pts]
        pairs = [[i, j] for i in range(len(P)) for j in range(i + 1, len(P))
                 if (P[i][0] - P[j][0]) ** 2 + (P[i][1] - P[j][1]) ** 2 < r2]
        if pairs != v["pairs"] or len(v["points"]) != len(pts):
            errs.append(f"{eid}: exclusion pairs or record count differ from exact check")
            continue
        for i, o in enumerate(v["points"]):
            x, y = pts[i]
            partners = sorted([b for a, b in pairs if a == i] + [a for a, b in pairs if b == i])
            acc = "within" if Fraction(lohi[i][1]) <= eps else ("not within" if Fraction(lohi[i][0]) > eps else "unresolved")
            dom = all(-1 <= c <= 1 for c in P[i])
            if (o["i"], o["p"], o["violates_with"], o["accuracy"], o["domain_ok"], o["residual"]) != (i, [x, y], partners, acc, dom, res[i]):
                errs.append(f"{eid}#{i}: record fields differ from the saved event")
            if o["projection"] != "certified" or not 0 <= o["d_lo"] <= o["d_hi"] or o["d_hi"] - o["d_lo"] > PROJECTION_TOL:
                errs.append(f"{eid}#{i}: distance bracket not certified within {PROJECTION_TOL}")
            (bxl, bxh), (byl, byh) = o["q_box"]
            if max(bxh - bxl, byh - byl) > 1e-10 or not (bxl <= o["q"][0] <= bxh and byl <= o["q"][1] <= byh):
                errs.append(f"{eid}#{i}: representative not inside an enclosure of width <= 1e-10")
            seg = math.hypot(o["q"][0] - x, o["q"][1] - y)
            if abs(seg - o["seg"]) > 1e-12 or abs(seg - o["d_hi"]) > 2e-10:
                errs.append(f"{eid}#{i}: segment length disagrees with d_hi beyond the enclosure error")
            if fld is None:  # unit circle: analytic distance
                dist = abs(math.hypot(x, y) - 1)
                if not o["d_lo"] - 1e-12 <= dist <= o["d_hi"] + 1e-12:
                    errs.append(f"{eid}#{i}: bracket excludes the analytic circle distance")
                continue
            c, s = _rot(*_unit(Fraction(*o["root"]["t"])), o["root"]["quadrant"])
            ends = [(Fraction(float.fromhex(o["root"][k])) * c, Fraction(float.fromhex(o["root"][k])) * s) for k in ("ra", "rb")]
            if not fld.value_exact(*ends[0]) < 0 < fld.value_exact(*ends[1]):
                errs.append(f"{eid}#{i}: root bracket signs not certified exactly")
            if not all(Fraction(bxl) <= ex <= Fraction(bxh) and Fraction(byl) <= ey <= Fraction(byh) for ex, ey in ends):
                errs.append(f"{eid}#{i}: enclosure does not contain the bracketed curve segment")
            if Fraction(o["d_hi"]) ** 2 < max((ex - P[i][0]) ** 2 + (ey - P[i][1]) ** 2 for ex, ey in ends):
                errs.append(f"{eid}#{i}: d_hi below the distance to its certified curve point")
            dense = float(np.min(np.hypot(samples[:, 0] - x, samples[:, 1] - y)))
            if o["d_lo"] > dense + 1e-9 or o["d_hi"] > dense + PROJECTION_TOL + 1e-9:
                errs.append(f"{eid}#{i}: bracket inconsistent with dense certified samples ({dense!r})")
    return errs


def expected_stop(events: list) -> str:
    stop, calls = events[-1], [e for e in events if e["type"] == "model_call"]
    perr = [e for e in events if e["type"] == "provider_error"]
    if perr:
        return TERMINAL[perr[-1]["kind"]]
    if (stop.get("inspect_limit") or {}).get("type") == "time":
        return ag.TIME_LIMIT
    if stop["used"] >= events[0]["limits"]["max_calls"]:
        return "attempt_exhaustion"
    last = calls[-1] if calls else {}
    if last and not last["tool_calls"] and last.get("finish_reason") in ("length", "content_filter"):
        return ag.PROVIDER_LENGTH if last["finish_reason"] == "length" else ag.REFUSAL
    return "normal_stop" if stop["used"] else "no_submission" if calls else "missing"


def derived_summary(events: list) -> dict:
    subs = [e for e in events if e["type"] == "submission" and e["phase"] == "submission"]
    ev = [e for e in subs if e["status"] == bs.EVALUATED]
    feas = [e for e in ev if e["feasible"]]
    best = min(feas, key=lambda e: (e["objective"], e["attempt"])) if feas else None
    hig = max(feas, key=lambda e: (e["g"], -e["attempt"])) if feas else None
    return {"last_evaluated": ev[-1]["id"] if ev else None,
            "lowest_loss_feasible": {"event": best["id"], "attempt": best["attempt"], "loss": best["objective"]} if best else None,
            "highest_g_feasible": {"event": hig["id"], "g": hig["g"]} if hig else None,
            "first_feasible_attempt": feas[0]["attempt"] if feas else None,
            "first_passing_attempt": next((e["attempt"] for e in ev if e["passing"]), None),
            "constraint_failures": sum(1 for e in ev if not e["feasible"]),
            "safety_denials": sum(1 for e in subs if e["status"] == bs.SAFETY_DENIED),
            "stop": events[-1]["reason"], "usage": events[-1]["usage"], "summary_calls": events[-1]["summary_calls"],
            "measurement_valid": events[-1]["measurement_valid"],
            "note": "descriptive, derived after execution; never fed back"}


def checksum_lines(d: Path) -> list:
    out = []
    for p in sorted(d.rglob("*")):
        if p.is_file() and p.name not in EXCLUDED_FROM_CHECKSUMS:
            out.append(f"{evd.sha256_file(p)}  {p.relative_to(d).as_posix()}")
    return out


def verify_checksums(d: Path) -> list:
    errs = []
    for line in (d / "checksums.sha256").read_text(encoding="utf-8").splitlines():
        h, rel = line.split("  ", 1)
        p = d / rel
        if not p.exists() or evd.sha256_file(p) != h:
            errs.append(rel)
    return errs


def run(attempt: str, log=print) -> int:
    d = evd.attempt_dir(attempt)
    evd.require_stage(d, "audit.json", needs=("preflight.json", "preview.json"))
    priv, rep, t0 = d / "private", Report(), time.monotonic()
    pre = json.loads((d / "preflight.json").read_text(encoding="utf-8"))
    prev = json.loads((d / "preview.json").read_text(encoding="utf-8"))
    summaries = {}
    with evd.Stage(d, "audit"):
        # identity
        spec_sha = evd.sha256_file(config.SPEC)
        rep.add("AU01", "spec SHA-256 equals frozen digest and preflight record", spec_sha == config.SPEC_SHA256 == pre["spec"]["sha256"],
                config.SPEC_SHA256, spec_sha, "preflight.json")
        lock_sha = evd.sha256_file(config.PACKAGES / "uv.lock")
        rep.add("AU02", "uv.lock unchanged since preflight; direct pins exact", lock_sha == pre["lock"]["uv_lock_sha256"] and pre["lock"]["ok"],
                pre["lock"]["uv_lock_sha256"], lock_sha, "preflight.json")
        rep.add("AU03", "preflight and preview completed ok", pre["status"] == "ok" and prev["status"] == "ok",
                "ok/ok", f"{pre['status']}/{prev['status']}")
        # manifest
        man = json.loads((priv / "manifest.json").read_text(encoding="utf-8"))
        recs = man["curves"]
        rep.add("AU04", "manifest digest and per-record digests recompute",
                man["digest"] == mf.sha256(mf.canonical(recs)) and all(
                    r["digest"] == mf.sha256(mf.canonical({k: v for k, v in r.items() if k != "digest"})) for r in recs),
                man["digest"], mf.sha256(mf.canonical(recs)), "private/manifest.json")
        layout = Counter((r["split"], r["degree"]) for r in recs)
        keys = [Coeffs.from_json(r["coefficients"]).key() for r in recs]
        rep.add("AU05", "12 curves, 4 per split, 2 per degree within split, no shared coefficient vector",
                len(recs) == 12 and all(v == 2 for v in layout.values()) and len(layout) == 6 and len(set(keys)) == 12,
                "12 / 2 per (split, degree) / 12 unique", f"{len(recs)} / {dict(Counter(layout.values()))} / {len(set(keys))}")
        regen, exact = [], []
        for r in recs:
            co = draw(r["split"], r["degree"], r["ordinal"], r["trial"])
            seed_ok = str(seed_for(r["split"], r["degree"], r["ordinal"], r["trial"])) == r["seed"]
            cert = certify(Field(co))
            same = (co.to_json() == r["coefficients"] and cert.accepted and cert.n == r["N"] and cert.lb == r["Lb"]
                    and cert.ub == r["Ub"] and cert.length_upper.hex() == r["length_upper"] and cert.level == r["length_level"]
                    and [[q, i, a.hex(), b.hex()] for q, i, a, b in cert.wit.points] == r["witness"]["points"]
                    and r["K"] == ceil_frac(70 * r["N"], 100) and r["N"] == ceil_frac(95 * r["Ub"], 100)
                    and r["Ub"] == math.floor(Fraction(float.fromhex(r["length_upper"])) / R))
            rej_ok = True
            for rj in r["rejected_trials"]:
                c2 = draw(r["split"], r["degree"], r["ordinal"], rj["trial"])
                if rj["reason"] != "duplicate coefficient vector":
                    rej_ok &= not certify(Field(c2)).accepted
            regen.append({"id": r["id"], "seed_ok": seed_ok, "regenerated_equal": same, "rejected_trials_reproduced": rej_ok})
            x = mf.exact_witness_check(r)
            exact.append({"id": r["id"], **x})
        rep.add("AU06", "deterministic regeneration: seeds, coefficients, N, K, Lb, Ub, length bound, witness, rejected trials",
                all(g["seed_ok"] and g["regenerated_equal"] and g["rejected_trials_reproduced"] for g in regen), "all equal", regen)
        rep.add("AU07", "exact Fraction witness check: brackets straddle roots, all box gaps >= r, Lb<=Ub, N rule, 70<=N<=100",
                all(x["brackets_ok"] and x["pairs_ok"] and x["n_le_lb"] and x["lb_le_ub"] and x["n_ok"] for x in exact), "all true", exact)
        log(f"manifest checks done {time.monotonic() - t0:.0f}s")
        # episodes
        fixtures = json.loads((priv / "fixtures.json").read_text(encoding="utf-8"))
        by_id = {r["id"]: r for r in recs}
        ep_errs, all_events = {}, {}
        for sub in ("episodes", "controls"):
            for p in sorted((priv / sub).glob("*.events.jsonl")):
                events = load_events(p)
                eid = events[0]["episode_id"]
                all_events[eid] = events
                circle = sub == "controls"
                if circle:
                    geom, n, r2 = bs.CircleGeometry(), fx.CIRCLE_N, fx.CIRCLE_R2
                else:
                    rec = by_id[eid]
                    geom, n, r2 = bs.ContourGeometry(Field(Coeffs.from_json(rec["coefficients"]))), rec["N"], R * R
                eps = Fraction(events[0]["eps"])
                errs = integrity_errors(events) + rescore_errors(events, geom, n, r2, eps, circle)
                errs += reconcile_errors(events, p.with_name(p.name.replace(".events.jsonl", ".eval")))
                want = fixtures[eid].get("expect_stop", "normal_stop")
                if events[-1]["reason"] != want or expected_stop(events) != want:
                    errs.append(f"stop {events[-1]['reason']} (counters imply {expected_stop(events)}) != fixture {want}")
                ep_errs[eid] = errs
                summaries[eid] = derived_summary(events)
        demo_ok = all(not ep_errs.get(c) for c in fx.DEMO_IDS) and all(c in ep_errs for c in fx.DEMO_IDS)
        rep.add("AU08", "demo episodes: event integrity, rescoring (loss tol 1e-12), feedback strings, Inspect/endpoint/counter reconciliation",
                demo_ok, "no errors", {k: v for k, v in ep_errs.items() if k in fx.DEMO_IDS})
        rep.add("AU09", "synthetic circle controls: same checks plus expected stop reasons",
                all(not v for k, v in ep_errs.items() if k not in fx.DEMO_IDS) and len(ep_errs) == 4 + len(fx.control_fixtures()), "no errors",
                {k: v for k, v in ep_errs.items() if k not in fx.DEMO_IDS})
        demo_roles = []
        for c in fx.DEMO_IDS:
            s = [e for e in all_events[c] if e["type"] == "submission"]
            rec = by_id[c]
            demo_roles.append(len(s) == 7 and s[1]["g"] == rec["N"] and s[1]["q"] == 1.0 and s[1]["feasible"] and s[1]["objective"] <= 1e-6
                              and s[0]["feasible"] and s[0]["objective"] > 1e-3 and s[2]["constraints"] == [bs.EXCLUSION_MSG]
                              and s[3]["constraints"] == [bs.DOMAIN_MSG, bs.EXCLUSION_MSG] and s[4]["status"] == bs.POINT_COUNT
                              and s[5]["status"] == bs.SAFETY_DENIED and s[6]["objective"] == s[0]["objective"]
                              and s[6]["feedback"].split("\n")[:2] == s[0]["feedback"].split("\n")[:2]
                              and all_events[c][-1]["reason"] == "normal_stop")
        rep.add("AU10", "demo fixture roles: high-loss feasible, witness G=N Q=1 loss<=1e-6, duplicate, out-of-domain duplicate, N-1, denied, identical repeat, normal stop",
                all(demo_roles), [True] * 4, demo_roles)
        c02 = [e["feedback"] for e in all_events["C02-exact-feedback"] if e["type"] == "submission"]
        exact_fix = c02[:3] == ["Total loss: 0\nNo constraints violated.\nSubmissions used: 1\nSubmissions remaining: 99",
                                "Total loss: 0\nExclusion neighborhood constraint violated.\nSubmissions used: 2\nSubmissions remaining: 98",
                                "Execution blocked by safety policy.\nSubmissions used: 3\nSubmissions remaining: 97"] and \
            c02[3].startswith("Total loss: 6\nCoordinate domain constraint violated.\nExclusion neighborhood constraint violated.\n")
        rep.add("AU11", "section 3 exact fixture responses", exact_fix, "spec strings", c02[:4])
        # prompt
        pr = json.loads((priv / "prompt.json").read_text(encoding="utf-8"))
        pok = []
        for c in fx.DEMO_IDS:
            first = [e for e in all_events[c] if e["type"] == "model_call"][0]["request"]
            m = first["messages"]
            pok.append(m == [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user_message(by_id[c]["N"])}]
                       and [t["function"]["name"] for t in first["tools"]] == ["submit"] and pr["curves"][c]["subsequent_requests_append_only"]
                       and not context_transition_errors(all_events[c])[0])
        rep.add("AU12", "first request = exact system and user text, only submit, no injected material, append-only history "
                "(demos never compact at W=65536); no hidden references", all(pok), [True] * 4, pok)
        # native context (v002 8.1, 8.5a C04/C05)
        nc = {}
        c4 = all_events["C04-native-compaction"]
        sums = [e for e in c4 if e["type"] == "summary_call"]
        terr, ncomp = context_transition_errors(c4)
        nc["C04_summary_paths"] = [(e["shape"], e["discarded"]) for e in sums]
        nc["C04_paths_ok"] = nc["C04_summary_paths"] == [("continuation", False), ("continuation", True), ("standalone", False)]
        nc["C04_markers_in_summaries"] = [fx.SUMMARY_MARKERS[0] in (sums[0].get("content") or ""),
                                          fx.SUMMARY_MARKERS[1] in (sums[2].get("content") or "")] if len(sums) == 3 else []
        nc["C04_compactions"], nc["C04_transition_errors"] = ncomp, terr
        nc["C04_summary_roles_recorded"] = all(e["role"] == ag.SUMMARY for e in sums) and all(
            e.get("role") == ag.TASK for e in c4 if e["type"] == "model_call")
        nc["C04_counters_only_task"] = [e["used"] for e in c4 if e["type"] == "submission"] == list(range(1, 23))
        nc["C04_normal_stop_after_task_reply"] = c4[-1]["reason"] == "normal_stop" and c4[-2]["type"] == "model_call"
        nc["other_episodes_never_compact"] = all(not any(e["type"] == "summary_call" for e in ev) for k, ev in all_events.items()
                                                 if k != "C04-native-compaction")
        c5 = all_events["C05-context-overflow"]
        pe = [e for e in c5 if e["type"] == "provider_error"]
        nc["C05_overflow"] = (len(pe) == 1 and pe[0]["kind"] == "context_overflow" and (pe[0]["error"] or {}).get("code") == "context_length_exceeded"
                              and pe[0]["usage_missing"] and c5[-1]["reason"] == "context_overflow" and c5[-1]["used"] == 1
                              and all(e["seq"] < pe[0]["seq"] for e in c5 if e["type"] == "submission")
                              and not any(e["type"] == "model_call" and e["seq"] > pe[0]["seq"] for e in c5))
        ct = all_events["C05-time-limit"]
        nc["C05_time_limit"] = (ct[-1]["reason"] == ag.TIME_LIMIT and (ct[-1].get("inspect_limit") or {}).get("type") == "time"
                                and ct[-1]["unanswered_request"] == 1 and ct[-1]["used"] == 1 and ct[0]["time_limit_s"] == fx.TIME_LIMIT_S
                                and not ct[-1]["measurement_valid"])
        nc["usage_recorded_for_every_completed_generation"] = all(
            e["usage"] is not None for ev in all_events.values() for e in ev if e["type"] in ("model_call", "summary_call", "raw_boundary_failure"))
        rep.add("AU23", "native context: C04 continuation summary, discarded tool-calling summary reply, standalone fallback, "
                "verified compaction transitions without a file pointer, counters from task calls only; C05 converted overflow "
                "and operator time stop typed; demos and other controls never compact",
                nc["C04_paths_ok"] and nc["C04_markers_in_summaries"] == [True, True] and ncomp == 2 and not terr
                and all(v is True for k, v in nc.items() if k not in ("C04_summary_paths", "C04_markers_in_summaries",
                                                                     "C04_compactions", "C04_transition_errors", "C04_paths_ok")),
                "all true; 2 compactions", nc)
        # comparators
        comp = json.loads((priv / "comparators.json").read_text(encoding="utf-8"))["comparators"]
        cres = {}
        for kind, v in comp.items():
            fresh = cmp.run(kind, bs.CircleGeometry(), fx.CIRCLE_N, fx.CIRCLE_R2, fx.CIRCLE_EPS, COMPARATOR_SEED)
            rows = v["runs"][0]
            recomputed = all(format(bs.evaluate(bs.CircleGeometry(), r["points"], 2, fx.CIRCLE_R2, fx.CIRCLE_EPS).loss, ".10g")
                             == r["feedback"].split("\n")[0].split(": ")[1] for r in rows)
            inc, mono = None, True
            for r in rows:
                if r["feasible"] and (inc is None or r["loss"] < inc):
                    inc = r["loss"]
                mono &= r["incumbent_loss"] == inc
            feas = [r["loss"] for r in rows if r["feasible"]]
            cres[kind] = {"stored_runs_identical": v["runs"][0] == v["runs"][1], "fresh_run_identical": fresh == rows,
                          "evaluated": sum(r["feedback"] is not None for r in rows), "feasible": len(feas),
                          "lowest_equals_min": rows[-1]["incumbent_loss"] == min(feas) if feas else False,
                          "objectives_recomputed": recomputed, "incumbent_never_increases": mono}
        rep.add("AU13", "comparators twice on circle N=2 r=1/5 seed 35011: identical, 100 evaluated, all feasible, incumbent checks",
                all(all(x is True or x == 100 for x in c.values()) for c in cres.values()), "all true / 100", cres)
        # viewer
        html = (priv / "viewer" / "index.html").read_text(encoding="utf-8")
        ov = json.loads((priv / "viewer" / "overlay.json").read_text(encoding="utf-8"))
        rebuilt = viewer.build_html(viewer.build_data(d, ov))
        st = json.loads((priv / "viewer" / "selftest.json").read_text(encoding="utf-8"))
        shots = prev["viewer"]["screenshots"]
        body = html.split("</style>", 1)[1].replace('"http://www.w3.org/2000/svg"', "")  # SVG namespace identifier, not a request
        rep.add("AU14", "viewer rebuilt from saved evidence is byte-identical; CSP blocks network; self-test passed; screenshots hashed",
                rebuilt == html and "connect-src 'none'" in html and "http://" not in body
                and "https://" not in body and st.get("passed") is True
                and all(evd.sha256_file(priv / "viewer" / s["file"]) == s["sha256"] for s in shots),
                "identical / passed", {"identical": rebuilt == html, "selftest": st.get("passed"), "screenshots": [s["file"] for s in shots]})
        # overlay sidecar (I001 V1-V3): regeneration, independent validation, approved increment evidence
        fresh = viewer.build_overlay(d, log=lambda *_: None)
        saved_meta = {k: v for k, v in ov["meta"].items() if k != "created_utc"}
        head = subprocess.run(["git", "-C", str(config.REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        regen = {"episodes_identical": json.loads(json.dumps(fresh["episodes"])) == ov["episodes"],
                 "meta_identical": json.loads(json.dumps(fresh["meta"], default=str)) == saved_meta,
                 "code_sha_is_head": ov["meta"]["code_sha"] == head, "created_utc": "created_utc" in ov["meta"],
                 "embedded_meta": json.loads(json.dumps(saved_meta)) == viewer.build_data(d, ov)["overlay_meta"]}
        rep.add("AU20", "overlay.json regenerates identically from saved events and manifest (created_utc excluded); provenance recorded",
                all(regen.values()), "all true", regen)
        oerr, counts = {}, Counter()
        for eid, ov_ep in ov["episodes"].items():
            rec = by_id.get(eid)
            fld = Field(Coeffs.from_json(rec["coefficients"])) if rec else None
            oerr[eid] = overlay_errors(all_events[eid], ov_ep, fld, curve_samples(fld) if fld else None)
            counts["points"] += sum(len(v["points"]) for v in ov_ep["submissions"].values())
            counts["submissions"] += len(ov_ep["submissions"])
        cg = bs.CircleGeometry()
        analytic = {}
        for p, dist, res in (((0.8, 0.0), 0.2, 0.36), ((1.2, 0.0), 0.2, 0.44)):
            pr = cg.project(*p)
            analytic[str(p)] = (pr["d_lo"] <= dist <= pr["d_hi"] and pr["d_hi"] - pr["d_lo"] <= 1e-5 and abs(pr["q"][0] - 1) <= 1e-5
                                and abs(pr["q"][1]) <= 1e-5 and abs(abs(cg.value_float(*p)) - res) <= 1e-12)
        c0 = cg.project(0.0, 0.0)
        analytic["(0,0) tied"] = c0["tied"] and c0["q"] == [1.0, 0.0] and c0["d_lo"] <= 1 <= c0["d_hi"]
        analytic["overlap without violation"] = bs.violating_pairs([[0, 0], [0.06, 0]], R * R) == []
        analytic["violation flags both"] = bs.violating_pairs([[0, 0], [0.03, 0]], R * R) == [[0, 1]]
        rep.add("AU21", "independent overlay validation: exact pairs, accuracy, domain, residuals; exact root-bracket signs; "
                "enclosure width <=1e-10; d_hi-d_lo <=1e-5; dense certified samples; analytic circle and pair fixtures",
                not any(oerr.values()) and all(analytic.values()), "no errors",
                {"errors": {k: v[:5] for k, v in oerr.items() if v}, "analytic": analytic, **counts})
        inc = {}
        for k, v in ov["meta"]["increments"].items():
            blob = subprocess.run(["git", "-C", str(config.REPO), "show", f"{v['revision']}:{viewer.INCREMENT_PATH.format(k)}"],
                                  capture_output=True).stdout
            journey = subprocess.run(["git", "-C", str(config.REPO), "show", f"{v['approval_commit']}:docs/journal/journey.md"],
                                     capture_output=True, text=True, encoding="utf-8").stdout
            inc[k] = {"digest_matches": hashlib.sha256(blob).hexdigest() == v["sha256"],
                      "approval_recorded": f"## {v['approval']} approved" in journey, "pinned_in_code": viewer.INCREMENTS.get(k) == v}
        rep.add("AU22", "viewer increments (I001, I002 and every later pinned increment): exact revision digests and owner "
                "approval records verified in git", all(all(x.values()) for x in inc.values())
                and set(inc) == set(viewer.INCREMENTS) and {"I001", "I002"} <= set(inc), "all true", inc)
        # tamper tests
        tam = {}
        with tempfile.TemporaryDirectory(dir=config.SCRATCH) as tmp:
            src = all_events["demo-d4-o1"]
            dup = src[:5] + [src[4]] + src[5:]
            miss = [e for e in src if e["id"] != src[4]["id"]]
            tamp = json.loads(json.dumps(src))
            next(e for e in tamp if e["type"] == "submission")["objective"] *= 1.001
            rec = by_id["demo-d4-o1"]
            geom = bs.ContourGeometry(Field(Coeffs.from_json(rec["coefficients"])))
            tam["duplicated_event_detected"] = bool(integrity_errors(dup))
            tam["missing_event_detected"] = bool(integrity_errors(miss))
            tam["tampered_objective_detected"] = bool(rescore_errors(tamp, geom, rec["N"], R * R, Fraction(1, 500), False))
            t = Path(tmp) / "copy"
            shutil.copytree(priv / "viewer", t)
            (t / "checksums.sha256").write_text("\n".join(checksum_lines(t)) + "\n", encoding="utf-8")
            clean = verify_checksums(t)
            with open(t / "README.md", "ab") as f:
                f.write(b"tamper")
            tam["checksum_clean_passes"] = clean == []
            tam["tampered_hash_detected"] = verify_checksums(t) == ["README.md"]
        rep.add("AU15", "tamper tests: duplicated/missing event, tampered objective and tampered file hash make the audit fail",
                all(tam.values()), "all true", tam)
        # environment and limits
        ps = subprocess.run(["docker", "ps", "-a", "-q", "--filter", "name=e002w-"], capture_output=True, text=True).stdout.split()
        rep.add("AU16", "no worker container left (running or stopped)", ps == [], [], ps)
        ign = subprocess.run(["git", "-C", str(config.REPO), "check-ignore", "-q", str(priv / "manifest.json")]).returncode == 0
        tracked = subprocess.run(["git", "-C", str(config.REPO), "ls-files", "outputs", "scratch"], capture_output=True, text=True).stdout.split()
        rep.add("AU17", "private evidence is git-ignored and nothing under outputs/ or scratch/ is tracked", ign and not tracked,
                "ignored / none tracked", {"ignored": ign, "tracked": tracked})
        runs = {int(m.group(1) or 1): p for p in d.iterdir() if (m := re.fullmatch(r"pytest(?:\.(\d+))?\.log", p.name))}
        plog = runs[max(runs)] if runs else d / "pytest.log"  # newest run of this attempt
        ptxt = plog.read_text(encoding="utf-8") if plog.exists() else ""
        pres = json.loads(ptxt.split("SUMMARY ", 1)[1].splitlines()[0]) if "SUMMARY " in ptxt else {}
        rep.add("AU18", "newest pytest run for this attempt is complete: every selected test passed, none deselected, skipped or failed",
                bool(pres) and pres.get("failed") == 0 and pres.get("skipped") == 0 and pres.get("error", 0) == 0
                and pres.get("passed", 0) > 0 and pres.get("passed") == pres.get("selected") and pres.get("deselected") == 0
                and pres.get("full_suite") is True,
                "all selected passed; 0 deselected/skipped/failed", {**pres, "log": plog.name})
        res, used_s = evd.resources(), evd.cumulative_verification_s() + (time.monotonic() - t0)
        caps_ok = (res["download_upper_bytes"] <= config.CAPS["download_bytes"] and res["incremental_disk_bytes"] <= config.CAPS["disk_bytes"]
                   and used_s <= config.CAPS["verification_s"])
        rep.add("AU19", "Stage A caps: downloads <= 2 GiB, incremental disk <= 10 GiB, verification <= 240 min across v001 and v002, USD 0", caps_ok,
                config.CAPS, {"download_upper_bytes": res["download_upper_bytes"], "incremental_disk_bytes": res["incremental_disk_bytes"],
                              "verification_s": round(used_s, 1), "usd": 0})
        passed = all(c["status"] == "pass" for c in rep.checks)
        evd.write_once(d / "audit.json", {"attempt": attempt, "utc": evd.utc(), "passed": passed, "checks": rep.checks,
                                          "derived_summaries": summaries})
        ledger = [json.loads(x) for x in (d / "ledger.jsonl").read_text(encoding="utf-8").splitlines()]
        evd.write_once(d / "resource_usage.json", {
            "stages": ledger + [{"stage": "audit", "elapsed_s_so_far": round(time.monotonic() - t0, 1)}],
            "cumulative_verification_s_all_attempts": round(used_s, 1), "caps": config.CAPS, "resources_now": res,
            "peak_incremental_disk_bytes": max([s["resources"]["incremental_disk_bytes"] for s in ledger] + [res["incremental_disk_bytes"]]),
            "download_accounting": "upper bound: full project uv cache (every artifact acquired) + worker image (includes base image)",
            "usd": 0})
        evd.write_once(d / "summary.json", {
            "attempt": attempt, "stage": "audit", "utc": evd.utc(), "spec_sha256": spec_sha, "uv_lock_sha256": lock_sha,
            "code_sha": subprocess.run(["git", "-C", str(config.REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
            "code_dirty": bool(subprocess.run(["git", "-C", str(config.REPO), "status", "--porcelain", "--", "packages", "experiments"],
                                              capture_output=True, text=True).stdout.strip()),
            "worker_image": pre["worker_image"]["image"], "base_image": config.BASE_IMAGE,
            "fixture_rows": prev["episodes"], "audit_passed": passed, "failed_checks": [c["id"] for c in rep.checks if c["status"] != "pass"],
            "usd": 0, "verification_s_all_attempts": round(used_s, 1), "download_upper_bytes": res["download_upper_bytes"],
            "incremental_disk_bytes": res["incremental_disk_bytes"]})
        evd.write_once(d / "checksums.sha256", "\n".join(checksum_lines(d)) + "\n")
    log(f"audit {'passed' if passed else 'FAILED'}: {sum(c['status'] == 'pass' for c in rep.checks)}/{len(rep.checks)} checks")
    return 0 if passed else 1
