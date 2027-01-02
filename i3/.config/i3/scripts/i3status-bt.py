#!/usr/bin/env python3
"""i3status wrapper — injects Bluetooth, keyboard layout and Claude blocks.

Claude block: tmux sessions where Claude is waiting for me, from the state
files written by ~/.claude/hooks/notify.py (~/.cache/claude-status/*.json).
  ⚠ name  waiting for a permission answer (urgent, red)
  ✓ name  turn finished; disappears once that session's terminal is focused
Click: focus the terminal of the first one (sessions.py focus).

Pomodoro block: the running timer, from ~/.cache/pom/state.json (pom.py),
with a bar of the time gone; its colour turns as the phase runs out.
Click: start / pause / resume (pom toggle) · right click: skip the phase.

Inbox block: lines waiting in the Obsidian inbox (99_Input/Inbox.md), so
captured thoughts (Alt+N, tmux prefix i) are seen to be safe and get sorted.
Click: capture another · right click: open the inbox in Obsidian.

Focus block: focus mode is on (focus-mode.py, Alt+Shift+F) and for how long.
Ends focus mode when the pomodoro's work phase is over, or after 3 h.
Click: end it now.

Tip block: today's tool to try (`learn`, keys package), from
~/.local/state/keys/tip.json; gone once you've used it. Click: when it helps ·
right click: not for me · middle click: another one. "🔍 N to decide": tools
whose two-week trial is over; click: the review (keep / drop / later).

Break nudge: minutes of keyboard/mouse use without a 5-minute pause and with
no pomodoro running, shown from 30 min; at 50 min (then every 20) a
notification suggests a break. Click: start a pomodoro · right click: I just
had a break (start counting again).

Temperature block: CPU package, shown only from 85 °C, red from 90 °C; when it
stays at 93 °C or more, a notification (the laptop powers off near 100 °C).
Click: btop. Ethernet is shown only while the cable is connected.

Low battery block: on battery at 20 % or less, with a notification at 20 % and
10 % (10 % also ends focus mode, which hides notifications). At 5 % a 60 s
countdown, then the laptop goes to sleep; plugging in cancels it. Still
unplugged after waking up: the countdown starts again. UPower powers off at 2 %.
"""

import contextlib
import glob
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse

from Xlib import display as Xdisplay

import xkb   # scripts/xkb.py, next to this file

BT_SCRIPT = os.path.expanduser("~/.config/i3/scripts/rofi-bluetooth.sh")
KBD_TOGGLE = os.path.expanduser("~/.config/i3/scripts/toggle-kbd.py")
SESSIONS = os.path.expanduser("~/.config/i3/scripts/sessions.py")
CLAUDE_DIR = os.path.expanduser("~/.cache/claude-status")
CARD = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
                    "flow", "card.json")
POM = os.path.expanduser("~/.config/tmux_workspaces/pom.py")
POM_STATE = os.path.expanduser("~/.cache/pom/state.json")
VAULT = os.environ.get("OBSIDIAN_VAULT") or os.path.expanduser("~/Documents/RemoteKnowledgeBase")
INBOX = os.path.join(VAULT, "99_Input", "Inbox.md")
CAPTURE = os.path.expanduser("~/.config/i3/scripts/quick-capture.sh")
FOCUS_MODE = os.path.expanduser("~/.config/i3/scripts/focus-mode.py")
FOCUS_STATE = os.path.expanduser("~/.cache/focus-mode.json")
FOCUS_MAX = 3 * 3600   # focus mode forgotten on: end it anyway

LEARN = os.path.expanduser("~/.local/bin/learn")
TIP_FILE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
                        "keys", "tip.json")
TERM = os.path.expanduser("~/.config/i3/scripts/term.sh")

NUDGE_SHOW = 30 * 60   # show the "without a break" block from here
NUDGE_AFTER = 50 * 60  # first break notification
NUDGE_AGAIN = 20 * 60  # then again every …
IDLE_RESET = 5 * 60    # this long without input counts as a break

TEMP_SHOW = 85         # °C: show the temperature block from here
TEMP_RED = 90
TEMP_ALERT = 93        # notification when it stays here …
TEMP_TICKS = 3         # … for this many ticks (short turbo spikes don't count)
TEMP_AGAIN = 5 * 60    # then again every …

