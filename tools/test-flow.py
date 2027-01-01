#!/usr/bin/env python3
"""flow's card and the day's page, tried for real in throwaway headless X servers.

    tools/test-flow.py [PART...]   about 20 s; needs i3, Xtigervnc, tmux, python3-xlib, python3-gi

  text    what is read from Claude Code's files, the page made of it, and who stays quiet
  back    the card after a while away: no key passes it, 1-3 go to the session, 4 is free
  drift   the card when what you chose waits; not in a call or over a full screen
  flips   the card after 12 focus moves in a row, switched off, asked for; full screen
  boot    the computer was off: the card comes once the terminals are back
  safe    a card that crashes, i3 restarts, a menu that is open when the screen locks

Pretend sessions in a temporary HOME, with a tmux server of their own. A minute lasts
0.05 s (FLOW_MINUTE), so 20 minutes away are one second.
"""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import signal
import site
import subprocess
import sys
import tempfile
import threading
import time

from Xlib import X
from Xlib.ext import xtest
from Xlib.protocol import event

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.dont_write_bytecode = True
FLOW = os.path.join(ROOT, "flow/.local/bin/flow")
MINUTE = .05


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, os.path.join(ROOT, path))     # flow has no .py
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


i3test = load("i3test", "tools/test-i3.py")
check, until, write, hop = i3test.check, i3test.until, i3test.write, i3test.hop
IDS = {n: f"{i}{i}{i}{i}0000-0000-4000-8000-000000000000" for i, n in enumerate(("alpha", "beta", "gamma", "shut"), 1)}


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat().replace("+00:00", "Z")


class Home:
    """Claude Code's files, as it writes them."""

    def __init__(self, home):
        self.home, self.now = home, time.time()

    def asked(self, name, *when, text="please look at the {} thing again", account=""):
        """Questions, each WHEN minutes (real ones) ago."""
        path = f"{self.home}/.claude{account}/history.jsonl"
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a") as f:
            for m in when:
                f.write(json.dumps({"display": text.format(name), "timestamp": int((self.now - m * 60) * 1000),
                                    "project": f"{self.home}/{name}", "sessionId": IDS[name]}) + "\n")

    def transcript(self, name, *entries):
        """Entries: (minutes ago, type or subtype, text)"""
        folder = f"{self.home}/.claude/projects/" + "".join(c if c.isalnum() else "-" for c in f"{self.home}/{name}")
        os.makedirs(folder, exist_ok=True)
        with open(f"{folder}/{IDS[name]}.jsonl", "a") as f:
            for ago, kind, text in entries:
                e = {"timestamp": iso(self.now - ago * 60)}
                if kind == "ai-title":
                    e = {"type": kind, "aiTitle": text}
                elif kind == "assistant":
                    e.update(type=kind, message={"stop_reason": "end_turn", "content": [{"type": "text", "text": text}]})
                else:
                    e.update(type="system", subtype=kind, content=text)
                f.write(json.dumps(e, separators=(",", ":")) + "\n")


