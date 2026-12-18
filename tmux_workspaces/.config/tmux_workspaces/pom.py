#!/usr/bin/env python3
"""pom — Pomodoro timer for tmux + i3.

One global timer lives in the tmux session "pom". It shows in the tmux status
bar (#{@pom}) and in the i3 bar (~/.cache/pom/state.json, read by
~/.config/i3/scripts/i3status-bt.py). Phase ends pop up a dunst notification
on every X display (desktop :0 and VNC :1) and play a sound.

  pom                 open the timer (popup inside tmux, else attach)
  pom toggle          start / pause / resume — whatever comes next
  pom start           start with the saved settings (or start the waiting phase)
  pom skip            skip the current phase
  pom stop            quit the timer
  pom status          one line: "work 12:34", "paused …", "" when idle
  pom stats [-d N] [-w N]   last N days (7) and N calendar weeks (4)
  pom ui [--now]      the timer itself (what runs in the "pom" session)

Keys in the timer: Space/p pause · n skip · + / - one minute more / less ·
w stats · q hide (keeps running) · Q quit. Enter starts a waiting phase.
"""

import argparse
import datetime as dt
import json
import math
import os
import select
import shlex
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, fields
from typing import Optional

try:
    import termios
    HAS_TTY = True
except ImportError:
    HAS_TTY = False

SELF = os.path.realpath(__file__)
SESSION = "pom"
STATE_DIR = os.path.expanduser("~/.local/state/pom")
SETTINGS_FILE = os.path.join(STATE_DIR, "settings.json")
HISTORY_FILE = os.path.join(STATE_DIR, "history.tsv")
RUN_FILE = os.path.expanduser("~/.cache/pom/state.json")
POPUP = os.path.expanduser("~/.config/tmux/scripts/popup-toggle.sh")
SOUNDS = "/usr/share/sounds/freedesktop/stereo/"
NOTIFY_ID = "74250"          # dunstify replace-id: one pom notification at a time

# ── ANSI ──────────────────────────────────────────────────────────────────────
RESET, BOLD, DIM = "\033[0m", "\033[1m", "\033[2m"
RED, GREEN, YELLOW, BLUE, CYAN = "\033[31m", "\033[32m", "\033[33m", "\033[34m", "\033[36m"
HOME, CLEAR, ERASE_DOWN = "\033[H", "\033[2J\033[H", "\033[J"
HIDE_CURSOR, SHOW_CURSOR = "\033[?25l", "\033[?25h"

# kind → (label, ANSI colour, tmux/i3 colour)
KINDS = {
    "work":  ("Work",        RED,   "#f38ba8"),
    "short": ("Short break", GREEN, "#a6e3a1"),
    "long":  ("Long break",  BLUE,  "#89b4fa"),
}
WAIT_COLOR = "#f9e2af"


def clock() -> float:
    """Seconds that keep counting through suspend (CLOCK_MONOTONIC stops)."""
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def fmt(seconds: float) -> str:
    m, s = divmod(max(int(seconds), 0), 60)
    return f"{m:02d}:{s:02d}"


