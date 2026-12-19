import hashlib
import json
import re
import subprocess
from fractions import Fraction
from pathlib import Path

import pytest
import torch

import e001_blocks as eb

SPEC_BYTES = subprocess.run(["git", "-C", str(eb.ROOT), "show", f"HEAD:{eb.SPEC}"], capture_output=True, check=True).stdout
SPEC_TEXT = SPEC_BYTES.decode("utf-8")
F = Fraction


def spec_block(marker):
    start = SPEC_TEXT.index("~~~text\n", SPEC_TEXT.index(marker)) + len("~~~text\n")
    return SPEC_TEXT[start:SPEC_TEXT.index("\n~~~", start)]


def gs(**groups):
    """Group scores from strings like 'LT' -> L and T fractions in halves, e.g. g1=(2, 1)."""
    return {g: {"L": F(l, 2), "T": F(t, 2)} for g, (l, t) in groups.items()}


# ---------- temp git repository with the frozen spec and approval records

class Repo:
    def __init__(self, root):
        self.root = root
        self.journal = root / eb.JOURNAL
        (root / Path(eb.SPEC).parent).mkdir(parents=True)
        self.journal.parent.mkdir(parents=True)
        (root / eb.SPEC).write_bytes(SPEC_BYTES)
        (root / ".gitignore").write_text("outputs/\nassets/\n", encoding="utf-8")
        (root / "uv.lock").write_text("lock\n", encoding="utf-8")
        self.journal.write_text("# Journey\n", encoding="utf-8")
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.commit("freeze")
        self.spec_commit = self.git("rev-parse", "HEAD").strip()

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                              capture_output=True, check=True, text=True).stdout

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)

    def approve(self, which, **over):
        stage = which
        rec = {"approval_id": f"E001-v002-{stage}", "stage": stage, "spec_commit": self.spec_commit,
               "spec_sha256": hashlib.sha256(SPEC_BYTES).hexdigest(), "max_new_charges_usd": 10 if stage != "A" else 0,
               "max_elapsed_minutes": 180, "max_download_bytes": 12 * 2**30, "max_disk_bytes": 25 * 2**30,
               "max_forwards": eb.FORWARD_CAP[stage], "approved": True} | over
        with open(self.journal, "a", encoding="utf-8") as f:
            f.write(f"\n## E001-v002-{stage}\n\nOwner approval.\n\n```json\n{json.dumps(rec, indent=2)}\n```\n")
        self.commit(f"approve {stage}")
        return rec


@pytest.fixture
def repo(tmp_path, monkeypatch):
    r = Repo(tmp_path / "repo")
    monkeypatch.setattr(eb, "ROOT", r.root)
    monkeypatch.setattr(eb, "OUTPUTS", r.root / "outputs" / "E001" / "v002")
    monkeypatch.setattr(eb, "ASSETS", r.root / "assets" / "E001")
    monkeypatch.setattr(eb, "EVIDENCE", tmp_path / "_evidence" / "E001" / "v002")
    return r


@pytest.fixture
def prepared(repo, monkeypatch):
    def no_network(*a, **k):
        raise AssertionError("network used")
    monkeypatch.setattr(eb.urllib.request, "urlopen", no_network)
    repo.approve("A")
    assert eb.main(["prepare", "--attempt", "R001", "--approval", "E001-v002-A"]) == 0
    return eb.OUTPUTS / "R001"


# ---------- B01 models and assets

def test_pins_and_revisions_match_spec():
    pins, model = {}, None
    for line in spec_block("Record raw SHA-256 of every downloaded file").splitlines():
        if line in ("Q", "S"):
            model = line
        else:
            name, pin = line.split()
            pins.setdefault(model, {})[name] = pin
    assert pins == {m: v["files"] for m, v in eb.MODELS.items()}
    for m, v in eb.MODELS.items():
        assert f"| {v['repo']} | {v['rev']} | {v['blocks']} |" in SPEC_TEXT


