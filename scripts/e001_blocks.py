"""E001 v002: single-block ablation of direct lookup versus three-alias tracing.

Protocol: experiments/E001-gpt-oss-depth/v002/spec.md (frozen; approvals in docs/journal/journey.md).
Commands: fixture, prepare (stage A), preflight (B), run (C), score, report, sync.
Exit codes: 0 success (including a valid scientific negative), 1 error, 2 unmet operational gate.
"""
import argparse
import base64
import hashlib
import json
import math
import os
import platform
import random
import re
import shutil
import subprocess
import sys
import time
import traceback
import urllib.request
from collections import Counter, defaultdict
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config  # noqa: E402  sets cache and determinism environment before torch loads

import torch  # noqa: E402

OUTPUTS = config.OUTPUTS_DIR / "E001" / "v002"
ASSETS = config.ASSETS_DIR / "E001"
EVIDENCE = config.EVIDENCE_DIR / "E001" / "v002"
REPORTS = Path("experiments/E001-gpt-oss-depth/reports/v002")
SPEC = "experiments/E001-gpt-oss-depth/v002/spec.md"
JOURNAL = "docs/journal/journey.md"

MODELS = {
    "Q": {"repo": "Qwen/Qwen2.5-1.5B", "rev": "8faed761d45a263340a0528343f099c05c9a4323", "blocks": 28,
          "arch": "Qwen2ForCausalLM", "files": {
              "config.json": "169d606d5cf502a5628a52381586679a6d0caaab",
              "generation_config.json": "cbbb3133034e192527e5321b4c679154e4819ab8",
              "model.safetensors": "a961db72e75d52b18e6b0c9d379e51a26973b233385e0e127fdda7d648aec796",
              "tokenizer.json": "443909a61d429dff23010e5bddd28ff530edda00",
              "tokenizer_config.json": "ba7e4c5637b9732dadcd66286ce48334e8b31e9e",
              "merges.txt": "20024bfe7c83998e9aeaf98a0cd6a2ce6306c2f0",
              "vocab.json": "4783fe10ac3adce15ac8f358ef5462739852c569"}},
    "S": {"repo": "HuggingFaceTB/SmolLM2-1.7B", "rev": "effd688a12921b4cc83e3312b6feb579f70f9c71", "blocks": 24,
          "arch": "LlamaForCausalLM", "files": {
              "config.json": "fdd9cb3110ec94e0f9652f54a0fc48fe21595e78",
              "generation_config.json": "0fce861c328ff24830f3037d91ce773254447bf7",
              "model.safetensors": "1193528982f4ac0c0b707ce36fd7dc03a0ef6f3e1a432deb886dce2e90c300c0",
              "tokenizer.json": "f922b1797f0c88e71addc8393787831f2477a4bd",
              "tokenizer_config.json": "d45192775d58298087a1fedf5967fe5b63b091ab",
              "special_tokens_map.json": "f6652f246cb895ca1edfb16d10b57917b266e335",
              "merges.txt": "69503b13f727ba3812b6803e97442a6de05ef5eb",
              "vocab.json": "0ad5ecc2035b7031b88afb544ee95e2d49baa484"}},
}
TEMPLATE = ("Each line is an assignment. What is the value of VARIABLE after all assignments? "
            "Answer with one digit immediately after the colon.\n\nPROGRAM\n\nAnswer:")
FIXTURE = "a = 3\nb = 7\nc = a\nd = b\ne = c\nf = d\ng = e\nh = f"
FORWARD_CAP = {"A": 0, "B": 200, "C": 5160}
PLANNED_ROWS = sum(80 * (1 + m["blocks"]) + 320 for m in MODELS.values())  # 4,960
TOLERANCE = 1e-5
RULE = ("eligible: tracing loss >= 0.15, lookup loss <= 0.10, gap >= 0.15; "
        "choose max gap, then greater tracing loss, then smaller block index")
APPROVAL_KEYS = {"approval_id", "stage", "spec_commit", "spec_sha256", "max_new_charges_usd", "max_elapsed_minutes",
                 "max_download_bytes", "max_disk_bytes", "max_forwards", "approved"}
ESTIMATES = {
    "status": "assumed from published parameter counts; preflight measures the real values",
    "Q": {"params": 1.54e9, "fp32_weight_bytes": 6.2e9}, "S": {"params": 1.71e9, "fp32_weight_bytes": 6.8e9},
    "checkpoint_download_bytes": 6.06 * 2**30, "linux_cuda_wheel_bytes": 2.92 * 2**30,
    "rows": {"Q": 80 * 29 + 320, "S": 80 * 25 + 320, "total": PLANNED_ROWS},
    "preflight_forwards": {"Q": 2 + 2 * 28 + 20, "S": 2 + 2 * 24 + 20},
}


class GateError(Exception):
    """Unmet operational gate: exit 2."""


class CheckError(GateError):
    """Failed verification check (fail closed)."""


# ---------- small utilities

def now():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=True).stdout


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.exists() else []


def append_jsonl(path, obj):
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(obj, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())


def event(adir, kind, **data):
    append_jsonl(adir / "events.jsonl", {"t": now(), "event": kind, **data})
    print(f"[{kind}] {json.dumps(data, sort_keys=True, default=str)[:240]}", flush=True)


def fx(x):
    return None if x is None else {"exact": f"{x.numerator}/{x.denominator}", "value": float(x)}


def mean(xs):
    xs = list(xs)
    return sum(xs, Fraction(0)) / len(xs)


def dir_bytes(path):
    return sum(p.stat().st_size for p in Path(path).rglob("*") if p.is_file() and not p.is_symlink())


BEHAVIOR_FILES = ("scripts/e001_blocks.py", "config.py", "pyproject.toml", "uv.lock", ".python-version")


def code_identity():
    return {"commit": git("rev-parse", "HEAD").decode().strip(),
            "files": {f: sha256_file(ROOT / f) if (ROOT / f).exists() else None for f in BEHAVIOR_FILES}}


# ---------- B02: task generator, independent interpreter, prompts

def make_group(split, i):
    rng = random.Random((71000 if split == "D" else 82000) + i)
    names = rng.sample(list("abcdefgh"), 8)
    a = (i - 1) % 10
    b = (a + 1 + rng.randrange(9)) % 10
    positions = sorted(rng.sample(range(8), 4))
    if (0 in positions) != (i % 2 == 1):
        positions = sorted(set(range(8)) - set(positions))
    programs = []
    for ra, rb in ((a, b), (b, a)):
        chains = [[f"{c[0]} = {root}"] + [f"{c[k]} = {c[k - 1]}" for k in range(1, 4)]
                  for c, root in ((names[:4], ra), (names[4:], rb))]
        programs.append("\n".join(chains[0 if k in positions else 1].pop(0) for k in range(8)))
    return {"group": f"{split}{i:02d}", "names": names, "roots": [(a, b), (b, a)], "positions": positions,
            "a0_first": 0 in positions, "programs": programs}


STATEMENT = re.compile(r"([a-h]) = ([0-9a-h])")


def interpret(program):
    env = {}
    for line in program.split("\n"):
        m = STATEMENT.fullmatch(line)
        if not m or m[1] in env or not (m[2].isdigit() or m[2] in env):
            raise ValueError(f"unsupported statement {line!r}")
        env[m[1]] = int(m[2]) if m[2].isdigit() else env[m[2]]
    return env


def prompt_text(var, program):
    return TEMPLATE.replace("VARIABLE", var).replace("PROGRAM", program)


def group_prompts(g):
    out = []
    a0, a3 = g["names"][0], g["names"][3]
    for v, program in enumerate(g["programs"]):
        env = interpret(program)
        line_of = {line[0]: n for n, line in enumerate(program.split("\n"))}
        for cond, var in (("L", a0), ("T", a3)):
            if env[var] != g["roots"][v][0]:
                raise ValueError(f"{g['group']}-{v}-{cond}: interpreter {env[var]} != generator {g['roots'][v][0]}")
            out.append({"id": f"{g['group']}-{v}-{cond}", "group": g["group"], "split": g["group"][0], "variant": v,
                        "condition": cond, "query": var, "text": prompt_text(var, program), "answer": env[var],
                        "query_line": line_of[var], "root_line": line_of[a0], "a0_first": g["a0_first"]})
    if out[0]["answer"] == out[2]["answer"]:
        raise ValueError(f"{g['group']}: swap did not change the answer")
    return out


