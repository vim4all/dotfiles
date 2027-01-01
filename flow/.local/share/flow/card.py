"""The card: fills the screen and takes only 1-4, or a click (part of flow).

An ordinary window, no keyboard grab, so i3lock can still lock over it. The i3 config
does the rest: full screen on every monitor (for_window) and, while the card is up, a
mode in which no other i3 key works.
"""
import os
import signal
import subprocess
import threading

os.environ["NO_AT_BRIDGE"] = "1"                 # no accessibility bus: slow to fail on VNC
import gi                                        # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

CLASS = "flow-card"                              # in the i3 config too
ELSE = 4                                         # "something else", always on this key
GRACE = 700                                      # ms: a key meant for the window before
KEYS = {f"{pad}{n}": n for n in range(1, ELSE + 1) for pad in ("", "KP_")}
FULL = Gdk.WindowState.FULLSCREEN
HELD = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.MOD4_MASK
WIDTH = 880
TALL = 760                                       # px: below this no room for the day's list
CSS = """
window { background: #1e1e2e; }
label { font-family: "JetBrainsMono Nerd Font", "JetBrains Mono", monospace; font-size: 15px; color: #cdd6f4; }
.head { font-size: 27px; font-weight: bold; color: #cba6f7; }
.row { background: #181825; border: 2px solid #313244; border-radius: 12px; padding: 14px 20px; }
.row:hover { border-color: #cba6f7; }
.number { font-size: 25px; font-weight: bold; color: #cba6f7; }
.title { font-size: 18px; font-weight: bold; }
.next { color: #bac2de; }
.dim { color: #7f849c; }
.day { color: #7f849c; font-weight: bold; }
.waits { color: #f9e2af; }
.asks { color: #fab387; }
.busy { color: #89b4fa; }
"""


def label(text, *classes, lines=1, **props):
    """Plain text only: titles come from elsewhere, so no markup is read from them."""
    w = Gtk.Label(label=text, xalign=0, **props)
    w.set_ellipsize(Pango.EllipsizeMode.END)
    if lines > 1:
        w.set_line_wrap(True)
        w.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        w.set_lines(lines)
    for c in classes:
        w.get_style_context().add_class(c)
    return w


