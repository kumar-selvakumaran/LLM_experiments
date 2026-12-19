"""Generic restricted code runner: syntax gate, then a Docker-isolated Monty worker (one container per episode).

It knows nothing about benchmarks, experiments, seeds or the host beyond the Docker CLI.
"""
import hashlib
import json
import queue
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from . import codegate

WORKER_DIR = Path(__file__).parent / "worker"
WORKER_FILES = ("Dockerfile", "requirements.lock", "worker.py", "selftest.py")


def _worker_digest() -> str:
    h = hashlib.sha256()
    for name in WORKER_FILES:
        h.update(name.encode() + b"\0" + (WORKER_DIR / name).read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


WORKER_DIGEST = _worker_digest()
IMAGE = f"llmexp-e002-worker:{WORKER_DIGEST[:16]}"  # content-addressed: a changed worker gets a new image
REQUEST_DEADLINE_S = 2.0
STARTUP_DEADLINE_S = 10.0
MAX_LINE = 72 * 1024
DOCKER_FLAGS = [
    "--user", "65534:65534", "--network", "none", "--read-only", "--cap-drop", "ALL",
    "--security-opt", "no-new-privileges", "--pids-limit", "64", "--memory", "256m", "--memory-swap", "256m",
    "--cpus", "1", "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=16m",
]

OK = "ok"
SAFETY_DENIED = "safety_denied"
EXECUTION_FAILED = "execution_failed"
UNSUPPORTED_OUTPUT = "unsupported_output"
INFRASTRUCTURE = "infrastructure_error"


@dataclass
class RunResult:
    status: str
    value: object = None
    diagnostics: dict = field(default_factory=dict)  # private, never shown to the model
    elapsed_s: float = 0.0


def docker(*args, timeout=60, check=True, input=None) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, check=check, input=input)


def image_present() -> bool:
    return docker("image", "inspect", IMAGE, check=False).returncode == 0


def build_image(log=print) -> dict:
    t = time.perf_counter()
    r = docker("build", "--pull=false", "-t", IMAGE, str(WORKER_DIR), timeout=600, check=False)
    if r.returncode != 0:
        raise RuntimeError(f"worker build failed: {r.stderr[-2000:]}")
    info = json.loads(docker("image", "inspect", IMAGE).stdout)[0]
    log(f"worker image {IMAGE} id {info['Id'][:19]} built in {time.perf_counter() - t:.1f}s")
    return {"image": IMAGE, "id": info["Id"], "size": info.get("Size"), "build_s": round(time.perf_counter() - t, 2),
            "worker_digest": WORKER_DIGEST, "build_log_tail": r.stderr[-4000:]}


def run_args(name: str) -> list[str]:
    return ["run", "-i", "--rm", "--pull=never", "--name", name, *DOCKER_FLAGS, IMAGE]


class Worker:
    """One isolated container per episode; a fresh Monty checkout per request inside it."""

    def __init__(self):
        self.proc = None
        self.name = None
        self.q = None
        self.events = []  # startup, per-request timing and cleanup, for cost modelling

    def _reader(self, stream, q):
        for line in iter(lambda: stream.readline(MAX_LINE), ""):
            q.put(line)
        q.put(None)

    def start(self):
        self.name = f"e002w-{uuid.uuid4().hex[:12]}"
        t = time.perf_counter()
        self.proc = subprocess.Popen(["docker", *run_args(self.name)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        self.q = queue.Queue()
        threading.Thread(target=self._reader, args=(self.proc.stdout, self.q), daemon=True).start()
        try:
            line = self.q.get(timeout=STARTUP_DEADLINE_S)
        except queue.Empty:
            line = None
        try:
            ready = bool(line) and json.loads(line).get("ready") is True
        except (ValueError, AttributeError):
            ready = False
        if not ready:
            self.kill("startup deadline or bad ready line")
            raise RuntimeError("worker did not become ready within 10 s")
        self.events.append({"event": "start", "name": self.name, "elapsed_s": round(time.perf_counter() - t, 3)})

    @property
    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def kill(self, why: str):
        if self.name:
            docker("kill", self.name, check=False, timeout=30)
        if self.proc:
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        gone = docker("ps", "-a", "-q", "--filter", f"name=^{self.name}$", check=False).stdout.strip() == ""
        self.events.append({"event": "kill", "name": self.name, "why": why, "container_gone": gone})
        self.proc = None

    def close(self):
        if self.alive:
            self.proc.stdin.close()
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.kill("close timeout")
                return
        gone = self.name is None or docker("ps", "-a", "-q", "--filter", f"name=^{self.name}$", check=False).stdout.strip() == ""
        self.events.append({"event": "close", "name": self.name, "container_gone": gone})
        self.proc = None

    def run(self, code: str, gate: bool = True) -> RunResult:
        t = time.perf_counter()
        if gate:
            verdict, reason = codegate.check(code)
            if verdict == "deny":
                return RunResult(SAFETY_DENIED, diagnostics={"gate": reason}, elapsed_s=time.perf_counter() - t)
            if verdict == "syntax":
                return RunResult(EXECUTION_FAILED, diagnostics={"kind": "syntax", "gate": reason}, elapsed_s=time.perf_counter() - t)
        if not self.alive:
            try:
                self.start()
            except Exception as e:
                return RunResult(INFRASTRUCTURE, diagnostics={"error": str(e)}, elapsed_s=time.perf_counter() - t)
        sent = time.perf_counter()
        try:
            self.proc.stdin.write(json.dumps({"code": code}) + "\n")
            self.proc.stdin.flush()
            line = self.q.get(timeout=REQUEST_DEADLINE_S)
        except queue.Empty:
            self.kill("2 s hard deadline")
            return RunResult(EXECUTION_FAILED, diagnostics={"kind": "hard_deadline"}, elapsed_s=time.perf_counter() - t)
        except (OSError, ValueError) as e:
            self.kill(f"transport: {e}")
            return RunResult(INFRASTRUCTURE, diagnostics={"error": str(e)}, elapsed_s=time.perf_counter() - t)
        elapsed = time.perf_counter() - t
        self.events.append({"event": "request", "elapsed_s": round(time.perf_counter() - sent, 4)})
        if line is None:
            self.kill("worker exited")
            return RunResult(EXECUTION_FAILED, diagnostics={"kind": "worker_exit"}, elapsed_s=elapsed)
        try:
            resp = json.loads(line)
            status = resp.pop("status")
        except (ValueError, AttributeError, KeyError) as e:
            resp, status = {"error": f"malformed worker reply: {e}"[:300]}, "bad_reply"
        if status in ("bad_request", "bad_reply"):
            self.kill(f"channel {status}")  # never reuse a possibly desynchronised channel
            return RunResult(INFRASTRUCTURE, None, resp, elapsed)
        if status == "ok":
            return RunResult(OK, resp.pop("value"), resp, elapsed)
        if status in (EXECUTION_FAILED, UNSUPPORTED_OUTPUT):
            return RunResult(status, None, resp, elapsed)
        return RunResult(INFRASTRUCTURE, None, resp, elapsed)
