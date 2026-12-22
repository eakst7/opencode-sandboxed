"""Load and regenerate the table of long options accepted by ``nono run``."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Sequence
from importlib import resources
from pathlib import Path

FLAGS_RESOURCE = "nono_run_flags.json"

_OPTION_RE = re.compile(r"^\s+(?:-\S+,\s+)?--([a-z0-9][a-z0-9-]*)(.*)$")
_PLACEHOLDER_RE = re.compile(r"<[^<>]+>")


def parse_nono_run_flags(help_text: str) -> dict[str, int]:
    """Extract long ``nono run`` options and their value counts from help text."""
    flags: dict[str, int] = {}
    for line in help_text.splitlines():
        match = _OPTION_RE.match(line)
        if match is None:
            continue
        name, remainder = match.groups()
        flags[name] = len(_PLACEHOLDER_RE.findall(remainder))
    return flags


def load_nono_run_flags() -> dict[str, int]:
    """Load the bundled long-option table for ``nono run``."""
    resource = resources.files("opencode_sandboxed").joinpath(FLAGS_RESOURCE)
    raw: object = json.loads(resource.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{FLAGS_RESOURCE} must contain a JSON object")
    flags: dict[str, int] = {}
    for name, arity in raw.items():
        if (
            not isinstance(name, str)
            or not isinstance(arity, int)
            or isinstance(arity, bool)
            or arity < 0
        ):
            raise ValueError(f"invalid nono run flag entry: {name!r}: {arity!r}")
        flags[name] = arity
    return flags


def render_nono_run_flags(flags: dict[str, int]) -> str:
    """Render a flag table as stable, human-readable JSON."""
    return json.dumps(dict(sorted(flags.items())), indent=2) + "\n"


def write_nono_run_flags(flags: dict[str, int], *, path: Path | None = None) -> Path:
    """Write a flag table to ``path`` or the bundled package resource."""
    target = (
        Path(str(resources.files("opencode_sandboxed").joinpath(FLAGS_RESOURCE)))
        if path is None
        else path
    )
    target.write_text(render_nono_run_flags(flags), encoding="utf-8")
    return target


def read_nono_run_help(*, nono: str = "nono") -> str:
    """Return ``nono run --help`` output."""
    result = subprocess.run(
        [nono, "run", "--help"],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def update_nono_run_flags(
    *, nono: str = "nono", path: Path | None = None
) -> tuple[Path, dict[str, int]]:
    """Regenerate the long-option table from the installed ``nono`` binary."""
    flags = parse_nono_run_flags(read_nono_run_help(nono=nono))
    if not flags:
        raise RuntimeError("no options found in `nono run --help` output")
    target = write_nono_run_flags(flags, path=path)
    return target, flags


def main(argv: Sequence[str] | None = None) -> int:
    """Console entry point for regenerating the bundled nono flag table."""
    parser = argparse.ArgumentParser(
        prog="opencode-sandboxed-update-nono-flags",
        description="Regenerate the bundled list of long options accepted by "
        "`nono run` from the installed nono binary.",
    )
    parser.add_argument(
        "--nono",
        default="nono",
        help="nono executable to query (default: %(default)s)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="write the flag table to this path instead of the package resource",
    )
    args = parser.parse_args(argv)

    try:
        target, flags = update_nono_run_flags(nono=args.nono, path=args.output)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"opencode-sandboxed-update-nono-flags: {exc}", file=sys.stderr)
        return 1

    print(f"Updated {target} with {len(flags)} nono run flags")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
