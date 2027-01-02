#!/bin/bash
# Set up these dotfiles on a machine (Ubuntu / Debian).
#   ./install.sh          link every package into $HOME with GNU Stow
#   ./install.sh --deps   also install apt packages, kitty and tmux's TPM first
#   ./install.sh i3 tmux  link only these packages
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"

PACKAGES=(bash git i3 i3status dunst picom rofi kitty btop flameshot fontconfig solaar bat lazygit vifm lazydocker tmux tmux_workspaces music pdf mpv clip claude opencode vimcommander vnc direnv ssh keys flow maint gdrive nvim)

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
  sudo apt-get update   # a fresh machine's lists may be stale: "Unable to locate package"
  # libmpv1 up to 22.04, libmpv2 after
  mpvlib=libmpv2; apt-cache show libmpv1 >/dev/null 2>&1 && mpvlib=libmpv1
  sudo apt install -y stow git direnv i3 rofi dunst feh picom flameshot xss-lock i3lock \
    network-manager-gnome pulseaudio-utils dex xbacklight autorandr rclone \
    tmux fzf fd-find bat ripgrep vifm xclip x11-utils python3 \
    cmus cava playerctl "$mpvlib" mpv zathura poppler-utils ffmpeg python3-mutagen \
    bear \
    python3-xlib python3-dbus python3-gi gir1.2-gtk-3.0 libnotify-bin btop ipython3 picocom psmisc \
    gnome-terminal tigervnc-standalone-server solaar
  # bear: compile_commands.json for Makefile projects (clangd)
  # python3-gi, gir1.2-gtk-3.0: flow's card
  # python3-xlib/-dbus: i3status-bt.py, toggle-kbd.py · libnotify-bin: notify-send
  # ipython3, btop: resurrect + stowed config · picocom/psmisc (fuser): serial.sh
  # gnome-terminal + tigervnc: VNC display :1 (term.sh falls back to gnome-terminal)
  # solaar: Logitech mouse (MX Master side buttons → PageUp/PageDown, solaar package)
  # Tools not in 22.04's apt (or too old there): pinned versions, checked
  # against these sha256 sums, so every machine gets the same, untampered
  # binary. To update one: bump the version, download it, put its sha256 here.
  fetch() { # URL SHA256 DIR — download into DIR (a new temp dir) and verify
    local f="$3/${1##*/}"
    curl -fsSL -o "$f" "$1" && echo "$2  $f" | sha256sum -c --quiet - ||
      { echo "install.sh: download or checksum failed: $1" >&2; return 1; }
  }
  gh=https://github.com
  mkdir -p ~/.local/bin
  # kitty 0.51.1: the release tarball, unpacked into ~/.local/kitty.app like
  # kitty's own installer does (so later updates by either way land in one place)
  if ! command -v kitty >/dev/null; then
    d=$(mktemp -d)
    fetch "$gh/kovidgoyal/kitty/releases/download/v0.51.1/kitty-0.51.1-x86_64.txz" \
      d309be978f017dbdcccae175d281092fefe7c8bc64478fa620581604ab0b53c0 "$d" &&
      mkdir -p ~/.local/kitty.app && tar xJf "$d"/*.txz -C ~/.local/kitty.app &&
      ln -sf ~/.local/kitty.app/bin/kitty ~/.local/kitty.app/bin/kitten ~/.local/bin/
    rm -rf "$d"
  fi
  # delta 0.20.1: git pager
  if ! command -v delta >/dev/null; then
    d=$(mktemp -d)
    fetch "$gh/dandavison/delta/releases/download/0.20.1/delta-0.20.1-x86_64-unknown-linux-musl.tar.gz" \
      69dcb4043f55c29118f408c6efd30115e0a4e0a6709253343b8c8fa814ab4a31 "$d" &&
      tar xzf "$d"/*.tar.gz -C "$d" && install -m755 "$d"/delta-*/delta ~/.local/bin/delta
    rm -rf "$d"
  fi
  # fzf 0.75.0: 22.04's apt has 0.29; tmux-sessionx (prefix C-o) needs ≥0.36.
  # Probe: an old fzf exits 2 (unknown --scrollbar); 1 only means "no match"
  fzf_new() { local rc=0; fzf --scrollbar x --filter x </dev/null >/dev/null 2>&1 || rc=$?; [ "$rc" -le 1 ]; }
  if ! command -v fzf >/dev/null || ! fzf_new; then
    d=$(mktemp -d)
    fetch "$gh/junegunn/fzf/releases/download/v0.75.0/fzf-0.75.0-linux_amd64.tar.gz" \
      0d6640f83582d991cf429754baad64b07e3a4e439a6019670f4b91da1314141c "$d" &&
      tar xzf "$d"/*.tar.gz -C ~/.local/bin fzf
    rm -rf "$d"
  fi
  # yt-dlp: not pinned on purpose, YouTube breaks old versions within weeks;
  # it updates itself (yt-dlp -U; ytm does it when a download fails)
  if ! command -v yt-dlp >/dev/null; then   # ytm (music package); apt's youtube-dl no longer works with YouTube
    # yt-dlp_linux: standalone, brings its own Python (the plain zipapp needs Python 3.11+, 22.04 has 3.10)
    curl -fsSL -o ~/.local/bin/yt-dlp https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp_linux
    chmod +x ~/.local/bin/yt-dlp   # updates itself: yt-dlp -U (ytm does it when a download fails)
  fi
  # gitleaks 8.30.1: pre-commit secret scan
  if ! command -v gitleaks >/dev/null; then
    d=$(mktemp -d)
    fetch "$gh/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz" \
      551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb "$d" &&
      tar xzf "$d"/*.tar.gz -C ~/.local/bin gitleaks
    rm -rf "$d"
  fi
  # zoxide 0.10.0: 22.04's apt has 0.4.3 (no --exclude, VimCommander's :z failed)
  if [ ! -x ~/.local/bin/zoxide ]; then
    d=$(mktemp -d)
    fetch "$gh/ajeetdsouza/zoxide/releases/download/v0.10.0/zoxide-0.10.0-x86_64-unknown-linux-musl.tar.gz" \
      2d93385b99f3e82cf2701609a1bffcad863fbeb75aa3fe7eb6be4d29be68b1ae "$d" &&
      tar xzf "$d"/*.tar.gz -C "$d" && install -m755 "$d/zoxide" ~/.local/bin/zoxide &&
      install -Dm644 "$d/completions/zoxide.bash" ~/.local/share/bash-completion/completions/zoxide
    rm -rf "$d"
  fi
  # python-xlib 0.33: 22.04's 0.29 can't tell how long you have been idle (flow, the bar's
  # break reminder). A wheel is a zip: unpacked where pip install --user would put it
  if ! python3 -c 'import Xlib.ext.screensaver' 2>/dev/null; then
    d=$(mktemp -d)
    fetch "https://files.pythonhosted.org/packages/fc/b8/ff33610932e0ee81ae7f1269c890f697d56ff74b9f5b2ee5d9b7fa2c5355/python_xlib-0.33-py2.py3-none-any.whl" \
      c3534038d42e0df2f1392a1b30a15a4ff5fdc2b86cfa94f072bf11b10a164398 "$d" &&
      python3 -m zipfile -e "$d"/*.whl "$(python3 -m site --user-site)"
    rm -rf "$d"
  fi
  # greenclip v4.2: clipboard history (Alt+Shift+V)
  if [ ! -x ~/.local/bin/greenclip ]; then
    d=$(mktemp -d)
    fetch "$gh/erebe/greenclip/releases/download/v4.2/greenclip" \
      80b189fc9ce2e0a56e33be642875f5c3fb53647465f8024a541621307a6a290f "$d" &&
      install -m755 "$d/greenclip" ~/.local/bin/greenclip
    rm -rf "$d"
  fi
  # pine v0.12.0: Audiobookshelf terminal client (music package)
  if [ ! -x ~/.local/bin/pine ]; then
    d=$(mktemp -d)
    fetch "$gh/Thelost77/pine/releases/download/v0.12.0/pine_v0.12.0_linux_amd64.tar.gz" \
      7dda476332e4b939fed29735dc5551ef7cad8410dc53074ef99385e25c633176 "$d" &&
      tar xzf "$d"/*.tar.gz -C "$d" && install -Dm755 "$d/pine" ~/.local/bin/pine
    rm -rf "$d"
  fi
  [ -d ~/.tmux/plugins/tpm ] || git clone https://github.com/tmux-plugins/tpm ~/.tmux/plugins/tpm
fi

command -v stow >/dev/null || { echo "stow is missing: sudo apt install stow (or ./install.sh --deps)"; exit 1; }

# nvim is its own repo, included here as a submodule
git submodule update --init --recursive

# Real folders, not links into the repo: these apps write their state next to the config
mkdir -p ~/.config/cmus ~/.config/cava ~/.config/pine ~/.config/btop/themes ~/.config/zathura ~/.config/mpv
mkdir -p ~/.local/state/mpv/watch_later ~/Pictures/mpv   # mpv: resume positions, screenshots
# Never fold these: ~/.claude holds login credentials and transcripts, ~/.config/opencode its state
mkdir -p ~/.claude/hooks ~/.config/opencode
# and never fold the systemd unit folder: `systemctl enable` writes links into it
mkdir -p ~/.config/systemd/user
# nor autostart: apps add their own entries there ("start with the system")
mkdir -p ~/.config/autostart
# nor solaar: it keeps per-device settings (serials, button diversion) in config.json
mkdir -p ~/.config/solaar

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
# pick up new or changed user units (login bus: the VNC session has its own, without systemd)
DBUS_SESSION_BUS_ADDRESS="unix:path=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/bus" systemctl --user daemon-reload 2>/dev/null || true
# snapd-desktop-integration (~90 MB) only matches snap themes to the GNOME desktop:
# not needed under i3. `systemctl --user unmask` it to bring it back.
DBUS_SESSION_BUS_ADDRESS="unix:path=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/bus" \
  systemctl --user mask --now snap.snapd-desktop-integration.snapd-desktop-integration.service >/dev/null 2>&1 || true
# Firefox (snap) reads user.js from its profile folder, whose name is random: copy it into
# every profile that has none yet (a copy, not a link: the snap may not follow links out)
for prof in ~/snap/firefox/common/.mozilla/firefox/*/; do
  [ -f "$prof/prefs.js" ] || continue
  if [ ! -e "$prof/user.js" ]; then cp firefox/user.js "$prof/user.js" && echo "Firefox: added user.js to $prof"
  elif ! cmp -s firefox/user.js "$prof/user.js"; then echo "Firefox: $prof/user.js differs from firefox/user.js — left alone"; fi
done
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
# mpv opens videos (double-click, xdg-open, VimCommander) instead of Totem
if command -v mpv >/dev/null && [ -f /usr/share/applications/mpv.desktop ]; then
  xdg-mime default mpv.desktop video/mp4 video/webm video/x-matroska video/quicktime video/x-msvideo \
    video/mpeg video/ogg video/x-flv video/3gpp image/gif
fi
echo "tmux plugins: open tmux and press prefix + I"
