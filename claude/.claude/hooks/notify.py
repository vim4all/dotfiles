#!/usr/bin/env python3
"""Claude Code hook: tell me when Claude needs input or has finished.

  notify.py notification  — desktop popup + terminal bell
  notify.py stop          — terminal bell only (turn finished)
  notify.py prompt        — I sent a prompt: Claude is working again
  notify.py asks          — a permission prompt opened: note who asks
  notify.py tool          — a tool ran (so a permission prompt may be answered)
  notify.py end           — the Claude session ended

The popup goes away when the question is answered. Claude Code tells that only once
the approved tool has run, or the turn is over.

The bell goes to Claude's terminal: inside tmux it flags the window in the
status bar, and gnome-terminal sets the urgency hint so i3 marks the workspace.

While I have chosen another Claude on flow's card (`flow --help`), this one sends no popup
and no bell: the i3 bar counts it.

Each event also records the session's state for the i3 bar
(~/.config/i3/scripts/i3status-bt.py), one file per tmux pane in
~/.cache/claude-status/:  {"session", "pane", "project", "state", "since"}
  state: "ask"  — waiting for a permission answer / input; "asker" (if known) is
                  the agent that asks, "" for the main Claude
         "done" — turn finished, waiting for the next prompt
         "busy" — working
"""
import contextlib
import json
import os
import subprocess
import sys
import tempfile
import time
import zlib

STATUS_DIR = os.path.expanduser("~/.cache/claude-status")
STATE = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
ASKED_DIR = os.path.join(STATE, "where-was-i", "asked")
CARD = os.path.join(STATE, "flow", "card.json")


def claude_tty() -> str:
    """Walk up from this hook to the first ancestor that has a terminal."""
    pid = os.getppid()
    for _ in range(6):
        try:
            out = subprocess.run(["ps", "-o", "tty=,ppid=", "-p", str(pid)],
                                 capture_output=True, text=True).stdout.split()
        except OSError:
            return ""
        if len(out) < 2:
            return ""
        tty, ppid = out
        if tty not in ("?", ""):
            return "/dev/" + tty
        pid = int(ppid)
    return ""


def bell() -> None:
    tty = claude_tty()
    if tty:
        try:
            with open(tty, "w") as f:
                f.write("\a")
        except OSError:
            pass


def tmux_session() -> str:
    pane = os.environ.get("TMUX_PANE")
    if not pane:
        return ""
    try:
        return subprocess.run(["tmux", "display-message", "-p", "-t", pane, "#S"],
                              capture_output=True, text=True, timeout=1).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def where(cwd: str) -> str:
    name = os.path.basename(cwd.rstrip("/")) or cwd
    pane = os.environ.get("TMUX_PANE")
    if pane:
        try:
            sw = subprocess.run(["tmux", "display-message", "-p", "-t", pane, "#S:#W"],
                                capture_output=True, text=True, timeout=1).stdout.strip()
            if sw:
                return f"{name}  [{sw}]"
        except (OSError, subprocess.SubprocessError):
            pass
    return name


def status_file() -> str:
    pane = os.environ.get("TMUX_PANE", "")
    return os.path.join(STATUS_DIR, pane.lstrip("%") + ".json") if pane else ""


