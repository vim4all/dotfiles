#!/bin/bash
# Set up these dotfiles on a machine (Ubuntu / Debian).
#   ./install.sh          link every package into $HOME with GNU Stow
#   ./install.sh --deps   also install apt packages, kitty and tmux's TPM first
#   ./install.sh i3 tmux  link only these packages
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"

PACKAGES=(bash git i3 i3status dunst picom rofi kitty btop bat lazygit vifm lazydocker tmux tmux_workspaces music pdf clip claude opencode vimcommander vnc direnv ssh keys maint gdrive nvim)

DEPS=0
SEL=()
for a in "$@"; do
  case "$a" in
    --deps) DEPS=1 ;;
    -h|--help) sed -n 2,5p "$0"; exit 0 ;;
    *) SEL+=("$a") ;;
  esac
done
[ ${#SEL[@]} -gt 0 ] && PACKAGES=("${SEL[@]}")

if [ "$DEPS" = 1 ]; then
  sudo apt install -y stow git direnv i3 rofi dunst feh picom flameshot xss-lock i3lock \
    network-manager-gnome pulseaudio-utils dex xbacklight autorandr rclone \
    tmux fzf fd-find bat ripgrep vifm xclip x11-utils python3 \
    cmus cava playerctl libmpv1 zathura poppler-utils ffmpeg python3-mutagen \
    bear \
    python3-xlib python3-dbus libnotify-bin btop ipython3 picocom psmisc \
    gnome-terminal tigervnc-standalone-server
  # bear: compile_commands.json for Makefile projects (clangd)
  # python3-xlib/-dbus: i3status-bt.py, toggle-kbd.py · libnotify-bin: notify-send
  # ipython3, btop: resurrect + stowed config · picocom/psmisc (fuser): serial.sh
  # gnome-terminal + tigervnc: VNC display :1 (term.sh falls back to gnome-terminal)
  if ! command -v kitty >/dev/null; then
    curl -L https://sw.kovidgoyal.net/kitty/installer.sh | sh /dev/stdin launch=n
    mkdir -p ~/.local/bin && ln -sf ~/.local/kitty.app/bin/kitty ~/.local/kitty.app/bin/kitten ~/.local/bin/
  fi
  if ! command -v delta >/dev/null; then   # git pager; not in Ubuntu 22.04's apt
    v=$(curl -fsSL https://api.github.com/repos/dandavison/delta/releases/latest | sed -n 's/.*"tag_name": "\(.*\)".*/\1/p')
    curl -fsSL "https://github.com/dandavison/delta/releases/download/$v/delta-$v-x86_64-unknown-linux-musl.tar.gz" \
      | tar xz -C /tmp && install -m755 "/tmp/delta-$v-x86_64-unknown-linux-musl/delta" ~/.local/bin/delta
  fi
  # fzf: 22.04's apt has 0.29; tmux-sessionx (prefix C-o) needs --scrollbar/--border-label/focus (≥0.36)
  if ! fzf --scrollbar x --filter x </dev/null >/dev/null 2>&1; then
    v=$(curl -fsSL https://api.github.com/repos/junegunn/fzf/releases/latest | sed -n 's/.*"tag_name": "v\{0,1\}\([^"]*\)".*/\1/p')
    mkdir -p ~/.local/bin
    curl -fsSL "https://github.com/junegunn/fzf/releases/download/v$v/fzf-$v-linux_amd64.tar.gz" | tar xz -C ~/.local/bin fzf
  fi
  if ! command -v yt-dlp >/dev/null; then   # ytm (music package); apt's youtube-dl no longer works with YouTube
    mkdir -p ~/.local/bin
    # yt-dlp_linux: standalone, brings its own Python (the plain zipapp needs Python 3.11+, 22.04 has 3.10)
    curl -fsSL -o ~/.local/bin/yt-dlp https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp_linux
    chmod +x ~/.local/bin/yt-dlp   # updates itself: yt-dlp -U (ytm does it when a download fails)
  fi
  if ! command -v gitleaks >/dev/null; then   # pre-commit secret scan; not in 22.04's apt
    v=$(curl -fsSL https://api.github.com/repos/gitleaks/gitleaks/releases/latest | sed -n 's/.*"tag_name": "v\(.*\)".*/\1/p')
    mkdir -p ~/.local/bin
    curl -fsSL "https://github.com/gitleaks/gitleaks/releases/download/v$v/gitleaks_${v}_linux_x64.tar.gz" \
      | tar xz -C ~/.local/bin gitleaks
  fi
  if [ ! -x ~/.local/bin/zoxide ]; then   # 22.04's apt has 0.4.3 (no --exclude, VimCommander's :z failed)
    v=$(curl -fsSL https://api.github.com/repos/ajeetdsouza/zoxide/releases/latest | sed -n 's/.*"tag_name": "v\(.*\)".*/\1/p')
    d=$(mktemp -d)
    curl -fsSL "https://github.com/ajeetdsouza/zoxide/releases/download/v$v/zoxide-$v-x86_64-unknown-linux-musl.tar.gz" \
      | tar xz -C "$d" && install -m755 "$d/zoxide" ~/.local/bin/zoxide &&
      install -Dm644 "$d/completions/zoxide.bash" ~/.local/share/bash-completion/completions/zoxide
    rm -rf "$d"
  fi
  if [ ! -x ~/.local/bin/greenclip ]; then   # clipboard history (Alt+Shift+V); not in apt
    mkdir -p ~/.local/bin
    curl -fsSL -o ~/.local/bin/greenclip https://github.com/erebe/greenclip/releases/latest/download/greenclip &&
      chmod 755 ~/.local/bin/greenclip
  fi
  if [ ! -x ~/.local/bin/pine ]; then   # Audiobookshelf terminal client (music package); not in apt
    v=$(curl -fsSL https://api.github.com/repos/Thelost77/pine/releases/latest | sed -n 's/.*"tag_name": "\(.*\)".*/\1/p')
    d=$(mktemp -d)
    curl -fsSL "https://github.com/Thelost77/pine/releases/download/$v/pine_${v}_linux_amd64.tar.gz" \
      | tar xz -C "$d" && install -Dm755 "$d/pine" ~/.local/bin/pine
    rm -rf "$d"
  fi
  [ -d ~/.tmux/plugins/tpm ] || git clone https://github.com/tmux-plugins/tpm ~/.tmux/plugins/tpm
fi

command -v stow >/dev/null || { echo "stow is missing: sudo apt install stow (or ./install.sh --deps)"; exit 1; }

# nvim is its own repo, included here as a submodule
git submodule update --init --recursive

# Real folders, not links into the repo: these apps write their state next to the config
mkdir -p ~/.config/cmus ~/.config/cava ~/.config/pine ~/.config/btop/themes ~/.config/zathura
# Never fold these: ~/.claude holds login credentials and transcripts, ~/.config/opencode its state
mkdir -p ~/.claude/hooks ~/.config/opencode
# and never fold the systemd unit folder: `systemctl enable` writes links into it
mkdir -p ~/.config/systemd/user

# Stow refuses to overwrite real files; list conflicts first so nothing is lost
if ! stow --no --verbose=0 --target="$HOME" "${PACKAGES[@]}" 2>/tmp/stow-check.$$; then
  echo "These files already exist in \$HOME — move them away (or into the repo) and run again:"
  grep -E "existing target|cannot stow" /tmp/stow-check.$$ || cat /tmp/stow-check.$$
  rm -f /tmp/stow-check.$$
  exit 1
fi
rm -f /tmp/stow-check.$$
stow --restow --target="$HOME" "${PACKAGES[@]}"
echo "linked: ${PACKAGES[*]}"
systemctl --user daemon-reload 2>/dev/null || true   # pick up new or changed user units
command -v batcat >/dev/null && batcat cache --build >/dev/null   # bat picks up the Catppuccin theme (delta has its own)

# Pre-commit hook (gitleaks + private patterns) for this repo and the nvim submodule
git config core.hooksPath .githooks
git -C nvim/.config/nvim config core.hooksPath "$PWD/.githooks"

# Local files that are not in the (public) repo
PRIV="${XDG_CONFIG_HOME:-$HOME/.config}/private-patterns"
if [ ! -f "$PRIV" ]; then
  mkdir -p "$(dirname "$PRIV")"
  cat > "$PRIV" <<'PRIVEOF'
# Regexes (grep -E, case-insensitive) that must never be committed to the public
# dotfiles; checked by .githooks/pre-commit. One per line, e.g.:
# you@company\.com
# Firstname Lastname
# 100\.12\.34\.56
PRIVEOF
  echo "created $PRIV — add your e-mail, name, IPs there"
fi
VC=vimcommander/.config/VimCommander
if [ -f "$VC/config.example.json" ] && [ ! -f "$VC/config.json" ]; then
  sed "s|@HOME@|$HOME|g" "$VC/config.example.json" > "$VC/config.json"
  echo "created VimCommander config from config.example.json"
fi
if [ ! -f ~/.config/pine/config.toml ] && [ -f ~/.config/pine/config.example.toml ]; then
  cp ~/.config/pine/config.example.toml ~/.config/pine/config.toml   # pine adds its device id here
  echo "created ~/.config/pine/config.toml from config.example.toml"
fi
if [ ! -f "$HOME/.gitconfig.local" ]; then
  printf '[user]\n\tname = %s\n\temail = %s\n' "$(whoami)" "you@example.com" > "$HOME/.gitconfig.local"
  echo "created ~/.gitconfig.local — put your git name and e-mail there"
fi
chmod 600 "$HOME/.gitconfig.local"   # name + e-mail: not for other users
# ssh refuses a group-writable config; git doesn't keep file modes
chmod 600 ssh/.ssh/config
mkdir -p ~/.ssh/sockets && chmod 700 ~/.ssh ~/.ssh/sockets
if [ ! -f "$HOME/.ssh/config.local" ]; then
  cat > "$HOME/.ssh/config.local" <<'SSHEOF'
# Your hosts (not in the dotfiles repo). Examples:
#
# Host board
#     HostName 192.168.0.50
#     User root
#     # reflashed boards get new host keys every time; don't nag
#     StrictHostKeyChecking no
#     UserKnownHostsFile /dev/null
#     LogLevel ERROR
#
# Host ws
#     HostName 100.x.y.z     # Tailscale
#     User me
SSHEOF
  chmod 600 "$HOME/.ssh/config.local"
  echo "created ~/.ssh/config.local — add your hosts there"
fi
# Snap Firefox can't start from the VNC session (private D-Bus); route it through
# i3/scripts/firefox.sh — via PATH and a launcher override (rofi, xdg-open)
SNAP_DESKTOP=/var/lib/snapd/desktop/applications/firefox_firefox.desktop
if [ -f "$SNAP_DESKTOP" ] && [ -x "$HOME/.config/i3/scripts/firefox.sh" ]; then
  mkdir -p ~/.local/bin ~/.local/share/applications
  ln -sfn "$HOME/.config/i3/scripts/firefox.sh" ~/.local/bin/firefox
  sed "s#^Exec=/snap/bin/firefox#Exec=$HOME/.local/bin/firefox#" "$SNAP_DESKTOP" \
    > ~/.local/share/applications/firefox_firefox.desktop
  echo "installed snap Firefox wrapper (VNC-safe)"
fi
# gnome-terminal is the VNC terminal (term.sh); give it kitty's font/theme
"$HOME/.config/i3/scripts/gnome-terminal-setup.sh" || true
# Fallback for symbols the Nerd Font lacks, e.g. Claude Code's ⏵⏵ (U+23F5),
# which gnome-terminal otherwise draws as a hex box. kitty has its own fallback.
SYMFONT=~/.local/share/fonts/NotoSansSymbols2-Regular.ttf
if [ ! -s "$SYMFONT" ] && ! fc-list ':charset=23f5' | grep -q .; then
  curl -sfL --create-dirs -o "$SYMFONT" \
    https://github.com/notofonts/notofonts.github.io/raw/main/fonts/NotoSansSymbols2/hinted/ttf/NotoSansSymbols2-Regular.ttf \
    && fc-cache -f ~/.local/share/fonts && echo "installed Noto Sans Symbols 2"
fi
echo "tmux plugins: open tmux and press prefix + I"