def fmt_long(seconds: float) -> str:
    h, m = divmod(int(seconds) // 60, 60)
    return f"{h}h{m:02d}m" if h else f"{m}m"


# ── Settings (remembered between runs) ────────────────────────────────────────
@dataclass
class Settings:
    work: int = 25
    short: int = 5
    long: int = 15
    every: int = 4            # long break after every N work sessions
    count: int = 0            # work sessions to run, 0 = until stopped
    auto_break: bool = False  # a break starts by itself when work ends
    auto_work: bool = False   # work starts by itself when a break ends
    sound: bool = True


def load_settings() -> Settings:
    try:
        with open(SETTINGS_FILE) as f:
            raw = json.load(f)
        names = {f.name for f in fields(Settings)}
        cfg = Settings(**{k: v for k, v in raw.items() if k in names})
    except (OSError, ValueError, TypeError):
        return Settings()
    # A hand-edited file must not break the timer (every: 0 → ZeroDivisionError):
    # numbers are clamped to the start screen's limits, bools coerced
    default = Settings()
    for attr, _, lo, hi, _ in _FIELDS:
        v = getattr(cfg, attr)
        if isinstance(getattr(default, attr), bool):
            setattr(cfg, attr, bool(v))
        else:
            try:
                setattr(cfg, attr, min(max(int(v), lo), hi))
            except (TypeError, ValueError):
                setattr(cfg, attr, getattr(default, attr))
    return cfg


def save_settings(cfg: Settings) -> None:
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(SETTINGS_FILE, "w") as f:
        json.dump(asdict(cfg), f, indent=1)


# ── History: one line per finished phase ──────────────────────────────────────
#   start (ISO)  kind  planned_s  actual_s  result (done|skip|quit)
def log_phase(started: dt.datetime, kind: str, planned: int, actual: float, result: str) -> None:
    if actual < 1:
        return
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(HISTORY_FILE, "a") as f:
        f.write(f"{started.isoformat(timespec='seconds')}\t{kind}\t{planned}\t{int(actual)}\t{result}\n")


def history(first: dt.date) -> dict:
    """{date: [pomodoros done, focus seconds]} for every day from *first* to today."""
    days = (dt.date.today() - first).days + 1
    out = {first + dt.timedelta(days=i): [0, 0] for i in range(max(days, 0))}
    try:
        with open(HISTORY_FILE) as f:
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) < 5 or p[1] != "work":
                    continue
                try:   # a truncated or hand-edited line is skipped, not fatal
                    day = dt.datetime.fromisoformat(p[0]).date()
                    secs = int(p[3])
                except ValueError:
                    continue
                if day in out:
                    out[day][0] += p[4] == "done"
                    out[day][1] += secs
    except OSError:
        pass
    return out


def monday(d: Optional[dt.date] = None) -> dt.date:
    d = d or dt.date.today()
    return d - dt.timedelta(days=d.weekday())


def totals(hist: dict, first: dt.date) -> tuple:
    vals = [v for d, v in hist.items() if d >= first]
    return sum(v[0] for v in vals), sum(v[1] for v in vals)


def tomatoes(n: int, cap: int = 12) -> str:
    return "🍅" * min(n, cap) + ("+" if n > cap else "")


def stats_lines(days: int = 7, weeks: int = 4) -> list:
    """Daily table for the last *days* days, then the last *weeks* calendar weeks."""
    t = dt.date.today()
    first = min(t - dt.timedelta(days=days - 1), monday(t) - dt.timedelta(weeks=weeks - 1))
    hist = history(first)
    lines = []
    if days:
        lines.append(f"  {BOLD}Last {days} days{RESET}")
        for i in range(days - 1, -1, -1):
            d = t - dt.timedelta(days=i)
            n, secs = hist[d]
            c = BOLD if d == t else ("" if n else DIM)
            lines.append(f"  {c}{d:%a %d.%m}  {n:>3}  {fmt_long(secs):>6}{RESET}  {tomatoes(n)}")
        n, secs = totals(hist, t - dt.timedelta(days=days - 1))
        lines.append(f"  {DIM}{'total':<9}  {n:>3}  {fmt_long(secs):>6}"
                     f"   {n / days:.1f} a day{RESET}")
    if weeks:
        lines += ["", f"  {BOLD}Weeks{RESET}"] if days else [f"  {BOLD}Weeks{RESET}"]
        for i in range(weeks - 1, -1, -1):
            mon = monday(t) - dt.timedelta(weeks=i)
            n, secs = totals({d: v for d, v in hist.items() if d < mon + dt.timedelta(days=7)}, mon)
            span = f"{mon:%d.%m}–{mon + dt.timedelta(days=6):%d.%m}"
            tag = "  this week" if i == 0 else ""
            c = BOLD if i == 0 else ("" if n else DIM)
            lines.append(f"  {c}W{mon:%V} {span}  {n:>3}  {fmt_long(secs):>6}{RESET}{DIM}{tag}{RESET}")
    return lines


# ── tmux status bar ───────────────────────────────────────────────────────────
# The phase goes into the global tmux option @pom (status-right shows #{@pom});
# setting an option redraws every client, so tmux polls nothing.
def tmux(*args: str, out: bool = False) -> str:
    try:
        r = subprocess.run(["tmux", *args], capture_output=True, text=True, timeout=2)
        return r.stdout.strip() if out else ""
    except (OSError, subprocess.SubprocessError):
        return ""


_status_last = ""


