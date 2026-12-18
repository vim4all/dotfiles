#!/usr/bin/env python3
"""Focus mode ($mod+Shift+f): one key for "heads down", one key to come back.

    on   notifications paused (dunst keeps them for later), the window goes
         fullscreen, a pomodoro starts (unless one is already running)
    off  notifications come back (the ones that waited pop up), fullscreen undone

It also ends by itself when the pomodoro's work phase is over, so the break
and the notifications that waited reach you (the i3 bar sees it:
i3status-bt.py). Claude prompts still show in the bar while it's on.
The lock screen (lock.sh) leaves notifications paused while focus mode is on.
When it ends, a rofi line asks "where were you?" for the tmux session you were
in when it started (its terminal title starts with "session:"): the note
shows in tmux when you come back to it (tmux scripts/note.sh). Esc skips it.

    focus-mode.py [toggle]   on ↔ off
    focus-mode.py on | off [REASON]
    focus-mode.py status     prints "on" / "off"

State: ~/.cache/focus-mode.json ({"since", "con", "seen_work", "session"}).
"""
import contextlib
import json
import os
import subprocess
import sys
import time

STATE = os.path.expanduser("~/.cache/focus-mode.json")
POM = os.path.expanduser("~/.config/tmux_workspaces/pom.py")
NOTE = os.path.expanduser("~/.config/tmux/scripts/note.sh")


def run(*cmd):
    with contextlib.suppress(OSError):
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)


def read():
    try:
        with open(STATE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write(st):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.replace(tmp, STATE)


def focused_window():
    try:
        tree = json.loads(subprocess.run(["i3-msg", "-t", "get_tree"], capture_output=True,
                                         text=True, timeout=5).stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    stack = [tree]
    while stack:
        node = stack.pop()
        if node.get("focused"):
            return node if node.get("window") else None
        stack += node.get("nodes", []) + node.get("floating_nodes", [])
    return None


def tmux_session(win):
    """The tmux session shown in this window (title "session:window:…"), if it exists."""
    name = (win or {}).get("name") or ""
    if ":" not in name:
        return None
    s = name.split(":", 1)[0]
    try:
        ok = subprocess.run(["tmux", "has-session", "-t", f"={s}"], capture_output=True,
                            timeout=3).returncode == 0
    except (OSError, subprocess.SubprocessError):
        ok = False
    return s if ok else None


def ask_where(session):
    """rofi: one line about what you were in the middle of → note.sh."""
    if not session or not os.path.exists(NOTE):
        return
    try:
        old = subprocess.run(["bash", NOTE, "get", session], capture_output=True,
                             text=True, timeout=5).stdout.strip()
        r = subprocess.run(["rofi", "-dmenu", "-p", "where were you?", "-lines", "0",
                            "-filter", old, "-mesg",
                            f"tmux session {session}: shown when you come back · Esc skips"],
                           capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.SubprocessError):
        return
    if r.returncode == 0:
        run("bash", NOTE, "set", session, r.stdout.strip())


def refresh_bar():
    run("pkill", "-USR1", "-x", "i3status")


def on():
    if read():
        return
    win = focused_window()
    st = {"since": time.time(), "con": None, "seen_work": False, "session": tmux_session(win)}
    if win and not win.get("fullscreen_mode"):
        run("i3-msg", "-q", f"[con_id={win['id']}] fullscreen enable")
        st["con"] = win["id"]                      # undo only what we did
    write(st)
    run("notify-send", "-a", "Focus", "-u", "low", "-t", "1500",
        "Focus mode on", "Notifications wait until the break")
    time.sleep(0.3)                                # let that one show before pausing
    run("dunstctl", "set-paused", "true")
    if os.path.exists(POM):
        with contextlib.suppress(OSError):         # `pom start` leaves a running timer alone
            subprocess.Popen(["python3", POM, "start"], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
    refresh_bar()


def off(reason=""):
    st = read()
    if st is None:
        return
    with contextlib.suppress(FileNotFoundError):
        os.remove(STATE)
    run("dunstctl", "set-paused", "false")
    if st.get("con"):
        run("i3-msg", "-q", f"[con_id={st['con']}] fullscreen disable")
    mins = int((time.time() - st.get("since", time.time())) // 60)
    run("notify-send", "-a", "Focus", "-u", "low", "Focus mode off",
        (reason + " · " if reason else "") + f"{mins} min focused")
    refresh_bar()
    ask_where(st.get("session"))


def main():
    args = sys.argv[1:] or ["toggle"]
    cmd = args[0]
    if cmd == "toggle":
        off() if read() else on()
    elif cmd == "on":
        on()
    elif cmd == "off":
        off(" ".join(args[1:]))
    elif cmd == "status":
        print("on" if read() else "off")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