def test_file_digest_and_wrong_pin_rejected(tmp_path, monkeypatch):
    f = tmp_path / "x.json"
    f.write_bytes(b'{"a": 1}\n')
    blob = subprocess.run(["git", "hash-object", "--no-filters", str(f)], capture_output=True, text=True).stdout.strip()
    assert eb.file_digest(f, blob) == blob
    assert eb.file_digest(f, "0" * 64) == hashlib.sha256(f.read_bytes()).hexdigest()
    monkeypatch.setattr(eb, "ASSETS", tmp_path)
    (tmp_path / "Q").mkdir()
    f.replace(tmp_path / "Q" / "x.json")
    monkeypatch.setitem(eb.MODELS, "Q", eb.MODELS["Q"] | {"files": {"x.json": blob}})
    assert eb.verify_assets("Q")["x.json"]["pin"] == blob
    monkeypatch.setitem(eb.MODELS, "Q", eb.MODELS["Q"] | {"files": {"x.json": "f" * 40}})
    with pytest.raises(eb.CheckError):
        eb.verify_assets("Q")


@pytest.mark.parametrize("cfg", [
    {"architectures": ["Qwen2ForCausalLM"], "num_hidden_layers": 28, "auto_map": {"AutoModel": "x.Y"}},
    {"architectures": ["LlamaForCausalLM"], "num_hidden_layers": 28},
    {"architectures": ["Qwen2ForCausalLM"], "num_hidden_layers": 24}])
def test_remote_code_and_wrong_architecture_rejected(cfg):
    with pytest.raises(eb.CheckError):
        eb.check_config(cfg, "Q")
    eb.check_config({"architectures": ["Qwen2ForCausalLM"], "num_hidden_layers": 28}, "Q")


def test_local_safetensors_checkpoint_and_fast_tokenizer_load(tmp_path, monkeypatch):
    from tokenizers import Tokenizer, models
    from transformers import PreTrainedTokenizerFast
    d = tmp_path / "Q"
    tiny = eb.tiny_model("Q")
    tiny.config.architectures = ["Qwen2ForCausalLM"]
    tiny.save_pretrained(d, safe_serialization=True)
    vocab = {chr(i): i for i in range(32, 127)} | {"\n": 10}
    PreTrainedTokenizerFast(tokenizer_object=Tokenizer(models.BPE(vocab=vocab, merges=[]))).save_pretrained(d)
    files = {p.name: eb.sha256_file(p) for p in d.iterdir()}
    monkeypatch.setattr(eb, "ASSETS", tmp_path)
    monkeypatch.setitem(eb.MODELS, "Q", eb.MODELS["Q"] | {"blocks": 4, "files": files})
    runner = eb.hf_runner("Q", "cpu")
    ids, digits = eb.token_contract(runner.encode, eb.prompt_text("g", eb.FIXTURE))
    assert digits == [ord(str(d)) for d in range(10)]
    assert torch.equal(runner.logits(ids, "C"), eb.forward(tiny, ids, "cpu"))
    assert eb.parity_checks(runner.model, runner.encode, "cpu")["forwards"] == 10


# ---------- B02 generator and splits

def test_template_and_worked_fixture_match_spec():
    assert eb.TEMPLATE == spec_block("Literal template")
    assert eb.FIXTURE == spec_block("Worked fixture")
    env = eb.interpret(eb.FIXTURE)
    swapped = eb.interpret(eb.FIXTURE.replace("a = 3", "a = 7").replace("b = 7", "b = 3"))
    assert (env["a"], env["g"], swapped["a"], swapped["g"]) == (3, 3, 7, 7)


def test_golden_groups():
    d01, h40 = eb.make_group("D", 1), eb.make_group("H", 40)
    assert d01["programs"][0] == "a = 0\ng = 7\nh = a\nb = g\nf = b\ne = h\nc = e\nd = f"
    assert (d01["roots"][0], d01["positions"], d01["a0_first"]) == ((0, 7), [0, 2, 5, 6], True)
    assert h40["programs"][1] == "c = 9\nf = 7\na = c\nd = a\ne = f\nb = e\nh = b\ng = d"
    assert (h40["roots"][0], h40["positions"], h40["a0_first"]) == ((9, 7), [1, 4, 5, 6], False)


