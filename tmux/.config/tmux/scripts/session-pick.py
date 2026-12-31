#!/usr/bin/env python3
"""Session picker (prefix s): what each tmux session is about, by area, last used first.

  session-pick.py open CLIENT SESSION   the picker, in a large popup
  session-pick.py seen                  remember when sessions were last used (tmux hooks)

Like tmux's choose-tree: the list on top, the selected session's screen below.
The one you came from is selected, so prefix s Enter jumps back and forth.
Typing filters by folder, name and topic.
  Tab by area / by time · Ctrl+X close a session · Ctrl+P hide the lower part

Sessions are in blocks, one per area (~/work/client: the folder projects are in,
at most two levels deep), each with its own colour; the area used last is on
top. Nothing to configure; ~/.local/state/tmux-area-colours.json remembers the
colours (edit or delete it to change them).

The topic is Claude's conversation title (the pane title), else the program
running. A session belongs to the folder it was started in; if that is just ~,
to the folder most of its panes are in. Marks: ● in a terminal now, ✓ Claude
finished, ⚠ Claude waits for an answer (from the hooks' ~/.cache/claude-status).
tmux forgets the times on a reboot, so they are kept in
~/.local/state/tmux-sessions-seen.json. Needs a recent fzf (--gutter, --ghost).
"""
import collections
import fcntl
import glob
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unicodedata

HOME = os.path.expanduser("~")
STATE = os.environ.get("XDG_STATE_HOME") or os.path.join(HOME, ".local/state")
SEEN = os.path.join(STATE, "tmux-sessions-seen.json")
COLOURS = os.path.join(STATE, "tmux-area-colours.json")
NOTES = os.path.join(STATE, "where-was-i")
CLAUDE_DIR = os.path.join(HOME, ".cache/claude-status")
HIDDEN = {"pom", "scratch", "music", "_boot"}   # popup-toggle.sh's tools, sessions.py
SHELLS = {"bash", "sh", "zsh", "fish"}
KEEP_DAYS = 120
BURST = 5
ME = f"python3 {shlex.quote(os.path.realpath(__file__))}"

BOLD, OFF = "\033[1m", "\033[0m"
GREEN, RED = "\033[38;2;166;227;161m", "\033[38;2;243;139;168m"


def tmux(*args):
    return subprocess.run(["tmux", *args], capture_output=True, text=True, errors="replace").stdout


def rows(cmd, *fields):
    """tmux list-…, one list of fields per line. The separator is spelled out:
    tmux 3.2 prints control characters in formats as octal."""
    out = tmux(*cmd, "-F", "<|>".join("#{%s}" % f for f in fields))
    return [r for r in (line.split("<|>") for line in out.splitlines()) if len(r) == len(fields)]


def num(s):
    return int(s) if s.isdigit() else 0


# ── When was each session last used ───────────────────────────────────────────

def load_seen():
    try:
        with open(SEEN) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def no_bursts(times):
    """Drop times shared by BURST sessions or more: resurrect's restore
    (prefix C-r) walks through all of them in a second, nobody used them."""
    ts = [t for t in times.values() if t]
    return {s: t for s, t in times.items() if t and sum(abs(t - o) <= 2 for o in ts) < BURST}


def last_used(seen):
    """{session: epoch}. Activity counts only for sessions attached since tmux
    started: restoring them after a reboot is activity as well."""
    found = rows(["list-sessions"], "session_name", "session_attached", "session_last_attached", "session_activity")
    seen = no_bursts(seen)
    live = no_bursts({name: max(num(last), num(act)) for name, _, last, act in found if num(last)})
    return {name: int(time.time()) if num(att) else max(seen.get(name, 0), live.get(name, 0))
            for name, att, _, _ in found}


