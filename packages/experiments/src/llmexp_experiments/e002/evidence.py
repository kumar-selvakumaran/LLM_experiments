"""Attempt folders, write-once evidence, the resource ledger and the loopback-only network guard."""
import datetime
import hashlib
import ipaddress
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from .. import config

ATTEMPT_RE = re.compile(r"^A\d{3}$")


def utc() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def attempt_dir(attempt: str) -> Path:
    if not ATTEMPT_RE.match(attempt):
        raise SystemExit(f"attempt must look like A001, got {attempt!r}")
    return config.OUTPUTS / attempt


def newest_attempt() -> Path | None:
    if not config.OUTPUTS.exists():
        return None
    found = sorted(p for p in config.OUTPUTS.iterdir() if p.is_dir() and ATTEMPT_RE.match(p.name))
    return found[-1] if found else None


def write_once(p: Path, data, binary: bool = False):
    """Create a new evidence file; refuse to replace an existing one."""
    p.parent.mkdir(parents=True, exist_ok=True)
    mode = "xb" if binary else "x"
    if isinstance(data, (dict, list)):
        data = json.dumps(data, indent=2, sort_keys=True, default=str) + "\n"
    with open(p, mode, **({} if binary else {"encoding": "utf-8", "newline": "\n"})) as f:
        f.write(data)


def require_stage(d: Path, stage_file: str, needs: tuple = ()):
    if not d.exists():
        raise SystemExit(f"{d} does not exist; run preflight first")
    for n in needs:
        if not (d / n).exists():
            raise SystemExit(f"{n} missing in {d}; run the earlier stage first")
    if (d / stage_file).exists():
        raise SystemExit(f"{stage_file} already exists in {d}; completed stage outputs are never replaced. "
                         "Use a new attempt ID.")


def dir_bytes(p: Path) -> int:
    total = 0
    for root, _, files in os.walk(p):
        for f in files:
            try:
                total += os.lstat(os.path.join(root, f)).st_size
            except OSError:
                pass
    return total


