from __future__ import annotations

import hashlib
import os
from pathlib import Path

from opencode_sandboxed.desktop import (
    desktop_instance_env,
    find_desktop_appimage,
)


def _touch(path: Path, mtime: float | None = None) -> Path:
    path.write_bytes(b"")
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def test_find_desktop_appimage_prefers_env_override(tmp_path: Path) -> None:
    override = _touch(tmp_path / "custom.AppImage")
    assert (
        find_desktop_appimage(environ={"OPENCODE_DESKTOP_APPIMAGE": str(override)})
        == override
    )


def test_find_desktop_appimage_returns_none_for_missing_override(
    tmp_path: Path,
) -> None:
    missing = tmp_path / "missing.AppImage"
    assert (
        find_desktop_appimage(environ={"OPENCODE_DESKTOP_APPIMAGE": str(missing)})
        is None
    )


def test_find_desktop_appimage_prefers_architecture_specific_name(
    tmp_path: Path,
) -> None:
    generic = _touch(tmp_path / "opencode-desktop-linux-arm64.AppImage")
    preferred = _touch(tmp_path / "opencode-desktop-linux-x86_64.AppImage")
    os.utime(generic, (1000, 1000))
    os.utime(preferred, (500, 500))
    assert (
        find_desktop_appimage(
            environ={},
            downloads_dir=tmp_path,
            machine="AMD64",
        )
        == preferred
    )


def test_find_desktop_appimage_falls_back_to_newest_matching_appimage(
    tmp_path: Path,
) -> None:
    older = _touch(tmp_path / "opencode-desktop-build1.AppImage", 1000)
    newer = _touch(tmp_path / "opencode-desktop-build2.AppImage", 2000)
    _touch(tmp_path / "other.AppImage", 3000)
    assert (
        find_desktop_appimage(
            environ={},
            downloads_dir=tmp_path,
            machine="x86_64",
        )
        == newer
    )
    assert older.exists()


def test_find_desktop_appimage_accepts_opencode_appimage_without_desktop(
    tmp_path: Path,
) -> None:
    appimage = _touch(tmp_path / "opencode-linux-x86_64.AppImage")
    assert (
        find_desktop_appimage(
            environ={},
            downloads_dir=tmp_path,
            machine="x86_64",
        )
        == appimage
    )


def test_find_desktop_appimage_returns_none_when_downloads_missing(
    tmp_path: Path,
) -> None:
    assert (
        find_desktop_appimage(
            environ={},
            downloads_dir=tmp_path / "missing",
            machine="x86_64",
        )
        is None
    )


def test_desktop_instance_env_keeps_existing_rune_dirs_root() -> None:
    env = desktop_instance_env({"RUNE_DIRS_ROOT": "/custom/root"}, cwd="/somewhere")
    assert env == {"RUNE_DIRS_ROOT": "/custom/root"}


def test_desktop_instance_env_creates_per_cwd_data_root(
    tmp_path: Path,
) -> None:
    first = desktop_instance_env(
        {"XDG_DATA_HOME": str(tmp_path)},
        cwd="/work/one",
        home=tmp_path,
    )
    second = desktop_instance_env(
        {"XDG_DATA_HOME": str(tmp_path)},
        cwd="/work/two",
        home=tmp_path,
    )

    expected_digest = hashlib.sha256(b"/work/one").hexdigest()[:16]
    expected_root = tmp_path / "opencode-desktop-sandboxed" / expected_digest
    assert first["RUNE_DIRS_ROOT"] == str(expected_root)
    assert expected_root.is_dir()
    assert second["RUNE_DIRS_ROOT"] != first["RUNE_DIRS_ROOT"]


def test_desktop_instance_env_defaults_to_user_data_home(
    tmp_path: Path,
) -> None:
    env = desktop_instance_env({}, cwd="/work/one", home=tmp_path)
    assert env["RUNE_DIRS_ROOT"].startswith(
        str(tmp_path / ".local" / "share" / "opencode-desktop-sandboxed")
    )
