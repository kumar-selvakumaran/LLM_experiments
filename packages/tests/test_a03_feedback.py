"""A03: exact feedback and objective (spec 3, 5, 8.2 status precedence, 8.5 row A03)."""
import math
from fractions import Fraction

from llmexp_benchmarks import scorer as bs
from llmexp_experiments.e002 import episode
from llmexp_harness import agent

CIRCLE = bs.CircleGeometry()
R2, EPS = Fraction(1, 25), Fraction(1, 500)
GOOD = [[1, 0], [0, 1]]


def ev(points, n=2, r2=R2):
    return bs.evaluate(CIRCLE, points, n, r2, EPS)


def test_dyadic_radius_boundary():
    """A03 exact dyadic test: x=float(1/25) is above r (accepted), math.nextafter(x, 0.0) is below (violated),
    compared via Fraction.from_float(x)**2 against r^2=1/625."""
    x = float(Fraction(1, 25))
    below = math.nextafter(x, 0.0)
    r2 = Fraction(1, 625)
    assert Fraction.from_float(x) ** 2 > r2 > Fraction.from_float(below) ** 2
    assert not bs.exclusion_violated([(0.0, 0.0), (x, 0.0)], r2)
    assert bs.exclusion_violated([(0.0, 0.0), (below, 0.0)], r2)
    assert bs.exclusion_violated([(0.0, 0.0), (0.0, below)], r2)
    assert ev([[0.0, 0.0], [x, 0.0]], r2=r2).exclusion_violated is False
    assert ev([[0.0, 0.0], [below, 0.0]], r2=r2).exclusion_violated is True


def test_half_radius_equality():
    """A03 test-only r=1/2: (0,0),(0.5,0) equality accepted; nextafter below violated, nextafter above accepted."""
    r2 = Fraction(1, 4)
    assert not bs.exclusion_violated([(0, 0), (0.5, 0)], r2)
    assert not bs.exclusion_violated([(0.0, 0.0), (0.0, -0.5)], r2)
    assert bs.exclusion_violated([(0, 0), (math.nextafter(0.5, 0.0), 0)], r2)
    assert not bs.exclusion_violated([(0, 0), (math.nextafter(0.5, 1.0), 0)], r2)


def test_domain_edges():
    """A03 domain edges: coordinates exactly +-1 accepted; nextafter outside either edge violates the domain while
    the objective is still reported."""
    for pts in ([[-1, -1], [1, 1]], [[-1.0, 1.0], [1.0, -1.0]]):
        o = ev(pts)
        assert o.status == bs.EVALUATED and o.domain_violated is False
    for bad in (math.nextafter(1.0, 2.0), math.nextafter(-1.0, -2.0)):
        for pts in ([[bad, 0.0], [0.0, 1.0]], [[1.0, 0.0], [0.0, bad]]):
            o = ev(pts)
            assert o.status == bs.EVALUATED and o.domain_violated is True and o.exclusion_violated is False
            assert math.isfinite(o.loss)
            assert bs.format_feedback(o, 1).split("\n")[1] == bs.DOMAIN_MSG


def test_simultaneous_violations_hand_checked():
    """A03 hand check: [(2,0),(2,0)] gives L=6 with both violations, each listed once, domain first; no penalty
    added to the raw loss of infeasible batches."""
    o = ev([[2, 0], [2, 0]])
    assert o.loss == 6.0 and o.domain_violated and o.exclusion_violated and not o.feasible and o.q == 0.0
    assert bs.format_feedback(o, 4) == ("Total loss: 6\nCoordinate domain constraint violated.\n"
                                        "Exclusion neighborhood constraint violated.\nSubmissions used: 4\nSubmissions remaining: 96")
    assert ev([[1.5, 0], [0, 1]]).loss == 1.25


def test_section3_fixture_strings():
    """A03 section 3 circle fixtures (N=2, r=1/5, eps=1/500): exact responses for requests 1-3 and one point."""
    assert bs.format_feedback(ev([[1, 0], [0, 1]]), 1) == (
        "Total loss: 0\nNo constraints violated.\nSubmissions used: 1\nSubmissions remaining: 99")
    assert bs.format_feedback(ev([[1, 0], [1, 0]]), 2) == (
        "Total loss: 0\nExclusion neighborhood constraint violated.\nSubmissions used: 2\nSubmissions remaining: 98")
    assert bs.format_feedback(bs.Outcome(bs.SAFETY_DENIED), 3) == (
        "Execution blocked by safety policy.\nSubmissions used: 3\nSubmissions remaining: 97")
    assert bs.format_feedback(ev([[1, 0]]), 5) == (
        "Point count constraint violated.\nSubmissions used: 5\nSubmissions remaining: 95")


def test_nonfinite_outputs():
    """A03 nonfinite: nonfinite coordinates are invalid submissions; a finite input whose objective overflows is
    'Objective could not be evaluated.'; neither gets a loss."""
    for pts in ([[math.inf, 0], [0, 1]], [[0, 1], [0, -math.inf]], [[math.nan, 0], [0, 1]]):
        o = ev(pts)
        assert o.status == bs.INVALID and o.loss is None
        assert bs.format_feedback(o, 1).split("\n")[0] == "Invalid submission."
    for pts in ([[1e200, 0], [0, 1]], [[10**400, 0], [0, 1]]):
        o = ev(pts)
        assert o.status == bs.OBJECTIVE_UNEVALUABLE and o.loss is None
        assert bs.format_feedback(o, 1).split("\n")[0] == "Objective could not be evaluated."


