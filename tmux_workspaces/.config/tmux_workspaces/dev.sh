#!/bin/bash
# Infer layout + AI command from invocation name — works with symlinks.
# Convention: <ai> = lite layout, <ai>_full = full layout.
#   dev_claude.sh       → lite layout: claude + shell (lazygit: Ctrl+a g popup)
#   dev_claude_full.sh  → full layout: claude
#   dev_gemini.sh       → lite layout: agy (Antigravity CLI — replaced the Gemini CLI) + shell
#   dev_gemini_full.sh  → full layout: agy
#   dev_open.sh         → lite layout: opencode + shell (lazygit: Ctrl+a g popup)
#   dev_open_full.sh    → full layout: opencode
#   dev_plain.sh        → full layout, no AI pane
#   dev.sh              → full layout, claude (default)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NAME=$(basename "$0" .sh)   # dev_claude / dev_claude_full / dev_gemini / ... / dev
_suffix=${NAME#dev_}        # claude / claude_full / gemini / ... / dev (when called directly)
LAYOUT="full"
case "$_suffix" in
  dev|"") AI_CMD="claude" ;;
  plain|none) AI_CMD="none" ;;
  claude) AI_CMD="claude"; LAYOUT="lite" ;;
  claude_full) AI_CMD="claude"; LAYOUT="full" ;;
  gemini|agy) AI_CMD="agy"; LAYOUT="lite" ;;
  gemini_full|agy_full) AI_CMD="agy"; LAYOUT="full" ;;
  open|opencode) AI_CMD="opencode"; LAYOUT="lite" ;;
  open_full|opencode_full) AI_CMD="opencode"; LAYOUT="full" ;;
  *) AI_CMD="$_suffix" ;;
esac
# Session-name suffix: keep "_gemini" for the agy workspace so old sessions still match
TAG="$AI_CMD"; [ "$AI_CMD" = "agy" ] && TAG="gemini"
[ "$AI_CMD" = "opencode" ] && TAG="open"

usage() {
  cat <<EOF
usage: ${NAME//_/-} [-c] [-a N | N] [DIR [SESSION]] [-- AI_ARGS...]

  DIR        project directory (default: .)
  SESSION    tmux session name (default: folder for full claude, folder_<ai> for
             lite, folder_<ai>_full for the other full AI layouts, folder_none for
             plain, + _aN for account N>1)
  N, -a N    Claude account number (default 1 = ~/.claude; N>1 = ~/.claude-N,
             created on first use — log in there once with /login).
             A bare number is the account unless a directory of that name exists.
  -c         continue the most recent AI conversation (claude/agy/opencode --continue)
  -- ARGS    extra arguments passed to the AI CLI, e.g. -- --model opus
  -h         show this help

If SESSION already exists it is attached and all other options are ignored.
EOF
}

CONTINUE=0
ACCOUNT=""
POS=()
AI_ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    -c|--continue) CONTINUE=1 ;;
    -a|--account) shift; ACCOUNT="${1:-}" ;;
    -h|--help) usage; exit 0 ;;
    --) shift; AI_ARGS=("$@"); break ;;
    -*) echo "error: unknown option '$1'" >&2; usage >&2; exit 1 ;;
    *) POS+=("$1") ;;
  esac
  shift
done

# `dev-claude 2 [DIR]`: a leading bare number selects the account (unless it's a dir)
if [ -z "$ACCOUNT" ] && [[ "${POS[0]:-}" =~ ^[0-9]+$ ]] && [ ! -d "${POS[0]}" ]; then
  ACCOUNT="${POS[0]}"; POS=("${POS[@]:1}")
fi
ACCOUNT="${ACCOUNT:-1}"
if ! [[ "$ACCOUNT" =~ ^[1-9][0-9]*$ ]]; then
  echo "error: account must be a number >= 1, got '$ACCOUNT'" >&2
  exit 1
fi
# Accounts are a Claude feature — don't create ~/.claude-N for other CLIs
if [ "$ACCOUNT" != 1 ] && [ "$AI_CMD" != "claude" ]; then
  echo "warning: account selection is only supported for claude — ignoring account $ACCOUNT" >&2
  ACCOUNT=1
fi

