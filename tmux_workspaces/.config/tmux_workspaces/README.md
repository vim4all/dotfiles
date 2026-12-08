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

## Pomodoro (`pom`)

One global timer in the tmux session `pom`. `prefix + w` opens it in a popup; `q`/`h`/`Esc`
(or `prefix + w` again) hides the popup and the timer keeps running. `Q` quits it (asks first),
same as cmus: `q` leaves, `Q` really quits.

Where it shows:

- **tmux status bar** — `● work 12:34`, `⏸` paused, yellow `▶ work? +01:20` when the next phase waits for you.
- **i3 bar** — `󰔟 12:34` next to the clock. Left click: start / pause / resume. Right click: skip.
- **Notifications** — when a phase ends, dunst shows a notification on both displays (desktop `:0` and VNC `:1`)
  and a sound plays. When the next phase waits for you, the notification stays until you start it.

Flow: work → break → work … with a long break after every N work sessions. By default a break
nothing starts by itself: when a phase ends, the next one waits until you start it
(Enter in the popup, a click in the i3 bar, or `pom start`), so a forgotten timer doesn't
pile up sessions. The start screen can switch on auto-start for breaks and/or work, and
pom remembers the settings (`~/.local/state/pom/settings.json`). The time keeps counting
through suspend. Every phase is logged to `~/.local/state/pom/history.tsv`; the timer shows today
and this week (Mon–Sun) from it.

| Key | Action |
|-----|--------|
| `↑`/`↓` / `k`/`j` | start screen: pick a setting |
| `←`/`→` / `h`/`l` / `-`/`+` | start screen: change it |
| `Enter`/`Space` | start (also: start a waiting phase) |
| `Space`/`p` | pause / resume |
| `n`/`s` | skip to the next phase |
| `+` / `-` | one minute more / less for this phase |
| `w` | stats: last 7 days and 4 weeks (any key goes back; the timer keeps running) |
| `q`/`h`/`Esc` | hide the popup, the timer keeps running; in the quit menu: back |
| `Q` | quit menu (`Q` or `Enter` confirms) |

From a shell, i3 or scripts (`~/.local/bin/pom`):

```bash
pom            # open it (popup inside tmux, attach outside)
pom toggle     # start / pause / resume
pom start      # start with the saved settings, or start the waiting phase
pom skip       # skip this phase
pom stop       # quit
pom status     # "work 12:34" — prints nothing when idle
pom stats      # pomodoros and focus time: last 7 days + last 4 calendar weeks
pom stats -d 30 -w 12   # longer periods (-d 0 / -w 0 leaves a table out)
```
