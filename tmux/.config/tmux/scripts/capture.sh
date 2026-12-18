#!/bin/bash
# Quick capture inside tmux (prefix i): park a thought without leaving what
# you're doing. Type one line, Enter appends it to the Obsidian inbox with a
# timestamp, Esc drops it. Same inbox, format and look as Alt+N (i3 rofi,
# AeroSpace fzf, GlazeWM), and it works over SSH from the phone. The i3 bar
# shows how many lines wait in the inbox.
# Vault: $OBSIDIAN_VAULT, else ~/Documents/RemoteKnowledgeBase.
set -u
VAULT="${OBSIDIAN_VAULT:-$HOME/Documents/RemoteKnowledgeBase}"
INBOX="$VAULT/99_Input/Inbox.md"

# The latest inbox lines, newest first, for context only (--disabled: typing
# doesn't filter them, and Enter always takes what was typed)
recent() { [ -f "$INBOX" ] && grep '^- ' "$INBOX" | tail -n 10 | awk '{ l[NR] = $0 } END { for (i = NR; i > 0; i--) print l[i] }' || true; }
text=$(recent | fzf --disabled --print-query --bind 'enter:print-query' --no-sort \
  --height 100% --layout=reverse --info=hidden --pointer=' ' --gutter=' ' --prompt 'capture ▸ ' \
  --header "→ ${INBOX#"$VAULT"/}   Enter saves · Esc drops" \
  --color='bg+:-1,fg:#6c7086,fg+:#6c7086,hl:#6c7086,hl+:#6c7086,header:#89b4fa,prompt:#cba6f7,query:#cdd6f4,border:#cba6f7' \
  --border=rounded --border-label ' Quick capture ' --border-label-pos=3) || exit 0
[ -z "${text//[[:space:]]/}" ] && exit 0

mkdir -p "$(dirname "$INBOX")"
[ -f "$INBOX" ] || printf '# Inbox\n\n' > "$INBOX"
printf -- '- %s %s\n' "$(date '+%Y-%m-%d %H:%M')" "$text" >> "$INBOX"
tmux display-message -d 1500 "📥 captured: $text" 2>/dev/null
pkill -USR1 -x i3status 2>/dev/null   # the i3 bar's inbox count, now
exit 0
