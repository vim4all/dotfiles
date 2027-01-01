"""What you were doing, from what Claude Code keeps on this computer (part of flow).

  history.jsonl         every question you asked: when, and in which folder
  sessions/PID.json     the open sessions: tmux pane; busy, waiting for an answer or
                        idle, and since when
  projects/*/ID.jsonl   a session's transcript: its title, the end of each turn, the
                        question Claude closed with, and the recap Claude Code writes
                        by itself while you look away

None of these formats is documented: what is missing or has changed is left out.
"""
import bisect
import contextlib
import datetime as dt
import glob
import json
import os
import re
import time

HOME = os.path.expanduser("~")
PROJECTS = os.path.join(HOME, ".claude/projects")     # one for all accounts (dev.sh links it)
DAYS = 15                    # how far back: the weekly check compares two weeks
RECENT = 4_000_000           # bytes of the question history: far more than DAYS
LONG = 170                   # characters of a next step that fit on the card
BREAK = 1800                 # s: a longer pause starts a new stretch
LATE = 600                   # s: an answer that waited longer for you counts as late
ID = re.compile(r"[0-9a-f-]{36}$")
MARKS = (b'"turn_duration"', b'"away_summary"', b'"ai-title"', b'"custom-title"', b'"end_turn"')
NEXT = re.compile(r"(?:^|(?<=[.!?)])\s+)(?:Next(?: step)?\b(?: is\b|:|,)?|Waiting (?:on|for) you:|"
                  r"(?:Your decision|You decide|Still yours to decide|Remaining):)\s*")


# ── Text ──────────────────────────────────────────────────────────────────────

