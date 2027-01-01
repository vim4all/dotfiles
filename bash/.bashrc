# ~/.bashrc: executed by bash(1) for non-login shells.
#
# ══════════════════════════════════════════════════════════════════════════════
#  OVERVIEW
#  A lean, functional bash config. No frameworks, no plugins — just bash.
#
#  SHELL OPTIONS
#    globstar   — ** matches files recursively (ls **/*.c)
#    cdspell    — typo correction for cd (cd Docuemnts → Documents)
#    autocd     — type a directory path to enter it without typing 'cd'
#
#  HISTORY
#    100k entries, no duplicates, timestamped. Shared across all sessions
#    in real time via 'history -a; history -n' in PROMPT_COMMAND.
#
#  READLINE
#    Up/Down     — partial-string history search (type prefix, then arrow up)
#    Tab         — case-insensitive, single-press shows all options
#
#  PROMPT  →   path [branch ●] [venv]  ❯
#    branch      — current git branch (yellow)
#    ●           — dim dot when there are uncommitted changes
#    venv        — active Python virtualenv name (dim)
#    ❯           — green on success, red on non-zero exit code
#
#  ALIASES
#    ll          — long list with human-readable sizes
#    la          — same but includes hidden files
#    .. / ... / ....  — go up 1 / 2 / 3 directories
#    cls         — clear screen
#    path        — print $PATH one entry per line
#    duh         — disk usage of current directory, sorted by size
#    week        — print current ISO week number
#    rg          — ripgrep with --smart-case (case-insensitive unless uppercase)
#
#  FUNCTIONS
#    mkcd <dir>      — mkdir -p and cd into it in one step
#    extract <file>  — unpack any archive (tar.gz, zip, 7z, bz2, zst, …)
#    vifm            — open vifm and cd to the last visited directory on exit
#
#  TOOLS
#    zoxide      — smart cd replacement (use 'z' instead of 'cd')
#    fzf         — Ctrl+R fuzzy history · Ctrl+T insert a file path · Ctrl+G cd
#                  into a subfolder · **<Tab> fuzzy completion (vim **, kill **)
#    keys        — Ctrl+←/→ move by word (Alt is the window manager's)
#    bat / fd    — Ubuntu's batcat / fdfind under their usual names
#    lesspipe    — makes 'less' handle binary/compressed files gracefully
#
#  PATH  (in order of precedence)
#    ~/.local/bin · ~/bin · ~/.npm-global/bin · ~/.opencode/bin ·
#    ~/.local/stm32cube/bin · system   (~/.config/shell/env.sh)
# ══════════════════════════════════════════════════════════════════════════════

# ── PATH + environment ─────────────────────────────────────────────────────────
# Above the interactive check, so `ssh host cmd` gets it too (POSIX, shared
# with ~/.profile; re-sourcing never duplicates PATH entries)
[ -r "$HOME/.config/shell/env.sh" ] && . "$HOME/.config/shell/env.sh"

# If not running interactively, don't do anything
case $- in
    *i*) ;;
      *) return;;
esac

# ── Shell options ──────────────────────────────────────────────────────────────
# globstar  — enables ** for recursive globs (e.g. ls **/*.c)
# cdspell   — fixes minor typos in cd (e.g. cd Docuemnts works)
# autocd    — type a path alone to cd into it, no 'cd' needed
shopt -s histappend checkwinsize globstar cdspell autocd

# ── History ────────────────────────────────────────────────────────────────────
HISTCONTROL=ignoreboth:erasedups  # no duplicates; a leading space keeps a command out
HISTSIZE=100000
HISTFILESIZE=200000
HISTTIMEFORMAT="%F %T  "           # timestamp each history entry
HISTIGNORE='ls:ll:la:l:cd:pwd:clear:cls:exit'   # trivial commands stay out of history

# ── Readline ───────────────────────────────────────────────────────────────────
# Up/down arrows do partial-string history search — type 'git' then press up
# to cycle only through past git commands.
bind '"\e[A": history-search-backward' 2>/dev/null
bind '"\e[B": history-search-forward'  2>/dev/null
bind 'set completion-ignore-case on'       # case-insensitive tab completion
bind 'set show-all-if-ambiguous on'        # single-tab shows all options
bind 'set mark-symlinked-directories on'   # append / to symlinked dirs

# ── Environment ────────────────────────────────────────────────────────────────
# iSH (iPhone) reports TERM=xterm but handles 256 colours; without this tmux,
# Claude and the prompt fall back to 8 colours over SSH
[ -n "$SSH_CONNECTION" ] && [ "$TERM" = "xterm" ] && export TERM=xterm-256color
export EDITOR=nvim
export LESS='-RFXi --mouse'   # -R colors, -F quit if one screen, -X no clear, -i smart case
export LESSHISTFILE=/dev/null  # don't litter ~/.lesshst
[ -x /usr/bin/lesspipe ] && eval "$(SHELL=/bin/sh lesspipe)"

# chroot label (Debian)
if [ -z "${debian_chroot:-}" ] && [ -r /etc/debian_chroot ]; then
    debian_chroot=$(cat /etc/debian_chroot)
