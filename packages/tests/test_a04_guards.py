"""A04/A06/A07 regression tests for the security watcher's fixes. Blocked targets are reserved names and the
TEST-NET-1 documentation address 192.0.2.1 (unroutable); a guard regression could at most send a DNS query for them."""
import asyncio
import http.client
import json
import os
import socket
import threading

import pytest
from platformdirs import user_data_path

from llmexp_experiments import config
from llmexp_experiments.e002 import audit, evidence, viewer
from llmexp_harness import runner

BLOCKED = "192.0.2.1"


@pytest.mark.parametrize("call", ["getaddrinfo", "gethostbyname", "gethostbyaddr", "getnameinfo"])
def test_guard_blocks_name_lookups(call):
    """W1/F7: in-process name and reverse lookups of non-loopback hosts are refused before any packet."""
    args = {"getaddrinfo": ("example.invalid", 80), "gethostbyname": ("example.invalid",),
            "gethostbyaddr": (BLOCKED,), "getnameinfo": ((BLOCKED, 80), 0)}[call]
    with pytest.raises(PermissionError, match="network guard"):
        getattr(socket, call)(*args)


def test_guard_blocks_tcp_connect_and_udp_send():
    """W1: non-loopback TCP connect and UDP sendto are refused."""
    with socket.socket() as s, pytest.raises(PermissionError, match="network guard"):
        s.connect((BLOCKED, 9))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s, pytest.raises(PermissionError, match="network guard"):
        s.sendto(b"x", (BLOCKED, 9))


def test_guard_blocks_asyncio_connect():
    """W1: asyncio connects (IOCP on Windows, which bypasses the socket.connect audit event) are refused."""
    async def go():
        await asyncio.open_connection(BLOCKED, 9)
    with pytest.raises(OSError, match="network guard"):
        asyncio.run(go())


def test_guard_allows_loopback():
    """W1: loopback stays usable (mock endpoint, viewer)."""
    with socket.socket() as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen()
        with socket.create_connection(srv.getsockname(), timeout=5):
            pass


def test_telemetry_and_app_data_local():
    """W2/F1: every tracing switch off, OpenTelemetry disabled, Inspect telemetry hooks removed, and framework
    app data (Inspect traces, sample buffers) resolved inside the git-ignored project scratch folder."""
    for k in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2"):
        assert os.environ[k] == "false", k
    assert os.environ["OTEL_SDK_DISABLED"] == "true"
    assert "INSPECT_TELEMETRY" not in os.environ and "INSPECT_API_KEY_OVERRIDE" not in os.environ
    assert user_data_path("inspect_ai").resolve().is_relative_to(config.SCRATCH.resolve())


def test_edge_and_docker_flags():
    """W3/F6: headless Edge has no usable DNS or proxy route; worker runs never pull from a registry."""
    f = viewer.EDGE_FLAGS
    assert "--host-resolver-rules=MAP * ~NOTFOUND" in f and "--proxy-server=127.0.0.1:9" in f
    assert "--disable-background-networking" in f
    assert "--pull=never" in runner.run_args("e002w-test")


def _get(port, path, host=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request("GET", path, headers={"Host": host} if host else {})
    r = c.getresponse()
    body = r.read()
    c.close()
    return r.status, body


def test_viewer_rejects_foreign_host_and_listing(tmp_path):
    """N2: requests with a foreign Host header get 403 (DNS rebinding); directory listings get 404."""
    (tmp_path / "index.html").write_text("<p>ok</p>", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    srv = viewer.make_server(tmp_path, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        assert _get(port, "/index.html", host="attacker.example")[0] == 403
        assert _get(port, "/sub/")[0] == 404
        assert _get(port, "/index.html") == (200, b"<p>ok</p>")
    finally:
        srv.shutdown()
        srv.server_close()


def test_write_once_refuses_overwrite(tmp_path):
    """W7/N1: evidence files are created once and never replaced."""
    p = tmp_path / "x.json"
    evidence.write_once(p, {"a": 1})
    with pytest.raises(FileExistsError):
        evidence.write_once(p, {"a": 2})
    assert json.loads(p.read_text(encoding="utf-8")) == {"a": 1}


def test_reconcile_detects_feedback_not_sent(controls):
    """W8: the audit fails when the tool message the model received differs from the recorded feedback."""
    run = controls["C02-exact-feedback"]
    assert audit.reconcile_errors(run["events"], run["eval"]) == []
    events = json.loads(json.dumps(run["events"]))
    next(e for e in events if e["type"] == "submission")["feedback"] += " tampered"
    errs = audit.reconcile_errors(events, run["eval"])
    assert errs and all("on the wire" in e for e in errs)
