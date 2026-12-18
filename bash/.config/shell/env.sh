# shellcheck shell=sh
# Shared environment, POSIX sh. Sourced by ~/.profile (the graphical session
# runs it with sh, so i3/rofi get the same PATH) and by the top of ~/.bashrc
# (terminals and `ssh host cmd`). Safe to source repeatedly: no duplicates.

__path_add() {
    [ -d "$1" ] || return 0
    case ":$PATH:" in *":$1:"*) ;; *) PATH="$1:$PATH" ;; esac
}
# macOS: Homebrew ahead of Apple's tools (bash 5, git, …). Moved to the front
# if /usr/bin is ahead of it: /etc/profile's path_helper puts /usr/bin first.
for __d in /opt/homebrew/sbin /opt/homebrew/bin; do
    [ -d "$__d" ] || continue
    case ":$PATH:" in *":$__d:"*":/usr/bin:"*) continue ;; esac   # already ahead of Apple's
    __p=":$PATH:"; while case $__p in *":$__d:"*) true ;; *) false ;; esac; do __p="${__p%%":$__d:"*}:${__p#*":$__d:"}"; done
    __p="${__p#:}"; PATH="$__d:${__p%:}"
done
unset __d __p
__path_add "$HOME/.local/stm32cube/bin"
__path_add "$HOME/.opencode/bin"     # opencode's installer appends to ~/.bashrc; it lives here instead
__path_add "$HOME/.npm-global/bin"
__path_add "$HOME/bin"
__path_add "$HOME/.local/bin"        # added last = highest precedence
unset -f __path_add
export PATH

export STM32CubeMX_PATH="$HOME/STM32CubeMX"
