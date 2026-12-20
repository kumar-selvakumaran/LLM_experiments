"""A08: limits and handback (spec 8.4 caps, 8.5 row A08). The last test closes the shared worker."""
import json
import subprocess
import sys
import time

from llmexp_experiments import config
from llmexp_experiments.e002 import evidence


def test_resources_within_caps():
    """A08 <=2 GiB dependency/image downloads (upper bound), <=10 GiB incremental storage, <=180 min (I006) cumulative
    automated verification recorded in attempt ledgers."""
    r = evidence.resources()
    assert 0 < r["download_upper_bytes"] <= config.CAPS["download_bytes"]
    assert 0 < r["incremental_disk_bytes"] <= config.CAPS["disk_bytes"]
    assert evidence.cumulative_verification_s() <= config.CAPS["verification_s"]


def test_cap_watchdog_stops_stage_before_cap(tmp_path):
    """I006 A08-M1 stop before the cap: with 2 s of allowance left above the stop margin, a running stage is stopped
    within seconds, its time is recorded as cap_stop in the attempt ledger and the process exits nonzero. (The probe
    uses a container prefix that matches nothing, so the session's shared worker is untouched.)"""
    code = ("import sys, time; from pathlib import Path; from llmexp_experiments import config; "
            "from llmexp_experiments.e002 import evidence as e; e.WORKER_PREFIX = 'e002-probe-none-'; "
            "config.CAPS['verification_s'] = e.cumulative_verification_s() + e.CAP_MARGIN_S + 2; "
            "e.cap_watchdog(Path(sys.argv[1]), 'probe', time.monotonic(), e.utc()); time.sleep(60); print('not stopped')")
    t = time.monotonic()
    r = subprocess.run([sys.executable, "-c", code, str(tmp_path)], capture_output=True, text=True, timeout=90)
    assert time.monotonic() - t < 30 and "not stopped" not in r.stdout and r.returncode != 0
    rec = json.loads((tmp_path / "ledger.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert rec["stage"] == "probe" and rec["status"] == "cap_stop" and 1.5 < rec["elapsed_s"] < 30


def test_no_real_model_or_paid_endpoint():
    """A08 zero spend, no external model: the only configured model is the scripted loopback mock; no remote URL
    is configured."""
    assert config.MOCK_MODEL.startswith("openai-api/mock/") and config.MOCK_MODEL.endswith(config.MOCK_MODEL_NAME)
    assert not [k for k, v in vars(config).items() if isinstance(v, str) and "://" in v]


def test_zz_no_worker_containers_remain(worker):
    """A08 no live jobs or containers at handback: after the shared worker closes, no e002w- container exists."""
    worker.close()
    deadline = time.monotonic() + 10
    while True:
        left = subprocess.run(["docker", "ps", "-a", "-q", "--filter", "name=e002w-"], capture_output=True, text=True,
                              check=True).stdout.split()
        if not left or time.monotonic() > deadline:
            break
        time.sleep(0.5)
    assert left == []