fi

# ── Colors ─────────────────────────────────────────────────────────────────────
if [ -x /usr/bin/dircolors ]; then
    test -r ~/.dircolors && eval "$(dircolors -b ~/.dircolors)" || eval "$(dircolors -b)"
    alias ls='ls --color=auto --group-directories-first'
    alias grep='grep --color=auto'
elif [ "$(uname)" = Darwin ]; then
    # BSD ls: -G colours; LSCOLORS ≈ the GNU defaults (blue dirs, cyan links…)
    export CLICOLOR=1 LSCOLORS=ExGxFxdaCxDaDahbadacec
    alias grep='grep --color=auto'
fi

# ── Prompt ─────────────────────────────────────────────────────────────────────
# Format:  path [branch ●] [venv]  ❯
#   ●  — dim dot when repo has uncommitted changes
#   ❯  — green on success, red on non-zero exit
__build_ps1() {
    local exit_code=$?
    # A program that died can leave mouse reporting on: moving the mouse then types
    # "35;37;17M" here. Turn it off
    printf '\e[?1000;1002;1003;1006l'

    local reset='\[\033[00m\]'
    local blue='\[\033[38;2;137;180;250m\]'
    local yellow='\[\033[38;2;249;226;175m\]'
    local green='\[\033[38;2;166;227;161m\]'
    local red='\[\033[38;2;243;139;168m\]'
    local dim='\[\033[2m\]'

    # One git call for branch + dirty state. Detached HEAD (normal in Yocto
    # layers) shows the short hash. Huge repo: `git config prompt.dirty false`
    # skips the dirty check there (branch only, no status scan).
    local git_part="" branch="" dirty="" line
    if [ "$(git config --get prompt.dirty 2>/dev/null)" = false ]; then
        branch=$(git symbolic-ref --short -q HEAD 2>/dev/null || git rev-parse --short HEAD 2>/dev/null)
    else
        local oid="" head=""
        while IFS= read -r line; do
            case $line in
                '# branch.oid '*)  oid=${line#\# branch.oid } ;;
                '# branch.head '*) head=${line#\# branch.head } ;;
                '#'*) ;;
                *) dirty="${dim} ●${reset}"; break ;;
            esac
        done < <(git status --porcelain=v2 --branch 2>/dev/null)
        if [ "$head" = "(detached)" ]; then branch=${oid:0:7}; else branch=$head; fi
    fi
    [ -n "$branch" ] && git_part=" ${yellow} ${branch}${reset}${dirty}"

    local venv_part=""
    [ -n "$VIRTUAL_ENV" ] && venv_part=" ${dim}($(basename "$VIRTUAL_ENV"))${reset}"

    local arrow_color
    [ "$exit_code" -eq 0 ] && arrow_color=$green || arrow_color=$red

    PS1="${blue} \w${reset}${git_part}${venv_part} ${arrow_color}❯${reset} "
}

PROMPT_COMMAND="__build_ps1; history -a; history -n"   # -n: read only new lines, not the whole file

# ── Aliases ────────────────────────────────────────────────────────────────────
alias ll='ls -lhF'             # long list, human-readable sizes
alias la='ls -lhAF'            # same + hidden files
alias l='ls -CF'
alias ..='cd ..'
alias ...='cd ../..'
alias ....='cd ../../..'
alias cls='clear'
alias path='echo "$PATH" | tr : "\n"'   # print PATH one entry per line
alias duh='du -sh -- * | sort -h'       # disk usage of current dir, sorted
alias week='date +%V'                   # current ISO week number
alias rg='rg --smart-case'             # case-insensitive unless uppercase used

# ── Functions ──────────────────────────────────────────────────────────────────
mkcd() { mkdir -p "$1" && cd "$1"; }   # create dir and cd into it

# extract <file> — universal archive unpacker
extract() {
    case "$1" in
        *.tar.bz2)  tar xjf "$1"         ;;
        *.tar.gz)   tar xzf "$1"         ;;
        *.tar.xz)   tar xJf "$1"         ;;
        *.tar.zst)  tar --zstd -xf "$1"  ;;
        *.tar)      tar xf "$1"          ;;
        *.bz2)      bunzip2 "$1"         ;;
        *.gz)       gunzip "$1"          ;;
        *.zip)      unzip "$1"           ;;
        *.7z)       7z x "$1"            ;;
        *)          echo "Don't know how to extract '$1'" ;;
    esac
}

# vifm: cd to last visited directory on exit
vifm() {
    local tmp dir
    tmp=$(mktemp)
    command vifm --choose-dir "$tmp" "$@"
    dir=$(cat "$tmp")
    rm -f "$tmp"
    [ -d "$dir" ] && cd "$dir"
}

# ── Completions ────────────────────────────────────────────────────────────────
if ! shopt -oq posix; then
    if [ -f /usr/share/bash-completion/bash_completion ]; then
        . /usr/share/bash-completion/bash_completion
    elif [ -n "${HOMEBREW_PREFIX:=$(brew --prefix 2>/dev/null)}" ] &&
         [ -r "$HOMEBREW_PREFIX/etc/profile.d/bash_completion.sh" ]; then
        . "$HOMEBREW_PREFIX/etc/profile.d/bash_completion.sh"   # macOS: brew bash-completion@2
    elif [ -f /etc/bash_completion ]; then
        . /etc/bash_completion
    fi
