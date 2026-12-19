"""A01: modular, frozen identity, reproducible setup (spec 8.1, 8.3, 8.5 row A01)."""
import ast
import hashlib
import importlib.metadata as md
import re
import subprocess
import tomllib

from llmexp_experiments import config
from llmexp_harness import runner


def imported_roots(pkg_dir):
    roots = set()
    for p in pkg_dir.rglob("*.py"):
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                roots |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                roots.add(node.module.split(".")[0])
    return roots


def test_spec_sha256_matches_freeze():
    """A01 spec hash: SHA-256 of the UTF-8 LF spec bytes equals the frozen digest in config."""
    data = config.SPEC.read_bytes()
    assert b"\r\n" not in data
    assert hashlib.sha256(data).hexdigest() == config.SPEC_SHA256


def test_direct_pins_installed_and_locked():
    """A01 locked deps (spec 8.3): installed direct versions and uv.lock entries equal the exact pins."""
    assert {k: md.version(k) for k in config.DIRECT_PINS} == config.DIRECT_PINS
    lock = tomllib.loads((config.PACKAGES / "uv.lock").read_text(encoding="utf-8"))
    locked = {p["name"]: p.get("version") for p in lock["package"]}
    assert {k: locked.get(k) for k in config.DIRECT_PINS} == config.DIRECT_PINS
    for name in ("llmexp-harness", "llmexp-benchmarks", "llmexp-experiments"):
        assert name in locked


def test_package_boundaries():
    """A01 boundary check (spec 8.1): harness never imports benchmark/experiment code; benchmarks never import
    harness, experiments or the model runtime."""
    src = config.PACKAGES
    harness = imported_roots(src / "harness" / "src" / "llmexp_harness")
    benchmarks = imported_roots(src / "benchmarks" / "src" / "llmexp_benchmarks")
    assert not harness & {"llmexp_benchmarks", "llmexp_experiments"}
    forbidden = {"llmexp_harness", "llmexp_experiments", "inspect_ai", "deepagents", "langgraph", "openai"}
    assert not benchmarks & forbidden
    assert not {m for m in benchmarks if m.startswith("langchain")}
    deps = {n: tomllib.loads((src / n / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
            for n in ("harness", "benchmarks")}
    assert not [d for d in deps["harness"] if d.startswith(("llmexp-benchmarks", "llmexp-experiments"))]
    assert not [d for d in deps["benchmarks"] if d.startswith(("llmexp-", "inspect-ai", "langchain", "deepagents"))]


def test_private_paths_git_ignored():
    """A01 all private paths ignored (spec 8.3): outputs, scratch, data, assets, secrets and the venv; none tracked."""
    for p in ("outputs/", "scratch/", "data/", "assets/", ".env", "packages/.venv/"):
        assert subprocess.run(["git", "-C", str(config.REPO), "check-ignore", "-q", p]).returncode == 0, p
    tracked = subprocess.run(["git", "-C", str(config.REPO), "ls-files", "outputs", "scratch", "data", "assets"],
                             capture_output=True, text=True, check=True).stdout.split()
    assert tracked == []


def test_worker_image_pinned(worker):
    """A01 pinned worker image (spec 8.2): FROM pinned by @sha256 to config.BASE_IMAGE, hash-locked Monty install,
    content-addressed image present."""
    df = (runner.WORKER_DIR / "Dockerfile").read_text(encoding="utf-8")
    froms = re.findall(r"^FROM\s+(\S+)", df, re.M)
    assert len(froms) == 1 and re.fullmatch(r"python:3\.11-slim@sha256:[0-9a-f]{64}", froms[0])
    assert froms[0].split("@")[1] == config.BASE_IMAGE.split("@")[1]
    assert "--require-hashes" in df
    reqs = (runner.WORKER_DIR / "requirements.lock").read_text(encoding="utf-8")
    blocks = [b for b in re.split(r"\n(?=\S)", reqs.strip()) if not b.startswith("#")]
    assert blocks and all("==" in b and "--hash=sha256:" in b for b in blocks)
    assert runner.IMAGE.endswith(runner.WORKER_DIGEST[:16]) and runner.image_present()