def test_split_is_deterministic_ordered_and_counterbalanced():
    prompts = eb.build_prompts()
    assert prompts == eb.build_prompts()
    assert len(prompts) == 240 and len({p["id"] for p in prompts}) == 240
    expected = [f"{s}{i:02d}-{v}-{c}" for s, n in (("D", 20), ("H", 40)) for i in range(1, n + 1) for v in (0, 1) for c in "LT"]
    assert [p["id"] for p in prompts] == expected
    by_group = {}
    for p in prompts:
        by_group.setdefault(p["group"], []).append(p)
        assert p["text"].endswith("Answer:") and p["answer"] == eb.interpret(p["text"].split("\n\n")[1])[p["query"]]
    for g, ps in by_group.items():
        i = int(g[1:])
        assert ps[0]["a0_first"] == (i % 2 == 1)
        assert ps[0]["answer"] == ps[1]["answer"] == (i - 1) % 10 != ps[2]["answer"] == ps[3]["answer"]
    for split in "DH":
        flags = [ps[0]["a0_first"] for g, ps in by_group.items() if g[0] == split]
        assert flags.count(True) == flags.count(False)


@pytest.mark.parametrize("program", ["a = __import__('os')", "a = b", "a = 1\na = 2", "a=1"])
def test_interpreter_rejects_unsupported_programs(program):
    with pytest.raises(ValueError):
        eb.interpret(program)


def test_duplicate_program_stops_with_ids(monkeypatch):
    real = eb.make_group
    monkeypatch.setattr(eb, "make_group", lambda s, i: real("D", 1) | {"group": f"{s}{i:02d}"})
    with pytest.raises(ValueError, match="D01-0 and D01-1|D01-0 and D02-0"):
        eb.build_prompts()


def test_token_boundary_contract():
    prompt = eb.prompt_text("g", eb.FIXTURE)
    ids, digits = eb.token_contract(eb.byte_encode, prompt)
    assert ids == eb.byte_encode(prompt) and digits == list(range(48, 58))
    merging = lambda s: eb.byte_encode(s[:-2]) + [1000] if s.endswith((":0", ":1")) else eb.byte_encode(s)
    with pytest.raises(eb.GateError, match="boundary"):
        eb.token_contract(merging, prompt)
    with pytest.raises(eb.GateError, match="distinct"):
        eb.token_contract(lambda s: eb.byte_encode(s.rstrip("0123456789")) + ([7] if s[-1].isdigit() else []), prompt)


# ---------- B03 intervention

@pytest.mark.parametrize("kind", ["Q", "S"])
def test_sham_bypass_and_restoration_parity(kind):
    model = eb.tiny_model(kind)
    rec = eb.parity_checks(model, eb.byte_encode, "cpu")
    assert rec["forwards"] == 10 and rec["arms"]["I"]["diff"] == 0
    assert all(a["restored_diff"] == 0 and a["ablation_diff"] > 0 for k, a in rec["arms"].items() if k != "I")
    assert rec["manual_head_diff"] <= eb.TOLERANCE
    assert all("forward" not in layer.__dict__ for layer in eb.blocks(model))


def test_bypass_that_runs_the_block_fails_closed(monkeypatch):
    real = eb.arm_context
    monkeypatch.setattr(eb, "arm_context", lambda model, arm: real(model, "C" if arm.startswith("A") else arm))
    with pytest.raises(eb.CheckError, match="call trace"):
        eb.parity_checks(eb.tiny_model("Q"), eb.byte_encode, "cpu")


def test_unrestored_block_fails_closed(monkeypatch):
    monkeypatch.setattr(eb, "restore", lambda layer: None)
    with pytest.raises(eb.CheckError):
        eb.parity_checks(eb.tiny_model("S"), eb.byte_encode, "cpu")


# ---------- B04 matrix, gates and candidate

def test_matrix_counts():
    assert eb.ESTIMATES["rows"] == {"Q": 2640, "S": 2320, "total": 4960}
    assert 80 * 29 == 2320 and 80 * 25 == 2000 and eb.PLANNED_ROWS == 4960
    assert eb.PLANNED_ROWS + 200 == eb.FORWARD_CAP["C"]
    assert sum(eb.ESTIMATES["preflight_forwards"].values()) <= eb.FORWARD_CAP["B"]