def build_prompts():
    groups = [make_group("D", i) for i in range(1, 21)] + [make_group("H", i) for i in range(1, 41)]
    seen = {}
    for g in groups:
        for v, program in enumerate(g["programs"]):
            key = program.encode("utf-8")
            if key in seen:
                raise ValueError(f"duplicate program bytes: {seen[key]} and {g['group']}-{v}")
            seen[key] = f"{g['group']}-{v}"
    prompts = [p for g in groups for p in group_prompts(g)]
    if len({p["id"] for p in prompts}) != len(prompts):
        raise ValueError("duplicate prompt IDs")
    return prompts


def serialize_prompts(prompts):
    public = "".join(json.dumps({k: v for k, v in p.items() if not (p["split"] == "H" and k == "answer")},
                                sort_keys=True) + "\n" for p in prompts)
    answers = json.dumps({p["id"]: p["answer"] for p in prompts if p["split"] == "H"}, indent=2, sort_keys=True) + "\n"
    return public.encode("utf-8"), answers.encode("utf-8")


def token_contract(encode, prompt):
    ids = list(encode(prompt))
    digit_ids = []
    for d in range(10):
        full = list(encode(prompt + str(d)))
        if len(full) != len(ids) + 1 or full[:-1] != ids:
            raise GateError(f"token boundary fails for digit {d}: prompt tail {ids[-4:]}, with digit {full[-5:]}")
        digit_ids.append(full[-1])
    if len(set(digit_ids)) != 10:
        raise GateError(f"digit continuations not distinct: {digit_ids}")
    return ids, digit_ids


# ---------- B06: approvals and authorization

def read_approval(journal, approval_id):
    lines = journal.replace("\r\n", "\n").split("\n")
    pat = re.compile(rf"(?<![\w-]){re.escape(approval_id)}(?![\w-])")
    heads = [n for n, line in enumerate(lines) if line.startswith("#") and pat.search(line)]
    if len(heads) != 1:
        raise GateError(f"{approval_id}: {len(heads)} journal headings name it; exactly one required")
    body = []
    for line in lines[heads[0] + 1:]:
        if line.startswith("#"):
            break
        body.append(line)
    blocks_ = re.findall(r"^```json\n(.*?)^```", "\n".join(body), re.S | re.M)
    if len(blocks_) != 1:
        raise GateError(f"{approval_id}: {len(blocks_)} fenced JSON records under its heading; exactly one required")
    rec = json.loads(blocks_[0])
    if set(rec) != APPROVAL_KEYS:
        raise GateError(f"{approval_id}: record keys {sorted(rec)} differ from the required set")
    if rec["approval_id"] != approval_id or rec["approved"] is not True:
        raise GateError(f"{approval_id}: record is not an approval of this ID")
    for k in APPROVAL_KEYS - {"approval_id", "stage", "spec_commit", "spec_sha256", "approved"}:
        if isinstance(rec[k], bool) or not isinstance(rec[k], (int, float)) or rec[k] < 0:
            raise GateError(f"{approval_id}: {k} must be a non-negative number")
    return rec


def authorize(stage, approval_id, adir=None):
    expected = f"E001-v002-{stage}"
    if approval_id != expected:
        raise GateError(f"stage {stage} requires approval {expected}, got {approval_id}")
    if git("status", "--porcelain").strip():
        raise GateError("worktree is not clean; commit or remove changes first")
    rec = read_approval(git("show", f"HEAD:{JOURNAL}").decode("utf-8"), approval_id)
    if rec["stage"] != stage or not re.fullmatch(r"[0-9a-f]{40}", rec["spec_commit"]):
        raise GateError(f"{approval_id}: wrong stage or malformed spec_commit")
    try:
        frozen = git("rev-parse", f"{rec['spec_commit']}:{SPEC}")
        blob = git("show", f"{rec['spec_commit']}:{SPEC}")
    except subprocess.CalledProcessError:
        raise GateError(f"spec commit {rec['spec_commit']} is not available in this checkout")
    if sha256_bytes(blob) != rec["spec_sha256"]:
        raise GateError("frozen spec SHA-256 does not match the approval record")
    if git("rev-parse", f"HEAD:{SPEC}") != frozen:
        raise GateError("checkout spec differs from the frozen blob")
    if rec["max_forwards"] > FORWARD_CAP[stage]:
        raise GateError(f"approved max_forwards {rec['max_forwards']} exceeds the stage {stage} limit {FORWARD_CAP[stage]}")
    prior = {"B": "A", "C": "B"}.get(stage)
    if prior and not (adir and (adir / "stages" / f"{prior}.json").exists()):
        raise GateError(f"stage {prior} has not completed for this attempt")
    return rec


def attempt_dir(attempt):
    if not re.fullmatch(r"R\d{3}", attempt):
        raise GateError(f"attempt must look like R001, got {attempt}")
    return OUTPUTS / attempt


def verify_prepared(adir):
    man = read_json(adir / "manifest.json")
    public, answers = serialize_prompts(build_prompts())
    if (adir / "prompts.jsonl").read_bytes() != public or (adir / "confirmation_answers.json").read_bytes() != answers:
        raise GateError("prepared prompts differ from the regenerated manifest")
    if sha256_bytes(public) != man["prompts_sha256"] or sha256_bytes(answers) != man["confirmation_answers_sha256"]:
        raise GateError("manifest hashes do not match the prepared inputs")
    return man


def load_prompts(adir):
    return read_jsonl(adir / "prompts.jsonl")


def confirmation_answers(adir, model_id):
    cand = adir / "candidate.json"
    if not cand.exists() or model_id not in read_json(cand):
        raise GateError(f"confirmation inputs stay locked until the {model_id} candidate is sealed")
    return read_json(adir / "confirmation_answers.json")


# ---------- B01: assets, configs, loading

def file_digest(path, pin):
    if len(pin) == 64:
        return sha256_file(path)
    h = hashlib.sha1(b"blob %d\0" % path.stat().st_size)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_assets(model_id):
    out = {}
    for name, pin in MODELS[model_id]["files"].items():
        p = ASSETS / model_id / name
        if not p.exists() or file_digest(p, pin) != pin:
            raise CheckError(f"{model_id}/{name}: missing or does not match pin {pin}")
        out[name] = {"pin": pin, "sha256": sha256_file(p), "bytes": p.stat().st_size}
    return out


def downloaded_bytes(adir):
    deps, assets = 0, 0
    for line in (adir / "downloads.log").read_text(encoding="utf-8").splitlines() if (adir / "downloads.log").exists() else []:
        kind, n = line.split()[:2]
        deps, assets = (max(deps, int(n)), assets) if kind == "dependencies" else (deps, assets + int(n))
    return deps + assets


def log_download(adir, kind, n):
    with open(adir / "downloads.log", "a", encoding="utf-8", newline="\n") as f:
        f.write(f"{kind} {n} {now()}\n")
        f.flush()
        os.fsync(f.fileno())


def fetch_assets(model_id, adir, budget, cap_bytes, cap_disk, opener=urllib.request.urlopen):
    m = MODELS[model_id]
    d = ASSETS / model_id
    d.mkdir(parents=True, exist_ok=True)
    for name, pin in m["files"].items():
        p = d / name
        if p.exists() and file_digest(p, pin) == pin:
            continue
        part = d / (name + ".part")
        url = f"https://huggingface.co/{m['repo']}/resolve/{m['rev']}/{name}"
        budget.check()
        with opener(url, timeout=60) as r, open(part, "wb") as f:
            size = int(r.headers.get("Content-Length") or 0)
            if downloaded_bytes(adir) + size > cap_bytes or dir_bytes(ROOT) + size > cap_disk:
                raise GateError(f"{model_id}/{name}: {size} more bytes would exceed the download or disk cap")
            pending = 0
            while chunk := r.read(1 << 20):
                pending += len(chunk)
                if downloaded_bytes(adir) + pending > cap_bytes:
                    log_download(adir, "asset", pending)
                    raise GateError(f"download cap {cap_bytes} bytes exceeded at {model_id}/{name}")
                f.write(chunk)
                if pending >= 64 << 20:
                    log_download(adir, "asset", pending)
                    pending = 0
                    budget.check()
            log_download(adir, "asset", pending)
        if file_digest(part, pin) != pin:
            part.unlink()
            raise CheckError(f"{model_id}/{name}: downloaded bytes do not match pin {pin}")
        part.replace(p)
        print(f"fetched {model_id}/{name}", flush=True)


