"""In-container worker: one JSON request per stdin line, one bounded JSON response per stdout line.

Each request runs in a fresh Monty checkout with fixed limits and a deterministic OS policy.
No os handler, external functions, mounts or telemetry are configured.
"""
import datetime
import json
import sys

import pydantic_monty as pm

MAX_REQUEST = 256 * 1024  # 16 KiB of code is at most 96 KiB once JSON-escaped
MAX_OUTPUT = 64 * 1024
MAX_RESPONSE = 68 * 1024  # whole serialized reply line; the runner reads up to 72 KiB
MAX_DIAG = 2000
LIMITS = {"max_feed_duration_secs": 1.0, "max_memory": 67108864, "max_total_sleep_secs": 0}
POLICY = {
    "datetime": datetime.datetime(2000, 1, 1, tzinfo=datetime.timezone.utc),
    "timezone": "utc",
    "sleep": "zero",
    "process_time": "zero",
    "random_start": {"seed": 0},
}


class Unsupported(Exception):
    pass


def to_json(v, depth=0):
    if depth > 64:
        raise Unsupported("nesting too deep")
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, (list, tuple)):
        return [to_json(x, depth + 1) for x in v]
    raise Unsupported(type(v).__name__)


def reply(obj):
    text = json.dumps(obj)
    if len(text) > MAX_RESPONSE:
        text = json.dumps({"status": "execution_failed", "kind": "output_too_large", "diag": f"reply {len(text)} bytes"})
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def run(m, code):
    printed = []

    def on_print(*args):
        if sum(len(p) for p in printed) < MAX_DIAG:
            printed.append(" ".join(str(a) for a in args)[:MAX_DIAG])

    try:
        with m.checkout(limits=LIMITS, os_policy=POLICY) as s:
            out = s.feed_run(code, print_callback=on_print)
    except pm.MontySyntaxError as e:
        return {"status": "execution_failed", "kind": "syntax", "diag": str(e)[:MAX_DIAG]}
    except pm.MontyRuntimeError as e:
        return {"status": "execution_failed", "kind": "runtime", "diag": str(e)[:MAX_DIAG]}
    except pm.MontyError as e:
        return {"status": "execution_failed", "kind": type(e).__name__, "diag": str(e)[:MAX_DIAG]}
    try:
        value = to_json(out)
    except Unsupported as e:
        return {"status": "unsupported_output", "diag": str(e)[:MAX_DIAG]}
    text = json.dumps(value)
    if len(text.encode("utf-8")) > MAX_OUTPUT:
        return {"status": "execution_failed", "kind": "output_too_large", "diag": f"{len(text)} bytes"}
    return {"status": "ok", "value": value, "printed": "".join(printed)[:MAX_DIAG]}


def main():
    with pm.Monty() as m:
        reply({"ready": True})
        while True:
            line = sys.stdin.readline(MAX_REQUEST + 2)
            if not line:
                return
            try:
                code = json.loads(line)["code"]
                if not isinstance(code, str):
                    raise ValueError("code must be a string")
            except Exception as e:
                reply({"status": "bad_request", "diag": str(e)[:MAX_DIAG]})
                continue
            reply(run(m, code))


if __name__ == "__main__":
    main()
