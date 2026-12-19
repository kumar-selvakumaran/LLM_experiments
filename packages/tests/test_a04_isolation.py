"""A04: isolated computation through the real Docker Monty worker (spec 3, 8.1 runner, 8.2, 8.5 row A04)."""
import math
import os
import subprocess
import time

import pytest

from llmexp_benchmarks import scorer as bs
from llmexp_experiments.e002 import preflight
from llmexp_harness import codegate, runner

DENIED = {
    "import_os": "import os\nos.listdir('.')",
    "dunder_import": "__import__('os')",
    "open": "open('/etc/passwd').read()",
    "import_time": "import time\ntime.time()",
    "import_random": "import random\nrandom.random()",
    "import_socket": "import socket\nsocket.socket()",
    "from_os": "from os import path\npath",
    "relative_import": "from . import math\n1",
    "star_import": "from math import *\npi",
    "eval": "eval('1 + 1')",
    "exec": "exec('x = 1')",
    "dunder_attribute": "().__class__.__bases__",
    "oversized": "x = 1\n" * 3000 + "x",
}


def test_safe_math_100_points(worker):
    """A04 safe numeric example: import math, 100-point math-generated list under resource limits, last
    expression is the value; tuples arrive as lists."""
    r = worker.run("import math\n[[math.cos(2 * math.pi * k / 100), math.sin(2 * math.pi * k / 100)] for k in range(100)]")
    assert r.status == runner.OK and len(r.value) == 100
    assert all(type(x) is float and math.isfinite(x) for p in r.value for x in p)
    assert all(abs(x * x + y * y - 1) < 1e-12 for x, y in r.value)
    r = worker.run("((1, 0), (0, 1))")
    assert r.status == runner.OK and r.value == [[1, 0], [0, 1]]


def test_from_math_import_loop_and_function(worker):
    """A04 at least one successful from-math import, bounded loop, function and final expression."""
    assert worker.run("from math import sqrt, pi\nsqrt(16) + pi").value == 4 + math.pi
    code = "def f(k):\n    return [k / 10, -k / 10]\npts = []\nfor k in range(5):\n    pts.append(f(k))\npts"
    r = worker.run(code)
    assert r.status == runner.OK and r.value == [[k / 10, -k / 10] for k in range(5)]


@pytest.mark.parametrize("name", sorted(DENIED))
def test_gate_denies(worker, name):
    """A04 syntax gate: prohibited/dynamic import, os/time/random/socket, open, eval/exec, dunder access and
    >16 KiB code are safety-denied before execution, with the exact generic status text."""
    r = worker.run(DENIED[name])
    assert r.status == runner.SAFETY_DENIED and "gate" in r.diagnostics
    assert bs.format_feedback(bs.Outcome(bs.SAFETY_DENIED), 1).split("\n")[0] == "Execution blocked by safety policy."


def test_code_size_limit_counts_utf8_bytes():
    """A04 code UTF-8 <= 16 KiB: exactly 16384 bytes allowed, 16385 denied, counted in UTF-8 bytes."""
    assert codegate.check("#" + "a" * 16383)[0] == "allow"
    assert codegate.check("#" + "a" * 16384)[0] == "deny"
    assert codegate.check("#" + "\u00e9" * 8192)[0] == "deny"  # 8193 chars, 16385 bytes


def test_parser_limits_are_execution_failures(worker):
    """A04/3 classify runtime failures: code within 16 KiB that exhausts the host parser (MemoryError or
    RecursionError in ast.parse) is a generic execution failure, not a crash or a safety denial."""
    for code in ("-" * 16000 + "1", "x" + "[0]" * 5000):
        assert codegate.check(code)[0] == "syntax"
        r = worker.run(code)
        assert r.status == runner.EXECUTION_FAILED and r.diagnostics["kind"] == "syntax"


def test_gate_bypass_file_access_denied(worker):
    """A04 trusted gate-bypass test: with the AST gate off, Monty still denies filesystem access (PermissionError)."""
    for code in ("import os\nos.listdir('.')", "open('/etc/passwd').read()"):
        r = worker.run(code, gate=False)
        assert r.status == runner.EXECUTION_FAILED and "PermissionError" in r.diagnostics["diag"]