def check_config(cfg, model_id):
    m = MODELS[model_id]
    if "auto_map" in cfg:
        raise CheckError(f"{model_id}: config requests remote code (auto_map)")
    if cfg.get("architectures") != [m["arch"]] or cfg.get("num_hidden_layers") != m["blocks"]:
        raise CheckError(f"{model_id}: architecture {cfg.get('architectures')} x {cfg.get('num_hidden_layers')} "
                         f"!= {m['arch']} x {m['blocks']}")


def load_model(model_id, device):
    from transformers import AutoModelForCausalLM
    d = ASSETS / model_id
    check_config(read_json(d / "config.json"), model_id)
    model = AutoModelForCausalLM.from_pretrained(d, dtype=torch.float32, attn_implementation="eager",
                                                 trust_remote_code=False, local_files_only=True, use_safetensors=True)
    if type(model).__name__ != MODELS[model_id]["arch"] or len(blocks(model)) != MODELS[model_id]["blocks"]:
        raise CheckError(f"{model_id}: loaded {type(model).__name__} with {len(blocks(model))} blocks")
    return model.to(device).eval()


def load_tokenizer(model_id):
    from transformers import AutoTokenizer
    d = ASSETS / model_id
    if "auto_map" in read_json(d / "tokenizer_config.json"):
        raise CheckError(f"{model_id}: tokenizer requests remote code (auto_map)")
    tok = AutoTokenizer.from_pretrained(d, use_fast=True, local_files_only=True, trust_remote_code=False)
    if not tok.is_fast:
        raise CheckError(f"{model_id}: tokenizer is not a fast tokenizer")
    return tok


def source_check():
    import importlib.metadata as md
    dist = md.distribution("transformers")
    if dist.version != "4.57.3":
        raise CheckError(f"transformers {dist.version} installed; 4.57.3 specified")
    wanted = {"transformers/models/qwen2/modeling_qwen2.py", "transformers/models/llama/modeling_llama.py",
              "transformers/modeling_layers.py"}
    out = {}
    for f in dist.files:
        name = str(f).replace("\\", "/")
        if name in wanted:
            digest = base64.urlsafe_b64encode(hashlib.sha256(f.locate().read_bytes()).digest()).rstrip(b"=").decode()
            if f.hash is None or f.hash.mode != "sha256" or f.hash.value != digest:
                raise CheckError(f"{name}: installed file differs from the distribution RECORD")
            out[name] = digest
    if set(out) != wanted:
        raise CheckError(f"missing RECORD entries: {sorted(wanted - set(out))}")
    return {"transformers": dist.version, "record_sha256": out}


# ---------- B03: intervention, tracing, parity

def blocks(model):
    return model.model.layers


def configure_torch(device):
    torch.use_deterministic_algorithms(True)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cudnn.benchmark = False
    torch.set_float32_matmul_precision("highest")
    if device == "cuda" and os.environ.get("CUBLAS_WORKSPACE_CONFIG") != ":4096:8":
        raise CheckError("CUBLAS_WORKSPACE_CONFIG must be :4096:8 before CUDA initializes")


def restore(layer):
    layer.__dict__.pop("forward", None)
    if "forward" in layer.__dict__ or layer.forward.__func__ is not type(layer).forward:
        raise CheckError("block forward was not restored")


@contextmanager
def arm_context(model, arm):
    if arm == "C":
        yield
        return
    layer = blocks(model)[0 if arm == "I" else int(arm[1:])]
    original = layer.forward
    layer.forward = (lambda *a, **kw: original(*a, **kw)) if arm == "I" else (lambda hidden_states, *a, **kw: hidden_states)
    try:
        yield
    finally:
        restore(layer)


def forward(model, ids, device):
    x = torch.tensor([ids], device=device)
    with torch.inference_mode():
        out = model(input_ids=x, attention_mask=torch.ones_like(x), use_cache=False, logits_to_keep=1)
    return out.logits[0, -1].double().cpu()


class Tracer:
    def __init__(self, model):
        self.handles = []
        for i, layer in enumerate(blocks(model)):
            for name in ("self_attn", "mlp"):
                self.handles.append(getattr(layer, name).register_forward_hook(self._count((i, name))))
            self.handles.append(layer.register_forward_hook(self._layer(i), with_kwargs=True))
        self.handles.append(model.model.norm.register_forward_hook(self._norm))
        self.handles.append(model.lm_head.register_forward_hook(self._count("lm_head")))
        self.reset()

    def reset(self):
        self.calls, self.ctx, self.identity, self.norm_out = Counter(), {}, {}, None

    def _count(self, key):
        return lambda m, a, o: self.calls.update([key])

    def _layer(self, i):
        def hook(m, args, kwargs, out):
            hs = args[0] if args else kwargs["hidden_states"]
            self.identity[i] = out is hs or torch.equal(out, hs)
            self.ctx[i] = [kwargs.get(k) for k in ("attention_mask", "position_ids", "position_embeddings", "cache_position")]
        return hook

    def _norm(self, m, a, o):
        self.calls.update(["norm"])
        self.norm_out = o

    def close(self):
        for h in self.handles:
            h.remove()


def same(a, b):
    if isinstance(a, (tuple, list)):
        return isinstance(b, (tuple, list)) and len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, torch.Tensor):
        return isinstance(b, torch.Tensor) and a.shape == b.shape and torch.equal(a, b)
    return a is b or a == b


def parity_checks(model, encode, device, charge=lambda: None):
    ids, _ = token_contract(encode, prompt_text("g", FIXTURE))
    n = len(blocks(model))
    full = Counter({(i, name): 1 for i in range(n) for name in ("self_attn", "mlp")} | {"norm": 1, "lm_head": 1})
    tracer, record = Tracer(model), {"blocks": n, "arms": {}}

    def go(arm):
        tracer.reset()
        charge()
        with arm_context(model, arm):
            logits = forward(model, ids, device)
        if not torch.isfinite(logits).all():
            raise CheckError(f"{arm}: non-finite logits")
        return logits, Counter(tracer.calls), dict(tracer.ctx), dict(tracer.identity), tracer.norm_out

    def close_to_clean(arm, logits, calls):
        diff = float((logits - clean).abs().max())
        if diff > TOLERANCE or int(logits.argmax()) != int(clean.argmax()) or calls != full:
            raise CheckError(f"{arm}: max diff {diff}, top {int(logits.argmax())} vs {int(clean.argmax())}, calls ok={calls == full}")
        return diff

    try:
        clean, calls, ctx_clean, _, norm_out = go("C")
        if calls != full:
            raise CheckError(f"clean call trace {dict(calls)} != expected")
        with torch.inference_mode():
            manual = model.lm_head(norm_out[:, -1:, :]).double().cpu()[0, -1]
        record["manual_head_diff"] = float((manual - clean).abs().max())
        if record["manual_head_diff"] > TOLERANCE:
            raise CheckError(f"manual head differs by {record['manual_head_diff']}")
        logits, calls, *_ = go("I")
        record["arms"]["I"] = {"diff": close_to_clean("I", logits, calls)}
        for k in range(n):
            arm = f"A{k:02d}"
            logits, calls, ctx, identity, _ = go(arm)
            expected = Counter({key: c for key, c in full.items() if not (isinstance(key, tuple) and key[0] == k)})
            if calls != expected:
                raise CheckError(f"{arm}: call trace differs; missing {dict(expected - calls)}, extra {dict(calls - expected)}")
            if not identity.get(k):
                raise CheckError(f"{arm}: bypass output is not its input")
            if not all(same(ctx[i], ctx_clean[i]) for i in range(n) if i != k):
                raise CheckError(f"{arm}: positions or masks of retained blocks differ from clean")
            restored, calls, *_ = go("C")
            record["arms"][arm] = {"ablation_diff": float((logits - clean).abs().max()),
                                   "restored_diff": close_to_clean(f"{arm} restored", restored, calls)}
    finally:
        tracer.close()
    record["forwards"] = 2 + 2 * n
    return record


def tiny_model(kind, seed=0):
    from transformers import LlamaConfig, LlamaForCausalLM, Qwen2Config, Qwen2ForCausalLM
    torch.manual_seed(seed)
    common = dict(vocab_size=256, hidden_size=32, intermediate_size=64, num_hidden_layers=4, num_attention_heads=4,
                  num_key_value_heads=2, max_position_embeddings=512, attn_implementation="eager")
    cfg, cls = (Qwen2Config(**common), Qwen2ForCausalLM) if kind == "Q" else (LlamaConfig(**common), LlamaForCausalLM)
    return cls(cfg).eval()


