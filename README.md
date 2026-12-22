# opencode-sandboxed

Run [OpenCode](https://opencode.ai) with its server inside a
[nono](https://github.com/always-further/nono) sandbox while the TUI or Desktop
client runs outside it.

The server listens on localhost only, gets a random password, and is granted
read/write access to the current directory via the `my-opencode` nono profile.

## Requirements

- Python 3.11+
- `nono` and `opencode` on `PATH`
- For the Desktop wrapper: the OpenCode Desktop AppImage in `~/Downloads`
  (or pointed to by `OPENCODE_DESKTOP_APPIMAGE`)

## Install

```bash
uv sync
# Install the console scripts onto your PATH:
uv tool install .
```

For development you can also run the entry points without installing them:

```bash
uv run opencode-sandboxed
uv run opencode-desktop-sandboxed
```

## Usage

```bash
opencode-sandboxed [nono run options...] [opencode TUI arguments...]
opencode-desktop-sandboxed [nono run options...] [opencode Desktop arguments...]
```

Long options recognized by `nono run` (for example `--allow DIR` or
`--read-file FILE`) are forwarded to the sandbox so additional paths can be
exposed to the server. All other arguments are passed to OpenCode.

The desktop wrapper isolates each working directory's app data under
`$XDG_DATA_HOME/opencode-desktop-sandboxed/<hash>` (via `RUNE_DIRS_ROOT`) so
multiple Desktop instances can run side by side.

## Development

All tooling lives in `pyproject.toml` and the environment is pinned by
`uv.lock`.

```bash
uv sync
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
```

The long options forwarded to `nono run` are bundled in
`nono_run_flags.json`. After upgrading `nono`, refresh that resource from the
installed binary with:

```bash
uv run opencode-sandboxed-update-nono-flags
```
