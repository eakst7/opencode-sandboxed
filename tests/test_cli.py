from __future__ import annotations

from pathlib import Path

import pytest

import opencode_sandboxed.cli as cli
from opencode_sandboxed.cli import main_desktop, main_tui
from opencode_sandboxed.runner import SandboxedRun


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


def test_main_tui_passes_nono_flags_to_sandbox_and_rest_to_opencode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[SandboxedRun] = []

    def fake_run_sandboxed(spec: SandboxedRun) -> int:
        captured.append(spec)
        return 0

    monkeypatch.setattr(cli, "run_sandboxed", fake_run_sandboxed)

    assert (
        main_tui(
            [
                "--allow",
                "/data/shared",
                "--model",
                "fast",
                "--read=/data/readonly",
            ]
        )
        == 0
    )

    assert len(captured) == 1
    spec = captured[0]
    assert list(spec.nono_args) == [
        "--allow",
        "/data/shared",
        "--read=/data/readonly",
    ]
    assert list(spec.argv) == ["--model", "fast"]
    assert spec.build_client_command("http://127.0.0.1:1234") == [
        "opencode",
        "--server",
        "http://127.0.0.1:1234",
        "--model",
        "fast",
    ]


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
