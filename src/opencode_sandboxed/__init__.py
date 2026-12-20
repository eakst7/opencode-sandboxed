"""Run OpenCode with its server inside a nono sandbox and the client outside it."""

from __future__ import annotations

from opencode_sandboxed.cli import main_desktop, main_tui
from opencode_sandboxed.desktop import find_desktop_appimage
from opencode_sandboxed.runner import (
    PROFILE,
    STARTUP_TIMEOUT_SECONDS,
    find_free_port,
    run_sandboxed,
    wait_for_server,
)

__all__ = [
    "PROFILE",
    "STARTUP_TIMEOUT_SECONDS",
    "find_desktop_appimage",
    "find_free_port",
    "main_desktop",
    "main_tui",
    "run_sandboxed",
    "wait_for_server",
]
