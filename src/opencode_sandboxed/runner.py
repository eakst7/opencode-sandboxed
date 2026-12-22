"""Shared machinery for launching an OpenCode server inside a nono sandbox."""

from __future__ import annotations

import base64
import contextlib
import http.client
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO
from urllib.parse import urlparse

PROFILE = "my-opencode"
STARTUP_TIMEOUT_SECONDS = 30.0

# Long options accepted by ``nono run`` and how many values each consumes.
# Mirrors ``nono run --help``; short options are not intercepted.
NONO_RUN_FLAG_ARITY: Mapping[str, int] = {
    "allow": 1,
    "read": 1,
    "write": 1,
    "allow-file": 1,
    "read-file": 1,
    "write-file": 1,
    "allow-unix-socket": 1,
    "allow-unix-socket-bind": 1,
    "allow-unix-socket-dir": 1,
    "allow-unix-socket-dir-bind": 1,
    "allow-unix-socket-subtree": 1,
    "allow-unix-socket-subtree-bind": 1,
    "bypass-protection": 1,
    "suppress-save-prompt": 1,
    "allow-cwd": 0,
    "workdir": 1,
    "block-net": 0,
    "network-profile": 1,
    "allow-domain": 1,
    "deny-domain": 1,
    "listen-port": 1,
    "open-port": 1,
    "allow-connect-port": 1,
    "upstream-proxy": 1,
    "upstream-bypass": 1,
    "proxy-port": 1,
    "proxy-ca-validity": 1,
    "credential": 1,
    "allow-endpoint": 1,
    "env-credential": 1,
    "env-credential-map": 2,
    "allow-command": 1,
    "block-command": 1,
    "silent": 0,
    "theme": 1,
    "log-file": 1,
    "profile": 1,
    "allow-launch-services": 0,
    "allow-gpu": 0,
    "strict-broker-path": 0,
    "sandbox-policy": 1,
    "isolate": 1,
    "allow-http2": 0,
    "extends": 1,
    "config": 1,
    "verbose": 0,
    "dry-run": 0,
    "detached": 0,
    "host": 1,
    "host-session": 1,
    "no-approval-view": 0,
    "detach-timeout": 1,
    "skip-dir": 1,
    "no-diagnostics": 0,
    "diagnostics-json": 0,
    "startup-timeout": 1,
    "network-denial-audit-rate": 1,
    "network-denial-audit-burst": 1,
    "no-audit": 0,
    "no-audit-integrity": 0,
    "audit-integrity": 0,
    "audit-sign-key": 1,
    "trust-override": 0,
    "name": 1,
    "capability-elevation": 0,
    "help": 0,
    "memory": 1,
    "max-processes": 1,
    "rollback": 0,
    "no-rollback-prompt": 0,
    "no-rollback": 0,
    "rollback-exclude": 1,
    "rollback-include": 1,
    "rollback-all": 0,
    "rollback-dest": 1,
    "record": 0,
    "record-required": 0,
    "record-file": 1,
    "deliver-to": 1,
}


def split_launcher_args(
    argv: Sequence[str],
) -> tuple[list[str], list[str]]:
    """Split launcher arguments into nono flags and opencode arguments.

    Long options understood by ``nono run`` (and their values) are returned
    first so they can be passed to the sandbox. Everything else is returned
    second for the launched OpenCode client. Arguments after ``--`` always go
    to OpenCode.
    """
    nono_args: list[str] = []
    opencode_args: list[str] = []
    index = 0

    while index < len(argv):
        arg = argv[index]
        index += 1

        if arg == "--":
            opencode_args.append(arg)
            opencode_args.extend(argv[index:])
            break

        if arg.startswith("--") and len(arg) > 2:
            raw_name, separator, _value = arg[2:].partition("=")
            if raw_name in NONO_RUN_FLAG_ARITY:
                arity = NONO_RUN_FLAG_ARITY[raw_name]
                nono_args.append(arg)
                if separator:
                    arity = max(arity - 1, 0)
                for _ in range(arity):
                    if index >= len(argv):
                        break
                    nono_args.append(argv[index])
                    index += 1
                continue

        opencode_args.append(arg)

    return nono_args, opencode_args


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for_server(
    proc: subprocess.Popen[bytes],
    url: str,
    password: str,
    *,
    timeout: float = STARTUP_TIMEOUT_SECONDS,
) -> int:
    """Return 0 once ready, 1 on timeout, or 2 if the server process exits."""
    parsed = urlparse(url)
    auth = base64.b64encode(f"opencode:{password}".encode()).decode()
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return 2

        conn = http.client.HTTPConnection(
            parsed.hostname or "127.0.0.1", parsed.port, timeout=1
        )
        try:
            conn.request("GET", "/api/info", headers={"Authorization": f"Basic {auth}"})
            response = conn.getresponse()
            response.read()
            if response.status == 200:
                return 0
        except (OSError, http.client.HTTPException):
            pass
        finally:
            conn.close()

        time.sleep(0.2)

    return 1


