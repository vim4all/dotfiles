#!/bin/bash
# Lock the screen with notifications paused, so Claude prompts and chat
# previews don't show over i3lock. Used by xss-lock (idle 10 min, suspend) and
# Alt+Shift+X. With xss-lock --transfer-sleep-lock, i3lock must be up before
# the machine sleeps: the sleep-lock fd is closed only once i3lock runs
# (pattern from xss-lock's transfer-sleep-lock-i3lock.sh).
opts=(--color=1e1e2e)
# The password is typed in us; in the background, so locking never waits for it
us() { ~/.config/i3/scripts/toggle-kbd.py us >/dev/null 2>&1 & }

pre_lock()  { dunstctl set-paused true 2>/dev/null; }
# Focus mode (focus-mode.py) keeps them paused after unlocking
post_lock() { [ -e ~/.cache/focus-mode.json ] || dunstctl set-paused false 2>/dev/null; }
trap post_lock EXIT

pre_lock
if [[ -e /dev/fd/${XSS_SLEEP_LOCK_FD:--1} ]]; then
  kill_i3lock() { pkill -xu "$EUID" "$@" i3lock; }
  trap 'kill_i3lock' TERM INT
  # i3lock must not inherit the fd; closing ours tells logind we're ready to sleep
  i3lock "${opts[@]}" {XSS_SLEEP_LOCK_FD}<&-
  exec {XSS_SLEEP_LOCK_FD}<&-
  us
  while kill_i3lock -0; do sleep 0.5; done
else
  trap 'kill %% 2>/dev/null' TERM INT
  us
  i3lock --nofork "${opts[@]}" &
  wait
fi
