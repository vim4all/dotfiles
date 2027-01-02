#!/bin/bash
# System-level settings that stow can't link (they live in /etc, owned by root).
# Safe to run again: every step checks or overwrites with the same result.
#   sudo ~/dotfiles/system/setup.sh
#   sudo ~/dotfiles/system/setup.sh vnc    only the VNC step
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run it with sudo"; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
step() { printf '\n\033[1;34m==\033[0m %s\n' "$*"; }

# A firewall rule, not VNC's own settings: those need a restart, which ends the whole
# VNC session
vnc_guard() {
    step "VNC: only from Tailscale and from this computer"
    command -v tailscale >/dev/null || { echo "  no Tailscale here, left as it is"; return; }
    install -Dm644 "$HERE/etc/vnc-guard.nft" /etc/vnc-guard.nft
    install -Dm644 "$HERE/etc/systemd/system/vnc-guard.service" /etc/systemd/system/vnc-guard.service
    systemctl daemon-reload
    systemctl enable -q vnc-guard.service
    systemctl reload-or-restart vnc-guard.service
    echo "  on, also after a reboot. Off: sudo systemctl disable --now vnc-guard"
}
case "${1:-}" in
    "") ;;
    vnc) vnc_guard; exit ;;
    *) echo "unknown step: $1 (there is: vnc)"; exit 1 ;;
esac

step "Packages: zram-tools (compressed swap), ncdu (disk usage)"
apt-get install -y -qq zram-tools ncdu >/dev/null

step "Config files → /etc"
for f in default/zramswap docker/daemon.json udev/rules.d/90-battery-charge-limit.rules \
         udev/rules.d/60-hdd-bfq.rules \
         systemd/journald.conf.d/size.conf systemd/system/user@1000.service.d/no-oomd.conf; do
    install -Dm644 "$HERE/etc/$f" "/etc/$f" && echo "  /etc/$f"
done

step "Swap: zram"
systemctl restart zramswap
swapon --show

step "Battery: charge to 80 %, resume below 75 %"
udevadm control --reload
for B in /sys/class/power_supply/BAT[0-9]; do
    [ -w "$B/charge_control_end_threshold" ] || { echo "  ${B##*/}: no charge limit here"; continue; }
    echo 80 >"$B/charge_control_end_threshold"
    echo 75 >"$B/charge_control_start_threshold"
    echo "  ${B##*/}: $(cat "$B/charge_control_start_threshold")-$(cat "$B/charge_control_end_threshold") %"
done

step "Hard disks (not SSDs): bfq scheduler, so a big search doesn't freeze the desktop"
modprobe bfq || echo "  no bfq in this kernel, the default stays"
udevadm trigger --action=change --subsystem-match=block --sysname-match='sd[a-z]'
udevadm settle --timeout=10 || true
for q in /sys/block/sd[a-z]/queue; do
    [ -r "$q/scheduler" ] || continue
    d="${q%/queue}"
    echo "  ${d##*/} (rotational $(cat "$q/rotational")): $(cat "$q/scheduler")"
done

step "oomd: don't kill whole user units (VNC session) on memory pressure"
systemctl daemon-reload
echo "  user@1000: $(systemctl show user@1000.service -p ManagedOOMMemoryPressure --value)"

step "Journal: max 500 MB"
systemctl restart systemd-journald

step "Keyboard: us,ua + Super+Space also for keyboards plugged in later (Bluetooth)"
# Super+Space (as on Windows), not Alt+Shift: Alt is the window manager's key
sed -i 's/^XKBLAYOUT=.*/XKBLAYOUT="us,ua"/; s/^XKBOPTIONS=.*/XKBOPTIONS="grp:win_space_toggle"/' /etc/default/keyboard

step "AppArmor: skip Discord's profile when it needs a newer AppArmor"
# Discord's .deb ships a profile for abi 4.0 (Ubuntu 24.04). On 22.04 it can't be
# parsed, and apparmor.service shows as failed after every boot. The profile only
# lifts a restriction 22.04 doesn't have, so nothing is lost.
if grep -qs 'abi/4.0' /etc/apparmor.d/discord && [ ! -e /etc/apparmor.d/abi/4.0 ]; then
    mkdir -p /etc/apparmor.d/disable
    ln -sfn /etc/apparmor.d/discord /etc/apparmor.d/disable/discord
    systemctl restart apparmor && echo "  apparmor: $(systemctl is-active apparmor)" \
        || echo "  apparmor still fails: journalctl -u apparmor"
fi

step "Snap: keep 2 revisions"
snap set system refresh.retain=2

step "Docker: logs max 3 × 10 MB per container"
if command -v dockerd >/dev/null; then
    dockerd --validate --config-file /etc/docker/daemon.json
    running="$(docker ps -q)"
    systemctl restart docker
    # containers with restart=unless-stopped come back by themselves; start the rest
    # that were running (e.g. an emulator started with plain `docker run`)
    [ -n "$running" ] && docker start $running >/dev/null
    echo "  applies to containers created from now on; recreate running ones to pick it up"
else
    echo "  no Docker here, skipped"
fi

vnc_guard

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