def show_server_log(
    log_path: Path,
    password: str,
    *,
    prog: str,
    stream: TextIO | None = None,
) -> None:
    try:
        with log_path.open(encoding="utf-8", errors="replace") as log_file:
            lines = log_file.readlines()
    except OSError:
        return

    if not lines:
        return

    output = sys.stderr if stream is None else stream
    print(f"{prog}: last server log lines:", file=output)
    tail = "".join(lines[-80:]).replace(password, "<redacted>")
    output.write(tail)
    if not tail.endswith("\n"):
        output.write("\n")


def stop_process(proc: subprocess.Popen[bytes] | None, timeout: float = 5.0) -> None:
    if proc is None or proc.poll() is not None:
        return

    try:
        proc.terminate()
    except ProcessLookupError:
        return

    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except ProcessLookupError:
            return
        proc.wait()


def handle_signal(signum: int, _frame: object) -> None:
    raise SystemExit(128 + signum)


def install_signal_handlers() -> None:
    signals = [signal.SIGINT, signal.SIGTERM]
    sighup = getattr(signal, "SIGHUP", None)
    if sighup is not None:
        signals.append(sighup)
    for sig in signals:
        signal.signal(sig, handle_signal)


@dataclass(frozen=True)
class SandboxedRun:
    """Parameters for launching a server in nono and a client against it."""

    prog: str
    argv: Sequence[str]
    build_client_command: Callable[[str], list[str]]
    nono_args: Sequence[str] = ()
    build_client_env: Callable[[dict[str, str]], dict[str, str]] | None = None
    set_server_password: bool = False
    extra_server_env: Mapping[str, str] = field(default_factory=dict)
    required_commands: Sequence[str] = ("nono", "opencode")
    profile: str = PROFILE
    startup_timeout: float = STARTUP_TIMEOUT_SECONDS


def run_sandboxed(spec: SandboxedRun) -> int:
    """Run the sandboxed server and client described by ``spec``.

    The server listens on localhost only, gets a random password, and is granted
    read/write access to the current directory via the nono profile.
    """
    for cmd in spec.required_commands:
        if shutil.which(cmd) is None:
            print(
                f"{spec.prog}: required command not found: {cmd}",
                file=sys.stderr,
            )
            return 1

    port = find_free_port()
    password = secrets.token_hex(32)
    server_url = f"http://127.0.0.1:{port}"
    env = os.environ.copy()
    env["OPENCODE_PASSWORD"] = password
    if spec.set_server_password:
        env["OPENCODE_SERVER_PASSWORD"] = password
    env.update(spec.extra_server_env)

    log_path: Path | None = None
    server_proc: subprocess.Popen[bytes] | None = None
    client_proc: subprocess.Popen[bytes] | None = None

    install_signal_handlers()

    try:
        fd, raw_log_path = tempfile.mkstemp(
            prefix=f"{spec.prog}-server.", suffix=".log"
        )
        log_path = Path(raw_log_path)
        nono_args = list(spec.nono_args)
        if not nono_args:
            nono_args, _ = split_launcher_args(spec.argv)
        with os.fdopen(fd, "w", encoding="utf-8") as log_file:
            server_proc = subprocess.Popen(
                [
                    "nono",
                    "run",
                    "--profile",
                    spec.profile,
                    "--allow-cwd",
                    "--listen-port",
                    str(port),
                    *nono_args,
                    "--",
                    "opencode",
                    "serve",
                    "--hostname",
                    "127.0.0.1",
                    "--port",
                    str(port),
                ],
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                env=env,
                start_new_session=True,
            )

        ready_status = wait_for_server(
            server_proc,
            server_url,
            password,
            timeout=spec.startup_timeout,
        )
        if ready_status != 0:
            if ready_status == 2:
                print(
                    f"{spec.prog}: sandboxed server exited before becoming ready",
                    file=sys.stderr,
                )
            else:
                print(
                    f"{spec.prog}: timed out waiting for sandboxed server at "
                    f"{server_url}",
                    file=sys.stderr,
                )
            show_server_log(log_path, password, prog=spec.prog)
            return 1

        print(
            f"{spec.prog}: server ready at {server_url} (pid {server_proc.pid})",
            file=sys.stderr,
        )

        client_env = (
            spec.build_client_env(env) if spec.build_client_env is not None else env
        )
        client_proc = subprocess.Popen(
            spec.build_client_command(server_url),
            env=client_env,
        )
        return client_proc.wait()
    finally:
        stop_process(client_proc)
        stop_process(server_proc)
        if log_path is not None:
            with contextlib.suppress(FileNotFoundError):
                log_path.unlink()
