from __future__ import annotations

from pathlib import Path

import pytest

from opencode_sandboxed.cli import main_desktop, main_tui


def test_main_tui_reports_missing_commands(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    assert main_tui([]) == 1
    assert "opencode-sandboxed: required command not found: nono" in (
        capsys.readouterr().err
    )


def test_main_desktop_reports_missing_appimage(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("OPENCODE_DESKTOP_APPIMAGE", str(tmp_path / "missing.AppImage"))
    assert main_desktop([]) == 1
    assert "opencode-desktop-sandboxed: OpenCode Desktop AppImage not found" in (
        capsys.readouterr().err
    )


def test_main_desktop_reports_non_executable_appimage(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    appimage = tmp_path / "opencode-desktop.AppImage"
    appimage.write_bytes(b"")
    appimage.chmod(0o644)
    monkeypatch.setenv("OPENCODE_DESKTOP_APPIMAGE", str(appimage))
    assert main_desktop([]) == 1
    assert "AppImage is not executable" in capsys.readouterr().err
