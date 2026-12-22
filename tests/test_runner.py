from __future__ import annotations

import base64
import io
import subprocess
import sys
import tempfile
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, cast

import pytest

from opencode_sandboxed import runner
from opencode_sandboxed.runner import (
    SandboxedRun,
    find_free_port,
    handle_signal,
    run_sandboxed,
    show_server_log,
    split_launcher_args,
    stop_process,
    wait_for_server,
)


class _InfoHandler(BaseHTTPRequestHandler):
    expected_auth = ""

    def do_GET(self) -> None:  # noqa: N802
        if (
            self.path == "/api/info"
            and self.headers.get("Authorization") == self.expected_auth
        ):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")
        else:
            self.send_response(401)
            self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass


@pytest.fixture
def info_server() -> Iterator[str]:
    password = "secret-password"
    _InfoHandler.expected_auth = (
        "Basic " + base64.b64encode(f"opencode:{password}".encode()).decode()
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), _InfoHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture
def sleeping_proc() -> Iterator[subprocess.Popen[bytes]]:
    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        yield proc
    finally:
        stop_process(proc)


def test_split_launcher_args_routes_nono_flags_and_values() -> None:
    nono_args, opencode_args = split_launcher_args(
        [
            "--model",
            "fast",
            "--allow",
            "/data/shared",
            "--read=/data/readonly",
            "--allow-cwd",
            "--continue",
            "-a",
            "short",
        ]
    )
    assert nono_args == [
        "--allow",
        "/data/shared",
        "--read=/data/readonly",
        "--allow-cwd",
    ]
    assert opencode_args == ["--model", "fast", "--continue", "-a", "short"]


def test_split_launcher_args_supports_multi_value_nono_flags() -> None:
    nono_args, opencode_args = split_launcher_args(
        ["--env-credential-map", "github", "GH_TOKEN", "--model", "fast"]
    )
    assert nono_args == ["--env-credential-map", "github", "GH_TOKEN"]
    assert opencode_args == ["--model", "fast"]


def test_split_launcher_args_stops_at_double_dash() -> None:
    nono_args, opencode_args = split_launcher_args(
        ["--allow", "/data", "--", "--allow", "/not-for-sandbox"]
    )
    assert nono_args == ["--allow", "/data"]
    assert opencode_args == ["--", "--allow", "/not-for-sandbox"]


def test_find_free_port_returns_a_bindable_port() -> None:
    port = find_free_port()
    assert 1 <= port <= 65535


def test_wait_for_server_returns_ready_when_authorized(
    info_server: str, sleeping_proc: subprocess.Popen[bytes]
) -> None:
    assert wait_for_server(sleeping_proc, info_server, "secret-password") == 0


def test_wait_for_server_times_out_with_wrong_password(
    info_server: str, sleeping_proc: subprocess.Popen[bytes]
) -> None:
    assert wait_for_server(sleeping_proc, info_server, "wrong", timeout=0.1) == 1


def test_wait_for_server_reports_exited_process() -> None:
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    try:
        proc.wait(timeout=5)
        assert wait_for_server(proc, "http://127.0.0.1:1", "pw", timeout=0.5) == 2
    finally:
        stop_process(proc)


def test_wait_for_server_times_out_when_nothing_listens(
    sleeping_proc: subprocess.Popen[bytes],
) -> None:
    port = find_free_port()
    assert (
        wait_for_server(sleeping_proc, f"http://127.0.0.1:{port}", "pw", timeout=0.1)
        == 1
    )


def test_show_server_log_prints_tail_and_redacts_password(
    tmp_path: Path,
) -> None:
    log_path = tmp_path / "server.log"
    lines = [f"line {index} password=hunter2\n" for index in range(100)]
    log_path.write_text("".join(lines), encoding="utf-8")
    stream = io.StringIO()

    show_server_log(log_path, "hunter2", prog="demo", stream=stream)

    output = stream.getvalue()
    assert output.startswith("demo: last server log lines:\n")
    assert "hunter2" not in output
    assert "<redacted>" in output
    assert "line 19 " not in output
    assert "line 20 password=<redacted>" in output
    assert output.endswith("\n")


def test_show_server_log_ignores_missing_or_empty_files(
    tmp_path: Path,
) -> None:
    stream = io.StringIO()
    show_server_log(tmp_path / "missing.log", "pw", prog="demo", stream=stream)
    empty = tmp_path / "empty.log"
    empty.write_text("", encoding="utf-8")
    show_server_log(empty, "pw", prog="demo", stream=stream)
    assert stream.getvalue() == ""


def test_stop_process_terminates_running_process() -> None:
    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    stop_process(proc)
    assert proc.poll() is not None


def test_stop_process_handles_none_and_exited_process() -> None:
    stop_process(None)
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait(timeout=5)
    stop_process(proc)


