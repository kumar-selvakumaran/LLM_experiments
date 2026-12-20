"""E002 Stage A CLI: preflight | preview | audit | view (see spec section 8.4)."""
import argparse
import sys

from .. import config  # noqa: F401  (environment first)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m llmexp_experiments.e002")
    sub = ap.add_subparsers(dest="stage", required=True)
    for name in ("preflight", "preview", "audit", "view"):
        p = sub.add_parser(name)
        p.add_argument("--attempt", required=True)
        if name == "view":
            p.add_argument("--host", default="127.0.0.1")
            p.add_argument("--port", type=int, default=0)
    a = ap.parse_args(argv)
    from . import evidence
    evidence.install_network_guard()
    if a.stage == "preflight":
        from . import preflight
        return preflight.run(a.attempt)
    if a.stage == "preview":
        from . import preview
        return preview.run(a.attempt)
    if a.stage == "audit":
        from . import audit
        return audit.run(a.attempt)
    from . import viewer
    return viewer.serve(a.attempt, a.host, a.port)


if __name__ == "__main__":
    sys.exit(main())
