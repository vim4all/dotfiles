# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

Personal tmux environment bootstrap: session-launcher scripts and a self-contained Pomodoro timer (`pom.py`).

## Scripts

All scripts are symlinks to `dev.sh`; behaviour is inferred from the invoked filename.

Naming convention: `<ai>` is the lite layout, `<ai>-full` is the full layout.

| Script | Layout | AI assistant | Default session name |
|--------|--------|-------------|----------------------|
| `dev.sh` | full | `claude` | `<folder-name>` |
| `dev_claude.sh` | lite | `claude` | `<folder-name>_claude` |
| `dev_claude_full.sh` | full | `claude` | `<folder-name>` |
| `dev_gemini.sh` | lite | `agy` (Antigravity CLI; the Gemini CLI no longer signs in personal accounts) | `<folder-name>_gemini` |
| `dev_gemini_full.sh` | full | `agy` | `<folder-name>_gemini_full` |
| `dev_open.sh` | lite | `opencode` | `<folder-name>_open` |
| `dev_open_full.sh` | full | `opencode` | `<folder-name>_open_full` |
| `dev_plain.sh` | full | none | `<folder-name>_none` |

```bash
bash dev_claude.sh [-c] [-a N | N] [DIR [SESSION]] [-- AI_ARGS...]   # dir defaults to cwd
```

**Accounts**: `-a N`, or a leading bare number that isn't an existing dir, selects Claude account N. N>1 → `CLAUDE_CONFIG_DIR=~/.claude-N` set as tmux *session* env (`new-session -e`, so all panes inherit it) and `_aN` appended to the default session name. `~/.claude-N` is created on first use with symlinks to `~/.claude/{settings.json,settings.local.json,statusline.py,hooks,projects}`; credentials and `.claude.json` stay per account.

`-c` appends `--continue` to the claude/agy/opencode command; args after `--` are shell-quoted and appended to the AI command. If the named session already exists (exact match) the script attaches (or `switch-client` when inside tmux) and exits, ignoring other options. All windows open in the resolved absolute path of `DIR`. Panes are targeted by pane ID, not index.

Account selection (`-a N` / leading bare number) is Claude-only; other CLIs warn and ignore it rather than creating a `~/.claude-N` directory.

All dev sessions set `detach-on-destroy on` when they are attached — by `dev.sh`, the picker, or the restore script — not just when created. Closing one therefore returns to the launching shell instead of switching to another session. Applying it on attach also covers sessions restored by tmux-resurrect, which does not preserve per-session options.

## Lite layout

Window `claude` (`opencode` for `dev_open.sh`, `agy` for `dev_gemini.sh`): AI CLI (~75%) above a shell (~25%). No git window — lazygit is a tmux popup on `Ctrl+a g`. `dev_gemini.sh` and `dev_gemini_full.sh` also set session-level Catppuccin Mocha styling with a Mauve (`#cba6f7`) accent.

## Full layout (Window 1 — `code`)

```
┌──────────────────┬───────────┐
│                  │           │
│   nvim (~65%)    │  AI CLI   │
│                  │  (~35%)   │
├──────────────────┤           │
│  terminal (~30%) │           │
└──────────────────┴───────────┘
```

The full layout is used by `dev_claude_full.sh`, `dev_gemini_full.sh`, `dev_open_full.sh`, `dev_plain.sh` and the default `dev.sh`. `dev_plain.sh` drops the AI pane (nvim above terminal).  
nvim restores `Session.vim` if present in the project directory, otherwise opens `.`.

**Window 2 — `repl`**: ipython (falls back to python3) + shell scratch, both in `DIR`.

**Window 3 — `git`**: lazygit, only inside a git repo. **Window 4 — `openocd`**: only when `run_openocd.sh` exists in `DIR`.

## pom.py

Standalone Python 3 Pomodoro timer — no dependencies beyond stdlib. Not part of the dev layouts: `~/.tmux.conf` binds `Ctrl+a w` to a popup attached to a global `pom` session. `countdown()` pushes the phase as a tmux-formatted string into the global tmux user option `@pom` at least once a second (`write_status()` → `tmux set -g @pom`); `status-right` shows `#{@pom}`, so tmux runs no polling script and `status-interval` is 15s (clock only). `main()` unsets `@pom` on exit, including SIGHUP/SIGTERM (e.g. the `pom` session being killed).

**Start screen** (interactive config before the first session):
- `↑`/`↓` or `k`/`j` — move between settings
- `←`/`→` or `-`/`+` — adjust value
- `Enter`/`Space` — start
- `q` — quit

**During a session:**
- `p`/`Space` — pause/resume
- `n`/`s` — skip to next phase
- `q` — open quit menu (second `q` confirms)

CLI flags set the initial values shown on the start screen:

```bash
python3 pom.py -w 25 -s 5 -l 15 -n 4   # 4 sessions, custom durations
```

### pom.py internals

- `read_key()` — puts stdin into raw mode per-call via `termios`/`tty`, reads up to 9 bytes to capture full escape sequences (arrow keys = `\x1b[A/B/C/D`). Uses `os.read(fd, …)` directly to bypass Python's buffered `TextIOWrapper`.
- `countdown()` — tracks `last_state = (remaining, paused, menu_open)` and only redraws when state changes (≈ once/second), not on every poll cycle.
- `render_start()` — uses `HOME + ERASE_DOWN` (not `CLEAR`) to overwrite in-place without flicker.
