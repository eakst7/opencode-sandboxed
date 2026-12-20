"""Helpers for locating and isolating the OpenCode Desktop AppImage."""

from __future__ import annotations

import hashlib
import os
import platform
from collections.abc import Mapping
from pathlib import Path

_ARCH_BY_MACHINE = {
    "x86_64": "x86_64",
    "amd64": "x86_64",
    "aarch64": "arm64",
    "arm64": "arm64",
}


def _preferred_appimage_names(machine: str) -> list[str]:
    arch = _ARCH_BY_MACHINE.get(machine.lower())
    preferred_names: list[str] = []
    if arch is not None:
        preferred_names.append(f"opencode-desktop-linux-{arch}.AppImage")
    preferred_names.extend(
        [
            "opencode-desktop-linux-x86_64.AppImage",
            "opencode-desktop-linux-arm64.AppImage",
        ]
    )
    return preferred_names


def find_desktop_appimage(
    *,
    environ: Mapping[str, str] | None = None,
    downloads_dir: Path | None = None,
    machine: str | None = None,
) -> Path | None:
    """Locate the OpenCode Desktop AppImage in the user's Downloads directory.

    ``OPENCODE_DESKTOP_APPIMAGE`` overrides the search when set.
    """
    env = os.environ if environ is None else environ
    override = env.get("OPENCODE_DESKTOP_APPIMAGE")
    if override:
        path = Path(override).expanduser()
        return path if path.is_file() else None

    downloads = Path.home() / "Downloads" if downloads_dir is None else downloads_dir
    if not downloads.is_dir():
        return None

    for name in _preferred_appimage_names(
        platform.machine() if machine is None else machine
    ):
        candidate = downloads / name
        if candidate.is_file():
            return candidate

    try:
        appimages = [
            path
            for path in downloads.iterdir()
            if path.is_file()
            and path.name.lower().endswith(".appimage")
            and "opencode" in path.name.lower()
            and "desktop" in path.name.lower()
        ]
        if not appimages:
            appimages = [
                path
                for path in downloads.iterdir()
                if path.is_file()
                and path.name.lower().endswith(".appimage")
                and "opencode" in path.name.lower()
            ]
    except OSError:
        return None

    if not appimages:
        return None
    return max(appimages, key=lambda path: path.stat().st_mtime)


def desktop_instance_env(
    base_env: Mapping[str, str],
    *,
    cwd: str | None = None,
    home: Path | None = None,
) -> dict[str, str]:
    """Give each working directory its own desktop data root and single-instance lock.

    OpenCode Desktop only allows one running instance per app-data directory, regardless
    of which --server it was launched with. RUNE_DIRS_ROOT isolates the app's data root,
    so launches from different directories can coexist without fighting over the
    instance lock.
    """
    env = dict(base_env)
    if "RUNE_DIRS_ROOT" in env:
        return env

    user_home = Path.home() if home is None else home
    data_home = Path(env.get("XDG_DATA_HOME") or user_home / ".local" / "share")
    working_dir = os.getcwd() if cwd is None else cwd
    resolved_cwd = os.path.realpath(working_dir)
    digest = hashlib.sha256(resolved_cwd.encode("utf-8")).hexdigest()[:16]
    root = data_home / "opencode-desktop-sandboxed" / digest
    root.mkdir(parents=True, exist_ok=True)
    env["RUNE_DIRS_ROOT"] = str(root)
    return env
