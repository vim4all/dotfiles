#!/bin/bash
# tmux-resurrect restore command for AI CLI panes: claude, opencode, agy.
#   ai-continue.sh [TOOL]      TOOL = claude (default) | opencode | agy
#
# Lazy: after a reboot the pane waits for a key instead of starting the CLI,
# so restored sessions you don't open cost no memory or CPU.
#   Enter    continue the last conversation in this folder (TOOL --continue)
#   n        new conversation
#   Ctrl+C   plain shell
#
# While it waits, this process is named after TOOL (exec -a), so its command
# line starts with "claude …": tmux-resurrect's next save (every 5 min) still
# sees the CLI in this pane and restores it again, lazily, after the next reboot.
#
# Claude account: resurrect doesn't save the session environment, so an _aN
# session (dev.sh -a N) would come back on account 1. The account is read from
# the session-name suffix and also put back into the session environment, so
# panes opened later use it too.
tool=${1:-claude}
case $tool in
  claude | opencode | agy) ;;
  *) echo "ai-continue.sh: unknown tool '$tool'" >&2; exit 1 ;;
esac

[ "$2" = --waiting ] || exec -a "$tool" /bin/bash "$0" "$tool" --waiting

s=$(tmux display-message -p -t "${TMUX_PANE:-}" '#S' 2>/dev/null)
account=
if [ "$tool" = claude ] && [[ "$s" =~ _a([0-9]+)$ ]] && [ "${BASH_REMATCH[1]}" != 1 ]; then
  account=${BASH_REMATCH[1]}
  export CLAUDE_CONFIG_DIR="$HOME/.claude-$account"
  tmux set-environment -t "=$s" CLAUDE_CONFIG_DIR "$CLAUDE_CONFIG_DIR"
fi

printf '\n  \033[1;34m%s\033[0m%s  \033[2m%s\033[0m\n\n' "$tool" "${account:+ (account $account)}" "${PWD/#$HOME/\~}"
printf '  Enter   continue the last conversation\n'
printf '  n       new conversation\n'
printf '  Ctrl+C  shell\n'
read -rsn1 key || exit 0
case $key in
  n | N) exec "$tool" ;;
  *) exec "$tool" --continue ;;
esac
