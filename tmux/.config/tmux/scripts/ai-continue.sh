#!/bin/bash
# tmux-resurrect restore command for Claude panes: `claude --continue` under the
# right account. Resurrect doesn't save the session environment, so an _aN
# session (dev.sh -a N) would otherwise come back on account 1. The account is
# read from the session-name suffix and also put back into the session
# environment, so panes opened later use it too.
#   ai-continue.sh [claude ARGS...]
s=$(tmux display-message -p '#S' 2>/dev/null)
if [[ "$s" =~ _a([0-9]+)$ ]] && [ "${BASH_REMATCH[1]}" != 1 ]; then
  export CLAUDE_CONFIG_DIR="$HOME/.claude-${BASH_REMATCH[1]}"
  tmux set-environment -t "=$s" CLAUDE_CONFIG_DIR "$CLAUDE_CONFIG_DIR"
fi
exec claude --continue "$@"
