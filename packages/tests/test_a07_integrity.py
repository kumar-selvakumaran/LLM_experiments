"""A07: analysis and integrity (spec 5 comparators, 8.4 audit, 8.5 row A07)."""
import copy

import pytest

from llmexp_benchmarks import scorer as bs
from llmexp_experiments.e002 import audit
from llmexp_experiments.e002 import comparators as cmp
from llmexp_experiments.e002 import fixtures as fx

SEED = 35011


@pytest.mark.parametrize("kind", [cmp.NONADAPTIVE, cmp.ADAPTIVE])
def test_comparators_on_circle(kind):
    """A07 comparators twice on circle N=2 r=1/5, seed 35011: identical proposals/losses, 100 evaluated, all
    feasible, objectives recomputed independently, final incumbent = minimum feasible loss, incumbent never
    increases and only changes on a strictly lower feasible loss."""
    runs = [cmp.run(kind, bs.CircleGeometry(), fx.CIRCLE_N, fx.CIRCLE_R2, fx.CIRCLE_EPS, SEED) for _ in range(2)]
    rows = runs[0]
    assert runs[0] == runs[1]
    assert [r["attempt"] for r in rows] == list(range(1, 101))
    assert all(r["feedback"] is not None and r["feasible"] for r in rows)
    for r in rows:
        o = bs.evaluate(bs.CircleGeometry(), r["points"], fx.CIRCLE_N, fx.CIRCLE_R2, fx.CIRCLE_EPS)
        assert o.feasible and r["feedback"].split("\n")[0] == f"Total loss: {format(o.loss, '.10g')}"
        assert r["loss"] == float(format(o.loss, ".10g"))  # comparators see only the public feedback text
    inc = None
    for r in rows:
        if inc is None or r["loss"] < inc:
            inc = r["loss"]
        assert r["incumbent_loss"] == inc
    assert rows[-1]["incumbent_loss"] == min(r["loss"] for r in rows)
    if kind == cmp.ADAPTIVE:
        assert all(r["how"] == "sample" for r in rows[:10])
        assert all(r["how"].startswith(("perturb", "unchanged")) for r in rows[10:])


def test_tampered_events_fail_audit(controls):
    """A07 tamper tests: a duplicated event, a missing event and a changed objective or status make the audit's
    integrity and rescoring checks fail; the untouched events pass."""
    events = controls["C02-exact-feedback"]["events"]
    args = (bs.CircleGeometry(), fx.CIRCLE_N, fx.CIRCLE_R2, fx.CIRCLE_EPS, True)
    assert audit.integrity_errors(events) == [] and audit.rescore_errors(events, *args) == []
    k = next(i for i, e in enumerate(events) if e["type"] == "submission")
    assert audit.integrity_errors(events[: k + 1] + [events[k]] + events[k + 1:])
    assert audit.integrity_errors(events[:k] + events[k + 1:])
    tampered = copy.deepcopy(events)
    next(e for e in tampered if e["type"] == "submission" and e["objective"])["objective"] += 1e-6
    assert audit.rescore_errors(tampered, *args)
    tampered = copy.deepcopy(events)
    next(e for e in tampered if e["type"] == "submission")["status"] = bs.INVALID
    assert audit.rescore_errors(tampered, *args)


def test_checksums_detect_modified_file(tmp_path):
    """A07 tampered hash: checksum lines verify a clean copy and report a modified or deleted file."""
    (tmp_path / "sub").mkdir()
    (tmp_path / "a.json").write_text('{"x": 1}\n', encoding="utf-8")
    (tmp_path / "sub" / "b.jsonl").write_text("line\n", encoding="utf-8")
    (tmp_path / "checksums.sha256").write_text("\n".join(audit.checksum_lines(tmp_path)) + "\n", encoding="utf-8")
    assert audit.verify_checksums(tmp_path) == []
    with open(tmp_path / "sub" / "b.jsonl", "ab") as f:
        f.write(b"tamper")
    assert audit.verify_checksums(tmp_path) == ["sub/b.jsonl"]
    (tmp_path / "a.json").unlink()
    assert audit.verify_checksums(tmp_path) == ["a.json", "sub/b.jsonl"]
