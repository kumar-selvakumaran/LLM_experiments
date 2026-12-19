"""Central E002 paths and constants. Import before any framework so caches and tracing stay local and off."""
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
PACKAGES = REPO / "packages"
SPEC = REPO / "experiments" / "E002-contour-depth" / "v001" / "spec.md"
SPEC_SHA256 = "a464f5a961cca2018d553e2577a2485e978a5055c2e62904e7d6aa1d59cf461c"  # journal E002-v001-A freeze
SCRATCH = REPO / "scratch"
FORMAL_OUTPUTS = REPO / "outputs" / "E002" / "v001"
OUTPUTS = Path(os.environ.get("E002_OUTPUTS") or FORMAL_OUTPUTS).resolve()  # override: dev/tests only
if os.environ.get("E002_OUTPUTS") and not OUTPUTS.is_relative_to(SCRATCH.resolve()):
    raise SystemExit("E002_OUTPUTS must be inside the git-ignored scratch/ folder")
APPDATA = SCRATCH / "cache" / "appdata"  # Inspect traces, sample buffers and view state stay in the project
UV_CACHE = SCRATCH / "cache" / "uv"
INSPECT_CACHE = SCRATCH / "cache" / "inspect"

CAPS = {"download_bytes": 2 * 1024**3, "disk_bytes": 10 * 1024**3, "verification_s": 180 * 60}  # I006 A08-M1: 180 min
# I006 A08-M1: verification time counts every formal, dev and ad hoc attempt ledger, plus unledgered time: the I005
# dispatch diagnostic (117 s) and a conservative 1500 s for browser/screenshot checks and start-up outside ledgers.
DEV_LEDGER_PARENT = SCRATCH / "dev"  # every A###/ledger.jsonl under each of its folders counts (dev, ad hoc, older roots)
UNLEDGERED_VERIFICATION_S = 117 + 1500
MOCK_MODEL = "openai-api/mock/e002-scripted"
MOCK_MODEL_NAME = "e002-scripted"
MOCK_API_KEY = "local-mock-no-credential"
BUDGET = 100
BASE_IMAGE = "python@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf"
EDGE = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
DIRECT_PINS = {"deepagents": "0.7.53", "inspect-ai": "0.3.298", "pydantic-monty": "1.7.0", "langchain-openai": "1.8.11"}

os.environ.setdefault("UV_CACHE_DIR", str(UV_CACHE))
os.environ.setdefault("INSPECT_CACHE_DIR", str(INSPECT_CACHE))
os.environ["WIN_PD_OVERRIDE_LOCAL_APPDATA"] = str(APPDATA)  # platformdirs on Windows
os.environ["XDG_DATA_HOME"] = str(APPDATA / "data")  # platformdirs elsewhere
os.environ["XDG_CACHE_HOME"] = str(APPDATA / "cache")
os.environ["XDG_STATE_HOME"] = str(APPDATA / "state")
for _k in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2"):
    os.environ[_k] = "false"
for _k in ("INSPECT_TELEMETRY", "INSPECT_API_KEY_OVERRIDE"):
    os.environ.pop(_k, None)
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["INSPECT_LOG_MODEL_API"] = "1"
