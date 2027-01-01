#!/usr/bin/env python3
"""Instant jumps: keys handled by one resident process, nothing started per press.

The i3 config binds them to `nop hop <what>`: i3 itself does nothing, but it
announces every binding to subscribers, and this daemon acts on it.

    hop.py daemon    (i3 exec_always) one per display; a new one replaces the old
    hop.py <what>    ask the running daemon, from a script or a terminal

  last      back to the window you were just in, on any workspace or monitor;
            again: return. Closed windows and the scratchpad are skipped
  waiting   the next Claude session that needs me: questions first, longest
            waiting first, then finished answers; else an urgent window
  layout    keyboard layout us <-> ua

Claude's state: ~/.cache/claude-status/*.json (~/.claude/hooks/notify.py). A
session is matched to its terminal by the title tmux sets, "SESSION:N:…".
"""
import contextlib
import fcntl
import glob
import hashlib
import json
import os
import re
import socket
import struct
import subprocess
import sys
import time

RUN, SUBSCRIBE, GET_TREE, SEND_TICK = 0, 2, 4, 10
WINDOW_EV, BINDING_EV, TICK_EV = 0x80000003, 0x80000005, 0x80000007
CLAUDE = os.path.expanduser("~/.cache/claude-status/*.json")
TERM = os.path.expanduser("~/.config/i3/scripts/term.sh")
TITLE_RE = re.compile(r"^([^:\s]+):\d+:")        # as in sessions.py
KEEP = 50


def sock_path():
    return os.environ.get("I3SOCK") or subprocess.run(
        ["i3", "--get-socketpath"], capture_output=True, text=True).stdout.strip()


class Conn:
    def __init__(self, path):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(path)
        self.f = self.s.makefile("rb")

    def recv(self):
        head = self.f.read(14)
        if len(head) < 14:
            raise EOFError                       # i3 restarted or exited
        n, typ = struct.unpack("=II", head[6:])
        body = self.f.read(n)
        if len(body) < n:
            raise EOFError
        return typ, json.loads(body)

    def ask(self, typ, body=""):
        raw = body.encode()
        self.s.sendall(b"i3-ipc" + struct.pack("=II", len(raw), typ) + raw)
        return self.recv()[1]


def windows(tree):
    """{con_id: {ws, title, urgent}}, most recently focused first as far as the
    tree knows, and the focused con_id."""
    found, focused = {}, None

    def walk(node, ws):
        nonlocal focused
        if node["type"] == "workspace":
            ws = node["name"]
        if node.get("window"):
            found[node["id"]] = {"ws": ws, "title": node.get("name") or "",
                                 "urgent": node.get("urgent", False)}
        if node.get("focused"):
            focused = node["id"]
        order = {cid: i for i, cid in enumerate(node["focus"])}
        for kid in sorted(node["nodes"] + node["floating_nodes"],
                          key=lambda k: order.get(k["id"], len(order))):
            walk(kid, ws)

    walk(tree, "")
    return found, focused


def claude_waiting():
    """[(session, pane, since)] to look at, the most pressing first."""
    rows = []
    for path in glob.glob(CLAUDE):
        try:
            with open(path) as f:
                st = json.load(f)
            if st["state"] in ("ask", "done"):
                rows.append((st["state"] != "ask", st["since"], st["session"], st["pane"]))
        except (OSError, ValueError, KeyError, TypeError):
            continue                             # removed or half-written
    return [(session, pane, since) for _, since, session, pane in sorted(rows)]


def spawn(*cmd):
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


