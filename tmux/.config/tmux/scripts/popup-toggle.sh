#!/bin/bash
# Open / hide a tool that keeps running in its own tmux session, in a popup.
#   popup-toggle.sh CLIENT CURRENT_SESSION TOOL [WIDTH HEIGHT]
# Called from a key binding as
#   run-shell -b "bash popup-toggle.sh '#{client_name}' '#{session_name}' TOOL"
# Pressed inside the tool's session (its popup): detach only this client, so
# the popup closes and the tool keeps running. Otherwise: open the popup.
#   TOOL = pom (Pomodoro, Ctrl+a w) · scratch (shell, Ctrl+a t) · music (Ctrl+a a)
client=$1 current=$2 tool=$3 w=$4 h=$5

case $tool in
  pom)
    w=${w:-64} h=${h:-24}
    # detach-on-destroy on: when pom quits, the popup closes (with the global
    # "off" it would switch to another session inside the popup)
    # a "pom" session tmux-resurrect brought back holds only a shell: drop it
    if tmux has-session -t =pom 2>/dev/null &&
       [[ $(tmux display-message -p -t =pom: '#{pane_current_command}') != python* ]]; then
      tmux kill-session -t =pom
    fi
    cmd='tmux new-session -A -s pom "python3 ~/.config/tmux_workspaces/pom.py ui" \; set-option -t pom detach-on-destroy on' ;;
  scratch)
    w=${w:-50%} h=${h:-50%}
    cmd='tmux new-session -A -s scratch \; set-option -t scratch detach-on-destroy on' ;;
  music)
    w=${w:-90%} h=${h:-90%}
    cmd='env -u TMUX ~/.local/bin/music' ;;
  *) tmux display-message -c "$client" "popup-toggle: unknown tool $tool"; exit 1 ;;
esac

if [ "$current" = "$tool" ]; then
  exec tmux detach-client -t "$client"
fi
exec tmux display-popup -c "$client" -E -w "$w" -h "$h" "$cmd"
