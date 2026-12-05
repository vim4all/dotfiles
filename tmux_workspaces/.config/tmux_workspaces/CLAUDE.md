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

Standalone Python 3 Pomodoro timer, stdlib only. `~/.local/bin/pom` links to it (stowed from `tmux_workspaces/.local/bin/pom`). Not part of the dev layouts: `Ctrl+a w` runs `popup-toggle.sh … pom`, a popup attached to the global `pom` session, which runs `pom.py ui`.

- **Subcommands**: `ui [--now]` is the timer itself (`--now` skips the start screen). `open` is the default: it opens the popup inside tmux and attaches outside. `toggle`/`start`/`skip` send SIGUSR1/SIGUSR2 to the running pid from the state file, or spawn a detached `pom` session with `ui --now`. `stop` sends SIGTERM and kills the session. `status` and `stats [-d N] [-w N]` are read-only.
- **Outputs**: the tmux option `@pom` (tmux-formatted, `status-right` shows `#{@pom}`, so no polling and `status-interval` stays 15s). Also `~/.cache/pom/state.json` (`phase` = setup|work|short|long|wait, `ends_at` as wall time, `remaining` when paused, `pid`), which `~/.config/i3/scripts/i3status-bt.py` reads (`pom_block`). Every state change sends SIGUSR1 to i3status so the bar updates right away. Both outputs are cleared on exit, including SIGHUP/SIGTERM.
- **Notifications**: `dunstify -r 74250` on every running dunst's D-Bus (read from `/proc/<pid>/environ`: desktop and VNC have separate buses), plus paplay of freedesktop sounds. A waiting phase is `critical` (sticky) and is closed with `dunstify -C` when the phase starts.
- **Persistence**: settings in `~/.local/state/pom/settings.json` (saved when you start from the start screen); history in `~/.local/state/pom/history.tsv` (`start kind planned_s actual_s done|skip|quit`). `history(first)` → `{date: [done, focus_s]}`; `stats_lines(days, weeks)` builds the table for both `pom stats` and the `w` overlay (calendar weeks, `monday()`). `Run.refresh()` rereads today/week after every phase.
- **Time**: `CLOCK_BOOTTIME`, so suspend counts. The terminal stays in no-echo/no-icanon/no-isig mode for the whole run (`Term`); Ctrl+C arrives as `\x03`.
- **Sequencing** (`ui()`): after a phase that finished on its own, `auto_break`/`auto_work` decide between starting the next phase and `wait_start()`. After a skip, the next phase always starts. With `count` set, pom stops after the last work session.
- **Resurrect**: tmux-resurrect restores a `pom` session holding only a shell. `popup-toggle.sh` and `session_ok()` kill such a session before starting a new one. A pane running python counts as alive, even without a state file.
- Redraws only when the shown second, pause, menu or total changes. `draw()` rewrites in place with `HOME` + per-line `\033[K`.