def write_status(text: str) -> None:
    global _status_last
    if text != _status_last:
        tmux("set-option", "-g", "@pom", text + "  ")
        _status_last = text


# ── State file for the i3 bar and `pom status` ────────────────────────────────
def write_state(**st) -> None:
    st["pid"] = os.getpid()
    os.makedirs(os.path.dirname(RUN_FILE), exist_ok=True)
    tmp = RUN_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.replace(tmp, RUN_FILE)
    # make i3status tick now, so the i3 bar follows a pause without a 2 s lag
    subprocess.run(["pkill", "-USR1", "-x", "i3status"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def read_state() -> Optional[dict]:
    """The running timer's state, or None (stale files are removed)."""
    try:
        with open(RUN_FILE) as f:
            st = json.load(f)
        os.kill(int(st["pid"]), 0)
        return st
    except (OSError, ValueError, KeyError, TypeError):
        try:
            os.remove(RUN_FILE)
        except OSError:
            pass
        return None


def clear_state() -> None:
    tmux("set-option", "-gu", "@pom")
    try:
        os.remove(RUN_FILE)
    except OSError:
        pass
    subprocess.run(["pkill", "-USR1", "-x", "i3status"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ── Notifications ─────────────────────────────────────────────────────────────
def _session_buses() -> list:
    """D-Bus addresses of every running dunst: the desktop (:0) and the VNC
    session (:1) each have their own bus and notification daemon."""
    buses = []
    try:
        pids = subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "dunst"],
                              capture_output=True, text=True).stdout.split()
    except OSError:
        pids = []
    for pid in pids:
        try:
            with open(f"/proc/{pid}/environ", "rb") as f:
                env = dict(v.split(b"=", 1) for v in f.read().split(b"\0") if b"=" in v)
            bus = env.get(b"DBUS_SESSION_BUS_ADDRESS", b"").decode()
            if bus and bus not in buses:
                buses.append(bus)
        except OSError:
            pass
    return buses


def notify(title: str, body: str, urgency: str = "normal", sound: Optional[str] = None) -> None:
    if sys.platform == "darwin":  # macOS: Notification Centre, its own sound
        script = "display notification %s with title %s" % (json.dumps(body), json.dumps("🍅 " + title))
        if sound:
            script += ' sound name "Glass"'
        try:
            subprocess.Popen(["osascript", "-e", script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
        tmux("display-message", "-d", "4000", f"🍅 {title} — {body}")
        return
    buses = _session_buses() or [os.environ.get("DBUS_SESSION_BUS_ADDRESS", "")]
    for bus in buses:
        env = dict(os.environ, DBUS_SESSION_BUS_ADDRESS=bus) if bus else None
        if shutil.which("dunstify"):
            cmd = ["dunstify", "-a", "Pomodoro", "-u", urgency, "-r", NOTIFY_ID, title, body]
        else:
            cmd = ["notify-send", "-a", "Pomodoro", "-u", urgency, title, body]
        try:
            subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
    if sound:
        play(sound)
    tmux("display-message", "-d", "4000", f"🍅 {title} — {body}")


def unnotify() -> None:
    """Close pom's notification (e.g. the sticky "break over" one)."""
    if not shutil.which("dunstify"):
        return
    for bus in _session_buses():
        try:
            subprocess.Popen(["dunstify", "-C", NOTIFY_ID],
                             env=dict(os.environ, DBUS_SESSION_BUS_ADDRESS=bus),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass


def play(name: str) -> None:
    path = os.path.join(SOUNDS, name)
    for player in ("paplay", "pw-play"):
        if shutil.which(player) and os.path.exists(path):
            try:
                subprocess.Popen([player, path], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
            except OSError:
                pass
            return
    sys.stdout.write("\a")


# ── Terminal ──────────────────────────────────────────────────────────────────
class Term:
    """Keys without echo or line buffering for the whole run (Ctrl+C arrives as
    a key); output post-processing stays on, so plain print() works."""

    def __init__(self):
        self.fd = sys.stdin.fileno() if HAS_TTY and sys.stdin.isatty() else None
        self.old = None

    def __enter__(self):
        if self.fd is not None:
            self.old = termios.tcgetattr(self.fd)
            new = termios.tcgetattr(self.fd)
            new[3] &= ~(termios.ECHO | termios.ICANON | termios.ISIG)
            new[6][termios.VMIN], new[6][termios.VTIME] = 1, 0
            termios.tcsetattr(self.fd, termios.TCSADRAIN, new)
        print(HIDE_CURSOR, end="", flush=True)
        return self

    def __exit__(self, *_):
        if self.old is not None:
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)
        print(SHOW_CURSOR, end="", flush=True)

    def key(self, timeout: float = 0.25) -> Optional[str]:
        if self.fd is None:
            time.sleep(timeout)
            return None
        try:
            r, _, _ = select.select([self.fd], [], [], timeout)
        except InterruptedError:
            return None
        if not r:
            return None
        ch = os.read(self.fd, 1).decode("utf-8", errors="replace")
        if ch == "\x1b" and select.select([self.fd], [], [], 0.04)[0]:
            ch += os.read(self.fd, 8).decode("utf-8", errors="replace")
        return ch


def draw(lines: list) -> None:
    """Redraw in place: every line erases its old tail, nothing below is left."""
    print(HOME + "".join(l + "\033[K\n" for l in lines) + ERASE_DOWN, end="", flush=True)


def hide() -> None:
    """Close the popup, the timer keeps running: detach the client this key came
    from. Only in the "pom" session, so it never detaches a normal session."""
    if os.environ.get("TMUX") and tmux("display-message", "-p", "#S", out=True) == SESSION:
        tmux("detach-client")


# ── Remote control: signals from `pom toggle` / `pom skip` ────────────────────
_requests: list = []
signal.signal(signal.SIGUSR1, lambda *_: _requests.append("toggle"))
signal.signal(signal.SIGUSR2, lambda *_: _requests.append("skip"))


def request() -> Optional[str]:
    return _requests.pop(0) if _requests else None


# ── Start screen ──────────────────────────────────────────────────────────────
# (attribute, label, min, max, unit)  — bool fields toggle
_FIELDS = [
    ("work",       "Work",                1, 180, "min"),
    ("short",      "Short break",         1,  60, "min"),
    ("long",       "Long break",          1,  90, "min"),
    ("every",      "Long break every",    1,  12, "sessions"),
    ("count",      "Stop after",          0,  99, "sessions"),
    ("auto_break", "Start breaks by itself", 0, 1, ""),
    ("auto_work",  "Start work by itself",   0, 1, ""),
    ("sound",      "Sound",               0,   1, ""),
]


def start_screen(term: Term, cfg: Settings) -> Optional[Settings]:
    sel = 0
    hist = history(monday())
    (done, focus), (wdone, wfocus) = hist[dt.date.today()], totals(hist, monday())
    print(CLEAR, end="")
    while True:
        lines = ["", f"  {BOLD}🍅  Pomodoro{RESET}", f"  {DIM}today {done} 🍅 · {fmt_long(focus)}"
                 f"   week {wdone} 🍅 · {fmt_long(wfocus)}{RESET}", ""]
        for i, (attr, label, _, _, unit) in enumerate(_FIELDS):
            v = getattr(cfg, attr)
            if isinstance(v, bool):
                disp = "yes" if v else "no"
            elif attr == "count" and v == 0:
                disp = "never"
            else:
                disp = f"{v} {unit}"
            if i == sel:
                lines.append(f"  {CYAN}{BOLD}▶ {label:<24}{RESET} {CYAN}{BOLD}‹ {disp} ›{RESET}")
            else:
                lines.append(f"    {DIM}{label:<24}{RESET}   {disp}")
        lines += ["", f"  {DIM}↑↓ j k select   ←→ h l - + change{RESET}",
                  f"  {DIM}Enter / Space start   w stats   q quit{RESET}"]
        draw(lines)

        key = None
        while key is None:
            key = term.key(0.5)
            if request() == "toggle":       # `pom toggle` from outside
                key = "\r"
        if key in ("\r", "\n", " "):
            save_settings(cfg)
            return cfg
        if key in ("q", "Q", "\x03", "\x1b"):
            return None
        if key == "w":
            print(CLEAR, end="")
            draw(["", *stats_lines(), "", f"  {DIM}any key: back{RESET}"])
            while term.key(0.5) is None:
                pass
            print(CLEAR, end="")
            continue
        attr, _, lo, hi, _ = _FIELDS[sel]
        v = getattr(cfg, attr)
        if key in ("\x1b[A", "k"):
            sel = (sel - 1) % len(_FIELDS)
        elif key in ("\x1b[B", "j", "\t"):
            sel = (sel + 1) % len(_FIELDS)
        elif key in ("\x1b[C", "\x1b[D", "l", "h", "+", "=", "-"):
            up = key in ("\x1b[C", "l", "+", "=")
            if isinstance(v, bool):
                setattr(cfg, attr, not v)
            else:
                step = 5 if attr == "work" and (v >= 20 if up else v > 20) else 1
                setattr(cfg, attr, max(lo, min(hi, v + (step if up else -step))))


# ── Timer ─────────────────────────────────────────────────────────────────────
class Run:
    def __init__(self, cfg: Settings):
        self.cfg = cfg
        self.done = self.skipped = self.breaks = 0
        self.work_secs = self.break_secs = 0.0
        self.refresh()

    def refresh(self) -> None:
        """Today and this week, from the history (so midnight rolls over)."""
        hist = history(monday())
        self.day_done, self.day_focus = hist[dt.date.today()]
        self.week_done, self.week_focus = totals(hist, monday())

    def mini(self) -> str:
        t = (f"today {self.day_done} 🍅 · {fmt_long(self.day_focus)}"
             f"   week {self.week_done} 🍅 · {fmt_long(self.week_focus)}")
        if self.skipped:
            t += f" · {self.skipped} skipped"
        return f"  {DIM}{t}{RESET}"

    def record(self, kind: str, started: dt.datetime, planned: int, actual: float, result: str):
        log_phase(started, kind, planned, actual, result)
        if kind == "work":
            self.work_secs += actual
            if result == "done":
                self.done += 1
            else:
                self.skipped += 1
        else:
            self.break_secs += actual
            self.breaks += result == "done"
        self.refresh()


def phase_label(kind: str, n: int) -> str:
    return f"Work #{n}" if kind == "work" else KINDS[kind][0]


def countdown(term: Term, run: Run, kind: str, n: int, total: int) -> str:
    """One timed phase. Returns 'done' | 'skip' | 'quit'."""
    label, color, hexc = KINDS[kind]
    label = phase_label(kind, n)
    started = dt.datetime.now()
    start = clock()
    pause_at: Optional[float] = None
    paused_total = 0.0
    menu = menu_paused = False
    overlay = False          # w: the stats table instead of the timer
    last_view = None
    publish = True
    print(CLEAR, end="")

    def elapsed() -> float:
        return (pause_at if pause_at is not None else clock()) - start - paused_total

    def toggle_pause():
        nonlocal pause_at, paused_total, publish
        if pause_at is None:
            pause_at = clock()
        else:
            paused_total += clock() - pause_at
            pause_at = None
        publish = True

    while True:
        el = elapsed()
        remaining = total - el
        paused = pause_at is not None

        if remaining <= 0:
            run.record(kind, started, total, total, "done")
            return "done"

        if publish:
            st = dict(phase=kind, label=label, session=n, total=total, paused=paused,
                      remaining=int(math.ceil(remaining)))
            if not paused:
                st["ends_at"] = time.time() + remaining
            write_state(**st)
            publish = False

        shown = int(math.ceil(remaining))
        icon = "⏸" if paused else "●"
        word = "work" if kind == "work" else "break"
        write_status(f"#[fg={hexc}]{icon} {word} {fmt(shown)}")

        view = (shown, paused, menu, total, overlay)
        if view != last_view and overlay:
            last_view = view
            draw(["", f"  {color}{BOLD}{label}{RESET}  {fmt(shown)}{' ⏸' if paused else ''}", "",
                  *stats_lines(), "", f"  {DIM}any key: back{RESET}"])
        elif view != last_view:
            last_view = view
            w = max(min(shutil.get_terminal_size().columns, 80) - 4, 10)
            filled = min(w, round(el / total * w))
            state = f"{YELLOW}{BOLD}⏸ paused{RESET}" if paused else f"{DIM}running{RESET}"
            if menu:
                keys = [f"  {YELLOW}{BOLD}Quit the timer?{RESET}  {BOLD}Q{RESET}/{BOLD}Enter{RESET} quit"
                        f"   {BOLD}q{RESET}/{BOLD}Esc{RESET} back", ""]
            else:
                keys = [f"  {DIM}Space pause  n skip  + - minute  w stats  q hide  Q quit{RESET}", ""]
            lines = ["", f"  {color}{BOLD}{label}{RESET}   {state}", "",
                     f"  {color}{'█' * filled}{RESET}{DIM}{'░' * (w - filled)}{RESET}", "",
                     f"  {BOLD}{fmt(shown)}{RESET}  {DIM}of {fmt(total)} · ends "
                     f"{(dt.datetime.now() + dt.timedelta(seconds=remaining)).strftime('%H:%M')}"
                     f"{' (paused)' if paused else ''}{RESET}", "", *keys, run.mini()]
            draw(lines)

        req = request()
        key = term.key(0.25) if req is None else None
        if overlay and key is not None:      # any key closes the stats
            overlay = False
            print(CLEAR, end="")
            continue
        if key == "w" and not menu:
            overlay = True
            print(CLEAR, end="")
            continue
        if req == "toggle" or key in (" ", "p"):
            if menu:             # Space in the quit menu: close it, resume
                menu = False
                if menu_paused:
                    toggle_pause()
                menu_paused = False
            else:
                toggle_pause()
        elif req == "skip" or key in ("n", "s"):
            run.record(kind, started, total, el, "skip")
            return "skip"
        elif key in ("+", "="):
            total += 60
            publish = True
        elif key == "-":
            total = max(total - 60, int(el) + 1)
            publish = True
        elif key == "Q" or (menu and key in ("\r", "\n")):
            if not menu:
                menu = True
                if not paused:
                    toggle_pause()
                    menu_paused = True
            else:
                run.record(kind, started, total, el, "quit")
                return "quit"
        elif key in ("q", "h", "\x1b"):     # bare Esc; arrows arrive longer
            if menu:
                menu = False
                if menu_paused and pause_at is not None:
                    toggle_pause()
                menu_paused = False
            else:
                hide()
        elif key == "\x03":
            run.record(kind, started, total, el, "quit")
            return "quit"


def wait_start(term: Term, run: Run, kind: str, n: int, prev: str) -> str:
    """Between phases when auto-start is off. Returns 'start' | 'skip' | 'quit'."""
    label, color, _ = KINDS[kind]
    label = phase_label(kind, n)
    since = clock()
    menu = overlay = False
    last_view = None
    write_state(phase="wait", next=kind, label=label, session=n, since=time.time())
    print(CLEAR, end="")
    while True:
        over = clock() - since
        write_status(f"#[fg={WAIT_COLOR},bold]▶ {'work' if kind == 'work' else 'break'}? "
                     f"#[nobold]+{fmt(over)}")
        view = (int(over), menu, overlay)
        if view != last_view and overlay:
            last_view = view
            draw(["", f"  {color}{BOLD}{label}{RESET} waiting +{fmt(over)}", "",
                  *stats_lines(), "", f"  {DIM}any key: back{RESET}"])
        elif view != last_view:
            last_view = view
            head = "Break over" if prev != "work" else f"Work #{n - (kind == 'work')} done"
            if menu:
                keys = f"  {YELLOW}{BOLD}Quit the timer?{RESET}  {BOLD}Q{RESET}/{BOLD}Enter{RESET} quit   {BOLD}q{RESET}/{BOLD}Esc{RESET} back"
            else:
                keys = f"  {DIM}Enter/Space start   n skip it   w stats   q hide   Q quit{RESET}"
            draw(["", f"  {GREEN}{BOLD}✓ {head}{RESET}   {DIM}waiting +{fmt(over)}{RESET}", "",
                  f"  Next: {color}{BOLD}{label}{RESET}  {DIM}"
                  f"{getattr(run.cfg, kind)} min{RESET}", "", keys, "", run.mini()])
        req = request()
        key = term.key(0.25) if req is None else None
        if overlay and key is not None:
            overlay = False
            print(CLEAR, end="")
            continue
        if key == "w" and not menu:
            overlay = True
            print(CLEAR, end="")
            continue
        if req == "toggle" or (not menu and key in ("\r", "\n", " ", "p")):
            return "start"
        if req == "skip" or (not menu and key in ("n", "s")):
            return "skip"
        if key == "Q" or (menu and key in ("\r", "\n")):
            if menu:
                return "quit"
            menu = True
        elif key in ("q", "h", "\x1b"):
            if menu:
                menu = False
            else:
                hide()
        elif key == "\x03":
            return "quit"


def announce(run: Run, finished: str, n: int, nxt: str, auto: bool) -> None:
    cfg = run.cfg
    nxt_label = phase_label(nxt, n + (nxt == "work"))
    mins = getattr(cfg, nxt)
    if finished == "work":
        title = f"Work #{n} done — {run.day_done} today"
        sound = "complete.oga"
    else:
        title = "Break over"
        sound = "alarm-clock-elapsed.oga"
    if auto:
        body = f"{nxt_label} started: {mins} min"
        urgency = "normal"
    else:
        body = f"{nxt_label} ({mins} min) is waiting: Ctrl+a w, or click 🍅 in the bar"
        urgency = "critical"           # stays until the next phase starts
    notify(title, body, urgency, sound if cfg.sound else None)


def summary(run: Run) -> None:
    print(CLEAR, end="")
    print(f"\n  {BOLD}🍅  Pomodoro — summary{RESET}\n")
    if not (run.done or run.skipped or run.breaks):
        print(f"  {DIM}Nothing recorded this time.{RESET}")
    rows = [(GREEN, "Pomodoros done", str(run.done)),
            (DIM, "Work skipped", str(run.skipped) if run.skipped else ""),
            (BLUE, "Breaks done", str(run.breaks) if run.breaks else ""),
            (CYAN, "Focus time", fmt_long(run.work_secs) if run.work_secs >= 60 else "")]
    for color, label, val in rows:
        if val and (val != "0" or label == "Pomodoros done"):
            print(f"  {color}{label:<18}{RESET} {BOLD}{val}{RESET}")
    print(f"\n  {DIM}Today:     {run.day_done} pomodoros, {fmt_long(run.day_focus)} focus{RESET}")
    print(f"  {DIM}This week: {run.week_done} pomodoros, {fmt_long(run.week_focus)} focus{RESET}\n")


def ui(now: bool) -> None:
    # Killing the "pom" session sends SIGHUP: exit through finally so the bars
    # don't keep a stale timer.
    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, lambda *_: sys.exit(0))
    if read_state():
        print("pom is already running — `pom` opens it.")
        return
    cfg = load_settings()
    run = Run(cfg)
    try:
        with Term() as term:
            write_state(phase="setup")
            if not now:
                if start_screen(term, cfg) is None:
                    return
            n, kind, auto, prev = 1, "work", True, ""
            while True:
                if not auto:
                    r = wait_start(term, run, kind, n, prev)
                    unnotify()
                    if r == "quit":
                        break
                    if r == "skip":
                        prev = kind
                        kind, n = next_phase(cfg, kind, n)
                        auto = True
                        continue
                r = countdown(term, run, kind, n, getattr(cfg, kind) * 60)
                if r == "quit":
                    break
                if kind == "work" and cfg.count and n >= cfg.count:
                    if r == "done":
                        notify(f"All {cfg.count} pomodoros done 🎉",
                               f"{run.day_done} today", "normal",
                               "complete.oga" if cfg.sound else None)
                    break
                prev = kind
                kind, n = next_phase(cfg, kind, n)
                # a phase the user skipped: they're here, go straight on
                auto = r == "skip" or (cfg.auto_break if kind != "work" else cfg.auto_work)
                if r == "done":
                    announce(run, prev, n - (kind == "work"), kind, auto)
                else:
                    unnotify()
    finally:
        clear_state()
        summary(run)
        if os.environ.get("TMUX") and sys.stdin.isatty():
            # leave the summary readable before the popup closes
            print(f"  {DIM}any key closes{RESET}", flush=True)
            with Term() as term:
                deadline = clock() + 30
                while clock() < deadline and term.key(0.5) is None:
                    pass


def next_phase(cfg: Settings, kind: str, n: int) -> tuple:
    if kind == "work":
        return ("long" if n % cfg.every == 0 else "short"), n
    return "work", n + 1


# ── CLI ───────────────────────────────────────────────────────────────────────
def session_ok() -> bool:
    """The "pom" session exists and runs pom. A session tmux-resurrect brought
    back holds just a shell: kill it, so a new one starts the timer."""
    if subprocess.run(["tmux", "has-session", "-t", f"={SESSION}"],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
        return False
    cmd = tmux("display-message", "-p", "-t", f"={SESSION}:", "#{pane_current_command}", out=True)
    if read_state() or cmd.startswith("python"):
        return True
    tmux("kill-session", "-t", f"={SESSION}")
    return False


def spawn(now: bool) -> None:
    session_ok()
    tmux("new-session", "-d", "-s", SESSION, "-x", "64", "-y", "22",
         f"python3 {shlex.quote(SELF)} ui" + (" --now" if now else ""))
    tmux("set-option", "-t", SESSION, "detach-on-destroy", "on")


def cmd_open() -> None:
    if os.environ.get("TMUX") and os.path.exists(POPUP):
        client = tmux("display-message", "-p", "#{client_name}", out=True)
        cur = tmux("display-message", "-p", "#S", out=True)
        os.execvp("bash", ["bash", POPUP, client, cur, "pom"])
    if not session_ok():
        spawn(now=False)
    os.execvp("tmux", ["tmux", "attach-session", "-t", f"={SESSION}"])


def cmd_signal(sig: int, start_if_idle: bool) -> int:
    st = read_state()
    if st and (sig == signal.SIGUSR1 or st.get("phase") not in ("setup", "wait")
               or sig == signal.SIGUSR2 and st.get("phase") == "wait"):
        os.kill(int(st["pid"]), sig)
        return 0
    if start_if_idle and not st:
        if session_ok():
            print("pom: an older pom is running in the pom session — `pom` opens it",
                  file=sys.stderr)
            return 1
        spawn(now=True)
        return 0
    print("pom: no timer running", file=sys.stderr)
    return 1


def status_line(st: Optional[dict]) -> str:
    if not st or st.get("phase") == "setup":
        return ""
    if st["phase"] == "wait":
        return f"waiting: {st['label']} +{fmt(time.time() - st['since'])}"
    rem = st["ends_at"] - time.time() if "ends_at" in st else st["remaining"]
    word = "work" if st["phase"] == "work" else "break"
    return f"{'paused ' if st.get('paused') else ''}{word} {fmt(math.ceil(rem))}"


def cmd_stats(days: int, weeks: int) -> None:
    lines = stats_lines(days, weeks)
    if not sys.stdout.isatty():
        import re
        lines = [re.sub(r"\033\[[0-9;]*m", "", l) for l in lines]
    print("\n".join(lines))


def main() -> int:
    ap = argparse.ArgumentParser(prog="pom", description=__doc__.split("\n\n")[0],
                                 epilog="Settings are kept in " + SETTINGS_FILE)
    ap.add_argument("cmd", nargs="?", default="open",
                    choices=["open", "ui", "toggle", "start", "skip", "stop", "status", "stats"])
    ap.add_argument("--now", action="store_true", help="ui: skip the start screen")
    ap.add_argument("-d", "--days", type=int, default=None, metavar="N",
                    help="stats: days in the daily table (default 7)")
    ap.add_argument("-w", "--weeks", type=int, default=None, metavar="N",
                    help="stats: calendar weeks (default 4)")
    a = ap.parse_args()

    if a.cmd == "ui":
        ui(a.now)
    elif a.cmd == "open":
        cmd_open()
    elif a.cmd == "toggle":
        return cmd_signal(signal.SIGUSR1, start_if_idle=True)
    elif a.cmd == "start":
        st = read_state()
        if st and st.get("phase") not in ("wait", "setup"):
            return 0                                   # already timing
        return cmd_signal(signal.SIGUSR1, start_if_idle=True)
    elif a.cmd == "skip":
        return cmd_signal(signal.SIGUSR2, start_if_idle=False)
    elif a.cmd == "stop":
        st = read_state()
        if st:
            os.kill(int(st["pid"]), signal.SIGTERM)
        tmux("kill-session", "-t", f"={SESSION}")
    elif a.cmd == "status":
        line = status_line(read_state())
        if line:
            print(line)
    elif a.cmd == "stats":
        days, weeks = a.days, a.weeks
        if days is None and weeks is None:
            days, weeks = 7, 4
        cmd_stats(max(days or 0, 0), max(weeks or 0, 0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
