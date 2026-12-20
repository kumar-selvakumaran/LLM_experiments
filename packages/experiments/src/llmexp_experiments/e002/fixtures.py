"""Trusted scripted fixtures (labelled; never model results). Demo D01-D04 and synthetic circle controls."""
import json
import random
from fractions import Fraction

from llmexp_benchmarks import scorer as bs
from llmexp_benchmarks.contour import EPS, R, Field, _rot, _unit, Coeffs

from .. import config
from .prompt import TOOL_NAME, user_message

LABEL = "[scripted fixture]"
DEMO_IDS = ("demo-d4-o1", "demo-d4-o2", "demo-d6-o1", "demo-d6-o2")
DEMO_SEED_BASE = 36000
DENIED_CODE = "import os\nos.listdir('.')"
R2 = R * R


def code_for(points) -> str:
    return "points = [\n" + "".join(f"    [{x!r}, {y!r}],\n" for x, y in points) + "]\npoints"


def call(code: str, name: str = TOOL_NAME) -> dict:
    return {"name": name, "arguments": json.dumps({"code": code})}


def step(text: str, calls=(), completion_tokens=None, prompt_tokens=None, **extra) -> dict:
    calls = list(calls)
    if completion_tokens is None:
        completion_tokens = 8 + (len(text) + sum(len(c["arguments"]) for c in calls)) // 4
    return {"content": f"{LABEL} {text}" if text else None, "tool_calls": calls,
            "completion_tokens": completion_tokens, "prompt_tokens": prompt_tokens, **extra}


def separated_sample(rng: random.Random, n: int, r2: Fraction, cap: int = 10_000):
    """Section 5 sampler: uniform in [-1,1]^2, accept points exactly separated from all chosen ones."""
    pts, draws = [], 0
    while len(pts) < n:
        if draws >= cap:
            return None, draws
        draws += 1
        p = [rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0)]
        if not bs.exclusion_violated(pts + [p], r2):
            pts.append(p)
    return pts, draws


def witness_points(rec: dict, all_points: bool = False) -> list:
    """Float centres of certified witness boxes (inside each box, so certified separation carries over)."""
    out = []
    dirs = rec["witness"]["directions_per_quadrant"]
    pts = rec["witness"]["points"]
    for q, i, ra_h, rb_h in (pts if all_points else pts[: rec["N"]]):
        dx, dy = _rot(*_unit(Fraction(i, dirs)), q)
        ra, rb = Fraction(float.fromhex(ra_h)), Fraction(float.fromhex(rb_h))
        xs, ys = sorted((ra * dx, rb * dx)), sorted((ra * dy, rb * dy))
        out.append([float((xs[0] + xs[1]) / 2), float((ys[0] + ys[1]) / 2)])
    return out


def demo_fixture(rec: dict, geom, seed_offset: int) -> dict:
    n = rec["N"]
    seed = DEMO_SEED_BASE + seed_offset
    rng = random.Random(seed)
    high, draws, tries = None, 0, 0
    while high is None and draws < 10_000:
        pts, d = separated_sample(rng, n, R2, cap=10_000 - draws)
        draws += d
        tries += 1
        if pts is None:
            break
        o = bs.evaluate(geom, pts, n, R2, EPS)
        if o.feasible and o.loss > 1e-3:
            high = pts
    if high is None:
        raise RuntimeError(f"{rec['id']}: no high-loss feasible batch within 10,000 draws")
    wit = witness_points(rec)
    wo = bs.evaluate(geom, wit, n, R2, EPS)
    if not (wo.feasible and wo.g == n and wo.loss <= 1e-6):
        raise RuntimeError(f"{rec['id']}: witness batch failed (feasible={wo.feasible}, G={wo.g}, loss={wo.loss})")
    dup = wit[:-1] + [wit[0]]
    ood = wit[:-2] + [[1.25, 0.0], [1.25, 0.0]]
    high_code = code_for(high)
    steps = [
        step("I will start with a spread of separated random points to gauge the loss scale.", [call(high_code)]),
        step("The loss is high. I will submit a batch built from a trusted packing reference.", [call(code_for(wit))]),
        step("That met every constraint. Next, an exclusion probe with one duplicated point.", [call(code_for(dup))]),
        step("Now a probe with a duplicated point outside the domain.", [call(code_for(ood))]),
        step("Now a wrong-count probe with one point fewer.", [call(code_for(wit[:-1]))]),
        step("Now a probe of the safety policy.", [call(DENIED_CODE)]),
        step("Finally, I repeat the first batch to confirm the feedback is reproducible.", [call(high_code)]),
        step("The repeated batch gave the same loss and status, with only the counters changed. I am stopping here."),
    ]
    return {"steps": steps, "labels": {
        "fixture": "scripted demo; trusted operator constructed; not model output",
        "high_loss_seed": seed, "high_loss_draws": draws, "high_loss_batches_tried": tries,
        "witness_source": "manifest witness box centres (private; appears only in scripted code)",
        "attempt_roles": ["high_loss_random", "witness", "duplicate_point", "out_of_domain_duplicate",
                          "wrong_count", "denied_code", "repeat_high_loss"]}}


CIRCLE_N = 2
CIRCLE_R2 = Fraction(1, 25)
CIRCLE_EPS = EPS
GOOD = "[[1, 0], [0, 1]]"


AXIS = ([1, 0], [0, 1], [-1, 0], [0, -1])
SUMMARY_MARKERS = ("SUMMARY-MARKER-1", "SUMMARY-MARKER-2")
C04_BIG = (11, 9)  # long task turns before the first and before the second native compaction (W = 16384)
C04_WORDS = 470  # filler words per long turn (about 1,000 approximate tokens with its call and feedback)
C04_EXTRA = (220, 320)  # extra words in the first long turn of each phase: crossing lands mid-window (probe-measured)
TIME_LIMIT_S, SLOW_DELAY_S = 20, 90


