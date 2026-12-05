# tmux-workspaces

Personal tmux session launcher with a built-in Pomodoro timer.

## Setup

The `dev-*` aliases are defined in `~/.bashrc` (dotfiles `bash` package) — nothing to install.

## Usage

```bash
dev-claude      [-c] [N] [DIR [SESSION]] [-- AI_ARGS]   # lite layout: Claude + a shell
dev-claude-full [-c] [N] [DIR [SESSION]] [-- AI_ARGS]   # full layout: Claude
dev-gemini      [-c] [DIR [SESSION]] [-- AI_ARGS]       # lite layout: Antigravity CLI (agy) + a shell
dev-gemini-full [-c] [DIR [SESSION]] [-- AI_ARGS]       # full layout: agy
dev-open        [-c] [DIR [SESSION]] [-- AI_ARGS]       # lite layout: OpenCode + a shell
dev-open-full   [-c] [DIR [SESSION]] [-- AI_ARGS]       # full layout: OpenCode
dev-plain       [DIR [SESSION]]                         # full layout, no AI pane
```

Naming convention: `<ai>` is the lite layout, `<ai>-full` is the full layout.

`DIR` defaults to the current directory. `SESSION` defaults to the folder name: `dev-claude` appends `_claude`, `dev-gemini` appends `_gemini`, `dev-open` appends `_open`, their full variants append `_full`, and `dev-plain` appends `_none` (`dev-claude-full` keeps the bare folder name). If the session already exists, the script attaches to it instead of creating a new one.

- `N` / `-a N` — Claude account (Claude only): `dev-claude 2`, `dev-claude 2 ~/proj`, `dev-claude-full -a 3`. Account 1 (default) is `~/.claude`; N>1 uses `~/.claude-N` (created on first use — run `/login` there once). Session gets `_aN` suffix, so one project can run under several accounts. Settings, hooks, statusline and `projects/` (memory, transcripts → `-c` works across accounts) are symlinked to `~/.claude`.
- `-c` — continue the most recent conversation (`claude --continue` / `agy --continue` / `opencode --continue`)
- `-- ARGS` — extra arguments passed to the AI CLI, e.g. `dev-claude -- --model opus`
- `-h` — help

Closing a dev session (lite or full) returns to the launching shell instead of switching to another tmux session. This is re-applied whenever the launcher or picker attaches, so restored and older sessions behave the same.

## Lite layouts (`dev-claude`, `dev-gemini`, `dev-open`)

`dev-claude` runs Claude, `dev-gemini` runs Antigravity CLI (`agy`), and `dev-open` runs OpenCode — same layout (`dev-gemini` uses a Catppuccin Mocha Mauve accent to stand apart from `dev-claude`).

```
┌──────────────────────────────┐
│  AI CLI             (~75%)   │
├──────────────────────────────┤
│  shell              (~25%)   │
└──────────────────────────────┘
```

No git window — open lazygit as a popup with `prefix + g`.

## Full layout

Used by `dev-claude-full`, `dev-gemini-full`, `dev-open-full`, `dev-plain` and the default `dev.sh`.

**Window 1 — `code`**

```
┌──────────────────┬───────────┐
│                  │           │
│   nvim (~65%)    │  AI CLI   │
│                  │  (~35%)   │
├──────────────────┤           │
│  terminal (~30%) │           │
└──────────────────┴───────────┘
```

nvim restores `Session.vim` if present, otherwise opens the project directory.

**Window 2 — `repl`**: ipython (falls back to python3) + shell scratch.

## Pomodoro (`pom.py`)

One global timer in the tmux session `pom`, shown in the tmux status bar (pom pushes it into the `@pom` tmux option).
`prefix + w` opens it in a popup; `q`/`h`/`Esc` in pom (or `prefix + w` again) hides the popup and the timer keeps running.
`Q` quits it — same as cmus: `q` leaves, `Q` really quits.

| Key | Action |
|-----|--------|
| `↑`/`↓` / `k`/`j` | navigate settings |
| `←`/`→` / `-`/`+` | adjust value |
| `Enter`/`Space` | start |
| `p`/`Space` | pause / resume |
| `n`/`s` | skip to next phase |
| `q`/`h`/`Esc` | hide the popup, timer keeps running (`prefix + w` brings it back); in the quit menu: back |
| `Q` | quit menu (`Q` or `Enter` to confirm) |
| `q`/`Q` | quit (start screen) |

CLI flags:

```bash
python3 pom.py -w 25 -s 5 -l 15 -n 4
```
