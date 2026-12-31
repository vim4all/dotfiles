#!/bin/bash
# Where was I? One line per tmux session about what you were in the middle of,
# so coming back after a break or an interruption starts from there, not from
# zero. Shown pinned in the status bar (📌) and for a few seconds when you
# attach or switch to the session, or come back to its window after a while
# (`flow watch`). Kept in files, so it survives a reboot.
# Without a note it shows the last thing you asked Claude there.
#
#   note.sh ask [SESSION]          prompt for it (prefix W; i3 focus mode asks at the break)
#   note.sh set SESSION [TEXT]     save it; no text clears it
#   note.sh show [SESSION]         load it into the status bar, flash it with its age
#   note.sh get SESSION            print it
#
# SESSION defaults to the current one. Files: ~/.local/state/where-was-i/SESSION
# (first line: when, as epoch seconds; second: the note).
set -u
DIR="${XDG_STATE_HOME:-$HOME/.local/state}/where-was-i"

current() { tmux display-message -p '#S' 2>/dev/null; }
file() { printf '%s/%s' "$DIR" "${1//\//_}"; }
note() { [ -f "$(file "$1")" ] && sed -n 2p "$(file "$1")"; }

age() { # seconds → "5 min" / "3 h" / "2 days"
  local s=$1
  if [ "$s" -lt 3600 ]; then echo "$((s / 60)) min"
  elif [ "$s" -lt 172800 ]; then echo "$((s / 3600)) h"
  else echo "$((s / 86400)) days"; fi
}

set_note() { # session, text
  local s=$1 text=${2:-}
  text=$(printf '%s' "$text" | tr '\n' ' ' | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')
  if [ -z "$text" ]; then
    rm -f "$(file "$s")"
    tmux set-option -t "=$s:" -u @note 2>/dev/null
  else
    mkdir -p "$DIR"
    printf '%s\n%s\n' "$(date +%s)" "$text" > "$(file "$s")"
    tmux set-option -t "=$s:" @note "$text" 2>/dev/null
  fi
  tmux refresh-client -S 2>/dev/null
}

show() {
  local s=$1 f text when
  f=$(file "$s")
  if [ ! -f "$f" ]; then
    tmux set-option -t "=$s:" -u @note 2>/dev/null
    asked "$s"
    return 0
  fi
  when=$(sed -n 1p "$f"); text=$(sed -n 2p "$f")
  tmux set-option -t "=$s:" @note "$text" 2>/dev/null
  flash "$s" "📌 where you were ($(age $(( $(date +%s) - ${when:-0} ))) ago): $text"
}

# # doubled, so tmux doesn't run #(…). By session: tmux 3.2a's -c is broken
flash() { # session, message
  tmux display-message -t "=$1:" -d 8000 "${2//\#/##}" 2>/dev/null
}

# No note: the last thing you asked Claude here, when that is a while ago
# (written by the Claude hook notify.py)
asked() {
  local f="$DIR/asked/${1//\//_}" when ago
  [ -f "$f" ] || return 0
  when=$(sed -n 1p "$f"); ago=$(( $(date +%s) - ${when:-0} ))
  [ "$ago" -ge 1200 ] && flash "$1" "↩ $(age "$ago") ago you asked: $(sed -n 2p "$f")"
  return 0
}

ask() { # in a terminal (the prefix W popup); Enter saves, Esc keeps the old note
  local s=$1 old text
  old=$(note "$s")
  text=$(printf '' | fzf --disabled --print-query --query "$old" --bind 'enter:print-query' \
    --height 100% --layout=reverse --info=hidden --pointer=' ' --gutter=' ' --prompt 'where was I ▸ ' \
    --header "session $s   Enter saves (empty: clears) · Esc keeps it" \
    --color='bg+:-1,header:#89b4fa,prompt:#cba6f7,query:#cdd6f4,border:#cba6f7' \
    --border=rounded --border-label ' Where was I? ' --border-label-pos=3) || return 0
  set_note "$s" "$text"
}

cmd=${1:-show}
s=${2:-$(current)}
[ -n "$s" ] || { echo "note.sh: no tmux session" >&2; exit 1; }
case $cmd in
  ask)  ask "$s" ;;
  set)  set_note "$s" "${3:-}" ;;
  show) show "$s" ;;
  get)  note "$s" ;;
  *)    sed -n '2,16p' "$0"; exit 1 ;;
esac
exit 0