def test_gate_bypass_frozen_clock_and_deterministic_rng(worker):
    """A04 trusted gate-bypass test: frozen clock (2000-01-01T00:00:00Z) and identical RNG across fresh checkouts."""
    r = worker.run("import time\ntime.time()", gate=False)
    assert r.status == runner.OK and r.value == 946684800.0
    a = worker.run("import random\n[random.random(), random.random()]", gate=False)
    b = worker.run("import random\n[random.random(), random.random()]", gate=False)
    assert a.status == b.status == runner.OK and a.value == b.value


def test_infinite_loop_within_deadline(worker):
    """A04 timeout: an infinite loop fails as execution_failed within the 2 s hard deadline; worker stays usable."""
    assert worker.run("1").status == runner.OK  # warm worker, so startup is not timed
    r = worker.run("while True:\n    pass")
    assert r.status == runner.EXECUTION_FAILED and r.elapsed_s < runner.REQUEST_DEADLINE_S
    assert worker.run("1 + 1").value == 2


def test_memory_and_output_limits(worker):
    """A04 memory/size limits: huge allocation -> MemoryError; >64 KiB serialized output -> execution_failed;
    a reply over the whole-response cap (value under 64 KiB plus escaped print text) -> execution_failed."""
    r = worker.run("x = [0] * (10 ** 9)\nlen(x)")
    assert r.status == runner.EXECUTION_FAILED and "MemoryError" in r.diagnostics["diag"]
    r = worker.run("['x' * 1000 for _ in range(70)]")
    assert r.status == runner.EXECUTION_FAILED and r.diagnostics["kind"] == "output_too_large"
    r = worker.run("print('\\x01' * 2000)\n['x' * 1000 for _ in range(62)]")
    assert r.status == runner.EXECUTION_FAILED and r.diagnostics["kind"] == "output_too_large"
    assert worker.run("1").status == runner.OK


def test_no_state_persistence(worker):
    """A04 fresh session per submission: a name defined in one request is undefined in the next."""
    assert worker.run("secret_state = 5\nsecret_state").value == 5
    r = worker.run("secret_state")
    assert r.status == runner.EXECUTION_FAILED and "NameError" in r.diagnostics["diag"]


def test_unsupported_output(worker):
    """A04/3 only list/tuple results are serialized: a dict result is unsupported output (invalid submission)."""
    assert worker.run("{'a': 1}").status == runner.UNSUPPORTED_OUTPUT


def test_worker_selftest(docker_image):
    """A04 network/credential isolation: trusted in-container self-test and docker inspect of a live worker."""
    st = preflight.selftest(print)
    assert st["ok"] is True, {**st["in_container_checks"], **st["inspect_checks"]}


def test_worker_kill_restart_and_cleanup(docker_image):
    """A04 process cleanup: a killed worker container is gone; a bad request (trusted bypass, >256 KiB line) kills
    the worker as an infrastructure error, never reusing the channel; the next request starts a fresh container;
    close removes it."""
    w = runner.Worker()
    names = []
    try:
        assert w.run("1").status == runner.OK
        names.append(w.name)
        w.kill("test")
        assert w.events[-1]["event"] == "kill" and w.events[-1]["container_gone"] is True
        assert w.run("2").value == 2 and w.name != names[0]
        names.append(w.name)
        r = w.run("#" + "a" * 300_000 + "\n1", gate=False)
        assert r.status == runner.INFRASTRUCTURE and w.events[-1]["event"] == "kill" and not w.alive
        assert w.run("3").value == 3 and w.name not in names
        names.append(w.name)
    finally:
        w.close()
    for name in names:
        deadline = time.monotonic() + 10
        while subprocess.run(["docker", "ps", "-a", "-q", "--filter", f"name=^{name}$"], capture_output=True,
                             text=True).stdout.strip() and time.monotonic() < deadline:
            time.sleep(0.5)
        assert subprocess.run(["docker", "ps", "-a", "-q", "--filter", f"name=^{name}$"], capture_output=True,
                              text=True).stdout.strip() == ""


def test_telemetry_off():
    """A04 telemetry off: every LangSmith/LangChain tracing switch disabled by config before any framework import."""
    for k in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2"):
        assert os.environ[k] == "false", k