def docker_image_bytes(ref: str) -> int:
    r = subprocess.run(["docker", "image", "inspect", "--format", "{{.Size}}", ref], capture_output=True, text=True)
    return int(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip().isdigit() else 0


def resources() -> dict:
    """Conservative upper bounds: uv cache = every dependency artifact acquired; image sizes are uncompressed."""
    from llmexp_harness import runner
    uv_cache = dir_bytes(config.UV_CACHE)
    base = docker_image_bytes(config.BASE_IMAGE)
    worker = docker_image_bytes(runner.IMAGE)
    venv = dir_bytes(config.PACKAGES / ".venv")
    outputs = dir_bytes(config.OUTPUTS)
    scratch_cache = dir_bytes(config.SCRATCH / "cache")
    return {"uv_cache_bytes": uv_cache, "base_image_bytes": base, "worker_image_bytes": worker, "venv_bytes": venv,
            "outputs_bytes": outputs, "scratch_cache_bytes": scratch_cache,
            "download_upper_bytes": uv_cache + worker,
            "incremental_disk_bytes": scratch_cache + venv + outputs + worker}


def ledger_add(d: Path, stage: str, started: str, elapsed_s: float, status: str, extra: dict | None = None):
    rec = {"stage": stage, "started_utc": started, "ended_utc": utc(), "elapsed_s": round(elapsed_s, 3),
           "status": status, "resources": resources(), **(extra or {})}
    with open(d / "ledger.jsonl", "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")
    return rec


def cumulative_verification_s() -> float:
    total = float(config.UNLEDGERED_VERIFICATION_S)
    dev = config.DEV_LEDGER_PARENT
    roots = {Path(r).resolve() for r in (config.V001_OUTPUTS, config.FORMAL_OUTPUTS, config.OUTPUTS,
                                         *(p for p in (dev.iterdir() if dev.exists() else ()) if p.is_dir()))}
    for root in sorted(roots):
        for a in sorted(root.glob("A[0-9][0-9][0-9]/ledger.jsonl")):
            for line in a.read_text(encoding="utf-8").splitlines():
                total += json.loads(line)["elapsed_s"]
    return total


def check_caps(stage: str):
    r = resources()
    used_s = cumulative_verification_s()
    over = []
    if r["download_upper_bytes"] > config.CAPS["download_bytes"]:
        over.append(f"downloads {r['download_upper_bytes']} B > 2 GiB")
    if r["incremental_disk_bytes"] > config.CAPS["disk_bytes"]:
        over.append(f"disk {r['incremental_disk_bytes']} B > 10 GiB")
    if used_s > config.CAPS["verification_s"]:
        over.append(f"verification {used_s:.0f} s > {config.CAPS['verification_s'] // 60} min")
    if over:
        raise SystemExit(f"{stage}: Stage A cap exceeded: {'; '.join(over)}")
    return r, used_s


def _loopback(addr) -> bool:
    host = addr[0] if isinstance(addr, tuple) else addr
    if not isinstance(host, str):
        return False
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def install_network_guard():
    """Block non-loopback socket connects, UDP sends, name lookups and Windows asyncio (IOCP) connects in this process.

    Docker CLI and Edge are separate processes: Docker workers run with --network none; Edge gets resolver and proxy blocks.
    """
    def block(what, target):
        raise PermissionError(f"E002 network guard: {what} {target!r} blocked")

    def hook(event, args):
        if event in ("socket.connect", "socket.sendto", "socket.sendmsg") and len(args) > 1 and isinstance(args[1], tuple) \
                and not _loopback(args[1]):
            block(event, args[1])
        if event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.getnameinfo") and args \
                and args[0] not in (None, "localhost") and not _loopback(args[0]):
            block(event, args[0])
    sys.addaudithook(hook)
    if sys.platform == "win32":
        from asyncio import windows_events
        connect = windows_events.IocpProactor.connect

        def guarded(self, conn, address):
            if not _loopback(address):
                block("asyncio connect", address)
            return connect(self, conn, address)
        sendto = windows_events.IocpProactor.sendto

        def guarded_sendto(self, conn, buf, flags=0, addr=None):
            if addr is not None and not _loopback(addr):
                block("asyncio sendto", addr)
            return sendto(self, conn, buf, flags, addr)
        windows_events.IocpProactor.connect = guarded
        windows_events.IocpProactor.sendto = guarded_sendto


CAP_MARGIN_S = 180  # I006 A08-M1: stop this long before the cap; bounds container removal and process-tree kill
WORKER_PREFIX = "e002w-"


def cap_watchdog(d: Path | None, name: str, t0: float, started: str) -> threading.Timer:
    """I006 A08-M1: stop a running stage before the cumulative verification cap. A timer fires at the remaining
    allowance minus CAP_MARGIN_S, removes worker containers, records the stage time and kills the stage's process tree."""
    remaining = config.CAPS["verification_s"] - cumulative_verification_s() - CAP_MARGIN_S
    if remaining <= 0:
        raise SystemExit(f"{name}: Stage A verification cap: {remaining + CAP_MARGIN_S:.0f} s left, within the {CAP_MARGIN_S} s stop margin")

    def stop():  # every step bounded (at most 3 x 30 s, inside CAP_MARGIN_S); always exits
        try:
            ids = subprocess.run(["docker", "ps", "-aq", "--filter", f"name={WORKER_PREFIX}"], capture_output=True,
                                 text=True, timeout=30).stdout.split()
            if ids:
                subprocess.run(["docker", "rm", "-f", *ids], capture_output=True, timeout=30)
        except Exception:
            pass  # still record and stop
        try:
            if d is not None and d.exists():  # minimal record: resources() may block
                with open(d / "ledger.jsonl", "a", encoding="utf-8", newline="\n") as f:
                    f.write(json.dumps({"stage": name, "started_utc": started, "ended_utc": utc(), "status": "cap_stop",
                                        "elapsed_s": round(time.monotonic() - t0, 3)}, sort_keys=True) + "\n")
            print(f"{name}: stopped before the Stage A verification cap", file=sys.stderr, flush=True)
            kill = (["taskkill", "/T", "/F", "/PID", str(os.getpid())] if os.name == "nt"
                    else ["pkill", "-9", "-P", str(os.getpid())])
            subprocess.run(kill, capture_output=True, timeout=30)
        finally:
            os._exit(3)

    t = threading.Timer(remaining, stop)
    t.daemon = True
    t.start()
    return t


class Stage:
    """Context manager timing one CLI stage into the attempt ledger, with the cap watchdog running throughout."""

    def __init__(self, d: Path, name: str):
        self.d, self.name = d, name

    def __enter__(self):
        self.t0, self.started = time.monotonic(), utc()
        self.watchdog = cap_watchdog(self.d, self.name, self.t0, self.started)
        return self

    def __exit__(self, et, ev, tb):
        self.watchdog.cancel()
        status = "ok" if et is None else f"failed: {et.__name__}: {ev}"
        if self.d.exists():
            ledger_add(self.d, self.name, self.started, time.monotonic() - self.t0, status)
        return False