def test_handle_signal_raises_system_exit() -> None:
    with pytest.raises(SystemExit) as excinfo:
        handle_signal(15, None)
    assert excinfo.value.code == 143


def test_run_sandboxed_reports_missing_command(
    capsys: pytest.CaptureFixture[str],
) -> None:
    result = run_sandboxed(
        SandboxedRun(
            prog="demo",
            argv=[],
            build_client_command=lambda url: ["true"],
            required_commands=("definitely-not-a-real-command-xyz",),
        )
    )
    assert result == 1
    assert (
        "demo: required command not found: definitely-not-a-real-command-xyz"
        in capsys.readouterr().err
    )


class _FakeProc:
    pid = 4242

    def __init__(self, returncode: int | None = None) -> None:
        self.returncode = returncode

    def poll(self) -> int | None:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def terminate(self) -> None:
        self.returncode = 0

    def kill(self) -> None:
        self.returncode = -9


def test_run_sandboxed_launches_server_then_client(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    popen_calls: list[tuple[list[str], dict[str, Any]]] = []
    procs = [_FakeProc(), _FakeProc(0)]
    created_logs: list[Path] = []
    real_mkstemp = tempfile.mkstemp

    def local_mkstemp(**kwargs: Any) -> tuple[int, str]:
        fd, name = real_mkstemp(dir=tmp_path, **kwargs)
        created_logs.append(Path(name))
        return fd, name

    def fake_popen(cmd: list[str], **kwargs: Any) -> _FakeProc:
        popen_calls.append((cmd, kwargs))
        return procs.pop(0)

    monkeypatch.setattr(runner, "find_free_port", lambda: 12345)
    monkeypatch.setattr(runner, "wait_for_server", lambda *a, **k: 0)
    monkeypatch.setattr(runner, "install_signal_handlers", lambda: None)
    monkeypatch.setattr(runner.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(runner.secrets, "token_hex", lambda n: "pw")
    monkeypatch.setattr(runner.tempfile, "mkstemp", local_mkstemp)

    result = run_sandboxed(
        SandboxedRun(
            prog="demo",
            argv=["--flag"],
            nono_args=["--allow", "/tmp/shared"],
            build_client_command=lambda url: ["client", "--server", url, "--flag"],
            set_server_password=True,
        )
    )

    assert result == 0
    assert len(popen_calls) == 2
    server_cmd, server_kwargs = popen_calls[0]
    assert server_cmd == [
        "nono",
        "run",
        "--profile",
        "my-opencode",
        "--allow-cwd",
        "--listen-port",
        "12345",
        "--allow",
        "/tmp/shared",
        "--",
        "opencode",
        "serve",
        "--hostname",
        "127.0.0.1",
        "--port",
        "12345",
    ]
    assert server_kwargs["env"]["OPENCODE_PASSWORD"] == "pw"
    assert server_kwargs["env"]["OPENCODE_SERVER_PASSWORD"] == "pw"
    assert server_kwargs["start_new_session"] is True

    client_cmd, client_kwargs = popen_calls[1]
    assert client_cmd == [
        "client",
        "--server",
        "http://127.0.0.1:12345",
        "--flag",
    ]
    assert client_kwargs["env"]["OPENCODE_PASSWORD"] == "pw"

    assert len(created_logs) == 1
    assert not created_logs[0].exists()
    assert "demo: server ready at http://127.0.0.1:12345 (pid 4242)" in (
        capsys.readouterr().err
    )


def test_run_sandboxed_reports_startup_failure_with_redacted_log(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    procs = [_FakeProc()]
    real_mkstemp = tempfile.mkstemp

    def local_mkstemp(**kwargs: Any) -> tuple[int, str]:
        return real_mkstemp(dir=tmp_path, **kwargs)

    def fake_popen(cmd: list[str], **kwargs: Any) -> _FakeProc:
        log_file = cast(Any, kwargs["stdout"])
        log_file.write("server failed with password=pw\n")
        log_file.flush()
        return procs.pop(0)

    monkeypatch.setattr(runner, "find_free_port", lambda: 12345)
    monkeypatch.setattr(runner, "wait_for_server", lambda *a, **k: 2)
    monkeypatch.setattr(runner, "install_signal_handlers", lambda: None)
    monkeypatch.setattr(runner.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(runner.secrets, "token_hex", lambda n: "pw")
    monkeypatch.setattr(runner.tempfile, "mkstemp", local_mkstemp)

    result = run_sandboxed(
        SandboxedRun(
            prog="demo",
            argv=[],
            build_client_command=lambda url: ["client"],
        )
    )

    err = capsys.readouterr().err
    assert result == 1
    assert "demo: sandboxed server exited before becoming ready" in err
    assert "password=<redacted>" in err
    assert "password=pw" not in err
    assert list(tmp_path.glob("*.log")) == []
