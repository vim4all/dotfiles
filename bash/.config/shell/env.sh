# shellcheck shell=sh
# Shared environment, POSIX sh. Sourced by ~/.profile (the graphical session
# runs it with sh, so i3/rofi get the same PATH) and by the top of ~/.bashrc
# (terminals and `ssh host cmd`). Safe to source repeatedly: no duplicates.

__path_add() {
    [ -d "$1" ] || return 0
    case ":$PATH:" in *":$1:"*) ;; *) PATH="$1:$PATH" ;; esac
}
# macOS: Homebrew first (its bash, git, … over Apple's old ones)
__path_add /usr/local/bin
__path_add /usr/local/sbin
__path_add /opt/homebrew/sbin
__path_add /opt/homebrew/bin
__path_add "$HOME/.local/stm32cube/bin"
__path_add "$HOME/.opencode/bin"     # opencode's installer appends to ~/.bashrc; it lives here instead
__path_add "$HOME/.npm-global/bin"
__path_add "$HOME/bin"
__path_add "$HOME/.local/bin"        # added last = highest precedence
unset -f __path_add
export PATH

export STM32CubeMX_PATH="$HOME/STM32CubeMX"