def byte_encode(text):
    return list(text.encode("utf-8"))


class Runner:
    def __init__(self, model, encode, device):
        self.model, self.encode, self.device = model, encode, device

    def logits(self, ids, arm):
        with arm_context(self.model, arm):
            return forward(self.model, ids, self.device)

    def close(self):
        del self.model
        if self.device == "cuda":
            torch.cuda.empty_cache()


def hf_runner(model_id, device):
    verify_assets(model_id)
    tok = load_tokenizer(model_id)
    return Runner(load_model(model_id, device), lambda s: tok(s, add_special_tokens=False)["input_ids"], device)


# ---------- B05: scoring and metrics

def logsumexp(xs):
    m = max(xs)
    return m + math.log(sum(math.exp(x - m) for x in xs))


def score_digits(digit_logits, gold):
    pred = min(range(10), key=lambda d: (-digit_logits[d], d))
    margin = digit_logits[gold] - max(x for d, x in enumerate(digit_logits) if d != gold)
    lse = logsumexp(digit_logits)
    return pred, margin, digit_logits[gold] - lse, lse


def make_row(runner, model_id, arm, p, gold):
    ids, digit_ids = token_contract(runner.encode, p["text"])
    t0 = time.perf_counter()
    logits = runner.logits(ids, arm)
    row = {"key": f"{model_id}|{arm}|{p['id']}", "model": model_id, "arm": arm, "prompt": p["id"], "token_ids": ids,
           "digit_ids": digit_ids, "gold": gold, "seconds": time.perf_counter() - t0, "t": now()}
    if not torch.isfinite(logits).all():
        return row | {"status": "failed", "reason": "non-finite logits"}
    dl = [float(logits[i]) for i in digit_ids]
    lse_all = float(torch.logsumexp(logits, 0))
    pred, margin, rlogp, lse = score_digits(dl, gold)
    return row | {"status": "ok", "reason": None, "digit_logits": dl, "logsumexp_all": lse_all,
                  "digit_mass": math.exp(lse - lse_all), "top_id": int(logits.argmax()), "pred": pred,
                  "margin": margin, "restricted_logprob": rlogp}


def group_scores(arm_rows, prompts, answers):
    acc = defaultdict(lambda: {"L": [], "T": [], "valid": True})
    for p in prompts:
        r, g = arm_rows.get(p["id"]), acc[p["group"]]
        if r is None or r["status"] != "ok":
            g["valid"] = False
            continue
        g[p["condition"]].append(int(score_digits(r["digit_logits"], answers[p["id"]])[0] == answers[p["id"]]))
    return {gid: ({c: Fraction(sum(v[c]), 2) for c in "LT"} if v["valid"] else None) for gid, v in acc.items()}


def effects_of(clean, abl, groups):
    if abl is None or any(clean.get(g) is None or abl.get(g) is None for g in groups):
        return None
    d_l = mean(clean[g]["L"] - abl[g]["L"] for g in groups)
    d_t = mean(clean[g]["T"] - abl[g]["T"] for g in groups)
    return d_l, d_t, d_t - d_l


def gate(clean, prompts):
    strata = {flag: sorted({p["group"] for p in prompts if p["a0_first"] == flag}) for flag in (True, False)}
    groups = sorted({p["group"] for p in prompts})
    if any(clean.get(g) is None for g in groups):
        return {"passed": False, "valid": False, "reason": "missing or failed clean rows"}
    acc_l, acc_t = mean(clean[g]["L"] for g in groups), mean(clean[g]["T"] for g in groups)
    joint = {("A0-first" if f else "B0-first"): mean(Fraction(int(clean[g]["T"] == 1)) for g in gs) for f, gs in strata.items()}
    passed = acc_l >= Fraction(4, 5) and acc_t >= Fraction(7, 10) and all(j >= Fraction(3, 5) for j in joint.values())
    return {"passed": passed, "valid": True, "lookup": fx(acc_l), "tracing": fx(acc_t),
            "joint_tracing": {k: fx(v) for k, v in joint.items()}}


def select_candidate(effects):
    eligible = [(gap, d_t, -k, k) for k, e in effects.items() if e is not None
                for d_l, d_t, gap in [e]
                if d_t >= Fraction(3, 20) and d_l <= Fraction(1, 10) and gap >= Fraction(3, 20)]
    return max(eligible)[3] if eligible else None


def bootstrap(clean, abl, groups, seed=91287, draws=10000):
    rng = random.Random(seed)
    contrib = [(clean[g]["T"] - abl[g]["T"]) - (clean[g]["L"] - abl[g]["L"]) for g in groups]
    n = len(groups)
    gaps = sorted(sum((contrib[rng.randrange(n)] for _ in range(n)), Fraction(0)) / n for _ in range(draws))
    return gaps[249], gaps[9749]


def difficulty_check(clean_rows, abl_rows, prompts, answers):
    pairs = sorted({(p["group"], p["variant"]) for p in prompts})
    keep = []
    for g, v in pairs:
        rows = [clean_rows.get(f"{g}-{v}-{c}") for c in "LT"]
        if any(r is None or r["status"] != "ok" for r in rows):
            continue
        scored = [score_digits(r["digit_logits"], answers[f"{g}-{v}-{c}"]) for r, c in zip(rows, "LT")]
        if all(s[0] == answers[f"{g}-{v}-{c}"] for s, c in zip(scored, "LT")) and abs(scored[0][1] - scored[1][1]) <= 1.0:
            keep.append((g, v))
    groups = sorted({g for g, _ in keep})
    out = {"pairs": len(keep), "groups": len(groups), "interpretable": len(groups) >= 10, "gap": None}
    losses = {c: [] for c in "LT"}
    for g, v in keep:
        for c in "LT":
            r = abl_rows.get(f"{g}-{v}-{c}")
            if r is None or r["status"] != "ok":
                return out | {"reason": "missing ablated row"}
            losses[c].append(Fraction(int(score_digits(r["digit_logits"], answers[f"{g}-{v}-{c}"])[0] != answers[f"{g}-{v}-{c}"])))
    if keep:
        out["gap"] = fx(mean(losses["T"]) - mean(losses["L"]))
    return out


def describe(tab, arms, prompts, answers):
    """Strata, per-position accuracy, margins, digit-format rate and candidate mass for the listed arms."""
    out = {}
    clean = group_scores(tab.get("C", {}), prompts, answers)
    for arm in arms:
        rows = tab.get(arm, {})
        gs = group_scores(rows, prompts, answers)
        strata = {}
        for label, flag in (("A0-first", True), ("B0-first", False)):
            groups = sorted({p["group"] for p in prompts if p["a0_first"] == flag})
            if any(gs.get(g) is None for g in groups):
                strata[label] = None
                continue
            e = effects_of(clean, gs, groups) if arm != "C" else None
            strata[label] = {"lookup": fx(mean(gs[g]["L"] for g in groups)), "tracing": fx(mean(gs[g]["T"] for g in groups)),
                             "joint_lookup": fx(mean(Fraction(int(gs[g]["L"] == 1)) for g in groups)),
                             "joint_tracing": fx(mean(Fraction(int(gs[g]["T"] == 1)) for g in groups)),
                             "effects": None if e is None else dict(zip(("delta_L", "delta_T", "gap"), map(fx, e)))}
        position, margins, changes = defaultdict(lambda: [0, 0]), defaultdict(list), defaultdict(list)
        fmt, mass = [], []
        for p in prompts:
            r = rows.get(p["id"])
            if r is None or r["status"] != "ok":
                continue
            pred, margin, rlogp, _ = score_digits(r["digit_logits"], answers[p["id"]])
            cell = position[f"{p['condition']}@line{p['query_line']}"]
            cell[0] += int(pred == answers[p["id"]])
            cell[1] += 1
            margins[p["condition"]].append(margin)
            fmt.append(int(r["top_id"] in r["digit_ids"]))
            mass.append(r["digit_mass"])
            c = tab.get("C", {}).get(p["id"])
            if arm != "C" and c and c["status"] == "ok":
                cm = score_digits(c["digit_logits"], answers[p["id"]])
                changes[f"margin_{p['condition']}"].append(margin - cm[1])
                changes[f"restricted_logprob_{p['condition']}"].append(rlogp - cm[2])
        out[arm] = {"strata": strata, "accuracy_by_query_line": {k: f"{a}/{b}" for k, a, b in
                                                                   ((k, *v) for k, v in sorted(position.items()))},
                    "mean_margin": {c: sum(v) / len(v) for c, v in margins.items() if v},
                    "mean_paired_change": {k: sum(v) / len(v) for k, v in changes.items() if v},
                    "digit_format_rate": sum(fmt) / len(fmt) if fmt else None,
                    "mean_digit_mass": sum(mass) / len(mass) if mass else None}
    return out