def save_seen():
    os.makedirs(STATE, exist_ok=True)
    with open(SEEN + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        seen = load_seen()
        new = {**no_bursts(seen), **{s: t for s, t in last_used(seen).items() if t}}
        limit = time.time() - KEEP_DAYS * 86400
        new = {s: t for s, t in new.items() if t > limit}
        tmp = SEEN + ".tmp"
        with open(tmp, "w") as f:
            json.dump(new, f, indent=1)
        os.replace(tmp, SEEN)


# ── The sessions ──────────────────────────────────────────────────────────────

def claude_states(panes, used):
    states = {}
    for path in glob.glob(os.path.join(CLAUDE_DIR, "*.json")):
        try:
            with open(path) as f:
                st = json.load(f)
            name, state, since = st["session"], st["state"], st["since"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if panes.get(st.get("pane")) != name:
            continue                               # that pane is gone
        if state == "ask" or (state == "done" and since >= used.get(name, 0)
                              and states.get(name) != "ask"):
            states[name] = state
    return states


def claude_last(name, path):
    """When Claude last worked in this folder, for sessions with no time of their own."""
    m = re.search(r"_a([2-9])$", name)             # dev.sh -a N: account N
    base = os.path.join(HOME, ".claude" + (f"-{m[1]}" if m else ""), "projects")
    files = glob.glob(os.path.join(base, re.sub(r"[^A-Za-z0-9]", "-", path), "*.jsonl"))
    return int(max(map(os.path.getmtime, files), default=0))


def topic(panes):
    """What the session is about: Claude's conversation title, else the program.
    '' for a bare shell. panes: [(command, title)]"""
    for _, title in panes:
        m = re.match(r"[✳✢✶✻✽·\u2800-\u28ff]\s+(.+)", title)      # ✳ idle, others: working
        if m and m[1] != "Claude Code":
            return m[1].strip()
    return next((cmd for cmd, _ in panes if cmd not in SHELLS), "")


def collect(current):
    used = last_used(load_seen())
    dirs, owner, info = collections.defaultdict(collections.Counter), {}, collections.defaultdict(list)
    for name, pane, path, cmd, title in rows(["list-panes", "-a"], "session_name", "pane_id",
                                             "pane_current_path", "pane_current_command", "pane_title"):
        owner[pane] = name
        info[name].append((cmd, title))
        if path and path != HOME:
            dirs[name][path] += 1
    states = claude_states(owner, used)
    out = []
    for name, att, path in rows(["list-sessions"], "session_name", "session_attached", "session_path"):
        if name in HIDDEN:
            continue
        if path in ("", HOME) and dirs[name]:
            path = dirs[name].most_common(1)[0][0]
        path = path or HOME
        base = os.path.basename(path)
        label = name
        if path != HOME and name.startswith(base + "_"):
            label = name[len(base) + 1:]           # the folder is shown anyway
        about = topic(info[name])
        t = used.get(name, 0)
        if not t and "claude" in name:
            t = claude_last(name, path)
        out.append({"name": name, "label": label, "used": t, "about": about or "shell",
                    "current": name == current,
                    "dir": "~" + path[len(HOME):] if (path + "/").startswith(HOME + "/") else path,
                    "attached": num(att) > 0, "state": states.get(name, "")})
    out.sort(key=lambda s: (not s["current"], -s["used"], s["dir"].lower(), s["name"].lower()))
    return split_areas(out)


# ── Colours (Catppuccin Mocha) ────────────────────────────────────────────────

def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# one per area, in the order they are first seen:
# blue, peach, green, mauve, pink, teal, yellow, red
AREAS = [rgb(h) for h in ("89b4fa", "fab387", "a6e3a1", "cba6f7", "f5c2e7", "94e2d5", "f9e2af", "f38ba8")]
# age: now → an hour → a day → a week → a month and older
AGES = [(60, rgb("a6e3a1")), (3600, rgb("94e2d5")), (86400, rgb("f9e2af")),
        (7 * 86400, rgb("fab387")), (30 * 86400, rgb("6c7086"))]
TEXT, FADED = rgb("cdd6f4"), rgb("7f849c")


def fg(c):
    return "\033[38;2;%d;%d;%dm" % c


def age_colour(s):
    """Fades from one colour in AGES to the next."""
    if s["attached"]:
        return AGES[0][1]
    t = time.time() - s["used"]                    # never used: older than everything
    for (t0, a), (t1, b) in zip(AGES, AGES[1:]):
        if t < t1:
            x = max(0, (t - t0) / (t1 - t0))
            return tuple(round(i + (j - i) * x) for i, j in zip(a, b))
    return AGES[-1][1]


# ── The list ──────────────────────────────────────────────────────────────────

def width(text):
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def fit(text, room, left=False):
    """Pad to room columns, or cut: a path from the left, its end says more."""
    if width(text) > room:
        while text and width(text) > room - 1:
            text = text[1:] if left else text[:-1]
        text = "…" + text if left else text + "…"
    return text + " " * (room - width(text))


def age(s):
    if s["current"]:
        return "here"
    if s["attached"]:
        return "now"
    if not s["used"]:
        return "–"
    t = max(0, int(time.time()) - s["used"])
    if t < 3600:
        return f"{t // 60} min"
    return f"{t // 3600} h" if t < 172800 else f"{t // 86400} d"


def mark(s):
    if s["state"] == "ask":
        return f"{RED}⚠{OFF}"
    if s["state"] == "done" and not s["attached"]:
        return f"{GREEN}✓{OFF}"
    return f"{fg(TEXT)}●{OFF}" if s["attached"] else " "


def split_areas(sessions):
    """Give every session its area and its project (the path inside the area).
    The area is the folder the project is in, at most two levels deep:
    ~/work/client/app/src → ~/work/client + app/src, ~/Documents/notes → ~/Documents + notes.
    A folder with other sessions' folders inside is an area itself."""
    folders = {s["dir"] for s in sessions}
    for s in sessions:
        d = s["dir"]
        parts = d.split("/")
        top = "/".join(parts[:3])
        if d in ("~", "/"):
            s["area"] = d
        elif len(parts) > 3 or any(o.startswith(d + "/") for o in folders):
            s["area"] = top
        else:
            s["area"] = "/".join(parts[:-1]) or "/"
        s["project"] = d[len(s["area"]):].strip("/") or "."
    return sessions


def area_colours(sessions):
    """{area: index in AREAS}. Remembered, so an area keeps its colour; a new
    one gets the colour used least."""
    try:
        with open(COLOURS) as f:
            known = {k: i for k, i in json.load(f).items() if isinstance(i, int)}
    except (OSError, ValueError, AttributeError):
        known = {}
    new = [a for a in dict.fromkeys(s["area"] for s in sessions) if a not in known]
    for a in new:
        taken = [i % len(AREAS) for i in known.values()]
        known[a] = min(range(len(AREAS)), key=lambda i: (taken.count(i), i))
    if new:
        os.makedirs(STATE, exist_ok=True)
        save_state(COLOURS, known)
    return known


def area_name(area, short):
    name = area.rpartition("/")[2] if short and area != "/" else area
    return name if name.endswith("/") else name + "/"


def choose(st, query=""):
    """Sessions to show, in order: by area and project (last used first), or by time."""
    words = query.lower().split()
    shown = [s for s in st["sessions"]
             if all(w in f"{s['dir']}/{s['name']} {s['about']}".lower() for w in words)]
    if st["mode"] == "folders":
        for key in ("dir", "area"):                # sorted by time already, and this keeps the order
            first = {}
            for i, s in enumerate(shown):
                first.setdefault(s[key], i)
            shown.sort(key=lambda s: first[s[key]])
    return shown


def columns(shown, cols):
    """Widths of area, project, topic and name, fitted into cols."""
    short = cols < 80                              # phone: topic and project matter more
    r = max([width(area_name(s["area"], short)) for s in shown], default=0)
    p, a, n = (max([width(s[k]) for s in shown], default=0) for k in ("project", "about", "label"))
    if short:
        n = 0
    room = cols - n - r - 22                       # pointer, bar, gaps, mark, age
    if p + a > room:
        a = min(a, max(room - p, room * 45 // 100))
        p = max(6, min(p, room - a))
    return r, p, a, n


def render(st, query=""):
    shown = choose(st, query)
    cols = num(os.environ.get("FZF_COLUMNS", "")) or shutil.get_terminal_size().columns
    r, p, a, n = columns(shown, cols)
    grouped = st["mode"] == "folders"
    items, area, folder = [], None, None
    for s in shown:
        colour = fg(AREAS[st["colours"].get(s["area"], 0) % len(AREAS)])
        # area and project are written once per block
        head = "" if grouped and s["area"] == area else area_name(s["area"], cols < 80)
        project = "" if grouped and s["dir"] == folder else s["project"]
        area, folder = s["area"], s["dir"]
        name = f"  {fg(FADED)}{fit(s['label'], n)}{OFF}" if n else ""
        about = fg(FADED if s["about"] == "shell" else TEXT) + fit(s["about"], a) + OFF
        items.append(f"{s['name']}\t{colour}▎ {BOLD}{fit(head, r)}{OFF} {fg(TEXT)}{fit(project, p, left=True)}{OFF}  "
                     f"{mark(s)} {about}{name}  {fg(age_colour(s))}{age(s):>6}{OFF}")
    return "".join(i + "\0" for i in items)


def load_state(path):
    with open(path) as f:
        return json.load(f)


def save_state(path, st):
    with open(path, "w") as f:
        json.dump(st, f)


def cmd_list(path, query=""):
    sys.stdout.write(render(load_state(path), query))


def cmd_pos(path, query=""):
    """Select the session you came from; while filtering, the first match."""
    st = load_state(path)
    names = [s["name"] for s in choose(st, query)]
    print(f"pos({names.index(st['previous']) + 1 if not query.strip() and st['previous'] in names else 1})")


def cmd_mode(path):
    st = load_state(path)
    st["mode"] = "recent" if st["mode"] == "folders" else "folders"
    save_state(path, st)


def cmd_close(path, name):
    name = name.strip()
    st = load_state(path)
    if not name:
        return
    if name == st["current"]:
        input(f"\n  You are in {name}: close it with Ctrl+a Ctrl+q. Enter goes back ")
        return
    cmds = [c for _, c in rows(["list-panes", "-s", "-t", f"={name}"], "pane_id", "pane_current_command")
            if c not in SHELLS]
    running = f" (running: {', '.join(sorted(set(cmds)))})" if cmds else ""
    if input(f"\n  Close session {name}{running}? [y/N] ").strip().lower() == "y":
        tmux("kill-session", "-t", f"={name}")
        st["sessions"] = collect(st["current"])
        st["colours"] = area_colours(st["sessions"])
        save_state(path, st)


def cmd_label(path, name):
    s = next((s for s in load_state(path)["sessions"] if s["name"] == name.strip()), None)
    if s:
        print(f" {s['name']} · {s['about']} ")


def cmd_preview(name):
    name = name.strip()
    if not name:
        return
    height = num(os.environ.get("FZF_PREVIEW_LINES", "")) or 30
    try:
        with open(os.path.join(NOTES, name.replace("/", "_"))) as f:
            print(f"📌 {f.read().splitlines()[1]}")
            height -= 1
    except (OSError, IndexError):
        pass
    # the pane that says most: a program (Claude, nvim …) before a plain shell
    panes = rows(["list-panes", "-s", "-t", f"={name}"], "pane_id", "pane_current_command",
                 "window_active", "pane_active")
    panes.sort(key=lambda p: (p[1] in SHELLS, p[2] != "1", p[3] != "1"))
    if panes:
        text = tmux("capture-pane", "-ep", "-t", panes[0][0]).splitlines()
        while text and not re.sub(r"\x1b\[[0-9;]*m", "", text[-1]).strip():
            text.pop()
        print("\n".join(text[-max(1, height):]) + OFF, end="")


def cmd_open(client, current):
    """From the key binding: a centred popup over most of the window."""
    w, h, previous = next((r[1:] for r in rows(["list-clients"], "client_name", "client_width", "client_height",
                                               "client_last_session") if r[0] == client), ("80", "24", ""))
    sessions = collect(current)
    if previous not in [s["name"] for s in sessions] or previous == current:
        previous = next((s["name"] for s in sessions if not s["current"]), current)
    signal.signal(signal.SIGHUP, lambda *_: sys.exit(1))   # tmux is gone: still tidy up
    fd, path = tempfile.mkstemp(prefix="session-pick-")
    os.close(fd)
    try:
        save_state(path, {"mode": "folders", "client": client, "current": current,
                          "previous": previous, "sessions": sessions,
                          "colours": area_colours(sessions)})
        w, h = num(w), num(h) - 1                  # the status bar stays free
        if w >= 100:                               # a phone needs all of it
            w, h = w * 95 // 100, h * 95 // 100
        tmux("display-popup", "-c", client, "-E", "-w", str(w), "-h", str(h),
             f"{ME} pick {shlex.quote(path)}")
    finally:
        os.unlink(path)


def cmd_pick(path):
    """Inside the popup."""
    st = load_state(path)
    f = shlex.quote(path)
    reload = f"reload-sync({ME} list {f} {{q}})"
    # the list gets the lines it needs, up to 60 %; the session's screen the rest
    lines = shutil.get_terminal_size().lines
    view = max(lines - len(st["sessions"]) - 4, lines * 2 // 5)     # 4: query line, blank line, frame
    try:
        r = subprocess.run([
            "fzf", "--read0", "--ansi", "--disabled", "--sync", "--delimiter=\t", "--with-nth=2..",
            "--height=100%", "--layout=reverse", "--info=hidden", "--prompt=▸ ", "--pointer=▌", "--gutter= ",
            "--no-scrollbar", "--border=none", "--no-separator", "--no-header", "--footer= ", "--footer-border=none", "--ellipsis=",
            "--ghost=type to filter · Enter switch · Tab by area / by time · ^X close · ^P hide the view",
            "--color=bg+:#313244,fg+:#cdd6f4,pointer:#f5c2e7,ghost:#7f849c,prompt:#cba6f7,"
            "preview-border:#585b70,preview-label:#cba6f7:bold",
            f"--preview={ME} preview {{1}}", f"--preview-window=down,{view},border-rounded,nowrap,noinfo",
            "--preview-label-pos=3",
            f"--bind=focus:transform-preview-label({ME} label {f} {{1}})",
            f"--bind=load:transform({ME} pos {f} {{q}})",
            f"--bind=change:{reload}",
            f"--bind=tab:execute-silent({ME} mode {f})+{reload}",
            f"--bind=ctrl-x:execute({ME} close {f} {{1}})+{reload}",
            "--bind=ctrl-p:toggle-preview",
        ], input=render(st), stdout=subprocess.PIPE, text=True)
    except FileNotFoundError:
        input("fzf is not installed. Enter closes ")
        return
    name = r.stdout.split("\t")[0]
    if r.returncode == 0 and name:
        tmux("switch-client", "-c", st["client"], "-t", f"={name}")
    elif r.returncode == 2:
        input("fzf failed (too old? install.sh --deps). Enter closes ")


COMMANDS = {"open": cmd_open, "pick": cmd_pick, "seen": save_seen, "list": cmd_list, "pos": cmd_pos,
            "mode": cmd_mode, "close": cmd_close, "label": cmd_label, "preview": cmd_preview}


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    try:
        COMMANDS[sys.argv[1]](*sys.argv[2:])
    except (KeyboardInterrupt, EOFError):
        pass