# BAT0 on the ThinkPad, BAT1 on the Surface
BAT = next(iter(sorted(glob.glob("/sys/class/power_supply/BAT*"))), "/sys/class/power_supply/BAT0")
BAT_LOW = 20           # %: block + notification
BAT_CRIT = 10          # red, notification that stays, focus mode off
BAT_SLEEP = 5          # suspend after BAT_GRACE seconds; above UPower's PowerOff (2 %)
BAT_GRACE = 60


# ── XKB (scripts/xkb.py, shared with toggle-kbd.py) ───────────────────────────

_xkb_d = None
_xkb_op = None


def _xkb_init():
    global _xkb_d, _xkb_op
    if _xkb_d is not None:
        return
    d = Xdisplay.Display()
    _xkb_op = xkb.init(d)
    _xkb_d = d


def _xkb_group():
    _xkb_init()
    return xkb.group(_xkb_d, _xkb_op)


# ── Status blocks ─────────────────────────────────────────────────────────────

BT_TTL = 10          # seconds between bluetoothctl polls (i3status ticks every 2 s)
_bt_cache = (0.0, None)


def bt_block():
    global _bt_cache
    now = time.monotonic()
    if _bt_cache[1] is not None and now - _bt_cache[0] < BT_TTL:
        return _bt_cache[1]
    block = _bt_query()
    _bt_cache = (now, block)
    return block


_bus = None


def _bt_query():
    """One BlueZ GetManagedObjects call over D-Bus (no subprocesses).
    bluetoothctl 5.64 (Ubuntu 22.04) has no `devices Connected`."""
    global _bus
    try:
        import dbus
        if _bus is None:
            _bus = dbus.SystemBus()
        mgr = dbus.Interface(_bus.get_object("org.bluez", "/"),
                             "org.freedesktop.DBus.ObjectManager")
        objs = mgr.GetManagedObjects(timeout=2)

        powered = any(ifs.get("org.bluez.Adapter1", {}).get("Powered")
                      for ifs in objs.values())
        if not powered:
            return {"name": "bluetooth", "full_text": "󰂲 bt", "color": "#6c7086"}

        for ifs in objs.values():
            dev = ifs.get("org.bluez.Device1")
            if dev and dev.get("Connected"):
                name = str(dev.get("Alias") or dev.get("Name") or "?")
                return {"name": "bluetooth", "full_text": f"󰂱 {name}", "color": "#a6e3a1"}
        return {"name": "bluetooth", "full_text": "󰂯 bt", "color": "#cdd6f4"}
    except Exception:
        _bus = None  # reconnect next time (e.g. bluetoothd restarted)
        return {"name": "bluetooth", "full_text": "󰂲 bt", "color": "#f38ba8"}


def layout_block():
    try:
        group = _xkb_group()
        if group == 1:
            return {"name": "keyboard", "full_text": "󰌌 UA", "color": "#89b4fa"}
        return {"name": "keyboard", "full_text": "󰌌 EN", "color": "#cdd6f4"}
    except Exception:
        return {"name": "keyboard", "full_text": "󰌌 ??", "color": "#6c7086"}


_panes_cache = (0.0, set())
_claude_first = ""   # session the block's click focuses


def _live_panes():
    """tmux pane ids that still exist (cached for 10 s)."""
    global _panes_cache
    now = time.monotonic()
    if now - _panes_cache[0] > 10:
        try:
            out = subprocess.run(["tmux", "list-panes", "-a", "-F", "#{pane_id}"],
                                 capture_output=True, text=True, timeout=2).stdout
            _panes_cache = (now, set(out.split()))
        except (OSError, subprocess.SubprocessError):
            pass
    return _panes_cache[1]


def _focused_title():
    try:
        from Xlib import X
        _xkb_init()
        d = _xkb_d
        root = d.screen().root
        active = root.get_full_property(d.intern_atom("_NET_ACTIVE_WINDOW"), X.AnyPropertyType)
        if not active or not active.value[0]:
            return ""
        win = d.create_resource_object("window", active.value[0])
        name = win.get_full_property(d.intern_atom("_NET_WM_NAME"), d.intern_atom("UTF8_STRING"))
        return name.value.decode("utf-8", "replace") if name else ""
    except Exception:
        return ""