def read_state() -> dict:
    try:
        with open(status_file()) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def set_state(state: str, cwd: str, **more) -> None:
    """Record this pane's Claude state; only for Claude running inside tmux."""
    path = status_file()
    if not path:
        return
    if state == "":
        for f in (path, asks_file()):
            with contextlib.suppress(OSError):
                os.remove(f)
        return
    session = tmux_session()
    if not session:
        return
    os.makedirs(STATUS_DIR, exist_ok=True)
    # Own temp name per writer: parallel tool calls fire several hooks at once
    fd, tmp = tempfile.mkstemp(dir=STATUS_DIR, suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump({"session": session, "pane": os.environ["TMUX_PANE"],
                       "project": os.path.basename(cwd.rstrip("/")),
                       "state": state, "since": int(time.time()), **more}, f)
        os.replace(tmp, path)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(tmp)


def asks_file() -> str:
    """Who asks, noted 6 s before the popup. A file of its own: the main Claude may
    finish its turn, and write its state, at the same moment."""
    return status_file().replace(".json", ".asks")


def who_asks(was: dict) -> dict:
    try:
        with open(asks_file()) as f:
            who = {"asker": f.read()}
        os.remove(asks_file())
        return who
    except OSError:     # not noted, or a second question while one is open
        return {"asker": was["asker"]} if "asker" in was else {}


def still_open(was: dict, data: dict) -> bool:
    """A question waits, and this step is no answer to it. After an answer only the one
    who asked goes on; the others work all the time: agents in the background, or the
    main Claude while an agent asks."""
    if was.get("state") != "ask" or "asker" not in was:
        return False
    asker, prompt = was["asker"], str(data.get("prompt", ""))
    if prompt:      # typed by me, or an agent has ended (its id is in the text)
        return prompt.startswith("<task-notification>") and asker not in prompt
    # Nor is a call that ran before the question (duration_ms leaves out the wait for me)
    began = time.time() - data.get("duration_ms", 0) / 1000
    return data.get("agent_id", "") != asker or began < was["since"]


def popup_id(data: dict) -> str:
    """One number per Claude: dunst then replaces its last popup, and can close it."""
    return str(zlib.crc32(str(data.get("session_id")).encode()) % 900_000 + 100_000)


def close_popup(data: dict) -> None:
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        subprocess.run(["dunstify", "-C", popup_id(data)], timeout=3)


def held_back(data: dict) -> bool:
    """I chose another Claude on flow's card. Not for one outside tmux, which the bar
    doesn't know, nor for half a day: then the card itself has stopped working."""
    pane = os.environ.get("TMUX_PANE")
    try:
        with open(CARD) as f:
            card = json.load(f)
        focus = card["focus"]
        return bool(pane and focus and pane != focus["pane"] and data.get("session_id") != focus["id"]
                    and time.time() - card["at"] < 12 * 3600)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def remember(prompt) -> None:
    """Keep the last real request per tmux session: tmux scripts/note.sh shows
    it when you come back after a while. Local, readable by you alone."""
    text = " ".join("".join(c if c.isprintable() else " " for c in str(prompt or "")).split())
    text = text.replace("#", "")            # tmux would run #(…) in a message
    if len(text) < 15 or text[0] in "/<!":  # "yes", commands, pasted blocks say nothing
        return
    session = tmux_session()
    if not session:
        return
    with contextlib.suppress(OSError):
        os.makedirs(ASKED_DIR, mode=0o700, exist_ok=True)
        path = os.path.join(ASKED_DIR, session.replace("/", "_"))
        fd, tmp = tempfile.mkstemp(dir=ASKED_DIR)       # mkstemp: mode 600
        with os.fdopen(fd, "w") as f:
            f.write(f"{int(time.time())}\n{text[:200]}\n")
        os.replace(tmp, path)


def main() -> None:
    event = sys.argv[1] if len(sys.argv) > 1 else "notification"
    try:
        data = json.load(sys.stdin)
    except ValueError:
        data = {}
    cwd = data.get("cwd") or os.getcwd()

    was = read_state()
    waits = still_open(was, data)

    if event == "asks":
        with contextlib.suppress(OSError), open(asks_file(), "w") as f:
            f.write(data.get("agent_id", ""))
        return
    if event == "prompt":
        remember(data.get("prompt"))
        if not waits:
            set_state("busy", cwd)
            close_popup(data)
        return
    if event == "tool":
        if was.get("state") == "ask" and not waits:     # the prompt was answered and the tool ran
            set_state("busy", cwd)
            if "asker" in was:          # else it may be someone else's tool: wait for the turn's end
                close_popup(data)
        return
    if event == "end":
        set_state("", cwd)
        close_popup(data)
        return

    quiet = held_back(data)
    if not quiet:
        bell()
    if event != "notification":  # stop
        if not waits:
            set_state("done", cwd)
            close_popup(data)
        return

    kind = data.get("notification_type", "")
    if kind in ("permission_prompt", "agent_needs_input"):
        set_state("ask", cwd, **who_asks(was))
    if quiet:
        return
    urgency = "critical" if kind == "permission_prompt" else "normal"
    popup = ["-a", "Claude Code", "-u", urgency, f"Claude · {where(cwd)}",
             data.get("message") or "Claude needs your attention"]
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        try:
            subprocess.run(["dunstify", "-r", popup_id(data), *popup], timeout=3)
        except FileNotFoundError:       # no dunst (macOS): a plain one, gone after a while
            subprocess.run(["notify-send", *popup], timeout=3)


if __name__ == "__main__":
    main()
