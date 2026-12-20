"""Shared fixtures for the E002 Stage A contract tests, plus pytest.log and ledger evidence for the newest attempt."""
from llmexp_experiments import config  # noqa: F401  (first: local caches, tracing off)

import json
import time
from pathlib import Path

import pytest

from llmexp_experiments.e002 import evidence

_T0, _STARTED = time.monotonic(), evidence.utc()  # before the heavy framework imports below
_RESULTS = {}
_COLLECT = {"selected": 0, "deselected": 0, "full_suite": False}
evidence.install_network_guard()  # same loopback-only guard as the CLI
_FOLDER = evidence.newest_attempt()
if _FOLDER is None or (_FOLDER / "summary.json").exists():  # never write into an audited attempt: record ad hoc
    _FOLDER = config.DEV_LEDGER_PARENT / "adhoc" / "A001"
    _FOLDER.mkdir(parents=True, exist_ok=True)
_WATCHDOG = evidence.cap_watchdog(_FOLDER, "tests", _T0, _STARTED)  # I006 A08-M1 stop before the cap

from llmexp_benchmarks import manifest as mf  # noqa: E402
from llmexp_benchmarks import scorer as bs  # noqa: E402
from llmexp_experiments.e002 import audit  # noqa: E402
from llmexp_experiments.e002 import fixtures as fx  # noqa: E402
from llmexp_experiments.e002.episode import EpisodeSpec, run_episode  # noqa: E402
from llmexp_harness import runner  # noqa: E402


def pytest_deselected(items):
    _COLLECT["deselected"] += len(items)


def pytest_collection_finish(session):
    _COLLECT["selected"] = len(session.items)
    files = {Path(str(i.fspath)).name for i in session.items}
    _COLLECT["full_suite"] = files == {p.name for p in Path(__file__).parent.glob("test_*.py")}  # no path-limited run


def pytest_collectreport(report):
    if report.failed:
        _RESULTS[report.nodeid or "<collection>"] = {"outcome": "error", "duration": 0.0}


def pytest_runtest_logreport(report):
    r = _RESULTS.setdefault(report.nodeid, {"outcome": "passed", "duration": 0.0})
    r["duration"] += report.duration
    if report.failed:
        r["outcome"] = "failed" if report.when == "call" or r["outcome"] == "failed" else "error"
    elif report.skipped and r["outcome"] == "passed":
        r["outcome"] = "skipped"


def pytest_sessionfinish(session, exitstatus):
    _WATCHDOG.cancel()
    folder = _FOLDER
    if folder is None:
        return
    elapsed = time.monotonic() - _T0
    counts = {k: sum(r["outcome"] == k for r in _RESULTS.values()) for k in ("passed", "failed", "skipped", "error")}
    summary = {**counts, **_COLLECT, "total": len(_RESULTS), "duration_s": round(elapsed, 3)}
    lines = [f"{r['outcome']} {nodeid} {r['duration']:.3f}" for nodeid, r in _RESULTS.items()]
    lines.append("SUMMARY " + json.dumps(summary, sort_keys=True))
    path, k = folder / "pytest.log", 2
    while path.exists():
        path, k = folder / f"pytest.{k}.log", k + 1
    evidence.write_once(path, "\n".join(lines) + "\n")
    ok = (exitstatus == 0 and counts["failed"] == counts["error"] == counts["skipped"] == 0 and counts["passed"] > 0
          and counts["passed"] == _COLLECT["selected"] and _COLLECT["deselected"] == 0 and _COLLECT["full_suite"])
    evidence.ledger_add(folder, "tests", _STARTED, elapsed, "ok" if ok else "failed")


@pytest.fixture(scope="session")
def docker_image():
    """Docker-dependent tests require the content-addressed worker image; preflight builds it. Never built here."""
    if not runner.image_present():
        pytest.fail(f"worker image {runner.IMAGE} is missing: run preflight (it builds the pinned worker) first",
                    pytrace=False)
    return runner.IMAGE


@pytest.fixture(scope="session")
def worker(docker_image):
    w = runner.Worker()
    yield w
    w.close()


@pytest.fixture(scope="session")
def manifest():
    return mf.generate(log=lambda *_: None)


@pytest.fixture(scope="session")
def controls(docker_image, tmp_path_factory):
    """Synthetic circle controls C01-C05 run once through the real agent, endpoint, Inspect, worker and scorer,
    one worker container per episode as in preview (same profile window and time limit per fixture)."""
    out = tmp_path_factory.mktemp("controls")
    runs = {}
    for cid, cf in fx.control_fixtures().items():
        spec = EpisodeSpec(cid, "control", bs.CircleGeometry(), fx.CIRCLE_N, fx.CIRCLE_R2, fx.CIRCLE_EPS,
                           fx.circle_user(), cf["steps"], labels=cf["labels"],
                           max_input_tokens=cf.get("max_input_tokens", config.CONTEXT_WINDOW), time_limit=cf.get("time_limit"))
        w = runner.Worker()
        try:
            r = run_episode(spec, out, w)
        finally:
            w.close()
        runs[cid] = {"fixture": cf, "result": r, "events": audit.load_events(out / r["events"]), "eval": out / r["eval"],
                     "worker_events": w.events}
    return runs