# ── Claude account: separate config dir per account (own login, own ~/.claude.json).
# Settings, statusline, hooks and projects/ (memory + transcripts, so `-c` can pick
# up a conversation started on another account) are symlinked to ~/.claude.
TMUX_ENV=()   # session environment → every pane (claude + shell) uses the account
if [ "$ACCOUNT" != 1 ]; then
  CLAUDE_DIR="$HOME/.claude-$ACCOUNT"
  TMUX_ENV=(-e "CLAUDE_CONFIG_DIR=$CLAUDE_DIR")
  if [ ! -d "$CLAUDE_DIR" ]; then
    mkdir -p "$CLAUDE_DIR"
    for f in CLAUDE.md settings.json settings.local.json statusline.py hooks projects; do
      [ -e "$HOME/.claude/$f" ] && ln -s "$HOME/.claude/$f" "$CLAUDE_DIR/$f"
    done
    echo "created $CLAUDE_DIR — run /login in the claude pane once for account $ACCOUNT"
  fi
fi

DIR="${POS[0]:-.}"

if [ ! -d "$DIR" ]; then
  echo "error: directory '$DIR' does not exist" >&2
  exit 1
fi
DIR=$(realpath "$DIR")

if [ -z "${POS[1]:-}" ]; then
  # Only [A-Za-z0-9_-]: tmux treats . and : as target separators, and the i3
  # session tracking (sessions.py) reads the name up to the first space
  base=$(basename "$DIR" | sed 's/[^A-Za-z0-9_-]/_/g')
  if [ "$AI_CMD" = "claude" ]; then
    # Full claude keeps the bare folder name; lite claude gets <folder>_claude
    if [ "$LAYOUT" = "lite" ]; then SESSION="${base}_claude"; else SESSION="$base"; fi
  elif [ "$AI_CMD" = "none" ]; then
    SESSION="${base}_none"
  elif [ "$LAYOUT" = "lite" ]; then
    SESSION="${base}_${TAG}"
  else
    SESSION="${base}_${TAG}_full"
  fi
  [ "$ACCOUNT" != 1 ] && SESSION+="_a$ACCOUNT"
else
  SESSION="${POS[1]}"
fi

# Build the AI command line (args are shell-quoted for send-keys)
AI_LINE="$AI_CMD"
if [ "$CONTINUE" = 1 ]; then
  case "$AI_CMD" in
    claude|agy|opencode) AI_LINE+=" --continue" ;;
    *) echo "warning: -c is only supported for claude, agy and opencode — ignored" >&2 ;;
  esac
fi
for a in "${AI_ARGS[@]}"; do AI_LINE+=" $(printf '%q' "$a")"; done

command -v tmux &>/dev/null || { echo "error: tmux not found" >&2; exit 1; }
missing=()
if [ "$LAYOUT" = "full" ]; then
  for cmd in nvim python3; do
    command -v "$cmd" &>/dev/null || missing+=("$cmd")
  done
