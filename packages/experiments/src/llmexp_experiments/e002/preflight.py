"""preflight: spec identity, locked dependencies, Docker isolation and limits, disk, no paid endpoint, attempt folder."""
import importlib.metadata as md
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from .. import config
from llmexp_harness import runner

from . import evidence as evd

ALLOWED_WORKER_ENV = {"PATH", "LANG", "GPG_KEY", "PYTHON_VERSION", "PYTHON_SHA256", "HOME", "HOSTNAME"}
PROVIDER_ENV_HINTS = ("_API_KEY", "_BASE_URL", "OPENAI", "ANTHROPIC", "HF_TOKEN", "AWS_", "AZURE_")


def cmd(*args, timeout=60) -> str:
    r = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return (r.stdout + r.stderr).strip()


def selftest(log) -> dict:
    """Trusted self-test with production flags, then docker inspect of a live worker container."""
    out = json.loads(runner.docker("run", "--rm", "-i", "--pull=never", *runner.DOCKER_FLAGS, "--entrypoint", "python", runner.IMAGE,
                                   "-I", "/opt/worker/selftest.py", timeout=60).stdout)
    checks = {
        "network_denied": out["network"].startswith("denied"),
        "dns_denied": out["dns"].startswith("denied"),
        "nonroot_uid": out["uid"] == 65534 and out["gid"] == 65534,
        "env_names_allowed": set(out["env_names"]) <= ALLOWED_WORKER_ENV,
        "no_docker_socket": out["secret_paths"].get("/var/run/docker.sock") is False
                            and out["secret_paths"].get("/run/docker.sock") is False,
        "no_run_secrets": out["secret_paths"].get("/run/secrets") in (False, []),
        "cap_eff_zero": int(out["cap_eff"], 16) == 0,
        "no_new_privs": out["no_new_privs"] == "1",
        "rootfs_readonly": out["rootfs_write"].startswith("denied"),
        "tmp_writable_noexec": out["tmp_write"] == "allowed" and out["tmp_exec"].startswith("denied"),
        "pids_64": out["pids_max"] == "64",
        "memory_256m": out["memory_max"] == str(256 * 1024 * 1024),
    }
    w = runner.Worker()
    try:
        r = w.run("import math\n[[math.cos(2 * math.pi * k / 100), math.sin(2 * math.pi * k / 100)] for k in range(100)]")
        info = json.loads(runner.docker("inspect", w.name).stdout)[0]
    finally:
        w.close()
    hc = info["HostConfig"]
    inspect_checks = {
        "safe_math_100_points": r.status == runner.OK and len(r.value) == 100,
        "no_mounts": info["Mounts"] == [] and not hc.get("Binds"),
        "network_none": hc["NetworkMode"] == "none" and not hc.get("PortBindings"),
        "readonly_rootfs": hc["ReadonlyRootfs"] is True,
        "cap_drop_all": hc.get("CapDrop") == ["ALL"] and not hc.get("CapAdd"),
        "no_new_privileges": "no-new-privileges" in (hc.get("SecurityOpt") or []),
        "not_privileged": hc["Privileged"] is False,
        "pids_limit_64": hc["PidsLimit"] == 64,
        "memory_256m": hc["Memory"] == 256 * 1024 * 1024 and hc["MemorySwap"] == 256 * 1024 * 1024,
        "cpus_1": hc["NanoCpus"] == 1_000_000_000,
        "tmpfs_only": hc.get("Tmpfs") == {"/tmp": "rw,noexec,nosuid,nodev,size=16m"},
        "user_nonroot": info["Config"]["User"] == "65534:65534",
        "env_names_allowed": {e.split("=", 1)[0] for e in info["Config"]["Env"]} <= ALLOWED_WORKER_ENV,
        "worker_cleaned_up": all(e.get("container_gone", True) for e in w.events if e["event"] in ("close", "kill")),
    }
    log(f"self-test: {sum(checks.values())}/{len(checks)} in-container, {sum(inspect_checks.values())}/{len(inspect_checks)} inspect")
    return {"in_container": out, "in_container_checks": checks, "inspect_checks": inspect_checks,
            "worker_events": w.events, "ok": all(checks.values()) and all(inspect_checks.values())}


