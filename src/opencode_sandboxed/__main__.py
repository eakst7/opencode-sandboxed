"""Enable ``python -m opencode_sandboxed`` to launch the TUI wrapper."""

from __future__ import annotations

import sys

from opencode_sandboxed.cli import main_tui

if __name__ == "__main__":
    sys.exit(main_tui())