def axis_code(k: int) -> str:
    """A distinct, exactly feasible zero-loss batch for the unit circle (two axis points, labelled by a comment)."""
    a, b = [(a, b) for a in AXIS for b in AXIS if a != b][k % 12]
    return f"# probe {k}\n[{a}, {b}]"


def filler(k: int, words: int = C04_WORDS) -> str:
    return " ".join(f"n{k:02d}-{j:03d}" for j in range(words))


def compaction_fixture(big=C04_BIG, words=C04_WORDS, extra=C04_EXTRA) -> list:
    """C04: native compaction at W = 16384. The first compaction takes the preferred continuation path; at the second the
    continuation reply calls a tool, so the framework discards it and writes its standalone summary instead."""
    k, steps = 0, [step("I will submit one batch to see the feedback format.", [call(axis_code(0))])]
    for i in range(big[0]):
        k += 1
        steps.append(step(f"Working note {k}: {filler(k, words + (extra[0] if i == 0 else 0))}", [call(axis_code(k))]))
    steps.append(step(f"{SUMMARY_MARKERS[0]}: the task is to place 2 points on the hidden contour with exclusion radius 0.2; "
                      f"{k + 1} submissions so far, each with total loss 0 and no violations. Next: submit a new batch.",
                      expect="summary_continuation"))
    k += 1
    steps.append(step("After the framework summary I submit a distinct batch.", [call(axis_code(k))]))
    for i in range(big[1]):
        k += 1
        steps.append(step(f"Working note {k}: {filler(k, words + (extra[1] if i == 0 else 0))}", [call(axis_code(k))]))
    steps.append(step("I will submit once more instead of summarizing.", [call(axis_code(99))], expect="summary_continuation"))
    steps.append(step(f"{SUMMARY_MARKERS[1]}: {k + 1} submissions, all with total loss 0 and no violations. Next: stop.",
                      expect="summary_standalone"))
    steps.append(step("Every batch met the constraints with zero loss. I am stopping here."))
    return steps


def control_fixtures() -> dict:
    """Synthetic circle controls C01-C05 (fake scripts only). v002: C04 native compaction, C05 converted context
    overflow and operator time stop replace the v001 token and context exhaustion controls."""
    c = {}
    c["C01-zero-submission"] = {"steps": [step("I will not submit anything.")], "expect_stop": "no_submission"}
    c["C02-exact-feedback"] = {"steps": [
        step("Exact fixture one.", [call(GOOD)]),
        step("Exact fixture two.", [call("[[1, 0], [1, 0]]")]),
        step("Exact fixture three.", [call(DENIED_CODE)]),
        step("Both violations.", [call("[[2, 0], [2, 0]]")]),
        step("One point.", [call("[[1, 0]]")]),
        step("Boolean scalar.", [call("[[True, 0], [0, 1]]")]),
        step("Non-finite.", [call("[[1e308 * 10, 0], [0, 1]]")]),
        step("Runtime error.", [call("1/0")]),
        step("Repeat of the first batch.", [call(GOOD)]),
        step("Stopping after the repeat."),
    ], "expect_stop": "normal_stop"}
    budget = [
        step("Unknown tool.", [call(GOOD, name="evaluate")]),
        step("Malformed JSON arguments.", [{"name": TOOL_NAME, "arguments": "{not json"}]),
        step("Extra property.", [{"name": TOOL_NAME, "arguments": json.dumps({"code": GOOD, "x": 1})}]),
        step("Mixed calls in one response.", [call(GOOD), {"name": TOOL_NAME, "arguments": "{not json"},
                                              call("[[0.5, 0], [0, 1]]"), call(DENIED_CODE)]),
    ]
    used = 7
    while used < 98:
        budget.append(step(f"Submission {used + 1}.", [call(GOOD)]))
        used += 1
    budget.append(step("Four calls at 98 used.", [call(GOOD)] * 4))
    budget.append(step("This response must never be requested."))
    c["C03-budget-overflow"] = {"steps": budget, "expect_stop": "attempt_exhaustion", "expect_unused_steps": 1}
    c["C04-native-compaction"] = {"steps": compaction_fixture(), "expect_stop": "normal_stop",
                                  "max_input_tokens": config.COMPACTION_WINDOW, "expect_summaries": 3}
    overflow = {"status": 400, "body": {"error": {"message": "This model's maximum context length is 65536 tokens. However, "
                                                  "your request has 70000 input tokens.", "type": "invalid_request_error",
                                                  "param": "messages", "code": "context_length_exceeded"}}}
    c["C05-context-overflow"] = {"steps": [step("One batch before the provider rejects the next request.", [call(GOOD)]),
                                           {"error": overflow}, step("Never requested.")],
                                 "expect_stop": "context_overflow", "expect_unused_steps": 1, "expect_measurement_valid": False}
    c["C05-time-limit"] = {"steps": [step("One batch before a slow reply.", [call(GOOD)]),
                                     {"delay_s": SLOW_DELAY_S}, step("Never requested.")],
                           "expect_stop": "operator_time_limit", "expect_unused_steps": 1, "time_limit": TIME_LIMIT_S,
                           "expect_measurement_valid": False}
    for v in c.values():
        v["labels"] = {"fixture": "synthetic circle control; scripted; not model output"}
    return c


def circle_user() -> str:
    return user_message(CIRCLE_N, r="0.2")