fi
[ "$AI_CMD" != "none" ] && ! command -v "$AI_CMD" &>/dev/null && missing+=("$AI_CMD")
[ ${#missing[@]} -gt 0 ] && echo "warning: command(s) not found: ${missing[*]}" >&2

attach() {
  # Closing a dev session returns to the launching shell instead of switching to
  # another session. Set it on attach too: tmux-resurrect restores sessions but
  # not their per-session options, so restored/older sessions would otherwise
  # inherit the global "off".
  tmux set -t "$SESSION" detach-on-destroy on 2>/dev/null
  if [ -n "$TMUX" ]; then
    tmux switch-client -t "=$SESSION"
  else
    tmux attach -t "=$SESSION"
  fi
}

# "=" forces an exact name match (otherwise "proj" would match "proj_claude")
if tmux has-session -t "=$SESSION" 2>/dev/null; then
  echo "session '$SESSION' already exists — attaching"
  attach
  exit 0
fi

COLS=${COLUMNS:-$(tput cols 2>/dev/null || echo 220)}
ROWS=${LINES:-$(tput lines 2>/dev/null || echo 50)}

IS_GIT=0
git -C "$DIR" rev-parse --is-inside-work-tree &>/dev/null && IS_GIT=1

# Catppuccin Mocha with a Mauve accent so the gemini workspaces stand apart
apply_gemini_style() {
  tmux set    -t "$SESSION" status-style "bg=#1e1e2e,fg=#cdd6f4"
  tmux set    -t "$SESSION" status-left "#{?client_prefix,#[bg=#f9e2af],#[bg=#cba6f7]}#[fg=#1e1e2e,bold] #S #[bg=#1e1e2e,fg=#cba6f7] "
  local w
  for w in $(tmux list-windows -t "$SESSION" -F '#{window_id}'); do
    tmux set -w -t "$w" window-status-current-format "#[bg=#313244,fg=#cba6f7,bold] #I:#W#{?window_zoomed_flag,[Z],} "
    tmux set -w -t "$w" pane-border-style "fg=#313244"
    tmux set -w -t "$w" pane-active-border-style "fg=#cba6f7"
  done
}

# ── Lite layout: just the AI CLI and a shell
if [ "$LAYOUT" = "lite" ]; then
  # ┌──────────────────────────────┐
  # │  AI CLI             (~75%)   │
  # ├──────────────────────────────┤
  # │  shell              (~25%)   │
  # └──────────────────────────────┘
  AI_WIN="$AI_CMD"
  tmux new-session -d "${TMUX_ENV[@]}" -s "$SESSION" -n "$AI_WIN" -x $COLS -y $ROWS -c "$DIR"
  [ "$TAG" = "gemini" ] && apply_gemini_style
  PANE_AI=$(tmux display-message -p -t "$SESSION:$AI_WIN" '#{pane_id}')
  tmux split-window -v -t "$PANE_AI" -l $(( ROWS * 25 / 100 )) -c "$DIR"
  tmux send-keys -t "$PANE_AI" "$AI_LINE" C-m
  tmux select-pane -t "$PANE_AI"
  # No git window: lazygit is a popup on Ctrl+a g (see ~/.tmux.conf)
  attach
  exit 0
fi

# ── Window 1: code
if [ "$AI_CMD" = "none" ]; then
  # ┌──────────────────────────────┐
  # │                              │
  # │   nvim (~70%)                │
  # │                              │
  # ├──────────────────────────────┤
  # │  terminal (~30%)             │
  # └──────────────────────────────┘
  tmux new-session -d "${TMUX_ENV[@]}" -s "$SESSION" -n code -x $COLS -y $ROWS -c "$DIR"
  PANE_NVIM=$(tmux display-message -p -t "$SESSION:code" '#{pane_id}')
  tmux split-window -v -t "$PANE_NVIM" -l $(( ROWS * 30 / 100 )) -c "$DIR"
else
  # ┌──────────────────┬───────────┐
  # │                  │           │
  # │   nvim (~65%)    │  AI CLI   │
  # │                  │  (~35%)   │
  # ├──────────────────┤           │
  # │  terminal (~30%) │           │
  # └──────────────────┴───────────┘
  tmux new-session -d "${TMUX_ENV[@]}" -s "$SESSION" -n code -x $COLS -y $ROWS -c "$DIR"
  PANE_NVIM=$(tmux display-message -p -t "$SESSION:code" '#{pane_id}')
  PANE_AI=$(tmux split-window   -h -t "$PANE_NVIM" -l $(( COLS * 35 / 100 )) -c "$DIR" -P -F '#{pane_id}')
  tmux split-window -v -t "$PANE_NVIM" -l $(( ROWS * 30 / 100 )) -c "$DIR"
  tmux send-keys -t "$PANE_AI"  "$AI_LINE" C-m
fi
# Pomodoro lives in the tmux status bar: Ctrl+a w opens it (see ~/.tmux.conf)
tmux send-keys -t "$PANE_NVIM" '[ -f Session.vim ] && nvim -S || nvim .' C-m
tmux select-pane -t "$PANE_NVIM"

# ── Window 2: repl
# ┌──────────────────────────────┐
# │  ipython / python3  (~65%)   │
# ├──────────────────────────────┤
# │  shell scratch      (~35%)   │
# └──────────────────────────────┘
tmux new-window -d -t "$SESSION" -n repl -c "$DIR"
PANE_REPL=$(tmux display-message -p -t "$SESSION:repl" '#{pane_id}')
tmux split-window -v -t "$PANE_REPL" -l $(( ROWS * 35 / 100 )) -c "$DIR"
tmux send-keys -t "$PANE_REPL" "command -v ipython >/dev/null && ipython || python3" C-m

# ── Window 3: git (only inside a git repo)
if [ "$IS_GIT" = 1 ]; then
  tmux new-window -d -t "$SESSION" -n git -c "$DIR"
  tmux send-keys -t "$SESSION:git" "lazygit 2>/dev/null || git status" C-m
fi

# ── Window 4: openocd (only when run_openocd.sh exists in project dir)
# ┌──────────────────────────────┐
# │  OpenOCD server     (~65%)   │
# ├──────────────────────────────┤
# │  flash / gdb shell  (~35%)   │
# └──────────────────────────────┘
if [[ -f "$DIR/run_openocd.sh" ]]; then
  tmux new-window -d -t "$SESSION" -n openocd -c "$DIR"
  PANE_OCD=$(tmux display-message -p -t "$SESSION:openocd" '#{pane_id}')
  tmux split-window -v -t "$PANE_OCD" -l $(( ROWS * 35 / 100 )) -c "$DIR"
  tmux send-keys -t "$PANE_OCD" "bash run_openocd.sh" C-m
fi

[ "$TAG" = "gemini" ] && apply_gemini_style
tmux select-window -t "$SESSION:code"
attach