def _chosen():
    """tmux session of the Claude picked on flow's card, or ""."""
    try:
        with open(CARD) as f:
            return json.load(f)["focus"]["session"]
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def claude_block():
    global _claude_first
    panes = _live_panes()
    focused = _focused_title()
    ask, done = [], []
    for path in glob.glob(os.path.join(CLAUDE_DIR, "*.json")):
        try:
            with open(path) as f:
                st = json.load(f)
        except (OSError, ValueError):
            continue
        session = st.get("session", "")
        # The bars of both i3s (:0 and :1) read these files and tick together
        # (USR1 reaches every i3status), so the other one may remove it first
        if panes and st.get("pane") not in panes:   # pane closed: forget it
            with contextlib.suppress(FileNotFoundError):
                os.remove(path)
            continue
        if st.get("state") == "done" and focused.startswith(session + ":"):
            with contextlib.suppress(FileNotFoundError):
                os.remove(path)                      # seen it
            continue
        if st.get("state") == "ask":
            ask.append((st.get("since", 0), session))
        elif st.get("state") == "done":
            done.append((st.get("since", 0), session))
    if not ask and not done:
        _claude_first = ""
        return None
    ask.sort()
    done.sort()
    _claude_first = (ask or done)[0][1]

    def short(s):
        # Drop the workspace suffix: _claude, _claude_full, _gemini[_full], …
        s = re.sub(r"_(?:claude|gemini|agy|open|opencode|none)(?:_full)?(?:_a\d+)?$", "", s)
        return s if len(s) <= 18 else s[:17] + "…"

    chosen, others = _chosen(), 0
    if chosen:                                   # the others: only how many, in grey
        others = sum(s != chosen for _, s in ask + done)
        ask, done = ([x for x in rows if x[1] == chosen] for rows in (ask, done))
        if not ask and not done:
            return {"name": "claude", "full_text": f"󰚩 +{others}", "color": "#7f849c"}
        _claude_first = chosen
    items = [f"⚠ {short(s)}" for _, s in ask] + [f"✓ {short(s)}" for _, s in done]
    others += len(items[3:])
    text = "  ".join(items[:3]) + (f"  +{others}" if others else "")
    block = {"name": "claude", "full_text": f"󰚩 {text}",
             "color": "#fab387" if ask else "#a6e3a1"}
    if ask:
        block["urgent"] = True
    return block


def pom_state():
    """The running timer's state (pom.py), or None."""
    try:
        with open(POM_STATE) as f:
            st = json.load(f)
        os.kill(int(st["pid"]), 0)
        return st
    except (OSError, ValueError, KeyError, TypeError):
        return None


def spawn(*cmd):
    with contextlib.suppress(OSError):
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)