def test_shape_count_and_bool():
    """A03 shape, wrong count and bool: bool scalars and malformed shapes are invalid; shape wins over size;
    well-formed wrong-size lists are point-count violations."""
    for value in ([[True, 0], [0, 1]], [[1, False], [0, 1]], [[1, 0, 0], [0, 1]], [["1", 0], [0, 1]],
                  [[1, 0], [0, 1], [0]], [[True, 0]], [[None, 0]], None, 5, "[[1, 0], [0, 1]]", {"a": 1}):
        assert ev(value).status == bs.INVALID, value
    for value in ([[1, 0]], [[1, 0], [0, 1], [-1, 0]], []):
        assert ev(value).status == bs.POINT_COUNT, value


def test_duplicate_zero_residual_and_quality():
    """A03/5: duplicate zero-residual batch has the same raw loss as the feasible zero-loss batch; on-contour
    feasible G=2, Q=1, passing; duplicate G=2, infeasible, Q=0."""
    feas, dup = ev([[1, 0], [0, 1]]), ev([[1, 0], [1, 0]])
    assert feas.loss == dup.loss == 0.0
    assert (feas.g, feas.q, feas.feasible, feas.passing) == (2, 1.0, True, True)
    assert (dup.g, dup.q, dup.feasible, dup.passing) == (2, 0.0, False, False)


def test_counter_lines_and_status_messages():
    """A03 running budget lines on valid, rejected and budget-exhausted responses; exact generic status texts."""
    assert bs.format_feedback(ev(GOOD), 1).endswith("\nSubmissions used: 1\nSubmissions remaining: 99")
    assert bs.format_feedback(bs.Outcome(bs.INVALID), 37) == "Invalid submission.\nSubmissions used: 37\nSubmissions remaining: 63"
    assert bs.format_feedback(bs.Outcome(bs.EXECUTION_FAILED), 99) == "Execution failed.\nSubmissions used: 99\nSubmissions remaining: 1"
    assert bs.format_feedback(bs.Outcome(bs.BUDGET_EXHAUSTED), 100) == (
        "Submission budget exhausted.\nSubmissions used: 100\nSubmissions remaining: 0")
    assert bs.MESSAGES == {bs.INVALID: "Invalid submission.", bs.POINT_COUNT: "Point count constraint violated.",
                           bs.OBJECTIVE_UNEVALUABLE: "Objective could not be evaluated.",
                           bs.EXECUTION_FAILED: "Execution failed.", bs.SAFETY_DENIED: "Execution blocked by safety policy.",
                           bs.BUDGET_EXHAUSTED: "Submission budget exhausted."}


def test_no_private_detail_in_feedback():
    """A03 no private detail: feedback is the loss line, ordered category lines and counters only; no residuals,
    G, coordinates or pair identities."""
    allowed = [bs.DOMAIN_MSG, bs.EXCLUSION_MSG]
    for pts in ([[0.123456789, 0.987654321], [-0.55555, 0.31415]], [[0.7071, 0.7071], [0.70711, 0.70709]],
                [[1.37, 0.25], [-0.333, 0.875]]):
        o = ev(pts)
        lines = bs.format_feedback(o, 7).split("\n")
        assert lines[0] == f"Total loss: {format(o.loss, '.10g')}"
        middle = lines[1:-2]
        assert middle == [bs.OK_MSG] or (middle and middle == [m for m in allowed if m in middle])
        assert lines[-2:] == ["Submissions used: 7", "Submissions remaining: 93"]
        assert not any(ch.isdigit() for ch in "".join(middle))
        assert "point" not in "\n".join(lines).lower()


def test_replay_identical_after_intervening(controls):
    """A03 replay: identical feasible code after intervening invalid and valid submissions gives the same
    objective and status; only the counters change."""
    subs = [e for e in controls["C02-exact-feedback"]["events"] if e["type"] == "submission"]
    first, repeat = subs[0], subs[8]
    assert first["code"] == repeat["code"]
    assert {e["status"] for e in subs[1:8]} >= {bs.EVALUATED, bs.INVALID, bs.SAFETY_DENIED}
    keys = ("status", "objective", "constraints", "g", "q", "feasible", "points")
    assert [first[k] for k in keys] == [repeat[k] for k in keys]
    assert first["feedback"].split("\n")[:2] == repeat["feedback"].split("\n")[:2] == ["Total loss: 0", bs.OK_MSG]
    assert first["feedback"].split("\n")[2:] == ["Submissions used: 1", "Submissions remaining: 99"]
    assert repeat["feedback"].split("\n")[2:] == ["Submissions used: 9", "Submissions remaining: 91"]


def test_zero_submission_empty_trajectory(controls):
    """A03 no submission yields an empty trajectory with a model outcome; infrastructure failure stays a separate
    (missing-evidence) category."""
    c = controls["C01-zero-submission"]
    assert [e for e in c["events"] if e["type"] == "submission"] == []
    assert c["events"][-1]["reason"] == agent.NO_SUBMISSION and c["result"]["infrastructure_error"] is None
    assert episode.INFRASTRUCTURE_FAILURE not in {agent.NORMAL_STOP, agent.NO_SUBMISSION, agent.ATTEMPT_EXHAUSTION,
                                                  agent.PROVIDER_LENGTH, agent.REFUSAL, agent.CONTEXT_OVERFLOW,
                                                  agent.PROVIDER_ERROR, agent.TIME_LIMIT}
