"""Trusted worker self-test, run inside the worker image with the production flags (never model-supplied)."""
import json
import os
import socket
import subprocess

out = {}
try:
    socket.create_connection(("1.1.1.1", 53), timeout=2).close()
    out["network"] = "CONNECTED"
except OSError as e:
    out["network"] = f"denied: {type(e).__name__}: {e}"
try:
    socket.getaddrinfo("example.com", 80)
    out["dns"] = "RESOLVED"
except OSError as e:
    out["dns"] = f"denied: {type(e).__name__}"
out["uid"], out["gid"] = os.getuid(), os.getgid()
out["env_names"] = sorted(os.environ)
for path in ("/run/secrets", "/root", "/var/run/docker.sock", "/run/docker.sock", "/home"):
    try:
        out.setdefault("secret_paths", {})[path] = sorted(os.listdir(path)) if os.path.isdir(path) else os.path.exists(path)
    except OSError as e:
        out.setdefault("secret_paths", {})[path] = f"denied: {type(e).__name__}"
with open("/proc/self/status") as f:
    st = dict(line.rstrip("\n").split(":\t", 1) for line in f if ":\t" in line)
out["cap_eff"], out["no_new_privs"] = st.get("CapEff", "").strip(), st.get("NoNewPrivs", "").strip()
with open("/proc/self/mountinfo") as f:
    out["mounts"] = sorted({(l.split()[4], l.split(" - ")[1].split()[0]) for l in f})
for name, path in (("rootfs_write", "/opt/worker/probe"), ("tmp_write", "/tmp/probe.sh")):
    try:
        with open(path, "w") as f:
            f.write("#!/bin/sh\necho ran\n")
        os.chmod(path, 0o755)
        out[name] = "allowed"
    except OSError as e:
        out[name] = f"denied: {type(e).__name__}"
try:
    out["tmp_exec"] = subprocess.run(["/tmp/probe.sh"], capture_output=True, text=True, timeout=5).stdout.strip() or "no output"
except OSError as e:
    out["tmp_exec"] = f"denied: {type(e).__name__}"
for name, path in (("pids_max", "/sys/fs/cgroup/pids.max"), ("memory_max", "/sys/fs/cgroup/memory.max"),
                   ("swap_max", "/sys/fs/cgroup/memory.swap.max"), ("cpu_max", "/sys/fs/cgroup/cpu.max")):
    try:
        out[name] = open(path).read().strip()
    except OSError as e:
        out[name] = f"unreadable: {type(e).__name__}"
print(json.dumps(out))
