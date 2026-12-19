"""ARCH-001 / AUD-071 / AUD-135: AZChat default port 8878 collides with AZHub and AZBrowser."""

from __future__ import annotations

import socket

import pytest

from azchat import cli, ui


def _free_base() -> int:
    for _ in range(50):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        base = s.getsockname()[1]
        s.close()
        if base > 65000:
            continue
        held, ok = [], True
        try:
            for p in range(base, base + 3):
                t = socket.socket()
                t.bind(("127.0.0.1", p))
                held.append(t)
        except OSError:
            ok = False
        finally:
            for t in held:
                t.close()
        if ok:
            return base
    pytest.skip("no free port block")


def _occupy(port: int) -> socket.socket:
    s = socket.socket()
    s.bind(("127.0.0.1", port))
    s.listen(1)
    return s


def _serve_bound(monkeypatch, argv):
    seen = {}

    def fake_forever(self, *a, **k):
        seen["port"] = self.server_address[1]
        raise KeyboardInterrupt

    monkeypatch.setattr(ui.ThreadingHTTPServer, "serve_forever", fake_forever)
    rc = cli.main(argv)
    return seen.get("port"), rc


def test_default_port_used_when_free(monkeypatch, capsys):
    base = _free_base()
    # Pretend `base` is the documented default by passing no --port and patching the default.
    port, rc = _serve_bound_default(monkeypatch, base)
    assert rc == 0
    assert port == base
    assert f"Open http://127.0.0.1:{base}/" in capsys.readouterr().out


def _serve_bound_default(monkeypatch, base):
    """Run `azchat ui` with no --port, with the documented default pointed at `base`."""
    seen = {}

    def fake_forever(self, *a, **k):
        seen["port"] = self.server_address[1]
        raise KeyboardInterrupt

    monkeypatch.setattr(ui.ThreadingHTTPServer, "serve_forever", fake_forever)
    real_choice = ui.cli_port_choice

    def choice(port, default_port, argv=None, env_names=()):
        chosen, fallback = real_choice(port, default_port, argv=argv, env_names=env_names)
        return (base if fallback else chosen), fallback

    monkeypatch.setattr(ui, "cli_port_choice", choice)
    rc = cli.main(["ui"])
    return seen.get("port"), rc


def test_default_falls_back_when_busy(monkeypatch, capsys):
    base = _free_base()
    blocker = _occupy(base)
    try:
        port, rc = _serve_bound_default(monkeypatch, base)
    finally:
        blocker.close()
    assert rc == 0
    assert port == base + 1
    out = capsys.readouterr().out
    assert f"Open http://127.0.0.1:{base + 1}/" in out
    assert f"Port {base} is already in use" in out


def test_explicit_busy_port_fails_closed(monkeypatch, capsys):
    base = _free_base()
    blocker = _occupy(base)
    try:
        port, rc = _serve_bound(monkeypatch, ["ui", "--port", str(base)])
    finally:
        blocker.close()
    assert rc != 0
    assert port is None
    err = capsys.readouterr()
    text = err.out + err.err
    assert "already in use" in text


def test_explicit_free_port_is_used(monkeypatch):
    base = _free_base()
    port, rc = _serve_bound(monkeypatch, ["ui", "--port", str(base)])
    assert rc == 0
    assert port == base
