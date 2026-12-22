"""Console entry points for the sandboxed OpenCode wrappers."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from opencode_sandboxed.desktop import desktop_instance_env, find_desktop_appimage
from opencode_sandboxed.runner import (
    SandboxedRun,
    run_sandboxed,
    split_launcher_args,
)

TUI_PROG = "opencode-sandboxed"
DESKTOP_PROG = "opencode-desktop-sandboxed"


def _argv(argv: Sequence[str] | None) -> list[str]:
    return list(sys.argv[1:] if argv is None else argv)


def _run_safely(action: Callable[[], int]) -> int:
    try:
        return action()
    except KeyboardInterrupt:
        return 130


def main_tui(argv: Sequence[str] | None = None) -> int:
    """Run the OpenCode TUI against a sandboxed server."""
    args = _argv(argv)
    nono_args, opencode_args = split_launcher_args(args)
    return _run_safely(
        lambda: run_sandboxed(
            SandboxedRun(
                prog=TUI_PROG,
                argv=opencode_args,
                nono_args=nono_args,
                build_client_command=lambda url: [
                    "opencode",
                    "--server",
                    url,
                    *opencode_args,
                ],
            )
        )
    )


def main_desktop(argv: Sequence[str] | None = None) -> int:
    """Run OpenCode Desktop against a sandboxed server."""
    args = _argv(argv)
    nono_args, opencode_args = split_launcher_args(args)

    def run() -> int:
        appimage = find_desktop_appimage()
        if appimage is None:
            print(
                f"{DESKTOP_PROG}: OpenCode Desktop AppImage not found in "
                f"{Path.home() / 'Downloads'}",
                file=sys.stderr,
            )
            return 1
        if not os.access(appimage, os.X_OK):
            print(
                f"{DESKTOP_PROG}: AppImage is not executable: {appimage} "
                "(run chmod +x on it)",
                file=sys.stderr,
            )
            return 1

        return run_sandboxed(
            SandboxedRun(
                prog=DESKTOP_PROG,
                argv=opencode_args,
                nono_args=nono_args,
                build_client_command=lambda url: [
                    str(appimage),
                    "--server",
                    url,
                    *opencode_args,
                ],
                build_client_env=desktop_instance_env,
                set_server_password=True,
            )
        )

    return _run_safely(run)
