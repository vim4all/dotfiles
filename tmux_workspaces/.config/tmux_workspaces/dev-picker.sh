#!/bin/bash
# Pick a project with rofi and open it in a tmux dev workspace in a new terminal.
#   dev-picker.sh [--tty] [claude|claude_full|gemini|gemini_full|open|open_full|plain]
#                                                          (default: claude)
# --tty: pick with fzf in the current terminal and attach right there (over
#        SSH, e.g. from the phone; `dev` in bash, also run at SSH login).
#        Keys: Enter open · Ctrl+r claude --continue · Ctrl+t another Claude
#        account · Ctrl+k kill session
# List, top to bottom:
#   ● session  ·  folder      running tmux sessions
#   ~   work   ~/notes        home, then the folders used most (zoxide), 30 in all
#   work/firmware             the other ~/wrk_dir/<group>/<project> folders
# Keys:
#   Enter  — open (attach if it's a running session)
#   Ctrl+r — open a new workspace with `claude --continue` (r = resume)
#   Ctrl+2 — open the folder (or the session's folder) with Claude account 2;
#            Ctrl+3 … likewise, for every ~/.claude-N there is (dev.sh -a N)
#   Ctrl+o — open the folder (or the session's folder) in VimCommander (rofi only)
#   Ctrl+k — kill the selected session (asks first)
# Ctrl, not Alt, so the same keys work in fzf from the phone (no Alt key there).
# A session that is already on screen gets focused; new terminals open on the
# dev workspaces (2: dev main screen, 1: dev left, 3: ref — two per workspace, first free).
TTY=0
[ "$1" = "--tty" ] && { TTY=1; shift; }
MODE="${1:-claude}"
WS="$HOME/.config/tmux_workspaces/dev_${MODE}.sh"
ACCOUNTS=()   # Claude accounts besides the first
if [[ "$MODE" == claude* ]]; then
  for d in "$HOME"/.claude-[2-9]; do [ -d "$d" ] && ACCOUNTS+=("${d##*-}"); done
fi

say() { if [ $TTY = 1 ]; then echo "dev: $*" >&2; else notify-send "dev-picker" "$*"; fi; }

attach_session() { # session — closing it returns to the launching shell
  tmux set -t "$1" detach-on-destroy on 2>/dev/null
  if [ -n "$TMUX" ]; then exec tmux switch-client -t "=$1"; fi
  exec tmux attach -t "=$1"
}

[ -f "$WS" ] || { say "unknown mode: $MODE"; exit 1; }
WRK="$HOME/wrk_dir"

short() { local p="$1"; p="${p#$WRK/}"; [ "$p" = "$1" ] && p="${1/#$HOME/\~}"; printf '%s' "$p"; }

# Folders under ~/wrk_dir that are worth listing: group/project, or a top-level
# folder that is itself a project (EVerest) — but not its source subfolders.
is_project() {
  local d="$1"
  [ -e "$d/.git" ] || [ -f "$d/CMakeLists.txt" ] || [ -f "$d/platformio.ini" ] ||
  [ -f "$d/Makefile" ] || [ -f "$d/pyproject.toml" ] || [ -f "$d/package.json" ]
}
projects() {
  local top d
  for top in "$WRK"/*/; do
    top="${top%/}"
    case "$(basename "$top")" in build|.*|_*) continue ;; esac
    if is_project "$top"; then echo "$top"; continue; fi
    for d in "$top"/*/; do
      d="${d%/}"
      [ -d "$d" ] && case "$(basename "$d")" in build|.*|_*) ;; *) echo "$d" ;; esac
    done
  done
}

declare -A SESSION_DIR
while IFS=$'\t' read -r s p; do SESSION_DIR["$s"]="$p"; done \
  < <(tmux list-sessions -F $'#S\t#{session_path}' 2>/dev/null)