def plain(text):
    """Without Markdown and links, on one line."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\(?https?://[^\s,)]+\)?", "", text)
    text = re.sub(r"\*\*|`|^[#>\-*]+ ", "", text, flags=re.M)
    return re.sub(r"\s*,(\s*,)+", ",", " ".join(text.split()))


def cut(text, size=LONG):
    """First letter large, no full stop, cut at a word."""
    text = text.strip()
    if len(text) > size:
        text = text[:size].rsplit(" ", 1)[0].rstrip(",;:. ") + "…"
    return text[:1].upper() + text[1:].removesuffix(".")


def last_sentences(text, size=LONG):
    parts = re.split(r"(?<=[.!?])\s+", text)
    out = parts.pop()
    while parts and len(out) + len(parts[-1]) < size:
        out = f"{parts.pop()} {out}"
    return out


def next_step(recap):
    text = plain(re.sub(r"\s*\(turn off recaps in /config\)\s*$", "", recap))
    m = NEXT.search(text)
    return cut(text[m.end():] if m else last_sentences(text))


def closing(message):
    """The question a message ends with, or ""."""
    text = plain(message.strip().split("\n\n")[-1])
    return cut(last_sentences(text)) if text.endswith("?") else ""


def last_question(asked):
    for _, text in reversed(asked):
        text = plain(re.sub(r"\[(?:Pasted text|Image)[^\]]*\]", "", text))
        if len(text) >= 15 and text[0] not in "/<!":   # "yes" and commands say nothing
            return "You asked: " + cut(text, LONG - 11)
    return ""


# ── Claude Code's files ───────────────────────────────────────────────────────

def accounts():
    """[(number, folder)]: account N lives in ~/.claude-N (dev.sh)."""
    found = [(re.search(r"/\.claude-(\d+)$", p), p) for p in glob.glob(HOME + "/.claude-*")]
    return [(1, HOME + "/.claude"), *sorted((int(m[1]), p) for m, p in found if m)]


def objects(path, start, *marks):
    """(end of its line, JSON object) from byte START on; with marks, only from lines
    that hold one. Line by line: a transcript can have hundreds of MB."""
    with open(path, "rb") as f:
        f.seek(start)
        for line in f:
            start += len(line)
            if not line.endswith(b"\n"):               # half-written: next time
                return
            d = None
            if not marks or any(m in line for m in marks):
                with contextlib.suppress(ValueError):
                    d = json.loads(line)
            yield start, d if isinstance(d, dict) else {}


def prompts(since):
    """{session: {"id", "account", "cwd", "asked": [(time, text)]}}"""
    rows = []
    for number, folder in accounts():
        path = folder + "/history.jsonl"
        with contextlib.suppress(OSError):
            for _, d in objects(path, max(0, os.path.getsize(path) - RECENT)):
                with contextlib.suppress(KeyError, TypeError):
                    t = d["timestamp"] / 1000
                    if t >= since and ID.match(d["sessionId"]):
                        rows.append((t, d["sessionId"], number, d["project"], str(d["display"])))
    out = {}
    for t, sid, number, cwd, text in sorted(rows):
        th = out.setdefault(sid, {"id": sid, "asked": []})
        th.update(account=number, cwd=cwd)             # as used last
        th["asked"].append((t, text))
    return out


def running():
    """{session: {"pane", "busy", "asks", "since", "name"}} of each Claude open in tmux."""
    out = {}
    for _, folder in accounts():
        for path in glob.glob(folder + "/sessions/*.json"):
            with contextlib.suppress(OSError, ValueError, KeyError, TypeError, IndexError):
                with open(path) as f:
                    d = json.load(f)
                with open(f"/proc/{d['pid']}/stat") as f:
                    born = f.read().rsplit(")", 1)[1].split()[19]
                pane = re.search(r"\.(%\d+)$", d["tmux"])
                if not pane or born != str(d["procStart"]):     # left behind by a crash
                    continue
                out[d["sessionId"]] = {
                    "pane": pane[1], "busy": d["status"] == "busy",
                    "asks": d["status"] == "waiting", "since": d["statusUpdatedAt"] / 1000,
                    "name": d.get("name") if d.get("nameSource") != "derived" else None}
    return out


def transcript(th):
    path = os.path.join(PROJECTS, re.sub(r"[^A-Za-z0-9]", "-", th["cwd"]), th["id"] + ".jsonl")
    if os.path.exists(path):
        return path
    return next(iter(glob.glob(os.path.join(PROJECTS, "*", th["id"] + ".jsonl"))), None)


def read_on(seen, path):
    """Add to SEEN what the transcript got since the last look."""
    start = seen.get("size", 0)
    if os.path.getsize(path) < start:                  # written anew
        start = 0
    for seen["size"], d in objects(path, start, *MARKS):
        with contextlib.suppress(KeyError, TypeError, ValueError, AttributeError):
            kind = d.get("subtype") or d["type"]
            if kind in ("ai-title", "custom-title"):
                mine = kind == "custom-title"          # /rename: stays over Claude's own
                if mine or not seen.get("renamed"):
                    seen.update(title=d["customTitle" if mine else "aiTitle"], renamed=mine)
                continue
            when = dt.datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp()
            if kind == "turn_duration":
                seen["ends"].append(int(when))
            elif kind == "away_summary":
                seen["recap"] = [when, d["content"]]
            elif kind == "assistant" and not d.get("isSidechain"):
                text = "".join(c["text"] for c in d["message"]["content"] if c["type"] == "text")
                if text.strip():
                    seen["said"] = [when, closing(text)]


def what_next(th, seen):
    """The recap's next step, else Claude's closing question, else your last question."""
    for key, read in (("recap", next_step), ("said", str)):
        when, text = seen.get(key) or (0, "")
        if text and when > th["last"]:                 # else you went on since
            return read(text)
    return last_question(th["asked"])


def load(index, now=None):
    """What you had in hand lately, the last one first. INDEX: file that remembers
    how far each transcript was read, so a look costs only what's new."""
    now = now or time.time()
    found, live = prompts(now - DAYS * 86400), running()
    try:
        with open(index) as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = {}
    new = {}
    for sid, th in found.items():
        seen = new[sid] = old.get(sid) or {"ends": []}
        path = transcript(th)
        if path:
            with contextlib.suppress(OSError):
                read_on(seen, path)
        seen["ends"] = sorted({e for e in seen["ends"] if e > now - DAYS * 86400})
        th.update(last=th["asked"][-1][0], ends=seen["ends"], live=live.get(sid))
        th["folder"] = os.path.basename(th["cwd"].rstrip("/")) or th["cwd"]
        th["title"] = (th["live"] or {}).get("name") or seen.get("title") or th["folder"]
        th["next"] = what_next(th, seen)
    if new != old:
        tmp = f"{index}.{os.getpid()}"
        with open(tmp, "w") as f:
            json.dump(new, f)
        os.replace(tmp, index)
    return sorted(found.values(), key=lambda th: -th["last"])


# ── A day ─────────────────────────────────────────────────────────────────────

def stretches(ths, a, b):
    """[[start, end, thread]]: when you asked about one thing, with breaks under BREAK.
    Two things at the same time give two stretches that overlap, not a zigzag."""
    times = sorted(t for th in ths for t, _ in th["asked"])
    out = []
    for th in ths:
        mine = []
        for t, _ in th["asked"]:
            if a <= t < b:
                if mine and t - mine[-1][1] < BREAK:
                    mine[-1][1] = t
                else:
                    mine.append([t, t, th])
        for s in mine:                                 # until Claude was done, or you moved on
            i = bisect.bisect_right(times, s[1])
            limit = min(times[i] if i < len(times) else b, s[1] + BREAK)
            s[1] = next((e for e in th["ends"] if s[1] < e <= limit), s[1])
        out += mine
    return sorted(out, key=lambda s: s[0])


def waits(ths, a, b):
    """(answers that waited over LATE for your next question, all of them), a to b."""
    late = n = 0
    for th in ths:
        asked = [t for t, _ in th["asked"]]
        for end in th["ends"]:
            i = bisect.bisect_right(asked, end - 1)
            if a <= end < b and i < len(asked):
                n += 1
                late += asked[i] - end > LATE
    return late, n