def test_gate_boundaries():
    prompts = [{"group": f"g{i}", "a0_first": i < 5} for i in range(10)]
    ok = gs(**{f"g{i}": (2 if i < 8 else 1, 2 if i in (0, 1, 2, 5, 6, 7) else 1) for i in range(10)})
    res = eb.gate(ok, prompts)
    assert (res["lookup"]["exact"], res["tracing"]["exact"]) == ("9/10", "4/5")
    assert res["passed"] and res["joint_tracing"] == {"A0-first": eb.fx(F(3, 5)), "B0-first": eb.fx(F(3, 5))}
    assert eb.gate(ok | gs(g2=(2, 1)), prompts)["passed"] is False          # A0-first joint 2/5
    edge = gs(**{f"g{i}": (2 if i < 6 else 1, 2 if i in (0, 1, 2, 5, 6, 7) else 1) for i in range(10)})
    assert eb.gate(edge, prompts)["lookup"]["exact"] == "4/5" and eb.gate(edge, prompts)["passed"]
    assert eb.gate(edge | gs(g5=(1, 2)), prompts)["passed"] is False      # lookup 3/4 < 4/5
    edge_t = ok | gs(g3=(2, 0), g4=(2, 0))
    assert eb.gate(edge_t, prompts)["tracing"]["exact"] == "7/10" and eb.gate(edge_t, prompts)["passed"]
    assert eb.gate(edge_t | gs(g8=(1, 0)), prompts)["passed"] is False    # tracing 13/20 < 7/10
    assert eb.gate(ok | {"g3": None}, prompts) == {"passed": False, "valid": False, "reason": "missing or failed clean rows"}


def test_candidate_rule_ties_and_thresholds():
    e = lambda l, t: (F(l), F(t), F(t) - F(l))
    assert eb.select_candidate({0: e("0", "0.15"), 1: e("0.1", "0.2")}) == 0      # boundary gap 0.15 eligible; 0.10 not
    assert eb.select_candidate({0: e("0.1", "0.25")}) == 0                         # boundary lookup loss 0.10 eligible
    assert eb.select_candidate({3: e("0", "0.25"), 1: e("0", "0.25")}) == 1        # full tie -> smaller index
    assert eb.select_candidate({0: e("0.1", "0.3"), 1: e("0.05", "0.25")}) == 0    # equal gap -> greater tracing loss
    assert eb.select_candidate({0: e("-0.2", "0.4"), 1: e("0", "0.3")}) == 0        # improvement on lookup allowed
    assert eb.select_candidate({0: e("0.11", "0.5"), 1: e("0", "0.14"), 2: None}) is None


# ---------- B05 metrics

def test_hand_scored_contrast():
    clean = gs(g1=(2, 2), g2=(2, 2))
    assert eb.effects_of(clean, gs(g1=(2, 1), g2=(2, 1)), ["g1", "g2"]) == (0, F(1, 2), F(1, 2))
    assert eb.effects_of(clean, gs(g1=(1, 1), g2=(1, 1)), ["g1", "g2"]) == (F(1, 2), F(1, 2), 0)
    assert eb.effects_of(clean, gs(g1=(2, 2)) | {"g2": None}, ["g1", "g2"]) is None


def test_digit_scoring_ties_margin_and_mass():
    logits = [0.0, 2.0, 2.0] + [0.0] * 7
    pred, margin, rlogp, lse = eb.score_digits(logits, 2)
    assert pred == 1 and margin == 0.0 and abs(rlogp - (2 - lse)) < 1e-12


def test_bootstrap_reproducible_and_degenerate():
    groups = [f"H{i:02d}" for i in range(1, 41)]
    clean = {g: {"L": F(1), "T": F(1)} for g in groups}
    abl = {g: {"L": F(1), "T": F(i % 3, 2)} for i, g in enumerate(groups)}
    assert eb.bootstrap(clean, abl, groups) == eb.bootstrap(clean, abl, groups)
    lo, hi = eb.bootstrap(clean, abl, groups)
    assert lo < hi
    assert eb.bootstrap(clean, clean, groups) == (0, 0)