def pom_block(st):
    """Remaining time is worked out from ends_at, so the 2 s tick is enough."""
    if not st:
        return None
    phase = st.get("phase")
    if phase == "wait":
        word = "work" if st.get("next") == "work" else "break"
        return {"name": "pom", "full_text": f"󰐊 {word}?", "color": "#f9e2af", "urgent": True}
    if phase not in ("work", "short", "long"):
        return None
    if st.get("paused"):
        rem = st.get("remaining", 0)
    else:
        rem = max(0, st.get("ends_at", 0) - time.time())
    m, s = divmod(int(-(-rem // 1)), 60)
    total = st.get("total") or 0
    left = rem / total if total > 0 else 1.0
    # Time made visible: a bar of the time gone, and a colour that turns as the
    # phase runs out (work: green → yellow → red; a break turns peach near its end)
    cells = 6
    gone = min(cells, max(0, round((1 - left) * cells)))
    bar = "▰" * gone + "▱" * (cells - gone)
    icon = "󰔟" if phase == "work" else "󰅶"
    if phase == "work":
        color = "#a6e3a1" if left > 0.5 else "#f9e2af" if left > 0.2 else "#f38ba8"
    else:
        color = "#fab387" if left <= 0.2 else {"short": "#a6e3a1", "long": "#89b4fa"}[phase]
    if st.get("paused"):
        icon, color = "󰏤", "#6c7086"
    return {"name": "pom", "full_text": f"{icon} {m:02d}:{s:02d} {bar}", "color": color}


_inbox_cache = (None, 0)


def inbox_block():
    """Captured lines ("- …") still in the inbox; re-read only when it changes."""
    global _inbox_cache
    try:
        mtime = os.stat(INBOX).st_mtime
    except OSError:
        return None
    if mtime != _inbox_cache[0]:
        try:
            with open(INBOX, encoding="utf-8", errors="replace") as f:
                n = sum(1 for line in f if line.startswith("- "))
        except OSError:
            return None
        _inbox_cache = (mtime, n)
    n = _inbox_cache[1]
    if not n:
        return None
    color = "#a6adc8" if n <= 5 else "#f9e2af" if n <= 15 else "#fab387"
    return {"name": "inbox", "full_text": f"󰚇 {n}", "color": color}


_tip = None


def tip_blocks():
    """[tip, decide] blocks from learn's tip.json (learn watch refreshes it)."""
    global _tip
    try:
        with open(TIP_FILE) as f:
            t = json.load(f)
    except (OSError, ValueError):
        return []
    _tip = t.get("tip")
    out = []
    if _tip:
        s = f"{_tip['key']} · {_tip['what']}"
        out.append({"name": "tip", "full_text": "💡 " + (s if len(s) <= 52 else s[:51] + "…"),
                    "color": "#f9e2af"})
    if t.get("decide"):
        out.append({"name": "decide", "full_text": f"🔍 {t['decide']} to decide", "color": "#fab387"})
    return out


_focus_ending = None   # "since" of the focus mode we already asked to end


def focus_block(pom):
    global _focus_ending
    try:
        with open(FOCUS_STATE) as f:
            st = json.load(f)
    except (OSError, ValueError):
        return None
    since = st.get("since", time.time())
    phase = pom.get("phase") if pom else None
    reason = None
    if phase == "work" and not st.get("seen_work"):
        st["seen_work"] = True                     # its pomodoro is running
        with contextlib.suppress(OSError):
            tmp = f"{FOCUS_STATE}.{os.getpid()}"
            with open(tmp, "w") as f:
                json.dump(st, f)
            os.replace(tmp, FOCUS_STATE)
    elif st.get("seen_work") and phase != "work":
        reason = "Pomodoro done: break time"
    if time.time() - since > FOCUS_MAX:
        reason = "On for 3 hours"
    if reason:
        if _focus_ending != since:                 # once, not every tick
            _focus_ending = since
            spawn(FOCUS_MODE, "off", reason)
        return None
    mins = int((time.time() - since) // 60)
    return {"name": "focus", "full_text": f"󰂛 focus {mins}m", "color": "#cba6f7"}


_active_since = None   # start of the current stretch without a break
_nudged_at = None
_nudge_tick = None     # last call; a long gap means the machine was suspended


def _idle_seconds():
    _xkb_init()
    return _xkb_d.screen().root.screensaver_query_info().idle / 1000


def nudge_block(pom):
    """Break guard: how long since the last real pause."""
    global _active_since, _nudged_at, _nudge_tick
    now = time.time()
    if _nudge_tick is not None and now - _nudge_tick >= IDLE_RESET:
        _active_since = _nudged_at = None          # suspended: that was a break too
    _nudge_tick = now
    try:
        idle = _idle_seconds()
    except Exception:
        return None
    if idle >= IDLE_RESET:                         # away (or locked): that was a break
        _active_since = _nudged_at = None
        return None
    if pom and pom.get("phase") in ("work", "short", "long", "wait"):
        _active_since, _nudged_at = now, None      # the pomodoro takes care of breaks
        return None
    if _active_since is None:
        _active_since = now - idle
    streak = now - _active_since
    if streak >= NUDGE_AFTER and (_nudged_at is None or now - _nudged_at >= NUDGE_AGAIN):
        _nudged_at = now
        spawn("notify-send", "-a", "Break", "-u", "normal", "-i", "appointment-soon",
              f"{int(streak // 60)} min without a break",
              "Stand up, water, look out of the window: 5 minutes.\n"
              "Click the timer in the bar to start a pomodoro.")
    if streak < NUDGE_SHOW:
        return None
    color = "#a6adc8" if streak < NUDGE_AFTER else "#fab387" if streak < 90 * 60 else "#f38ba8"
    return {"name": "nudge", "full_text": f"󰥔 {int(streak // 60)}m", "color": color}


_temp_path = None
_temp_hot = 0          # ticks in a row at TEMP_ALERT or more
_temp_alerted = None


def _cpu_temp():
    """CPU package temperature in °C, or None (hwmon numbers change per boot)."""
    global _temp_path
    try:
        if _temp_path is None:
            for name in glob.glob("/sys/class/hwmon/hwmon*/name"):
                with open(name) as f:
                    if f.read().strip() == "coretemp":
                        _temp_path = os.path.join(os.path.dirname(name), "temp1_input")
        if _temp_path is None:
            return None
        with open(_temp_path) as f:
            return int(f.read()) // 1000
    except (OSError, ValueError):
        _temp_path = None
        return None


def temp_block():
    global _temp_hot, _temp_alerted
    t = _cpu_temp()
    if t is None:
        return None
    _temp_hot = _temp_hot + 1 if t >= TEMP_ALERT else 0
    now = time.monotonic()
    if _temp_hot >= TEMP_TICKS and (_temp_alerted is None or now - _temp_alerted >= TEMP_AGAIN):
        _temp_alerted = now
        spawn("notify-send", "-a", "Temperature", "-u", "critical", "-i", "dialog-warning",
              f"CPU at {t} °C", "The laptop powers off near 100 °C.\n"
              "Stop a heavy job; click the temperature in the bar for btop.")
    if t < TEMP_SHOW:
        return None
    block = {"name": "temp", "full_text": f"󰔏 {t}°C",
             "color": "#f38ba8" if t >= TEMP_RED else "#fab387"}
    if t >= TEMP_ALERT:
        block["urgent"] = True
    return block


_bat_warned = None     # lowest level already notified (BAT_LOW, BAT_CRIT)
_bat_deadline = None   # when to suspend
_bat_tick = None       # last call; a long gap means the machine was suspended


def _battery():
    """(percent, discharging), or None without a battery."""
    try:
        with open(f"{BAT}/capacity") as c, open(f"{BAT}/status") as s:
            return int(c.read()), s.read().strip() == "Discharging"
    except (OSError, ValueError):
        return None


def _bat_notify(title, body, urgency="critical"):
    spawn("notify-send", "-a", "Battery", "-u", urgency, "-i", "battery-caution", title, body)


def _end_focus():
    """Focus mode pauses dunst. Not while locked: queued messages would show over i3lock."""
    if os.path.exists(FOCUS_STATE) and subprocess.run(
            ["pgrep", "-x", "i3lock"], stdout=subprocess.DEVNULL).returncode:
        spawn(FOCUS_MODE, "off")


def battery_block():
    global _bat_warned, _bat_deadline, _bat_tick
    now = time.time()
    if _bat_tick is not None and now - _bat_tick > 30:
        _bat_deadline = None                       # just woke up: a full countdown again
    _bat_tick = now
    bat = _battery()
    if bat is None or not bat[1] or bat[0] > BAT_LOW:
        _bat_warned = _bat_deadline = None
        return None
    pct = bat[0]
    text = f"󰂃 {pct}%"
    if pct <= BAT_SLEEP:
        if _bat_deadline is None:
            _bat_deadline = now + BAT_GRACE
            _end_focus()
            _bat_notify(f"Battery {pct} %: going to sleep in {BAT_GRACE} s",
                        "Plug in the charger to cancel.")
        elif now >= _bat_deadline:
            _bat_deadline = now + BAT_GRACE        # refused? try again after another minute
            if os.environ.get("DISPLAY", "").split(".")[0] != ":1":   # one bar is enough, not VNC's
                spawn("systemctl", "suspend")
        _bat_warned = BAT_CRIT
        text += f" sleep in {max(0, int(_bat_deadline - now))}s"
    else:
        _bat_deadline = None
        if pct <= BAT_CRIT and _bat_warned != BAT_CRIT:
            _bat_warned = BAT_CRIT
            _end_focus()
            _bat_notify(f"Battery {pct} %", f"Plug in the charger. The laptop goes to sleep at {BAT_SLEEP} %.")
        elif _bat_warned is None:
            _bat_warned = BAT_LOW
            _bat_notify(f"Battery {pct} %", "Time to plug in the charger.", "normal")
    block = {"name": "lowbat", "full_text": text, "color": "#f38ba8" if pct <= BAT_CRIT else "#fab387"}
    if pct <= BAT_CRIT:
        block["urgent"] = True
    return block


# ── Compact texts ─────────────────────────────────────────────────────────────

def compact(blocks):
    """Squeeze double spaces and add a short_text, which i3bar uses by itself
    when the full texts don't fit (the 1620 px VNC screen, many blocks)."""
    for b in blocks:
        full = b["full_text"] = re.sub(r" {2,}", " ", b.get("full_text", "")).strip()
        name = b.get("name")
        short = full
        if name == "memory":
            short = re.sub(r"\s*([KMGT])iB.*", r"\1", full)      # used only, no total
            b["full_text"] = full = re.sub(r" ([KMGT]iB)/(\S+ \1)", r"/\2", full)  # unit once
        elif name == "tztime":                     # no year, no seconds
            short = re.sub(r"\d{4}-(\d\d-\d\d) (\d\d:\d\d):\d\d", r"\1 \2", full)
        elif name == "tip" and _tip:               # click shows the rest
            short = f"💡 {_tip['key']}"
        elif name == "bluetooth":
            short = full if len(full) <= 12 else full[:11] + "…"
        if short != full:
            b["short_text"] = short
    return blocks


# ── Click listener ────────────────────────────────────────────────────────────

def click_listener():
    for raw in sys.stdin:
        line = raw.strip().lstrip(",")
        if not line:
            continue
        try:
            ev = json.loads(line)
            if ev.get("name") == "bluetooth":
                global _bt_cache
                _bt_cache = (0.0, None)
                subprocess.Popen(
                    [BT_SCRIPT],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            elif ev.get("name") == "claude" and _claude_first:
                subprocess.Popen(
                    [SESSIONS, "focus", _claude_first],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            elif ev.get("name") == "pom":
                subprocess.Popen(
                    ["python3", POM, "skip" if ev.get("button") == 3 else "toggle"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            elif ev.get("name") == "inbox":
                if ev.get("button") == 3:
                    vault = urllib.parse.quote(os.path.basename(VAULT.rstrip("/")))
                    spawn("xdg-open", f"obsidian://open?vault={vault}&file=99_Input%2FInbox")
                else:
                    spawn(CAPTURE)
            elif ev.get("name") == "tip":
                button = ev.get("button")
                if button == 3:
                    spawn(LEARN, "skip")
                elif button == 2:
                    spawn(LEARN, "next")
                elif _tip:
                    spawn("notify-send", "-a", "Learn", "-u", "normal",
                          f"💡 {_tip['key']}", f"{_tip['what']}\n\n{_tip.get('when', '')}".strip()
                          + "\n\nRight click: not for me · middle click: another one")
            elif ev.get("name") == "decide":
                spawn(TERM, LEARN, "review")
            elif ev.get("name") == "temp":
                spawn(TERM, "btop")
            elif ev.get("name") == "focus":
                spawn(FOCUS_MODE, "off")
            elif ev.get("name") == "nudge":
                global _active_since, _nudged_at
                if ev.get("button") == 3:
                    _active_since, _nudged_at = time.time(), None
                else:
                    spawn("python3", POM, "start")
            elif ev.get("name") == "keyboard":
                subprocess.Popen(
                    [KBD_TOGGLE],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
        except (json.JSONDecodeError, ValueError):
            pass


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    threading.Thread(target=click_listener, daemon=True).start()

    proc = subprocess.Popen(
        ["i3status", "--config", os.path.expanduser("~/.config/i3status/config")],
        stdout=subprocess.PIPE,
        text=True,
    )

    # Protocol header — enable click events
    header = json.loads(proc.stdout.readline())
    header["click_events"] = True
    # i3bar freezes us (SIGSTOP) while the bar is covered, e.g. by i3lock; the
    # break nudge would then never see the idle time and count it as work.
    header["stop_signal"] = header["cont_signal"] = 0
    print(json.dumps(header), flush=True)

    # Opening bracket
    print(proc.stdout.readline().strip(), flush=True)

    first = True
    for raw in proc.stdout:
        line = raw.strip().lstrip(",")
        if not line:
            continue
        try:
            blocks = json.loads(line)
        except json.JSONDecodeError:
            continue

        blocks = [b for b in blocks          # ethernet: only when connected
                  if not (b.get("name") == "ethernet" and b["full_text"].endswith(" off"))]
        blocks.insert(1, bt_block())         # after wireless
        pom = pom_state()
        for b in reversed(tip_blocks()):
            blocks.insert(0, b)              # after the inbox
        ib = inbox_block()
        if ib:
            blocks.insert(0, ib)
        cb = claude_block()
        if cb:
            blocks.insert(0, cb)             # leftmost: easy to spot
        tb = temp_block()
        if tb:
            blocks.insert(0, tb)
        fb = focus_block(pom)
        if fb:
            blocks.insert(0, fb)             # leftmost while it's on
        lb = battery_block()
        if lb:
            blocks.insert(0, lb)             # leftmost of all
        blocks.insert(-1, layout_block())    # before tztime
        nb = nudge_block(pom)
        if nb:
            blocks.insert(-1, nb)
        pb = pom_block(pom)
        if pb:
            blocks.insert(-1, pb)            # next to the clock

        prefix = "" if first else ","
        first = False
        print(f"{prefix}{json.dumps(compact(blocks))}", flush=True)


if __name__ == "__main__":
    main()