list() {
  # Running sessions; drop the folders they cover from the lists below
  local s d n=0
  declare -A seen=()
  for s in "${!SESSION_DIR[@]}"; do
    printf '● %s  ·  %s\n' "$s" "$(short "${SESSION_DIR[$s]}")"
  done | sort -k2
  for s in "${!SESSION_DIR[@]}"; do seen["${SESSION_DIR[$s]}"]=1; done

  # Home (zoxide leaves it out), then the folders used most. -a and no check for
  # Drive folders: once an hour each check waits ~0.4 s for the network
  while read -r d; do
    [ -n "${seen[$d]}" ] && continue
    case "$d" in
      /|/home|/tmp|/tmp/*) continue ;;
      "$HOME"/GoogleDrive/*) ;;
      *) [ -d "$d" ] || continue ;;
    esac
    seen["$d"]=1; short "$d"; echo
    n=$((n + 1)); [ $n -ge 30 ] && break
  done < <(echo "$HOME"; zoxide query -la 2>/dev/null)

  while read -r d; do
    [ -n "${seen[$d]}" ] && continue; seen["$d"]=1; short "$d"; echo
  done < <(projects)
}

# The list comes from <(…), not a pipe: a pipe would make the picker wait for the
# whole list after a choice, also when a slow disk or network holds it up
choice=$(
  if [ $TTY = 1 ]; then
    # fzf; map its --expect keys onto rofi's custom-key exit codes
    keys=ctrl-r,ctrl-k header="Enter open · ^R continue · ^K kill · Esc shell"
    [ ${#ACCOUNTS[@]} -gt 0 ] && keys+=,ctrl-t header+=$'\n^T another Claude account'
    out=$(fzf --reverse --no-sort --prompt "dev-$MODE ▸ " --expect "$keys" --header "$header") || exit 1
    key=$(head -1 <<<"$out"); sel=$(sed -n 2p <<<"$out")
    printf '%s' "$sel"
    case "$key" in ctrl-r) exit 10 ;; ctrl-k) exit 12 ;; ctrl-t) exit 30 ;; *) exit 0 ;; esac
  else
    keys=(-kb-custom-1 "Control+r" -kb-custom-2 "Control+o" -kb-custom-3 "Control+k")
    help=$'Enter: open  ·  Ctrl+r: claude --continue  ·  Ctrl+o: VimCommander\nCtrl+k: kill session'
    for n in "${ACCOUNTS[@]}"; do
      keys+=("-kb-custom-$((n + 2))" "Control+$n"); help+="  ·  Ctrl+$n: account $n"
    done
    rofi -dmenu -i -p "dev-$MODE" -mesg "$help" -kb-remove-to-eol "" "${keys[@]}" -no-show-icons
  fi < <(list)
)
rc=$?
ACCOUNT=""
case $rc in
  0|10|11|12) ;;
  1[3-9]|20) ACCOUNT=$((rc - 11)) ;;             # Ctrl+2 … Ctrl+9
  30) read -rsn1 -p "Claude account (${ACCOUNTS[*]}): " ACCOUNT </dev/tty; echo >&2
      [[ " ${ACCOUNTS[*]} " == *" $ACCOUNT "* ]] || exit 0 ;;
  *) exit 0 ;;
esac
[ -z "$choice" ] && exit 0

session=""
if [[ "$choice" == "● "* ]]; then
  session="${choice#● }"; session="${session%%  ·  *}"
  dir="${SESSION_DIR[$session]}"
elif [[ "$choice" == "~"* || "$choice" == /* ]]; then
  dir="${choice/#\~/$HOME}"
else
  dir="$WRK/$choice"
fi

# Ctrl+k: kill a session, then show the picker again
if [ $rc -eq 12 ]; then
  [ -z "$session" ] && { say "kill only works on a running session (●)"; exit 0; }
  if [ $TTY = 1 ]; then
    read -rp "kill session $session? [y/N] " ok </dev/tty
  else
    ok=$(printf 'no\nyes, kill %s\n' "$session" | rofi -dmenu -i -p "kill session $session?" -no-show-icons)
  fi
  [[ "$ok" == [yY]* ]] && tmux kill-session -t "=$session"
  exec "$0" $([ $TTY = 1 ] && echo --tty) "$MODE"
fi

[ -d "$dir" ] || { say "not a directory: $dir"; exit 1; }

OPTS=(); [ $rc -eq 10 ] && OPTS=(-c)
if [ -n "$ACCOUNT" ]; then
  # Each account has its own session (…_aN): the running one, else a new one
  OPTS=(-a "$ACCOUNT"); session=""
  for s in "${!SESSION_DIR[@]}"; do
    [ "${SESSION_DIR[$s]}" = "$dir" ] && [[ "$s" == *"_a$ACCOUNT" ]] && session="$s"
  done
fi

# Terminal mode: attach in this terminal (switch if already inside tmux)
if [ $TTY = 1 ]; then
  [ -n "$session" ] && attach_session "$session"
  cd "$dir" && exec bash "$WS" "${OPTS[@]}" "$dir"
fi

# Ctrl+o: VimCommander
[ $rc -eq 11 ] && exec "$HOME/.local/bin/vimcommander" "$dir"

# the terminal may not pass i3's environment through, so set PATH explicitly
ENVPATH="$HOME/.local/bin:$HOME/.npm-global/bin:$PATH"

SESSIONS="$HOME/.config/i3/scripts/sessions.py"

# Running session already on screen → focus that terminal instead of opening another
[ -n "$session" ] && "$SESSIONS" focus "$session" && exit 0

# New terminals go to the dev workspaces: 1, then 2, then 3, two per workspace
# (see sessions.py pick-ws). Switch there first so the window opens in place.
ws=$("$SESSIONS" pick-ws 2>/dev/null)
[ -n "$ws" ] && i3-msg -q "workspace --no-auto-back-and-forth \"$ws\""

# Running session → just attach (closing it returns to the launching shell)
if [ -n "$session" ]; then
  tmux set -t "$session" detach-on-destroy on 2>/dev/null
  exec ~/.config/i3/scripts/term.sh env PATH="$ENVPATH" tmux attach -t "=$session"
fi

exec ~/.config/i3/scripts/term.sh -d "$dir" \
  env PATH="$ENVPATH" bash "$WS" "${OPTS[@]}" "$dir"