def test_difficulty_subset_counts_matched_pairs():
    prompts = [{"group": f"G{i}", "variant": v} for i in range(12) for v in (0, 1)]
    answers = {f"G{i}-{v}-{c}": 3 for i in range(12) for v in (0, 1) for c in "LT"}
    row = lambda top, other=0.0: {"status": "ok", "digit_logits": [other] * 3 + [top] + [other] * 6}
    clean = {k: row(5.0 if k.endswith("L") else 5.5) for k in answers}
    clean["G0-0-T"] = row(9.0)                                     # margin gap 4 > 1: excluded
    abl = {k: row(5.0) if k.endswith("L") or k.startswith("G1-") else row(0.0, 1.0) for k in answers}
    out = eb.difficulty_check(clean, abl, prompts, answers)
    assert (out["pairs"], out["groups"], out["interpretable"]) == (23, 12, True)
    assert out["gap"]["exact"] == "21/23"


# ---------- B04-B07 end to end with a scripted runner

class FakeRunner:
    def __init__(self, model_id, adir, bad_block, log, fail_key=None):
        self.model_id, self.adir, self.bad, self.log, self.fail_key = model_id, adir, bad_block, log, fail_key
        self.encode = eb.byte_encode
        self.by_text = {p["text"]: p["id"] for p in eb.load_prompts(adir)}

    def logits(self, ids, arm):
        text = bytes(ids).decode()
        pid = self.by_text[text]
        sealed = (self.adir / "candidate.json").exists() and self.model_id in eb.read_json(self.adir / "candidate.json")
        self.log.append((self.model_id, arm, pid, sealed))
        program, var = text.split("\n\n")[1], re.search(r"value of (\w) after", text)[1]
        gold = eb.interpret(program)[var]
        noisy = int(hashlib.md5(program.encode()).hexdigest(), 16) % 3 != 0
        target = (gold + 1) % 10 if arm == f"A{self.bad:02d}" and pid.endswith("T") and noisy else gold
        out = torch.zeros(256, dtype=torch.float64)
        out[48 + target] = 5.0
        if f"{self.model_id}|{arm}|{pid}" == self.fail_key:
            out[0] = float("nan")
        return out

    def close(self):
        pass


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setitem(eb.MODELS, "Q", eb.MODELS["Q"] | {"blocks": 3})
    monkeypatch.setitem(eb.MODELS, "S", eb.MODELS["S"] | {"blocks": 2})


def run_fake(adir, log, max_forwards=5160, fail_key=None, bad=None):
    bad = bad or {"Q": 1, "S": 0}
    budget = eb.Budget(adir, "C", max_forwards)
    return eb.run_matrix(adir, lambda m: FakeRunner(m, adir, bad[m], log, fail_key), budget)


def test_end_to_end_order_seal_and_valid_score(prepared, small):
    log = []
    status = run_fake(prepared, log)
    assert status["Q"]["candidate"] == 1 and status["S"]["candidate"] == 0
    rows = eb.read_jsonl(prepared / "rows.jsonl")
    assert len(rows) == (80 * 4 + 320) + (80 * 3 + 320)
    q = [r["arm"] for r in rows if r["model"] == "Q"]
    assert q == ["C"] * 80 + ["A00"] * 80 + ["A01"] * 80 + ["A02"] * 80 + ["C"] * 160 + ["A01"] * 160
    d_ids = [p["id"] for p in eb.load_prompts(prepared) if p["split"] == "D"]
    assert [r["prompt"] for r in rows[:80]] == d_ids
    assert all(sealed == pid.startswith("H") for _, _, pid, sealed in log)
    s = eb.summarize(prepared)
    assert s["valid"] and s["problems"] == []
    assert s["models"]["Q"]["confirmation"]["h1"] == "preliminary support" and s["recurrence"]
    assert len(s["models"]["Q"]["discovery"]["describe"]) == 4
    assert s["models"]["Q"]["discovery"]["describe"]["A01"]["strata"]["A0-first"]["effects"]["gap"]["value"] > 0
    assert eb.main(["score", "--attempt", "R001"]) == 0
    assert eb.main(["report", "--attempt", "R001"]) == 0
    eb.verify_sums(prepared)
    assert (prepared / "figures" / "Q_discovery.png").exists()
    assert "Evidence valid: True" in (eb.ROOT / eb.REPORTS / "R001.md").read_text(encoding="utf-8")