def run(attempt: str, log=print) -> int:
    d = evd.attempt_dir(attempt)
    if d.exists():
        raise SystemExit(f"{d} already exists; evidence is never overwritten. Use the next attempt ID.")
    d.mkdir(parents=True)
    (d / "private").mkdir()
    result = {"attempt": attempt, "stage": "preflight", "started_utc": evd.utc()}
    status = "failed"
    with evd.Stage(d, "preflight"):
        try:
            spec_sha = evd.sha256_file(config.SPEC)
            lock_sha = evd.sha256_file(config.PACKAGES / "uv.lock")
            pins = {k: md.version(k) for k in config.DIRECT_PINS}
            docker_ok = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True,
                                       text=True).returncode == 0
            free = shutil.disk_usage(config.REPO).free
            provider_env = sorted(k for k in os.environ if any(h in k.upper() for h in PROVIDER_ENV_HINTS))
            result.update({
                "spec": {"path": str(config.SPEC.relative_to(config.REPO)), "sha256": spec_sha,
                         "expected": config.SPEC_SHA256, "ok": spec_sha == config.SPEC_SHA256},
                "lock": {"uv_lock_sha256": lock_sha, "direct_pins": pins, "ok": pins == config.DIRECT_PINS},
                "python": {"version": platform.python_version(), "executable_in_project_venv":
                           os.path.normcase(sys.prefix) == os.path.normcase(str(config.PACKAGES / ".venv"))},
                "uv_version": cmd("uv", "--version"),
                "docker": {"reachable": docker_ok},
                "disk_free_bytes": free,
                "paid_endpoint": {"model": config.MOCK_MODEL, "loopback_mock_only": config.MOCK_MODEL.startswith(
                    "openai-api/mock/"), "provider_env_names_present": provider_env, "usd": 0},
            })
            if not result["spec"]["ok"]:
                raise SystemExit(f"spec digest mismatch: {spec_sha}")
            if not result["lock"]["ok"]:
                raise SystemExit(f"direct pins differ: {pins}")
            if not docker_ok:
                raise SystemExit("Docker daemon unavailable: start Docker Desktop (owner action), then use a new attempt")
            if free < 12 * 1024**3:
                raise SystemExit(f"only {free} B free; need 12 GiB headroom for the 10 GiB cap")
            result["docker"]["version"] = cmd("docker", "version", "--format", "{{.Server.Version}} {{.Server.Os}}/{{.Server.Arch}}")
            result["docker"]["base_image"] = cmd("docker", "image", "inspect", "--format", "{{.Id}} {{.Size}}", config.BASE_IMAGE)
            if runner.image_present():
                result["worker_image"] = {"image": runner.IMAGE, "built_now": False,
                                          "id": cmd("docker", "image", "inspect", "--format", "{{.Id}}", runner.IMAGE)}
            else:
                result["worker_image"] = {**runner.build_image(log), "built_now": True}
            result["worker_image"]["provenance"] = {n: evd.sha256_file(runner.WORKER_DIR / n) for n in runner.WORKER_FILES}
            result["selftest"] = selftest(log)
            if not result["selftest"]["ok"]:
                raise SystemExit("worker isolation self-test failed; evidence kept, ask research to review")
            result["resources"], result["cumulative_verification_s"] = evd.check_caps("preflight")
            result["limits"] = {"caps": config.CAPS, "monty": {"max_feed_duration_secs": 1.0, "max_memory": 67108864,
                                "max_total_sleep_secs": 0}, "deadlines_s": {"request": runner.REQUEST_DEADLINE_S,
                                "startup": runner.STARTUP_DEADLINE_S}, "docker_flags": runner.DOCKER_FLAGS}
            status = "ok"
        finally:
            result.update({"status": status, "ended_utc": evd.utc()})
            evd.write_once(d / "preflight.json", result)
            env = [f"utc={evd.utc()}", f"python={platform.python_version()} {Path(sys.executable).name}",
                   f"platform={platform.platform()}", f"uv={result.get('uv_version')}",
                   f"docker={result.get('docker', {}).get('version')}", f"worker_image={runner.IMAGE}",
                   f"base_image={config.BASE_IMAGE}"] + [f"{k}=={v}" for k, v in sorted(
                       (dist.metadata["Name"], dist.version) for dist in md.distributions())]
            evd.write_once(d / "env.txt", "\n".join(env) + "\n")
    log(f"preflight {status}: {d}")
    return 0
