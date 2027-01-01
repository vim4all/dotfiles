#!/bin/bash
# Lock the screen with notifications paused, so Claude prompts and chat
# previews don't show over i3lock. Used by xss-lock (idle 10 min, suspend) and
# Alt+Shift+X. With xss-lock --transfer-sleep-lock, i3lock must be up before
# the machine sleeps: the sleep-lock fd is closed only once i3lock runs
# (pattern from xss-lock's transfer-sleep-lock-i3lock.sh).
opts=(--color=1e1e2e)
# The password is typed in us; in the background, so locking never waits for it
us() { ~/.config/i3/scripts/toggle-kbd.py us >/dev/null 2>&1 & }

# An open menu holds the keyboard: i3lock then gives up after a few seconds and the
# screen stays open. rofi is closed first (pid file: ~/.local/bin/rofi), any other menu
# with Esc once i3lock has failed. Not before: a key still held down looks the same
menu_off() { pkill -F "${XDG_RUNTIME_DIR:-/tmp}/rofi$DISPLAY.pid" -x rofi 2>/dev/null; }
esc() {
  python3 -c 'from Xlib import X, XK, display; from Xlib.ext import xtest
d = display.Display(); k = d.keysym_to_keycode(XK.XK_Escape)
xtest.fake_input(d, X.KeyPress, k); xtest.fake_input(d, X.KeyRelease, k); d.sync()'
}

pre_lock()  { dunstctl set-paused true 2>/dev/null; menu_off; }
# Focus mode (focus-mode.py) keeps them paused after unlocking
post_lock() { [ -e ~/.cache/focus-mode.json ] || dunstctl set-paused false 2>/dev/null; }
trap post_lock EXIT

pre_lock
if [[ -e /dev/fd/${XSS_SLEEP_LOCK_FD:--1} ]]; then
  # This screen's i3lock only: a suspend locks the desk and VNC, each with its own
  mine() {
    local p
    for p in $(pgrep -xu "$EUID" i3lock); do
      grep -qzFx "DISPLAY=$DISPLAY" "/proc/$p/environ" 2>/dev/null && echo "$p"
    done
  }
  trap 'kill $(mine) 2>/dev/null' TERM INT
  # i3lock must not inherit the fd; closing ours tells logind we're ready to sleep
  for _ in 1 2 3; do i3lock "${opts[@]}" {XSS_SLEEP_LOCK_FD}<&- && break; esc; done
  exec {XSS_SLEEP_LOCK_FD}<&-
  us
  pids=$(mine)
  while kill -0 $pids 2>/dev/null; do sleep 0.5; done
else
  trap 'kill %% 2>/dev/null' TERM INT
  us
  for _ in 1 2 3; do
    i3lock --nofork "${opts[@]}" &
    wait $!
    [ $? = 1 ] || break     # 1: could not lock; 0: unlocked
    esc
  done
fi
