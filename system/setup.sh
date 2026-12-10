#!/bin/bash
# System-level settings that stow can't link (they live in /etc, owned by root).
# Safe to run again: every step checks or overwrites with the same result.
#   sudo ~/dotfiles/system/setup.sh
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run it with sudo"; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
step() { printf '\n\033[1;34m==\033[0m %s\n' "$*"; }

step "Packages: zram-tools (compressed swap), ncdu (disk usage)"
apt-get install -y -qq zram-tools ncdu >/dev/null

step "Config files → /etc"
for f in default/zramswap docker/daemon.json udev/rules.d/90-battery-charge-limit.rules \
         systemd/journald.conf.d/size.conf systemd/system/user@1000.service.d/no-oomd.conf; do
    install -Dm644 "$HERE/etc/$f" "/etc/$f" && echo "  /etc/$f"
done

step "Swap: zram"
systemctl restart zramswap
swapon --show

step "Battery: charge to 80 %, resume below 75 %"
udevadm control --reload
B=/sys/class/power_supply/BAT0
if [ -w "$B/charge_control_end_threshold" ]; then
    echo 80 >"$B/charge_control_end_threshold"
    echo 75 >"$B/charge_control_start_threshold"
    echo "  now: $(cat $B/charge_control_start_threshold)-$(cat $B/charge_control_end_threshold) %"
fi

step "oomd: don't kill whole user units (VNC session) on memory pressure"
systemctl daemon-reload
echo "  user@1000: $(systemctl show user@1000.service -p ManagedOOMMemoryPressure --value)"

step "Journal: max 500 MB"
systemctl restart systemd-journald

step "Keyboard: us,ua + Super+Space also for keyboards plugged in later (Bluetooth)"
# Super+Space (as on Windows), not Alt+Shift: Alt is the window manager's key
sed -i 's/^XKBLAYOUT=.*/XKBLAYOUT="us,ua"/; s/^XKBOPTIONS=.*/XKBOPTIONS="grp:win_space_toggle"/' /etc/default/keyboard

step "Snap: keep 2 revisions"
snap set system refresh.retain=2

step "Docker: logs max 3 × 10 MB per container"
dockerd --validate --config-file /etc/docker/daemon.json
running="$(docker ps -q)"
systemctl restart docker
# containers with restart=unless-stopped come back by themselves; start the rest
# that were running (e.g. an emulator started with plain `docker run`)
[ -n "$running" ] && docker start $running >/dev/null
echo "  applies to containers created from now on; recreate running ones to pick it up"

step "Services this laptop doesn't need"
# ModemManager: there is no modem, and it sends AT commands to every new serial
#   port, so freshly plugged STM32 / ESP32 boards (/dev/ttyACM*) can be busy
# cups-browsed: auto-adds network printers (the HP is set up directly); had
#   CVE-2024-47176. Printing itself (cups) stays.
# kerneloops: sends kernel crash reports to an outside server
# Masked, so nothing starts them on demand; `systemctl unmask NAME` undoes it.
for s in ModemManager cups-browsed kerneloops; do
    systemctl mask --now "$s.service" >/dev/null 2>&1 && echo "  masked $s"
done

step "FTP server: removed (files go over SSH: VimCommander :ssh, sftp://)"
# vsftpd listened on every interface with plain-text passwords; sshd already
# serves SFTP, encrypted, to the same logins
if dpkg -s vsftpd >/dev/null 2>&1; then
    apt-get purge -y -qq vsftpd >/dev/null && echo "  vsftpd purged"
fi

step "Ubuntu news, adverts and metrics: off"
# motd-news and update-notifier download news and Ubuntu Pro adverts for the
# login message; unattended-upgrades still installs security updates
for t in motd-news update-notifier-download update-notifier-motd; do
    systemctl disable --now "$t.timer" >/dev/null 2>&1 && echo "  disabled $t.timer"
done
[ -f /etc/default/motd-news ] && sed -i 's/^ENABLED=.*/ENABLED=0/' /etc/default/motd-news
command -v pro >/dev/null && pro config set apt_news=false >/dev/null 2>&1 && echo "  pro apt_news off"
# GNOME's app store: nothing else uses it, and it is what starts packagekitd
snap list snap-store >/dev/null 2>&1 && snap remove snap-store >/dev/null && echo "  snap-store removed"

printf '\n\033[1;32mdone\033[0m\n'