fi

# ── Tools ──────────────────────────────────────────────────────────────────────
eval "$(zoxide init bash)"

# ── fzf ───────────────────────────────────────────────────────────────────────
# Ubuntu ships fd/bat as fdfind/batcat; macOS (brew) under their real names
__fd=fd;  command -v fd  >/dev/null || { __fd=fdfind;  alias fd='fdfind'; }
__bat=bat; command -v bat >/dev/null || { __bat=batcat; alias bat='batcat'; }
if command -v fzf >/dev/null; then
  export FZF_DEFAULT_COMMAND="$__fd --type f --hidden --follow --exclude .git"
  export FZF_CTRL_T_COMMAND="$FZF_DEFAULT_COMMAND"
  export FZF_ALT_C_COMMAND="$__fd --type d --hidden --follow --exclude .git"
  # Catppuccin Mocha
  export FZF_DEFAULT_OPTS='--height 40% --layout=reverse --border
    --color=bg+:#313244,spinner:#f5e0dc,hl:#f38ba8,fg:#cdd6f4,header:#f38ba8
    --color=info:#cba6f7,pointer:#f5e0dc,marker:#f5e0dc,fg+:#cdd6f4,prompt:#cba6f7,hl+:#f38ba8'
  export FZF_CTRL_T_OPTS="--preview '$__bat --color=always --style=numbers --line-range :200 {} 2>/dev/null'"
  export FZF_ALT_C_OPTS="--preview 'ls -1F --color=always {} | head -50'"
  if [ -f /usr/share/doc/fzf/examples/key-bindings.bash ]; then
    for f in /usr/share/doc/fzf/examples/key-bindings.bash \
             /usr/share/bash-completion/completions/fzf; do
      [ -f "$f" ] && . "$f"
    done
  else
    eval "$(fzf --bash 2>/dev/null)"   # newer fzf (brew on macOS) carries its own
  fi
  # fzf's cd is on Alt+C, which the window manager owns (i3 / GlazeWM /
  # AeroSpace); Ctrl+G replays it
  bind -m emacs-standard '"\C-g": "\ec"'
fi
# Word moves without Alt (Alt+F/B are the window manager's)
bind '"\e[1;5C": forward-word'
bind '"\e[1;5D": backward-word'
# direnv: per-project environments from .envrc (ESP32 projects: `use esp_idf`,
# see ~/.config/direnv/lib/esp_idf.sh). Messages are dimmed.
if command -v direnv >/dev/null; then
  export DIRENV_LOG_FORMAT=$'\e[2mdirenv: %s\e[0m'
  eval "$(direnv hook bash)"
fi

# ── Workspace aliases ──────────────────────────────────────────────────────────
alias dev-claude="bash $HOME/.config/tmux_workspaces/dev_claude.sh"
alias dev-claude-full="bash $HOME/.config/tmux_workspaces/dev_claude_full.sh"
alias dev-gemini="bash $HOME/.config/tmux_workspaces/dev_gemini.sh"
alias dev-gemini-full="bash $HOME/.config/tmux_workspaces/dev_gemini_full.sh"
alias dev-open="bash $HOME/.config/tmux_workspaces/dev_open.sh"
alias dev-open-full="bash $HOME/.config/tmux_workspaces/dev_open_full.sh"
alias dev-plain="bash $HOME/.config/tmux_workspaces/dev_plain.sh"
# TigerVNC desktop :1 runs as a user unit (vnc package); restart it after
# changing ~/.vnc/config or xstartup
alias vnc-restart='systemctl --user restart vncserver@:1'
alias claude-notes='claude --add-dir ~/Documents/RemoteKnowledgeBase'   # Claude with Obsidian vault access

# kitty: remote hosts don't know TERM=xterm-kitty — use a generic one over ssh
[ "$TERM" = "xterm-kitty" ] && alias ssh='TERM=xterm-256color ssh'

# ── Project picker in the terminal ─────────────────────────────────────────────
# `dev` = Alt+P for the terminal (fzf): attach a session or start dev-claude.
# An SSH login (e.g. iSH on the phone) opens it straight away; Esc → plain shell.
# Skip it once with: ssh -t host 'DEV_NO_PICKER=1 bash -l'
alias dev='bash ~/.config/tmux_workspaces/dev-picker.sh --tty'
if [ -n "$SSH_CONNECTION" ] && [ -z "$TMUX" ] && [ -z "$DEV_NO_PICKER" ] && [ "$SHLVL" -le 1 ] &&
   command -v fzf >/dev/null && command -v tmux >/dev/null; then
  bash ~/.config/tmux_workspaces/dev-picker.sh --tty
fi

# This machine only (nvm, work tools…): not in the repo. Installers that append
# to ~/.bashrc write into the repo through the link — move their lines here.
[ -f ~/.bashrc.local ] && . ~/.bashrc.local