class Card(Gtk.Window):
    def __init__(self, content, stale, prepare, area):
        super().__init__(title="flow")
        self.content, self.stale, self.prepare, self.area = content, stale, prepare, area
        self.choice, self.shown, self.ready, self.at = None, None, False, area()
        self.set_wmclass(CLASS, CLASS)
        self.fullscreen()                        # the i3 rule makes it all monitors
        self.place = Gtk.Fixed()
        self.add(self.place)
        self.frame = Gtk.Box()                   # as large as the monitor you look at
        self.frame.set_size_request(self.at["width"], self.at["height"])
        self.place.put(self.frame, 0, 0)
        self.connect("key-press-event", self.on_key)
        self.connect("delete-event", lambda *_: True)
        self.connect("configure-event", self.on_move)
        self.connect("window-state-event", self.on_state)
        self.connect("focus-out-event", lambda *_: GLib.timeout_add(300, self.refocus) and False)
        self.connect("map-event", lambda *_: GLib.timeout_add(GRACE, self.on_ready) and False)
        GLib.timeout_add_seconds(30, self.refresh)
        GLib.timeout_add_seconds(2, self.check)
        for sig in (signal.SIGTERM, signal.SIGINT):
            GLib.unix_signal_add(GLib.PRIORITY_HIGH, sig, Gtk.main_quit)
        self.refresh()
        self.show_all()

    # ── What it shows ──

    def refresh(self):
        new = self.content()
        if new != self.shown and self.choice is None:
            self.shown = new
            self.fill(self.card(new))
        return True

    def fill(self, widget):
        for old in self.frame.get_children():
            self.frame.remove(old)
        widget.set_halign(Gtk.Align.CENTER)
        widget.set_valign(Gtk.Align.CENTER)
        self.frame.pack_start(widget, True, True, 0)
        self.frame.show_all()

    def card(self, c):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_size_request(min(WIDTH, self.at["width"] - 40), -1)
        box.add(label(c["head"], "head", lines=2))
        box.add(label(c["sub"], "dim", lines=2, margin_bottom=10))
        for n, row in enumerate(c["rows"], 1):
            box.add(self.row(n, **row))
        box.add(self.row(ELSE, "Something else", note="a free half hour"))
        if c["today"] and self.at["height"] >= TALL:
            box.add(label(c["day"], "day", margin_top=12))
            grid = Gtk.Grid(column_spacing=16, row_spacing=2)
            for i, (when, what) in enumerate(c["today"]):
                grid.attach(label(when, "dim"), 0, i, 1, 1)
                grid.attach(label(what, "dim", max_width_chars=70), 1, i, 1, 1)
            box.add(grid)
        box.add(label("Press a number, or click. Nothing else works until you do.", "dim", margin_top=10))
        return box

    def row(self, n, title, folder="", next="", note="", tone="dim"):
        grid = Gtk.Grid(column_spacing=18, row_spacing=4)
        grid.attach(label(str(n), "number", valign=Gtk.Align.CENTER), 0, 0, 1, 2 if next else 1)
        line = Gtk.Align.BASELINE
        name = Gtk.Box(spacing=12, hexpand=True, valign=line)
        name.pack_start(label(title, "title", valign=line), False, True, 0)
        name.pack_start(label(folder, "dim", valign=line), False, True, 0)
        grid.attach(name, 1, 0, 1, 1)
        grid.attach(label(note, tone, valign=line), 2, 0, 1, 1)
        if next:
            grid.attach(label(next, "next", lines=2, hexpand=True, max_width_chars=60), 1, 1, 2, 1)
        box = Gtk.Box()
        box.get_style_context().add_class("row")
        box.add(grid)
        takes = Gtk.EventBox()                   # a box has no clicks of its own
        takes.add(box)
        takes.connect("button-press-event", lambda *_: self.choose(n))
        takes.connect("enter-notify-event", lambda *_: box.set_state_flags(Gtk.StateFlags.PRELIGHT, False))
        takes.connect("leave-notify-event", lambda *_: box.unset_state_flags(Gtk.StateFlags.PRELIGHT))
        return takes

    # ── What it takes ──

    def on_key(self, _, ev):
        n = KEYS.get(Gdk.keyval_name(ev.keyval))
        if n and not ev.state & HELD:
            self.choose(n)
        return True                              # every other key ends here

    def choose(self, n):
        if self.ready and self.choice is None and (n == ELSE or n <= len(self.shown["rows"])):
            self.choice = n
            if n != ELSE:
                self.fill(label(f"Opening {self.shown['rows'][n - 1]['title']} …", "head"))
            threading.Thread(target=self.leave, daemon=True).start()
        return True

    def leave(self):                             # not in the window's thread: may take a while
        try:
            self.prepare(self.choice)
        finally:
            GLib.idle_add(Gtk.main_quit)

    # ── Staying in front ──

    def on_ready(self):
        self.ready = True

    def on_move(self, *_):
        """Also when the screen gets another size: VNC takes that of who connects."""
        at = self.area()
        if at != self.at:
            self.at = at
            self.frame.set_size_request(at["width"], at["height"])
            if self.choice is None:
                self.fill(self.card(self.shown))
        _, x, y = self.get_window().get_origin()
        self.place.move(self.frame, at["x"] - x, at["y"] - y)

    def on_state(self, _, ev):
        """No longer full screen: i3lock, once unlocked, gives the focus back to the window
        from before it locked, and i3 then puts the card among the tiles."""
        if ev.changed_mask & FULL and not ev.new_window_state & FULL:
            self.front()

    def refocus(self):
        if not self.is_active():
            self.front()

    def front(self):
        if self.choice is None:
            subprocess.run(["i3-msg", "-q", f'[class="^{CLASS}$"] fullscreen enable global, focus'], timeout=5)

    def check(self):
        if self.choice is None and self.stale():
            Gtk.main_quit()
        elif not self.get_window().get_state() & FULL:
            self.front()
        return True


def ask(content, stale, prepare, area):
    """Show CONTENT() until a number is chosen, run PREPARE(number), return the number.
    None when STALE(): a card on another screen was answered. AREA(): the monitor to use."""
    GLib.set_prgname(CLASS)
    Gdk.set_program_class(CLASS)
    css = Gtk.CssProvider()
    css.load_from_data(CSS.encode())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    card = Card(content, stale, prepare, area)
    Gtk.main()
    card.hide()
    Gdk.Display.get_default().sync()
    return card.choice