def test_confirmation_inputs_locked_before_seal(prepared):
    with pytest.raises(eb.GateError, match="locked"):
        eb.confirmation_answers(prepared, "Q")


def test_no_candidate_and_capability_failure_dispositions(prepared, small):
    log = []
    status = run_fake(prepared, log, bad={"Q": 99, "S": 99})
    assert status["Q"]["candidate"] is None and status["Q"]["skipped"] == ["confirmation"]
    s = eb.summarize(prepared)
    assert s["valid"] and s["models"]["Q"]["disposition"].startswith("no eligible")
    assert set(s["models"]["Q"]["discovery"]["describe"]) == {"C", "A00", "A01", "A02"}
    assert s["models"]["Q"]["reconciliation"]["omitted"] == {"confirmation": [320, "no eligible candidate"]}


def test_capability_gate_failure_is_valid_uninformative(prepared, small, monkeypatch):
    monkeypatch.setattr(FakeRunner, "logits", lambda self, ids, arm: torch.zeros(256, dtype=torch.float64))
    status = run_fake(prepared, [])
    assert status["Q"]["disposition"].startswith("uninformative: discovery")
    s = eb.summarize(prepared)
    assert s["valid"] and s["models"]["S"]["reconciliation"]["planned"] == 80


@pytest.mark.parametrize("key", ["Q|C|D03-1-T", "Q|A02|D05-0-L", "S|C|H07-1-L"])
def test_nonfinite_row_stops_run_and_blocks_resume(prepared, small, key):
    with pytest.raises(eb.CheckError, match="non-finite"):
        run_fake(prepared, [], fail_key=key)
    assert eb.read_jsonl(prepared / "rows.jsonl")[-1]["key"] == key
    with pytest.raises(eb.CheckError, match="failed row"):
        run_fake(prepared, [])
    assert eb.summarize(prepared)["valid"] is False


def test_resume_after_forward_cap_matches_uninterrupted_run(prepared, small, tmp_path):
    with pytest.raises(eb.GateError, match="forward cap"):
        run_fake(prepared, [], max_forwards=500)
    assert len(eb.read_jsonl(prepared / "rows.jsonl")) == 500
    with pytest.raises(eb.GateError, match="forward cap"):
        run_fake(prepared, [], max_forwards=500)                  # cumulative: no reset on rerun
    run_fake(prepared, [], max_forwards=5160)
    rows = eb.read_jsonl(prepared / "rows.jsonl")
    assert len(rows) == 1200 and len({r["key"] for r in rows}) == 1200
    assert len((prepared / "forwards.log").read_text().splitlines()) == 1200
    assert eb.summarize(prepared)["valid"]