# ---------- B04: run matrix

RESERVE_MINUTES = 30
PROPOSED_C_CAPS = {"minutes": 180, "usd": 10, "status": "proposed in spec section 7; the C approval record binds"}


class Budget:
    """Cumulative per-attempt limits. Forwards are counted in a ledger, so reruns never reset them.

    Time: elapsed plus projected work must fit the stage's approved minutes; stage C also keeps the
    30-minute recovery, sync and termination reserve inside them. Cost: elapsed plus projected work plus
    the reserve, at the all-in hourly rate, must fit the approved charges.
    """

    def __init__(self, adir, stage, max_forwards, billing_start=None, usd_per_hour=None, max_usd=None,
                 max_minutes=None, mean_seconds=0.0, clock=time.time):
        self.ledger, self.stage, self.max_forwards, self.mean, self.clock = adir / "forwards.log", stage, max_forwards, mean_seconds, clock
        self.used = len(self.ledger.read_text(encoding="utf-8").splitlines()) if self.ledger.exists() else 0
        self.start = (datetime.strptime(billing_start, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).timestamp()
                      if billing_start else None)
        self.rate, self.max_usd, self.max_minutes = usd_per_hour, max_usd, max_minutes

    def estimate(self, remaining_rows=0):
        if self.start is None:
            return None
        elapsed = (self.clock() - self.start) / 60
        work = elapsed + remaining_rows * self.mean * 1.25 / 60
        return {"elapsed_minutes": elapsed, "projected_minutes": work,
                "projected_usd": (work + RESERVE_MINUTES) / 60 * self.rate}

    def check(self, remaining_rows=0):
        est = self.estimate(remaining_rows)
        if est is None:
            return None
        limit = self.max_minutes - (RESERVE_MINUTES if self.stage == "C" else 0)
        if est["projected_minutes"] > limit or est["projected_usd"] > self.max_usd:
            raise GateError(f"time or cost cap: {est['projected_minutes']:.1f} min of {limit} allowed, projected USD "
                            f"{est['projected_usd']:.2f} of {self.max_usd}")
        return est

    def charge(self):
        self.check()
        if self.used >= self.max_forwards:
            raise GateError(f"forward cap {self.max_forwards} exhausted ({self.used} used in this attempt)")
        with open(self.ledger, "a", encoding="utf-8", newline="\n") as f:
            f.write(f"{self.stage} {now()}\n")
            f.flush()
            os.fsync(f.fileno())
        self.used += 1


class Lazy:
    def __init__(self, make):
        self.make, self.obj = make, None

    def __getattr__(self, name):
        if self.obj is None:
            self.obj = self.make()
        return getattr(self.obj, name)


def discovery_rows_sha(rows, model_id):
    lines = [json.dumps(r, sort_keys=True) for r in rows if r["model"] == model_id and r["prompt"].startswith("D")]
    return sha256_bytes("\n".join(lines).encode("utf-8"))


def seal(adir, model_id, cand, effects, rows):
    path = adir / "candidate.json"
    data = read_json(path) if path.exists() else {}
    entry = {"model": model_id, "revision": MODELS[model_id]["rev"], "candidate": cand, "rule": RULE,
             "input_sha256": sha256_file(adir / "prompts.jsonl"), "discovery_rows_sha256": discovery_rows_sha(rows, model_id),
             "scores": {f"A{k:02d}": (None if e is None else dict(zip(("delta_L", "delta_T", "gap"), map(fx, e))))
                        for k, e in effects.items()}, "code": code_identity()}
    if model_id in data:
        old = data[model_id]
        if old["candidate"] != cand or old["discovery_rows_sha256"] != entry["discovery_rows_sha256"]:
            raise GateError(f"{model_id}: sealed candidate differs from the recomputed one on resume")
        return
    data[model_id] = entry | {"sealed_at": now()}
    write_json(path, data)
    event(adir, "candidate_sealed", model=model_id, candidate=cand, sha256=sha256_file(path))


def run_matrix(adir, factory, budget, models=("Q", "S")):
    prompts = load_prompts(adir)
    disc = [p for p in prompts if p["split"] == "D"]
    conf = [p for p in prompts if p["split"] == "H"]
    answers = {p["id"]: p["answer"] for p in disc}
    rows_path = adir / "rows.jsonl"
    existing = read_jsonl(rows_path)
    if any(r["status"] != "ok" for r in existing):
        raise CheckError("attempt has a failed row; it is invalid. Start a new attempt after owner review")
    state = {"cursor": 0, "written": 0}
    all_rows = list(existing)
    status = {}

    def do_arm(runner, model_id, arm, plist, gold):
        out = {}
        for p in plist:
            key = f"{model_id}|{arm}|{p['id']}"
            if state["cursor"] < len(existing):
                r = existing[state["cursor"]]
                if r["key"] != key:
                    raise GateError(f"rows.jsonl diverges from the plan at row {state['cursor']}: {r['key']} != {key}")
                state["cursor"] += 1
            else:
                if state["written"] % 40 == 0:
                    budget.check(PLANNED_ROWS - len(all_rows))
                budget.charge()
                r = make_row(runner, model_id, arm, p, gold[p["id"]])
                append_jsonl(rows_path, r)
                all_rows.append(r)
                state["written"] += 1
                if r["status"] != "ok":
                    event(adir, "row_failed", key=key, reason=r["reason"])
                    raise CheckError(f"{key}: {r['reason']}; the attempt is invalid")
            out[p["id"]] = r
        event(adir, "arm_done", model=model_id, arm=arm, rows=len(out),
              failed=sum(r["status"] != "ok" for r in out.values()))
        return out

    for model_id in models:
        runner = Lazy(lambda m=model_id: factory(m))
        st = status[model_id] = {"skipped": []}
        n = MODELS[model_id]["blocks"]
        groups_d = sorted({p["group"] for p in disc})
        clean = group_scores(do_arm(runner, model_id, "C", disc, answers), disc, answers)
        st["discovery_gate"] = gate(clean, disc)
        if not st["discovery_gate"]["valid"]:
            raise CheckError(f"{model_id}: clean discovery rows incomplete")
        if not st["discovery_gate"]["passed"]:
            st["disposition"] = "uninformative: discovery capability gate failed"
            st["skipped"] = [f"discovery A00-A{n - 1:02d}", "confirmation"]
        else:
            effects = {k: effects_of(clean, group_scores(do_arm(runner, model_id, f"A{k:02d}", disc, answers), disc, answers),
                                     groups_d) for k in range(n)}
            if any(e is None for e in effects.values()):
                raise CheckError(f"{model_id}: discovery ablation rows incomplete")
            cand = select_candidate(effects)
            seal(adir, model_id, cand, effects, all_rows)
            st["candidate"] = cand
            if cand is None:
                st["disposition"] = "no eligible discovery candidate (negative discovery finding)"
                st["skipped"] = ["confirmation"]
            else:
                hans = confirmation_answers(adir, model_id)
                hclean = group_scores(do_arm(runner, model_id, "C", conf, hans), conf, hans)
                st["confirmation_gate"] = gate(hclean, conf)
                if not st["confirmation_gate"]["valid"]:
                    raise CheckError(f"{model_id}: clean confirmation rows incomplete")
                if not st["confirmation_gate"]["passed"]:
                    st["disposition"] = "uninformative: confirmation capability gate failed"
                    st["skipped"] = [f"confirmation A{cand:02d}"]
                else:
                    do_arm(runner, model_id, f"A{cand:02d}", conf, hans)
                    st["disposition"] = "confirmation complete"
        event(adir, "model_done", model=model_id, disposition=st["disposition"], skipped=st["skipped"])
        if runner.obj is not None:
            runner.obj.close()
    if state["cursor"] != len(existing):
        raise GateError(f"rows.jsonl has {len(existing) - state['cursor']} rows beyond the plan")
    write_json(adir / "run_status.json", status)
    return status


# ---------- evidence

