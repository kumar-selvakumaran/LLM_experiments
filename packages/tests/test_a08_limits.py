"""A08: limits and handback (spec 8.4 caps, 8.5 row A08). The last test closes the shared worker."""
import subprocess
import time

from llmexp_experiments import config
from llmexp_experiments.e002 import evidence


def test_resources_within_caps():
    """A08 <=2 GiB dependency/image downloads (upper bound), <=10 GiB incremental storage, <=120 min cumulative
    automated verification recorded in attempt ledgers."""
    r = evidence.resources()
    assert 0 < r["download_upper_bytes"] <= config.CAPS["download_bytes"]
    assert 0 < r["incremental_disk_bytes"] <= config.CAPS["disk_bytes"]
    assert evidence.cumulative_verification_s() <= config.CAPS["verification_s"]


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