class Hop:
    def __init__(self, path):
        self.cmd, self.events = Conn(path), Conn(path)
        self.events.ask(SUBSCRIBE, '["window","binding","tick"]')
        self.recent = list(windows(self.cmd.ask(GET_TREE))[0])
        self.visited = set()                     # waiting sessions already jumped to
        self.xkb = None

    def focus(self, cid):
        self.cmd.ask(RUN, f"[con_id={cid}] focus")

    def loop(self):
        while True:
            typ, ev = self.events.recv()
            if typ == WINDOW_EV:
                self.on_window(ev["change"], ev["container"]["id"])
                continue
            if typ == BINDING_EV:
                words = ev["binding"]["command"].split()
                words = words[1:] if words[:1] == ["nop"] else []
            elif typ == TICK_EV:
                words = ev.get("payload", "").split()
            else:
                continue
            action = getattr(self, "do_" + words[1], None) if len(words) == 2 and words[0] == "hop" else None
            if action:
                try:
                    action()
                except (OSError, ValueError, KeyError, ImportError) as e:
                    print(f"hop {words[1]}: {e!r}", file=sys.stderr)

    def on_window(self, change, cid):
        if change in ("focus", "close"):
            with contextlib.suppress(ValueError):
                self.recent.remove(cid)
        if change == "focus":
            self.recent.insert(0, cid)
            del self.recent[KEEP:]

    def do_last(self):
        alive, now = windows(self.cmd.ask(GET_TREE))
        target = next((c for c in self.recent if c != now and c in alive
                       and alive[c]["ws"] != "__i3_scratch"), None)
        if target:
            self.focus(target)
        else:
            self.cmd.ask(RUN, "workspace back_and_forth")

    def do_waiting(self):
        alive, now = windows(self.cmd.ask(GET_TREE))
        shown = {}
        for cid, w in alive.items():
            m = TITLE_RE.match(w["title"])
            if m:
                shown.setdefault(m.group(1), cid)
        here = next((s for s, cid in shown.items() if cid == now), None)
        waiting = [w for w in claude_waiting() if w[0] != here]
        # Every one gets its turn before the first comes round again
        fresh = [w for w in waiting if w not in self.visited]
        if not fresh:
            self.visited.clear()
            fresh = waiting
        for session, pane, since in fresh:
            self.visited.add((session, pane, since))
            if subprocess.run(["tmux", "select-window", "-t", pane, ";", "select-pane", "-Z", "-t", pane],
                              capture_output=True).returncode:
                continue                         # the pane is gone
            if session in shown:
                self.focus(shown[session])
            else:
                spawn(TERM, "tmux", "attach", "-t", "=" + session)
            return
        urgent = next((c for c, w in alive.items() if w["urgent"] and c != now), None)
        if urgent:
            self.focus(urgent)
        else:
            spawn("notify-send", "-u", "low", "-t", "1200", "Nothing is waiting for you")

    def do_layout(self):
        if self.xkb is None:
            from Xlib import display

            import xkb                           # scripts/xkb.py, next to this file
            d = display.Display()
            self.xkb = xkb, d, xkb.init(d)
        xkb, d, op = self.xkb
        xkb.lock_group(d, op, 0 if xkb.group(d, op) else 1)
        spawn("pkill", "-USR1", "-x", "i3status")     # redraw the layout block now

    def do_quit(self):
        sys.exit(0)


def tick(what):
    Conn(sock_path()).ask(SEND_TICK, "hop " + what)


def daemon():
    path = sock_path()
    run = os.environ.get("XDG_RUNTIME_DIR") or os.path.expanduser("~/.cache")
    disp = hashlib.md5(os.environ.get("DISPLAY", "").encode()).hexdigest()[:8]
    lock = open(os.path.join(run, f"hop-{disp}.lock"), "w")
    for _ in range(40):
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:                          # the one from before the restart
            with contextlib.suppress(OSError, EOFError):
                tick("quit")
            time.sleep(0.05)
    else:
        sys.exit("hop: another daemon holds the lock and does not answer")
    lost = time.monotonic()
    while time.monotonic() - lost < 10:          # i3 restarting in place, or gone
        with contextlib.suppress(OSError, EOFError, ValueError):
            hop = Hop(path)
            try:
                hop.loop()
            finally:
                lost = time.monotonic()
        time.sleep(0.05)


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) == 2 else ""
    if arg == "daemon":
        daemon()
    elif arg and hasattr(Hop, "do_" + arg):
        tick(arg)
    else:
        sys.exit(__doc__)
