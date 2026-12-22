from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from opencode_sandboxed import nono_flags
from opencode_sandboxed.nono_flags import (
    load_nono_run_flags,
    parse_nono_run_flags,
    render_nono_run_flags,
    update_nono_run_flags,
)

SAMPLE_HELP = """\
Run a command inside the sandbox

USAGE
  nono run [flags] <program>...

FILESYSTEM:
  -a, --allow <DIR>
          Allow read/write access to a directory (recursive)

      --allow-cwd
          Allow CWD access without prompting

      --env-credential-map <CREDENTIAL_REF> <ENV_VAR>
          Map a credential reference to an environment variable

  -v, --verbose...
          Enable verbose output
"""


def test_parse_nono_run_flags_extracts_names_and_value_counts() -> None:
    assert parse_nono_run_flags(SAMPLE_HELP) == {
        "allow": 1,
        "allow-cwd": 0,
        "env-credential-map": 2,
        "verbose": 0,
    }


def test_load_nono_run_flags_reads_bundled_resource() -> None:
    flags = load_nono_run_flags()
    assert flags["allow"] == 1
    assert flags["allow-cwd"] == 0
    assert flags["env-credential-map"] == 2


def test_render_nono_run_flags_sorts_entries() -> None:
    rendered = render_nono_run_flags({"write": 1, "allow": 1})
    assert rendered == '{\n  "allow": 1,\n  "write": 1\n}\n'


def test_update_nono_run_flags_writes_output_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(nono_flags, "read_nono_run_help", lambda *, nono: SAMPLE_HELP)
    output = tmp_path / "flags.json"

    target, flags = update_nono_run_flags(nono="custom-nono", path=output)

    assert target == output
    assert flags == parse_nono_run_flags(SAMPLE_HELP)
    assert json.loads(output.read_text(encoding="utf-8")) == flags


def test_update_nono_run_flags_rejects_empty_help(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(nono_flags, "read_nono_run_help", lambda *, nono: "usage")

    with pytest.raises(RuntimeError, match="no options found"):
        update_nono_run_flags(path=tmp_path / "flags.json")


def test_main_reports_missing_nono(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError("nono")

    monkeypatch.setattr(nono_flags.subprocess, "run", fail)

    assert nono_flags.main(["--output", str(tmp_path / "flags.json")]) == 1
    assert "opencode-sandboxed-update-nono-flags: nono" in capsys.readouterr().err
