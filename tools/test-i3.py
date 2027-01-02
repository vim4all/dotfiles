#!/usr/bin/env python3
"""Press the i3 keys for real, in throwaway headless X servers.

    tools/test-i3.py        about 15 s; needs i3, Xtigervnc, tmux, python3-xlib

Two parts, side by side:
  keys   every binding of the default mode, in the us and the ua layout. The
         commands are replaced by markers, so nothing runs; i3 must report
         exactly the binding whose key was pressed.
  jumps  scripts/hop.py (Alt+Esc, Alt+U, Alt+`), lock.sh and launcher.sh with
         simple windows, a tmux server of their own and stubs for the programs.

Never touches the running i3, tmux or $HOME: both parts get a temporary HOME
and runtime folder, and a copy of the config without its start-up programs.
"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from Xlib import XK, X, display
from Xlib.ext import xtest

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
I3 = os.path.join(ROOT, "i3/.config/i3")
sys.path.insert(0, os.path.join(I3, "scripts"))
sys.dont_write_bytecode = True
import xkb  # noqa: E402

spec = importlib.util.spec_from_file_location("hop", os.path.join(I3, "scripts/hop.py"))
hop = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hop)

failed = []
XK.load_keysym_group("xf86")
MODS = {"Mod1": "Alt_L", "Mod4": "Super_L", "Ctrl": "Control_L", "Control": "Control_L", "Shift": "Shift_L"}


def check(name, ok, detail=""):
    print(f"{'ok  ' if ok else 'FAIL'}  {name}{'' if ok else f'   {detail}'}", flush=True)
    if not ok:
        failed.append(name)


def until(what, secs=4):
    end = time.time() + secs
    while time.time() < end:
        if what():
            return True
        time.sleep(0.01)
    return False


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, mode)


def config_lines():
    """The config without bar and start-up programs, lines continued by \\ joined."""
    with open(os.path.join(I3, "config")) as f:
        text = re.sub(r"\\\n\s*", " ", f.read())
    text = re.sub(r"(?ms)^bar \{.*?^\}\n", "", text)
    return [ln for ln in text.splitlines() if not re.match(r"exec(_always)?\s", ln)]


class Desk:
    """i3 on an X server of its own."""

    def __init__(self, number, lines):
        while os.path.exists(f"/tmp/.X{number}-lock") or os.path.exists(f"/tmp/.X11-unix/X{number}"):
            number += 1
        self.home = tempfile.mkdtemp(prefix="test-i3-")
        self.run_dir = self.home + "/run"
        os.mkdir(self.run_dir, 0o700)
        drop = ("I3SOCK", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS", "TMUX", "TMUX_PANE",
                "XDG_CACHE_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME")
        self.env = {k: v for k, v in os.environ.items() if k not in drop}
        self.env.update(HOME=self.home, DISPLAY=f":{number}", XDG_RUNTIME_DIR=self.run_dir,
                        TMUX_TMPDIR=self.run_dir, PATH=f"{self.home}/bin:{self.env['PATH']}",
                        PYTHONDONTWRITEBYTECODE="1")
        shutil.copytree(I3 + "/scripts", self.home + "/.config/i3/scripts")
        write(self.home + "/.config/i3/config", "\n".join(lines) + "\n")
        self.server = subprocess.Popen(
            ["Xtigervnc", f":{number}", "-rfbport", "-1",
             # newer TigerVNC (26.04) does not start without a port or a socket
             "-rfbunixpath", self.run_dir + "/vnc.sock", "-SecurityTypes", "None", "-geometry", "1600x900"],
            env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        until(lambda: os.path.exists(f"/tmp/.X11-unix/X{number}"), 10)
        self.sh("setxkbmap", "us,ua")
        self.wm = None

    def stub(self, name, more=""):
        write(f"{self.home}/bin/{name}", f'#!/bin/sh\necho "{name} $*" >>"$HOME/log"\n{more}', 0o755)

    def log(self):
        try:
            with open(self.home + "/log") as f:
                return f.read()
        except OSError:
            return ""

    def sh(self, *cmd):
        return subprocess.run(cmd, env=self.env, capture_output=True, text=True, timeout=20).stdout.strip()

    def start(self):
        self.wm = subprocess.Popen(["i3", "-c", self.home + "/.config/i3/config"], env=self.env,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        path = []

        def up():
            p = self.sh("i3", "--get-socketpath")
            path[:] = [p]
            return p and os.path.exists(p)
        if not until(up, 10):
            raise RuntimeError("i3 did not start")
        self.env["I3SOCK"] = path[0]
        self.i3 = hop.Conn(path[0])
        self.d = display.Display(self.env["DISPLAY"])
        self.op = xkb.init(self.d)

    def group(self, to=None):
        if to is not None:
            xkb.lock_group(self.d, self.op, to)
            self.d.sync()
        return xkb.group(self.d, self.op)

    def press(self, combo):
        """'$mod+Shift+1' -> real key events; False when no key has that symbol."""
        codes = []
        for k in combo.replace("$mod", "Mod1").split("+"):
            k = MODS.get(k, k)
            sym = XK.string_to_keysym(k) or XK.string_to_keysym(k.replace("XF86", "XF86_"))
            code = self.d.keysym_to_keycode(sym) if sym else 0
            if not code:
                return False
            codes.append(code)
        for c in codes:
            xtest.fake_input(self.d, X.KeyPress, c)
        for c in reversed(codes):
            xtest.fake_input(self.d, X.KeyRelease, c)
        self.d.sync()
        return True

    def window(self, title, cls="test"):
        s = self.d.screen()
        w = s.root.create_window(0, 0, 300, 200, 0, s.root_depth, background_pixel=0x1e1e2e)
        w.set_wm_name(title)
        w.set_wm_class(cls, cls)
        w.map()
        self.d.sync()
        until(lambda: self.focused() == title)
        return w

    def focused(self):
        alive, now = hop.windows(self.i3.ask(hop.GET_TREE))
        return alive[now]["title"] if now in alive else None

    def expect(self, name, title):
        check(name, until(lambda: self.focused() == title), f"on {self.focused()!r}, not {title!r}")

    def hop_pids(self):
        out = self.sh("pgrep", "-f", "^python3 .*/hop.py daemon").split()
        mine = []
        for p in out:
            try:
                with open(f"/proc/{p}/environ") as f:
                    if f"HOME={self.home}\0" in f.read():
                        mine.append(p)
            except OSError:
                pass
        return mine

    def stop(self):
        self.sh("tmux", "kill-server")
        for p in (self.wm, self.server):
            if p and p.poll() is None:
                p.terminate()
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
        shutil.rmtree(self.home, ignore_errors=True)


def test_keys():
    binds, lines, in_mode = [], [], False
    for ln in config_lines():
        if re.match(r"mode\s", ln):
            in_mode = True
        m = re.match(r"bindsym\s+(\S+)\s+", ln)
        if m and not in_mode:
            lines.append(f"bindsym {m[1]} nop key{len(binds)}")
            binds.append(m[1])
        else:
            lines.append(ln)
        if ln.startswith("}"):
            in_mode = False
    desk = Desk(77, lines)
    try:
        desk.start()
        events = hop.Conn(desk.env["I3SOCK"])
        events.ask(hop.SUBSCRIBE, '["binding"]')
        events.s.settimeout(1.5)
        for group, layout in enumerate(("us", "ua")):
            desk.group(group)
            wrong = []
            for i, combo in enumerate(binds):
                if not desk.press(combo):
                    wrong.append(f"{combo}: no such key")
                    continue
                try:
                    got = events.recv()[1]["binding"]["command"]
                except OSError:
                    got = "nothing"
                    events = hop.Conn(desk.env["I3SOCK"])
                    events.ask(hop.SUBSCRIBE, '["binding"]')
                    events.s.settimeout(1.5)
                if got != f"nop key{i}":
                    wrong.append(f"{combo}: {got}")
            check(f"keys: all {len(binds)} bindings fire in {layout}", not wrong, "; ".join(wrong))
    finally:
        desk.stop()


def test_jumps():
    lines = config_lines() + ["exec_always --no-startup-id ~/.config/i3/scripts/hop.py daemon"]
    lines = [re.sub(r"^(bindsym \S+\s+)exec .*", r"\1nop", ln) for ln in lines]
    desk = Desk(177, lines)
    try:
        for name in ("dunstctl", "notify-send", "i3lock", "rofi"):
            desk.stub(name)
        write(desk.home + "/.config/i3/scripts/term.sh", '#!/bin/sh\necho "term $*" >>"$HOME/log"\n', 0o755)
        desk.start()
        check("jumps: hop starts", until(lambda: desk.hop_pids(), 5))
        time.sleep(0.4)
        desk.window("a:1:x")
        desk.window("b:1:x")
        desk.press("$mod+2")
        until(lambda: desk.focused() is None)
        desk.window("c:1:x")
        desk.window("editor")
        desk.press("$mod+1")
        desk.expect("jumps: (workspace 1)", "b:1:x")
        desk.press("$mod+Escape")
        desk.expect("Alt+Esc: to the window before, on another workspace", "editor")
        desk.press("$mod+Escape")
        desk.expect("Alt+Esc again: return", "b:1:x")
        desk.press("$mod+Escape")
        desk.expect("Alt+Esc: and back", "editor")

        def claude(session, state, since):
            if not desk.sh("tmux", "list-panes", "-t", "=" + session, "-F", "#{pane_id}"):
                desk.sh("tmux", "-f", "/dev/null", "new-session", "-d", "-s", session, "sleep 300")
            pane = desk.sh("tmux", "list-panes", "-t", "=" + session, "-F", "#{pane_id}").splitlines()[0]
            write(f"{desk.home}/.cache/claude-status/{pane[1:]}.json",
                  json.dumps({"session": session, "pane": pane, "state": state, "since": since}))
        claude("a", "done", 1)
        claude("b", "ask", 9)
        claude("c", "ask", 5)
        for title, why in (("c:1:x", "the question waiting longest"), ("b:1:x", "the next question"),
                           ("a:1:x", "then the finished one"), ("c:1:x", "then round again")):
            desk.press("$mod+u")
            desk.expect(f"Alt+U: {why}", title)
        desk.sh("tmux", "kill-session", "-t", "=b")
        claude("hidden", "ask", 0)
        desk.press("$mod+u")
        check("Alt+U: opens a session no window shows", until(lambda: "term tmux attach -t =hidden" in desk.log()), desk.log())
        shutil.rmtree(desk.home + "/.cache/claude-status")
        desk.press("$mod+u")
        check("Alt+U: says when nothing waits", until(lambda: "notify-send" in desk.log()), desk.log())

        desk.group(0)
        desk.press("$mod+grave")
        check("Alt+`: us to ua", until(lambda: desk.group() == 1))
        desk.press("$mod+grave")
        check("Alt+`: ua to us, pressed in ua", until(lambda: desk.group() == 0))
        desk.press("$mod+grave")
        until(lambda: desk.group() == 1)
        desk.sh(desk.home + "/.config/i3/scripts/lock.sh")
        check("lock.sh: locks, in the us layout", until(lambda: desk.group() == 0) and "i3lock --nofork" in desk.log(), desk.log())

        apps = desk.home + "/.local/share/applications"
        os.makedirs(apps)
        launcher, cache = desk.home + "/.config/i3/scripts/launcher.sh", desk.home + "/.cache/rofi-drun-desktop.cache"
        calls = []
        for when in ("none", "fresh", "changed"):
            if when == "fresh":
                write(cache, "")
            if when == "changed":
                os.utime(apps, (time.time() + 5,) * 2)
            desk.sh(launcher)
            calls.append("-drun-reload-desktop-cache" in desk.log().splitlines()[-1])
        check("launcher.sh: rebuilds the cache only when needed", calls == [True, False, True], calls)

        first = desk.hop_pids()
        desk.sh("i3-msg", "restart")
        ok = until(lambda: len(desk.hop_pids()) == 1 and desk.hop_pids() != first, 8)
        check("restart: a new hop replaces the old one", ok, f"{first} -> {desk.hop_pids()}")
        time.sleep(0.5)
        desk.i3 = hop.Conn(desk.env["I3SOCK"])
        before = desk.focused()
        desk.press("$mod+Escape")
        check("Alt+Esc works after a restart", until(lambda: desk.focused() not in (None, before)), desk.focused())
        desk.sh(desk.home + "/.config/i3/scripts/hop.py", "last")
        check("hop.py last, from a script", until(lambda: desk.focused() == before), desk.focused())
        desk.wm.kill()                               # a crash leaves the socket file behind
        check("hop ends when i3 is gone", until(lambda: not desk.hop_pids(), 15))
    finally:
        desk.stop()


def guarded(test):
    try:
        test()
    except Exception as e:
        check(test.__name__, False, repr(e))


if __name__ == "__main__":
    threads = [threading.Thread(target=guarded, args=(t,)) for t in (test_keys, test_jumps)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    print("i3 keys: all ok" if not failed else f"i3 keys: {len(failed)} failed")
    sys.exit(bool(failed))