def write_sums(adir):
    files = sorted(p for p in adir.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    text = "".join(f"{sha256_file(p)}  {p.relative_to(adir).as_posix()}\n" for p in files)
    (adir / "SHA256SUMS").write_text(text, encoding="utf-8", newline="\n")
    return len(files)


def verify_sums(adir):
    bad = [name for digest, name in (line.split("  ", 1) for line in
                                     (adir / "SHA256SUMS").read_text(encoding="utf-8").splitlines())
           if not (adir / name).is_file() or sha256_file(adir / name) != digest]
    if bad:
        raise CheckError(f"checksum failures: {bad}")


def environment(device):
    import transformers
    env = {"python": sys.version.split()[0], "platform": platform.platform(), "machine": platform.machine(),
           "torch": torch.__version__, "torch_cuda": torch.version.cuda, "transformers": transformers.__version__,
           "device": device, "cpu_count": os.cpu_count(), "deterministic": torch.are_deterministic_algorithms_enabled(),
           "tf32_matmul": torch.backends.cuda.matmul.allow_tf32, "tf32_cudnn": torch.backends.cudnn.allow_tf32,
           "cublas_workspace": os.environ.get("CUBLAS_WORKSPACE_CONFIG")}
    if device == "cuda":
        p = torch.cuda.get_device_properties(0)
        smi = subprocess.run(["nvidia-smi", "--query-gpu=driver_version,uuid", "--format=csv,noheader", "-i", "0"],
                             capture_output=True, text=True).stdout.strip().split(", ")
        env |= {"gpu": p.name, "gpu_total_bytes": p.total_memory, "cudnn": torch.backends.cudnn.version(),
                "driver": smi[0] if smi else None, "gpu_uuid_private": smi[1] if len(smi) > 1 else None}
    return env


def ram_bytes():
    if sys.platform == "win32":
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + \
                       [(n, ctypes.c_ulonglong) for n in ("total", "avail", "tpage", "apage", "tvirt", "avirt", "aext")]
        s = Status()
        s.length = ctypes.sizeof(Status)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
        return s.total
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")


# ---------- commands

def cmd_fixture(args, info):
    configure_torch("cpu")
    out = OUTPUTS / "fixture"
    out.mkdir(parents=True, exist_ok=True)
    env = interpret(FIXTURE)
    swapped = interpret(FIXTURE.replace("a = 3", "a = 7").replace("b = 7", "b = 3"))
    if (env["a"], env["g"], swapped["a"], swapped["g"]) != (3, 3, 7, 7):
        raise CheckError("worked fixture answers differ from the spec")
    prompts = build_prompts()
    checks = {"prompts": len(prompts), "models": {}}
    for kind in ("Q", "S"):
        checks["models"][kind] = parity_checks(tiny_model(kind), byte_encode, "cpu")
        print(f"fixture {kind}: parity, bypass trace and restoration passed on {checks['models'][kind]['blocks']} blocks")
    write_json(out / "checks.json", checks | {"env": environment("cpu"), "t": now()})
    print("FIXTURE PASS")


def cmd_prepare(args, info):
    rec = info["approval"] = authorize("A", args.approval)
    adir = attempt_dir(args.attempt)
    try:
        adir.mkdir(parents=True)
    except FileExistsError:
        raise GateError(f"{adir.name} exists; use the next unused attempt number")
    info["adir"] = adir
    (adir / "checks").mkdir()
    (adir / "stages").mkdir()
    public, answers = serialize_prompts(build_prompts())
    (adir / "prompts.jsonl").write_bytes(public)
    (adir / "confirmation_answers.json").write_bytes(answers)
    write_json(adir / "manifest.json", {
        "spec": {"path": SPEC, "commit": rec["spec_commit"], "sha256": rec["spec_sha256"]},
        "approvals": [{"id": args.approval, "journal": JOURNAL}], "code": code_identity(),
        "prompts_sha256": sha256_bytes(public), "confirmation_answers_sha256": sha256_bytes(answers),
        "assets": {m: {"repo": v["repo"], "revision": v["rev"], "pins": v["files"]} for m, v in MODELS.items()},
        "runtime": environment("cpu"), "device": {"A": "cpu", "B/C": "one Lambda NVIDIA A100 40 GB"},
        "limits": {k: rec[k] for k in APPROVAL_KEYS if k.startswith("max_")}, "planned_rows": PLANNED_ROWS})
    gpu = None
    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        gpu = {"name": p.name, "total_bytes": p.total_memory}
    disk = shutil.disk_usage(ROOT)
    write_json(adir / "checks" / "resources_A.json", {
        "cpu_count": os.cpu_count(), "ram_bytes": ram_bytes(), "gpu": gpu, "disk_free_bytes": disk.free,
        "venv_bytes": dir_bytes(ROOT / ".venv") if (ROOT / ".venv").exists() else None,
        "uv_cache_bytes": dir_bytes(ROOT / ".cache" / "uv") if (ROOT / ".cache" / "uv").exists() else None,
        "estimates": ESTIMATES})
    event(adir, "prepared", prompts=len(public.splitlines()), prompts_sha256=sha256_bytes(public))


def stage_budget(adir, stage, rec, args, mean_seconds=0.0):
    return Budget(adir, stage, min(rec["max_forwards"], FORWARD_CAP[stage]), args.billing_start, args.usd_per_hour,
                  rec["max_new_charges_usd"], rec["max_elapsed_minutes"], mean_seconds)


def c_projection(est):
    """Projected joint B+C rental against the proposed C caps. Reported, never enforced by B."""
    if est is None:
        return None
    return est | {"proposed_caps": PROPOSED_C_CAPS,
                  "fits_proposed": est["projected_minutes"] <= PROPOSED_C_CAPS["minutes"] - RESERVE_MINUTES
                  and est["projected_usd"] <= PROPOSED_C_CAPS["usd"]}


def cmd_preflight(args, info):
    adir = info["adir"] = attempt_dir(args.attempt)
    rec = info["approval"] = authorize("B", args.approval, adir)
    verify_prepared(adir)
    budget = stage_budget(adir, "B", rec, args)
    need = sum(2 + 2 * m["blocks"] + 20 for m in MODELS.values())
    plan = {"forwards_needed": need, "forwards_used": budget.used, "max_forwards": budget.max_forwards,
            "download_bytes_estimate": ESTIMATES["checkpoint_download_bytes"] + args.prior_download_bytes,
            "max_download_bytes": rec["max_download_bytes"], "time_and_cost": budget.check()}
    if budget.used + need > budget.max_forwards or plan["download_bytes_estimate"] > rec["max_download_bytes"]:
        raise GateError(f"preflight plan exceeds approved limits: {plan}")
    if args.dry_run:
        info["dry_run"] = True
        event(adir, "preflight_dry_run", **plan)
        return
    if not (torch.cuda.is_available() and "A100" in torch.cuda.get_device_name(0)):
        raise GateError("preflight requires one CUDA A100; none is available")
    device = "cuda"
    configure_torch(device)
    checks = {"source": source_check(), "env": environment(device), "models": {}, "code": code_identity()}
    log_download(adir, "dependencies", args.prior_download_bytes)
    for m in MODELS:
        fetch_assets(m, adir, budget, rec["max_download_bytes"], rec["max_disk_bytes"])
    info["download_bytes"] = downloaded_bytes(adir)
    prompts = load_prompts(adir)
    for m in MODELS:
        assets = verify_assets(m)
        runner = hf_runner(m, device)
        lengths = [len(token_contract(runner.encode, p["text"])[0]) for p in prompts]
        torch.cuda.reset_peak_memory_stats()
        parity = parity_checks(runner.model, runner.encode, device, budget.charge)
        times = []
        swapped = FIXTURE.replace("a = 3", "a = 7").replace("b = 7", "b = 3")
        combos = [prompt_text(var, prog) for prog in (FIXTURE, swapped) for var in ("a", "g")]
        for k in range(20):
            ids, _ = token_contract(runner.encode, combos[k % 4])
            budget.charge()
            t0 = time.perf_counter()
            runner.logits(ids, "C" if k % 2 == 0 else f"A{MODELS[m]['blocks'] // 2:02d}")
            times.append(time.perf_counter() - t0)
        checks["models"][m] = {"assets": assets, "prompt_tokens": [min(lengths), max(lengths)], "parity": parity,
                               "timed_seconds": times, "mean_seconds": sum(times) / len(times),
                               "peak_gpu_bytes": torch.cuda.max_memory_allocated()}
        runner.close()
        print(f"preflight {m}: assets, tokenizer contract, parity and timing passed", flush=True)
    rows = ESTIMATES["rows"]
    mean_s = sum(rows[m] * checks["models"][m]["mean_seconds"] for m in MODELS) / rows["total"]
    budget.mean = mean_s
    checks["projection"] = {"rows": rows, "mean_seconds": mean_s,
                            "gpu_minutes_with_margin": rows["total"] * mean_s * 1.25 / 60,
                            "if_C_follows": c_projection(budget.estimate(rows["total"]))}
    info["mean_forward_seconds"] = mean_s
    write_json(adir / "checks" / "preflight.json", checks)
    event(adir, "preflight_pass", forwards=budget.used, projected=checks["projection"])


def cmd_run(args, info, factory=None):
    adir = info["adir"] = attempt_dir(args.attempt)
    rec = info["approval"] = authorize("C", args.approval, adir)
    verify_prepared(adir)
    b = read_json(adir / "stages" / "B.json")
    pre = read_json(adir / "checks" / "preflight.json")
    if code_identity()["files"] != pre["code"]["files"]:
        raise GateError("behavior-affecting files differ from the preflight")
    budget = stage_budget(adir, "C", rec, args, b["mean_forward_seconds"])
    rows_done = len(read_jsonl(adir / "rows.jsonl"))
    plan = {"forwards_used": budget.used, "max_forwards": budget.max_forwards, "rows_done": rows_done,
            "rows_max": PLANNED_ROWS, "time_and_cost": budget.check(PLANNED_ROWS - rows_done)}
    if budget.used + PLANNED_ROWS - rows_done > budget.max_forwards:
        raise GateError(f"forward plan exceeds the cumulative cap: {plan}")
    if args.dry_run:
        info["dry_run"] = True
        event(adir, "run_dry_run", **plan)
        return
    device = pre["env"]["device"]
    configure_torch(device)
    env = environment(device)
    keys = ("python", "torch", "torch_cuda", "transformers", "cudnn", "gpu", "driver", "gpu_uuid_private")
    if any(env.get(k) != pre["env"].get(k) for k in keys):
        raise GateError(f"runtime or device differs from the preflight in {[k for k in keys if env.get(k) != pre['env'].get(k)]}")
    for m in MODELS:
        if verify_assets(m) != pre["models"][m]["assets"]:
            raise GateError(f"{m}: model files differ from the preflight")
    start_used = budget.used
    try:
        run_matrix(adir, factory or (lambda m: hf_runner(m, device)), budget)
    finally:
        info["forwards"] = budget.used - start_used


def summarize(adir):
    """Offline rescore and reconciliation. Any problem makes the attempt invalid for inference."""
    prompts = load_prompts(adir)
    rows = read_jsonl(adir / "rows.jsonl")
    cand = read_json(adir / "candidate.json") if (adir / "candidate.json").exists() else {}
    status = read_json(adir / "run_status.json") if (adir / "run_status.json").exists() else {}
    answers = {p["id"]: p["answer"] for p in prompts if p["split"] == "D"}
    hans = read_json(adir / "confirmation_answers.json")
    disc = [p for p in prompts if p["split"] == "D"]
    conf = [p for p in prompts if p["split"] == "H"]
    groups_d, groups_h = sorted({p["group"] for p in disc}), sorted({p["group"] for p in conf})
    keys = Counter(r["key"] for r in rows)
    problems = []
    if dups := sorted(k for k, c in keys.items() if c > 1):
        problems.append(f"duplicate rows: {dups[:3]}")
    if failed := [r["key"] for r in rows if r["status"] != "ok"]:
        problems.append(f"failed rows: {failed[:3]}")
    for r in rows:
        gold = answers.get(r["prompt"], hans.get(r["prompt"]) if r["model"] in cand else None)
        if r["status"] == "ok" and gold is not None:
            pred, margin, rlogp, _ = score_digits(r["digit_logits"], gold)
            if (pred, margin, rlogp, gold) != (r["pred"], r["margin"], r["restricted_logprob"], r["gold"]):
                problems.append(f"offline rescore differs: {r['key']}")
    out = {"attempt": adir.name, "rows": len(rows), "models": {}}
    planned_all = set()
    for m, spec in MODELS.items():
        n = spec["blocks"]
        tab = defaultdict(dict)
        for r in rows:
            if r["model"] == m and keys[r["key"]] == 1:
                tab[r["arm"]][r["prompt"]] = r
        clean = group_scores(tab.get("C", {}), disc, answers)
        g_d = gate(clean, disc)
        planned = {f"{m}|C|{p['id']}" for p in disc}
        omitted = {}
        ms = {"discovery": {"gate": g_d}}
        if not g_d["valid"]:
            disposition = "invalid: clean discovery rows incomplete"
        elif not g_d["passed"]:
            disposition = "uninformative: discovery capability gate failed"
            omitted = {"discovery ablations": [80 * n, "discovery capability gate"], "confirmation": [320, "discovery capability gate"]}
        else:
            arms = [f"A{k:02d}" for k in range(n)]
            planned |= {f"{m}|{a}|{p['id']}" for a in arms for p in disc}
            effects = {k: effects_of(clean, group_scores(tab.get(a, {}), disc, answers), groups_d) for k, a in enumerate(arms)}
            ms["discovery"] |= {"effects": {f"A{k:02d}": None if e is None else dict(zip(("delta_L", "delta_T", "gap"), map(fx, e)))
                                            for k, e in effects.items()},
                                "describe": describe(tab, ["C"] + arms, disc, answers)}
            sealed = cand.get(m)
            if any(e is None for e in effects.values()):
                disposition = "invalid: discovery ablation rows incomplete"
            elif sealed is None:
                disposition = "invalid: discovery complete but no sealed candidate"
            elif (sealed["candidate"] != select_candidate(effects)
                  or sealed["discovery_rows_sha256"] != discovery_rows_sha(rows, m)):
                disposition = "invalid: sealed candidate or discovery digest differs"
            elif sealed["candidate"] is None:
                disposition = "no eligible discovery candidate (negative discovery finding)"
                omitted = {"confirmation": [320, "no eligible candidate"]}
                ms["discovery"]["candidate"] = None
            else:
                arm = f"A{sealed['candidate']:02d}"
                ms["discovery"]["candidate"] = sealed["candidate"]
                planned |= {f"{m}|C|{p['id']}" for p in conf}
                hc = group_scores(tab.get("C", {}), conf, hans)
                g_h = gate(hc, conf)
                cs = ms["confirmation"] = {"arm": arm, "gate": g_h}
                if not g_h["valid"]:
                    disposition = "invalid: clean confirmation rows incomplete"
                elif not g_h["passed"]:
                    disposition = "uninformative: confirmation capability gate failed"
                    omitted = {"confirmation candidate": [160, "confirmation capability gate"]}
                    cs["h1"] = "uninformative"
                else:
                    planned |= {f"{m}|{arm}|{p['id']}" for p in conf}
                    ha = group_scores(tab.get(arm, {}), conf, hans)
                    e = effects_of(hc, ha, groups_h)
                    if e is None:
                        disposition = "invalid: confirmation candidate rows incomplete"
                    else:
                        lo, hi = bootstrap(hc, ha, groups_h)
                        d_l, d_t, gap = e
                        support = d_t >= Fraction(3, 20) and d_l <= Fraction(1, 10) and gap >= Fraction(3, 20) and lo > 0
                        cs |= {"effects": dict(zip(("delta_L", "delta_T", "gap"), map(fx, e))),
                               "interval_95": [fx(lo), fx(hi)], "degenerate_interval": lo == hi,
                               "h1": "preliminary support" if support else (
                                   "inconclusive (interval includes zero)" if lo <= 0 <= hi else "missed threshold"),
                               "difficulty": difficulty_check(tab["C"], tab[arm], conf, hans),
                               "describe": describe(tab, ["C", arm], conf, hans)}
                        disposition = "confirmation complete"
        if disposition.startswith("invalid"):
            problems.append(f"{m}: {disposition}")
        if status.get(m, {}).get("disposition") != disposition:
            problems.append(f"{m}: run status {status.get(m, {}).get('disposition')!r} != recomputed {disposition!r}")
        present = {r["key"] for r in rows if r["model"] == m}
        missing, unexpected = sorted(planned - present), sorted(present - planned)
        if missing:
            problems.append(f"{m}: {len(missing)} planned rows missing, first {missing[0]}")
        if unexpected:
            problems.append(f"{m}: {len(unexpected)} unexpected rows, first {unexpected[0]}")
        planned_all |= planned
        ms |= {"disposition": disposition, "reconciliation": {
            "planned": len(planned), "completed_ok": sum(tab[a].get(k.split("|")[2], {}).get("status") == "ok"
                                                         for k in planned for a in [k.split("|")[1]]),
            "failed": sum(r["status"] != "ok" for r in rows if r["model"] == m), "missing": len(missing),
            "unexpected": len(unexpected), "omitted": omitted}}
        out["models"][m] = ms
    if stray := sorted(k for k in keys if k.split("|")[0] not in MODELS):
        problems.append(f"rows for unknown models: {stray[:3]}")
    out["problems"], out["valid"] = problems, not problems
    out["recurrence"] = not problems and all(out["models"][m].get("confirmation", {}).get("h1") == "preliminary support"
                                             for m in MODELS)
    return out


def figures(adir, summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    (adir / "figures").mkdir(exist_ok=True)
    for m, ms in summary["models"].items():
        eff = {k: v for k, v in ms["discovery"].get("effects", {}).items() if v}
        if not eff:
            continue
        idx = [int(k[1:]) for k in eff]
        fig, ax = plt.subplots(figsize=(7, 3.5))
        for key, label in (("delta_L", "lookup loss"), ("delta_T", "tracing loss"), ("gap", "gap (T - L)")):
            ax.plot(idx, [eff[k][key]["value"] for k in eff], marker="o", ms=3, label=label)
        ax.axhline(0, color="grey", lw=0.8)
        ax.set_xlabel("ablated block (zero-based)")
        ax.set_ylabel("accuracy change, clean - ablated")
        n = MODELS[m]["blocks"]
        top = ax.secondary_xaxis("top", functions=(lambda x: x / (n - 1), lambda r: r * (n - 1)))
        top.set_xlabel("relative depth i/(N-1)")
        ax.set_title(f"{m} discovery: signed single-block effects")
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(adir / "figures" / f"{m}_discovery.png", dpi=120)
        plt.close(fig)


def cmd_score(args, info):
    adir = attempt_dir(args.attempt)
    summary = summarize(adir)
    write_json(adir / "summary.json", summary)
    figures(adir, summary)
    for m, ms in summary["models"].items():
        print(f"{m}: {ms['disposition']}; h1={ms.get('confirmation', {}).get('h1')}; "
              f"rows ok {ms['reconciliation']['completed_ok']}/{ms['reconciliation']['planned']}")
    if summary["problems"]:
        raise CheckError(f"evidence invalid, no inference: {summary['problems'][:5]}")


def pct(f):
    return "n/a" if f is None else f"{100 * f['value']:.1f} pp ({f['exact']})"


def cmd_report(args, info):
    adir = attempt_dir(args.attempt)
    s = read_json(adir / "summary.json")
    lines = [f"# E001 v002 {s['attempt']} report", "",
             f"Rows: {s['rows']}. Evidence valid: {s['valid']}. Recurrence: {s['recurrence']}.", ""]
    if s["problems"]:
        lines += ["**Invalid evidence; no hypothesis inference.** Problems:", ""] + [f"- {x}" for x in s["problems"]] + [""]
    for m, ms in s["models"].items():
        d, rc = ms["discovery"], ms["reconciliation"]
        lines += [f"## {m} ({MODELS[m]['repo']}@{MODELS[m]['rev'][:12]})", "", f"- Disposition: {ms['disposition']}",
                  f"- Discovery gate: passed={d['gate']['passed']}, lookup {pct(d['gate'].get('lookup'))}, "
                  f"tracing {pct(d['gate'].get('tracing'))}", f"- Sealed candidate: {d.get('candidate')}",
                  f"- Rows: planned {rc['planned']}, ok {rc['completed_ok']}, failed {rc['failed']}, "
                  f"missing {rc['missing']}, unexpected {rc['unexpected']}, omitted {rc['omitted']}"]
        c = ms.get("confirmation")
        if c:
            e = c.get("effects") or {}
            lines += [f"- Confirmation {c['arm']}: gate passed={c['gate']['passed']}; H1: {c.get('h1')}",
                      f"- Held-out delta_L {pct(e.get('delta_L'))}, delta_T {pct(e.get('delta_T'))}, gap {pct(e.get('gap'))}",
                      f"- 95% interval: {[pct(x) for x in c.get('interval_95') or []]}, degenerate {c.get('degenerate_interval')}",
                      f"- Difficulty check: {c.get('difficulty')}"]
        lines.append("")
    lines += ["Selection bias: the discovery gap of the chosen block is biased upward; only the sealed holdout supports "
              "inference. No mechanism or general reasoning claim follows from the primary effect alone.", ""]
    text = "\n".join(lines)
    (adir / "report.md").write_text(text, encoding="utf-8", newline="\n")
    (ROOT / REPORTS).mkdir(parents=True, exist_ok=True)
    (ROOT / REPORTS / f"{s['attempt']}.md").write_text(text, encoding="utf-8", newline="\n")
    print(f"report: {REPORTS / (s['attempt'] + '.md')}; checksummed {write_sums(adir)} files")


def cmd_sync(args, info):
    adir = attempt_dir(args.attempt)
    dest = EVIDENCE / args.attempt
    shutil.copytree(adir, dest, dirs_exist_ok=True)
    bad = [p.relative_to(adir).as_posix() for p in adir.rglob("*")
           if p.is_file() and sha256_file(p) != sha256_file(dest / p.relative_to(adir))]
    if bad:
        raise CheckError(f"evidence copy differs: {bad}")
    print(f"synced {args.attempt} to {dest}")


COMMANDS = {"fixture": cmd_fixture, "prepare": cmd_prepare, "preflight": cmd_preflight, "run": cmd_run,
            "score": cmd_score, "report": cmd_report, "sync": cmd_sync}
STAGE_OF = {"prepare": "A", "preflight": "B", "run": "C"}


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fixture")
    for name in ("prepare", "preflight", "run"):
        p = sub.add_parser(name)
        p.add_argument("--attempt", required=True)
        p.add_argument("--approval", required=True)
        if name != "prepare":
            p.add_argument("--billing-start", required=True, help="UTC YYYYMMDDTHHMMSSZ when provider billing began")
            p.add_argument("--usd-per-hour", type=float, required=True, help="all-in hourly rate including tax")
            p.add_argument("--dry-run", action="store_true", help="check authorization, inputs and limits only")
        if name == "preflight":
            p.add_argument("--prior-download-bytes", type=int, default=0, help="remote bytes already downloaded")
    for name in ("score", "report", "sync"):
        sub.add_parser(name).add_argument("--attempt", required=True)
    args = ap.parse_args(argv)
    info, start, t0 = {}, now(), time.time()
    try:
        COMMANDS[args.cmd](args, info)
        rc = 0
    except GateError as e:
        print(f"GATE: {e}", file=sys.stderr)
        info["error"], rc = str(e), 2
    except Exception as e:
        traceback.print_exc()
        info["error"], rc = repr(e), 1
    stage, adir = STAGE_OF.get(args.cmd), info.get("adir")
    if stage and adir and adir.exists():
        record = {"stage": stage, "argv": sys.argv if argv is None else argv, "exit": rc, "start": start, "end": now(),
                  "seconds": time.time() - t0, "forwards": info.get("forwards", 0), "forwards_cumulative":
                  len((adir / "forwards.log").read_text().splitlines()) if (adir / "forwards.log").exists() else 0,
                  "download_bytes": info.get("download_bytes", 0), "attempt_bytes": dir_bytes(adir),
                  "approval": info.get("approval"), "code": code_identity(), "error": info.get("error"),
                  "env": environment("cuda" if stage != "A" and torch.cuda.is_available() else "cpu"),
                  "mean_forward_seconds": info.get("mean_forward_seconds"),
                  "peak_gpu_bytes": torch.cuda.max_memory_allocated() if torch.cuda.is_available() else None}
        record["dry_run"] = info.get("dry_run", False)
        (adir / "stages").mkdir(exist_ok=True)
        write_json(adir / "stages" / f"{stage}-{start}.json", record)
        if rc == 0 and not record["dry_run"]:
            write_json(adir / "stages" / f"{stage}.json", record)
        event(adir, "stage_end", stage=stage, exit=rc, error=info.get("error"))
    return rc


if __name__ == "__main__":
    sys.exit(main())