def corrupt(adir, how):
    rows = eb.read_jsonl(adir / "rows.jsonl")
    if how == "missing final row":
        rows = rows[:-1]
    elif how == "duplicate":
        rows.append(rows[5])
    elif how == "rescore":
        rows[3]["pred"] = (rows[3]["pred"] + 1) % 10
    elif how == "unexpected":
        rows.append(rows[0] | {"key": "Q|A09|D01-0-L", "arm": "A09"})
    (adir / "rows.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows), encoding="utf-8")
    if how == "seal":
        c = eb.read_json(adir / "candidate.json")
        c["Q"]["candidate"] = 2
        eb.write_json(adir / "candidate.json", c)
    if how == "status":
        (adir / "run_status.json").unlink()


@pytest.mark.parametrize("how", ["missing final row", "duplicate", "rescore", "unexpected", "seal", "status"])
def test_score_rejects_corrupted_evidence(prepared, small, how):
    run_fake(prepared, [])
    corrupt(prepared, how)
    s = eb.summarize(prepared)
    assert not s["valid"] and s["problems"] and not s["recurrence"]
    assert eb.main(["score", "--attempt", "R001"]) == 2
    assert (prepared / "summary.json").exists()


# ---------- B06 authorization, stages and limits

def test_prepare_writes_inputs_without_network(prepared):
    man = eb.read_json(prepared / "manifest.json")
    assert man["spec"]["sha256"] == hashlib.sha256(SPEC_BYTES).hexdigest()
    assert man["limits"]["max_forwards"] == 0 and man["planned_rows"] == 4960
    assert "answer" not in json.loads((prepared / "prompts.jsonl").read_text().splitlines()[-1])
    assert eb.read_json(prepared / "stages" / "A.json")["exit"] == 0
    eb.verify_prepared(prepared)
    assert eb.main(["prepare", "--attempt", "R001", "--approval", "E001-v002-A"]) == 2   # no overwrite


@pytest.mark.parametrize("change, match", [
    ({"approved": False}, "not an approval"), ({"spec_sha256": "0" * 64}, "SHA-256"),
    ({"max_forwards": 1}, "exceeds"), ({"stage": "B"}, "wrong stage"), ({"extra": 1}, "keys")])
def test_bad_approval_records_rejected(repo, change, match):
    repo.approve("A", **change)
    with pytest.raises(eb.GateError, match=match):
        eb.authorize("A", "E001-v002-A")


def test_unauthorized_or_out_of_order_stage_rejected(repo, prepared):
    with pytest.raises(eb.GateError, match="requires approval"):
        eb.authorize("A", "E001-v002-B")
    with pytest.raises(eb.GateError, match="0 journal headings"):
        eb.authorize("B", "E001-v002-B", prepared)
    repo.approve("C")
    with pytest.raises(eb.GateError, match="stage B has not completed"):
        eb.authorize("C", "E001-v002-C", prepared)
    (repo.root / "stray.txt").write_text("x")
    with pytest.raises(eb.GateError, match="not clean"):
        eb.authorize("C", "E001-v002-C", prepared)


def test_preflight_dry_run_checks_limits_without_completing_stage(repo, prepared):
    repo.approve("B")
    args = ["preflight", "--attempt", "R001", "--approval", "E001-v002-B", "--billing-start", eb.now(),
            "--usd-per-hour", "2.5", "--dry-run"]
    assert eb.main(args) == 0
    assert not (prepared / "stages" / "B.json").exists()
    assert any(json.loads(line)["event"] == "preflight_dry_run" for line in (prepared / "events.jsonl").read_text().splitlines())
    assert eb.main(args[:-3] + ["--usd-per-hour", "2.5", "--prior-download-bytes", str(6 * 2**30), "--dry-run"]) == 2


def test_run_requires_identical_behavior_files(repo, prepared):
    repo.approve("B")
    eb.write_json(prepared / "stages" / "B.json", {"exit": 0, "mean_forward_seconds": 0.05})
    eb.write_json(prepared / "checks" / "preflight.json", {"code": eb.code_identity(), "env": {}, "models": {}})
    repo.approve("C")
    base = ["run", "--attempt", "R001", "--approval", "E001-v002-C", "--billing-start", eb.now(), "--usd-per-hour", "2"]
    assert eb.main(base + ["--dry-run"]) == 0
    (repo.root / "uv.lock").write_text("changed\n")
    repo.commit("change lock")
    assert eb.main(base + ["--dry-run"]) == 2


def test_budget_time_cost_and_ledger(tmp_path):
    start = "20261219T000000Z"
    t0 = eb.datetime.strptime(start, "%Y%m%dT%H%M%SZ").replace(tzinfo=eb.timezone.utc).timestamp()
    clock = [t0 + 60 * 60]
    b = eb.Budget(tmp_path, "C", 3, start, 2.0, 10.0, 180, mean_seconds=1.0, clock=lambda: clock[0])
    assert b.check(0)["projected_usd"] == pytest.approx(3.0)
    with pytest.raises(eb.GateError, match="time or cost"):
        b.check(5000)                                           # 60 + 104 min > 150
    b_pre = eb.Budget(tmp_path / "pre", "B", 200, start, 2.0, 10.0, 60, mean_seconds=1.0, clock=lambda: t0 + 30 * 60)
    proj = eb.c_projection(b_pre.estimate(4960))                # B's 60-minute cap is not applied to C work
    assert proj["projected_minutes"] == pytest.approx(30 + 4960 * 1.25 / 60) and proj["fits_proposed"] is True
    assert eb.c_projection(b_pre.estimate(8000))["fits_proposed"] is False
    for _ in range(3):
        b.charge()
    with pytest.raises(eb.GateError, match="forward cap"):
        b.charge()
    assert eb.Budget(tmp_path, "C", 5).used == 3                # ledger persists
    clock[0] = t0 + 151 * 60
    with pytest.raises(eb.GateError, match="time or cost"):                # C keeps 30 of 180 minutes in reserve
        eb.Budget(tmp_path, "C", 9, start, 2.0, 10.0, 180, clock=lambda: clock[0]).charge()
    b_stage = lambda minutes, usd: eb.Budget(tmp_path / "b", "B", 9, start, 2.0, usd, 60, clock=lambda: t0 + minutes * 60)
    (tmp_path / "b").mkdir()
    b_stage(59, 5.0).charge()                                               # B: no reserve inside its 60 minutes
    with pytest.raises(eb.GateError, match="time or cost"):
        b_stage(61, 5.0).charge()
    with pytest.raises(eb.GateError, match="time or cost"):
        b_stage(1, 1.0).charge()                                            # (1 + 30) / 60 * 2 = 1.03 > 1


class FakeResponse:
    def __init__(self, data, length=None):
        self.data, self.headers = data, {"Content-Length": str(len(data) if length is None else length)}

    def read(self, n):
        chunk, self.data = self.data[:n], self.data[n:]
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_fetch_assets_verifies_and_enforces_download_cap(repo, prepared, monkeypatch):
    payload = b"x" * (3 << 20)
    pin = hashlib.sha256(payload).hexdigest()
    monkeypatch.setitem(eb.MODELS, "Q", eb.MODELS["Q"] | {"files": {"model.safetensors": pin}})
    budget = eb.Budget(prepared, "B", 200)
    with pytest.raises(eb.GateError, match="download cap"):
        eb.fetch_assets("Q", prepared, budget, 2 << 20, 2**40, opener=lambda url, timeout: FakeResponse(payload, 0))
    with pytest.raises(eb.GateError, match="would exceed"):
        eb.fetch_assets("Q", prepared, budget, 2**40, 1, opener=lambda url, timeout: FakeResponse(payload))
    eb.fetch_assets("Q", prepared, budget, 2**40, 2**40, opener=lambda url, timeout: FakeResponse(payload))
    assert eb.verify_assets("Q")["model.safetensors"]["sha256"] == pin
    assert eb.downloaded_bytes(prepared) == (3 << 20) + (3 << 20)    # received bytes count even when refused
    bad = eb.MODELS["Q"] | {"files": {"model.safetensors": "0" * 64}}
    monkeypatch.setitem(eb.MODELS, "Q", bad)
    (eb.ASSETS / "Q" / "model.safetensors").unlink()
    with pytest.raises(eb.CheckError, match="do not match"):
        eb.fetch_assets("Q", prepared, budget, 2**40, 2**40, opener=lambda url, timeout: FakeResponse(payload))


# ---------- B07 evidence

def test_checksums_detect_tampering_and_sync_verifies(prepared):
    eb.write_sums(prepared)
    eb.verify_sums(prepared)
    assert eb.main(["sync", "--attempt", "R001"]) == 0
    assert (eb.EVIDENCE / "R001" / "manifest.json").read_bytes() == (prepared / "manifest.json").read_bytes()
    (prepared / "prompts.jsonl").write_bytes(b"tampered\n")
    with pytest.raises(eb.CheckError, match="prompts.jsonl"):
        eb.verify_sums(prepared)
    with pytest.raises(eb.GateError):
        eb.verify_prepared(prepared)


def test_fixture_command_passes(tmp_path, monkeypatch):
    monkeypatch.setattr(eb, "OUTPUTS", tmp_path)
    assert eb.main(["fixture"]) == 0
    assert set(eb.read_json(tmp_path / "fixture" / "checks.json")["models"]) == {"Q", "S"}