def test_text():
    with tempfile.TemporaryDirectory(prefix="test-flow-") as tmp:
        os.environ.update(HOME=tmp)
        r = load("recall", "flow/.local/share/flow/threads.py")
        for recap, want in (
                ("Goal: a thing. Next: you decide whether to merge, https://x.y/pull/2, and when.", "You decide whether to merge, and when"),
                ("It is done. Next is your call on the **name**. (turn off recaps in /config)", "Your call on the name"),
                ("ORCID is next. Please unlock the desk.", "ORCID is next. Please unlock the desk"),
                ("All ready. Waiting on you: the two dates.", "The two dates")):
            check(f"next step of {recap[:34]!r}", r.next_step(recap) == want, r.next_step(recap))
        check("closing question", r.closing("Done.\n\nWant me to **push** it to `main`?") == "Want me to push it to main?")
        check("no closing question", r.closing("Want me to push it?\n\nDone.") == "")
        h = Home(tmp)
        h.asked("alpha", 100, 95, 20)
        h.asked("beta", 97, 50, text="yes")
        h.asked("gamma", 200, account="-2")
        h.transcript("alpha", (99, "turn_duration", ""), (90, "turn_duration", ""), (88, "away_summary", "Next: old step."),
                     (19, "assistant", "Done. Shall I go on?"), (19, "turn_duration", ""), (0, "ai-title", "Alpha title"))
        h.transcript("beta", (49, "turn_duration", ""), (45, "away_summary", "Goal: b. Next: send the letter."))
        index = tmp + "/index.json"
        for look in ("first", "second"):
            ths = r.load(index, h.now)
            got = {t["folder"]: (t["title"], t["next"], t["account"]) for t in ths}
            want = {"alpha": ("Alpha title", "Done. Shall I go on?", 1), "beta": ("beta", "Send the letter", 1),
                    "gamma": ("gamma", "You asked: Please look at the gamma thing again", 2)}
            check(f"sessions, {look} look", got == want, got)
        h.transcript("alpha", (5, "away_summary", "Next: the new step."))
        ths = r.load(index, h.now)
        check("only what's new is read", ths[0]["next"] == "The new step" and len(ths[0]["ends"]) == 3, ths[0])
        check("answers that waited", r.waits(ths, h.now - 86400, h.now) == (1, 2), r.waits(ths, h.now - 86400, h.now))
        page = subprocess.run([FLOW], capture_output=True, text=True).stdout
        check("the page", "  Alpha title\n" in page and "- **Alpha title** (alpha): The new step\n" in page, page)
        runs = [(round((h.now - a) / 60), round((h.now - b) / 60), t["folder"]) for a, b, t in r.stretches(ths, h.now - 86400, h.now)]
        check("stretches", runs == [(200, 200, "gamma"), (100, 90, "alpha"), (97, 97, "beta"), (50, 49, "beta"), (20, 19, "alpha")], runs)


        flow, day = load("flow", FLOW), dt.date
        days = {day(2027, 1, d).isoformat(): {"answers": [late, 10]} for d, late in enumerate([1] * 14, 4)}
        for what, started, base, want in (
                ("after two weeks", day(2027, 1, 1), 42, "it helped"), ("after one: too early", day(2027, 1, 8), 42, None),
                ("a small change", day(2027, 1, 1), 17, "no real change")):
            exp = {"id": "card", "baseline": base, "started": started.isoformat()}
            got = flow.verdict(exp, days, day(2027, 1, 11), day(2027, 1, 17))
            check(f"verdict, {what}", want in got if want and got else got is want, got)
        offered = [t["folder"] for t in flow.offer(ths, ths[2])]
        check("the card: what you chose, what you asked last, the rest", offered == ["gamma", "alpha", "beta"], offered)
        quiet(tmp)


def quiet(home):
    """Something is chosen: which Claude may still send a popup, and what the bar shows."""
    hook, bar = load("hook", "claude/.claude/hooks/notify.py"), load("bar", "i3/.config/i3/scripts/i3status-bt.py")
    bar._live_panes, bar._focused_title = (lambda: {"%1", "%2", "%3"}), (lambda: "")
    for pane, name, state in ((1, "alpha", "done"), (2, "beta", "ask"), (3, "gamma", "done")):
        write(f"{home}/.cache/claude-status/{pane}.json",
              json.dumps({"session": name + "_claude", "pane": f"%{pane}", "state": state, "since": pane}))

    def now(focus, age=0):
        write(home + "/.local/state/flow/card.json", json.dumps({"at": time.time() - age, "focus": focus}))
        held = []
        for pane, sid in (("%1", IDS["alpha"]), ("%2", IDS["beta"]), ("%9", IDS["alpha"])):
            os.environ["TMUX_PANE"] = pane
            held.append(hook.held_back({"session_id": sid}))
        b = bar.claude_block()
        return held, b["full_text"][2:], bool(b.get("urgent"))
    alpha, shut = ({"id": IDS[n], "pane": p, "session": n + "_claude"} for n, p in (("alpha", "%1"), ("shut", None)))
    for what, got, want in (
            ("nothing chosen: all may", now(None), ([False, False, False], "⚠ beta  ✓ alpha  ✓ gamma", True)),
            ("one is chosen: only that one", now(alpha), ([False, True, False], "✓ alpha  +2", False)),
            ("chosen, and nothing new in it", now(shut), ([True, True, True], "+3", False)),
            ("after half a day: all again", now(alpha, 50000)[0], [False, False, False])):
        check(f"popups and bar, {what}", got == want, got)
    os.environ.pop("TMUX_PANE")


class Screen(i3test.Desk):
    """A desk with three Claudes in tmux, one that was closed, and flow's recorder."""

    def __init__(self, number, off=0, **conf):
        lines = i3test.config_lines() + [f"exec_always --no-startup-id {FLOW} watch"]
        super().__init__(number, lines)
        # python-xlib from pip, if there: Ubuntu 22.04's own doesn't know the idle time
        self.env.update(FLOW_MINUTE=str(MINUTE), PYTHONUSERBASE=site.getuserbase())
        for name in ("dunstctl", "notify-send", "dunstify", "i3lock"):
            self.stub(name)
        self.stub("pactl", 'cat "$HOME/mic" 2>/dev/null')
        write(self.home + "/.config/i3/scripts/term.sh", '#!/bin/sh\necho "term $*" >>"$HOME/log"\n', 0o755)
        write(self.home + "/.local/state/flow/settings.json", json.dumps(conf))
        if off:                                               # minutes (real ones) since the last sign of you
            write(self.home + "/.local/state/flow/events.log", f"{int(time.time() - off * 60)} :0 firefox\n")
        self.claude = Home(self.home)
        for i, name in enumerate(("alpha", "beta", "gamma")):
            self.claude.asked(name, 10 + i)
            self.claude.transcript(name, (1, "away_summary", f"Next: do {name}."), (0, "ai-title", f"{name.title()} work"))
            self.sh("tmux", "-f", "/dev/null", "new-session", "-d", "-s", f"{name}_claude", "sleep 300")
            self.status(name, "idle")
        self.claude.asked("shut", 9)
        os.makedirs(self.home + "/shut")
        self.start()
        for name in ("gamma", "beta", "alpha"):
            self.last = self.window(f"{name}_claude:1:x", "kitty")
        self.recorder = lambda: self.mine("flow watch")

    def mine(self, what):
        out = []
        for p in self.sh("pgrep", "-f", what).split():
            try:
                with open(f"/proc/{p}/environ") as f:
                    if f"HOME={self.home}\0" in f.read() and p != str(os.getpid()):
                        out.append(p)
            except OSError:
                pass
        return out

    def status(self, name, status, since=None):
        pane, pid = self.sh("tmux", "list-panes", "-t", f"={name}_claude", "-F", "#{pane_id} #{pane_pid}").split()
        with open(f"/proc/{pid}/stat") as f:
            born = f.read().rsplit(")", 1)[1].split()[19]
        write(f"{self.home}/.claude/sessions/{pid}.json", json.dumps({
            "pid": int(pid), "procStart": born, "sessionId": IDS[name], "status": status, "nameSource": "derived",
            "tmux": f"{name}_claude:@0.{pane}", "statusUpdatedAt": (since or time.time()) * 1000}))

    def state(self):
        try:
            with open(self.home + "/.local/state/flow/card.json") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def card(self):
        """The card is up, in front, and takes keys."""
        alive, now = hop.windows(self.i3.ask(hop.GET_TREE))
        return now in alive and alive[now]["title"] == "flow"

    def mode(self):
        return json.loads(self.sh("i3-msg", "-t", "get_binding_state"))["name"]

    def comes(self, secs=8):
        return until(self.card, secs) and time.sleep(.9) is None     # its first 0.7 s take no key

    def answer(self, key):
        self.press(key)
        return until(lambda: not self.card() and self.mode() == "default", 6)

    def click(self, x, y):
        xtest.fake_input(self.d, X.MotionNotify, x=x, y=y)
        for kind in (X.ButtonPress, X.ButtonRelease):
            xtest.fake_input(self.d, kind, 1)
        self.d.sync()

    def full(self):
        """Titles of the windows in full screen."""
        todo, out = [json.loads(self.sh("i3-msg", "-t", "get_tree"))], []
        while todo:
            n = todo.pop()
            todo += n["nodes"] + n["floating_nodes"]
            if n.get("window") and n["fullscreen_mode"]:
                out.append(n["name"])
        return out

    def unlock(self):
        """What i3lock does once unlocked: the window from before gets the focus back."""
        ask = event.ClientMessage(window=self.last, client_type=self.d.intern_atom("_NET_ACTIVE_WINDOW"),
                                  data=(32, [2, 0, 0, 0, 0]))
        self.d.screen().root.send_event(ask, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
        self.d.sync()
        time.sleep(.5)

    def awake(self, secs):
        """Somebody is there: a key that does nothing, all the time."""
        end = time.time() + secs
        while time.time() < end:
            self.press("Shift")
            time.sleep(.1)


KEYS = ["Escape", "Return", "space", "Tab", "q", "x", "0", "5", "F11", "Ctrl+c", "Ctrl+d", "Ctrl+w", "Ctrl+q", "Ctrl+2",
        "Mod4+2", "Mod1+F4", "Ctrl+Shift+w", *(f"$mod+{k}" for k in (
            "1", "2", "4", "Left", "Right", "Tab", "Escape", "u", "d", "p", "f", "r", "Return", "slash", "Shift+q", "Shift+2",
            "Shift+Escape", "Shift+e", "Shift+c"))]


def test_back():
    desk = Screen(377, card=20)
    try:
        check("back: the card comes after 20 minutes away", desk.comes(), desk.sh("xwininfo", "-root", "-tree"))
        desk.unlock()
        check("back: unlocking the screen leaves it in full screen", desk.card() and desk.full() == ["flow"], desk.full())
        passed = []
        for group in (0, 1):
            desk.group(group)
            for k in KEYS:
                desk.press(k)
                time.sleep(.03)
                if not desk.card() or desk.state():
                    passed.append(k)
                    break
        check(f"back: none of {len(KEYS)} keys passes it, in us and ua", not passed, passed)
        desk.press("2")                                       # in ua: the one you were on is 1, and closed
        desk.expect("back: 2 goes to the session that waits", "alpha_claude:1:x")
        check("back: i3's keys work again", until(lambda: desk.mode() == "default"), desk.mode())
        f = desk.state().get("focus") or {}
        check("back: it is chosen", f.get("session") == "alpha_claude" and f.get("pane", "").startswith("%"), f)
        time.sleep(25 * MINUTE)
        check("back: not again within 30 minutes", not desk.card())
        check("back: but after that", desk.comes())
        desk.group(0)
        check("back: 4 is free", desk.answer("4") and desk.state()["focus"] is None, desk.state())
        check("back: no session was opened for it", "term" not in desk.log(), desk.log())
        desk.comes()
        desk.answer("1")
        want = f"-a 1 {desk.home}/shut -- --resume {IDS['shut']}"
        check("back: a closed session is continued", until(lambda: want in desk.log()), desk.log())
        desk.comes()
        desk.sh("xrandr", "-s", "800x600")                    # VNC: somebody connects with a smaller window
        time.sleep(.5)
        for y in (300, 320):                                  # one of the two is not between two rows
            desk.click(30, y)
        check("back: the card follows the size of the screen, and takes a click", until(lambda: not desk.card()))
    finally:
        desk.stop()


def test_drift():
    desk = Screen(477, card=20)
    try:
        desk.comes()
        desk.answer("2")
        desk.expect("drift: (at what was chosen)", "alpha_claude:1:x")
        desk.awake(35 * MINUTE)
        check("drift: no card while you are there", not desk.card())
        desk.press("$mod+Left")
        desk.expect("drift: (elsewhere)", "beta_claude:1:x")
        write(desk.home + "/mic", "12 protocol-native.c\n")
        desk.awake(40 * MINUTE)
        check("drift: none during a call", not desk.card())
        desk.status("alpha", "busy")                          # before the call ends: then it would be due
        os.remove(desk.home + "/mic")
        desk.awake(40 * MINUTE)
        check("drift: none while its Claude works", not desk.card())
        desk.status("alpha", "waiting")                       # asks for a permission
        film = desk.window("a film", "player")      # mpv would go to workspace 6
        desk.press("$mod+f")
        desk.awake(40 * MINUTE)
        check("drift: none over a full-screen video", not desk.card())
        film.destroy()
        end = time.time() + 6
        while time.time() < end and not desk.card():
            desk.press("Shift")
            time.sleep(.05)                                   # a pause, at this speed
        check("drift: then it comes", desk.comes(1), desk.state())
        desk.press("1")
        desk.expect("drift: 1 goes back to what was chosen", "alpha_claude:1:x")
    finally:
        desk.stop()


def test_flips():
    desk = Screen(777, card=20)
    try:
        desk.comes()
        desk.answer("4")
        desk.awake(32 * MINUTE)
        for _ in range(12):
            desk.press("$mod+Left")
            time.sleep(.02)
        check("flips: 12 focus moves in a row bring it", desk.comes(), desk.state())
        desk.answer("4")
        desk.sh(FLOW, "set", "card", "off")
        time.sleep(40 * MINUTE)
        check("off: it stays away", not desk.card())

        def typed():
            desk.press("Shift")
            desk.sh(FLOW, "card")
            return desk.comes()
        write(desk.home + "/mic", "12 protocol-native.c\n")
        check("`flow card` shows it all the same, even in a call", typed())
        desk.answer("2")
        desk.expect("full screen: (alpha)", "alpha_claude:1:x")
        desk.press("$mod+f")
        until(desk.full)
        typed()
        desk.answer("4")
        check("full screen: is back after the card", until(lambda: desk.full() == ["alpha_claude:1:x"]), desk.full())
        typed()
        desk.answer("3")
        desk.expect("full screen: does not hide another that was chosen", "beta_claude:1:x")
        check("full screen: (ended for it)", not desk.full(), desk.full())
    finally:
        desk.stop()


def test_boot():
    desk = Screen(977, off=50, card=20)
    try:
        check("boot: no card before the terminals are back", not until(desk.card, 1.5))
        write(desk.env["I3SOCK"] + ".restored", "")
        check("boot: then it comes", desk.comes())
        desk.answer("1")                                      # a closed one, and tmux is up: nothing to wait for
        check("boot: and opens what you were on", until(lambda: "--resume " + IDS["shut"] in desk.log()), desk.log())
    finally:
        desk.stop()


def test_safe():
    desk = Screen(577, card=20)
    try:
        desk.comes()
        pid = desk.mine("flow card back")
        for p in pid:
            os.kill(int(p), signal.SIGKILL)
        check("safe: a card that dies gives the keys back", pid and until(lambda: desk.mode() == "default"), (pid, desk.mode()))
        check("safe: and is not tried again at once", not until(desk.card, 25 * MINUTE))
        check("safe: (it comes again)", desk.comes())
        old = desk.recorder()
        desk.group(1)
        desk.press("$mod+Shift+r")                            # the emergency exit, in ua
        check("safe: Alt+Shift+R takes the card away", until(lambda: not desk.mine("flow card"), 6))
        ok = until(lambda: desk.recorder() and not set(desk.recorder()) & set(old), 6)
        check("safe: and a new recorder takes over", ok, (old, desk.recorder()))
        desk.i3 = hop.Conn(desk.env["I3SOCK"])
        check("safe: with i3's keys", until(lambda: desk.mode() == "default"), desk.mode())
        desk.awake(25 * MINUTE)
        check("safe: which doesn't bring it straight back", not desk.card())

        desk.stub("rofi", 'echo $$ >"$XDG_RUNTIME_DIR/rofi$DISPLAY.pid"; while sleep .2; do :; done')
        menu = subprocess.Popen([desk.home + "/bin/rofi"], env=desk.env)
        until(lambda: os.path.exists(f"{desk.run_dir}/rofi{desk.env['DISPLAY']}.pid"))
        desk.stub("i3lock", '[ "$(grep -c "^i3lock" "$HOME/log")" -gt 1 ]')     # fails once, as with a menu of another program
        desk.sh(desk.home + "/.config/i3/scripts/lock.sh")
        check("lock.sh: closes an open menu", until(lambda: menu.poll() is not None))
        check("lock.sh: tries again when it could not lock", desk.log().count("i3lock --nofork") == 2, desk.log())
    finally:
        desk.stop()


if __name__ == "__main__":
    site.getuserbase()                               # before HOME changes
    if importlib.util.find_spec("gi") is None or importlib.util.find_spec("Xlib.ext.screensaver") is None:
        print("flow: python3-gi or python-xlib 0.30+ missing, skipped (install.sh --deps)")
        sys.exit()
    parts = {"text": test_text, "back": test_back, "drift": test_drift, "flips": test_flips,
             "boot": test_boot, "safe": test_safe}
    wanted = [parts[p] for p in sys.argv[1:] or parts]
    if test_text in wanted:
        test_text()                                  # not beside the others: it changes HOME
    threads = [threading.Thread(target=i3test.guarded, args=(t,)) for t in wanted if t is not test_text]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    print("flow: all ok" if not i3test.failed else f"flow: {len(i3test.failed)} failed")
    sys.exit(bool(i3test.failed))
