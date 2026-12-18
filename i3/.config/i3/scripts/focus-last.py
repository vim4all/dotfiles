#!/usr/bin/env python3
"""Jump back to the window you were just in ($mod+Escape).

Like Alt+Tab with two windows, but across workspaces and monitors: press it
after an interruption to get back to where you were; press it again to return.
Windows that were closed or sent to the scratchpad are skipped.

    focus-last.py daemon   (i3 exec_always) record focus changes; one per i3 (flock)
    focus-last.py          focus the previous window that still exists

History, newest first: ~/.cache/focus-last/<display>.json. Without a daemon
(no history yet) it falls back to `workspace back_and_forth`.
Standard library only: talks to the i3 IPC socket like `keys i3-log`.
"""
import contextlib
import fcntl
import hashlib
import json
import os
import socket
import struct
import subprocess
import sys
import time

STATE = os.path.expanduser("~/.cache/focus-last")
KEEP = 20
_disp = hashlib.md5(os.environ.get("DISPLAY", "x").encode()).hexdigest()[:8]
HISTORY = os.path.join(STATE, _disp + ".json")
LOCK = os.path.join(STATE, _disp + ".lock")

GET_TREE, SUBSCRIBE, WINDOW_EV = 4, 2, 0x80000003


def sock_path():
    return os.environ.get("I3SOCK") or subprocess.run(
        ["i3", "--get-socketpath"], capture_output=True, text=True).stdout.strip()


def send(s, typ, body=b""):
    s.sendall(b"i3-ipc" + struct.pack("=II", len(body), typ) + body)


def recv(f):
    head = f.read(14)
    if len(head) < 14:
        raise EOFError
    n, typ = struct.unpack("=II", head[6:])
    return typ, json.loads(f.read(n) or b"{}")


def read_history():
    try:
        with open(HISTORY) as f:
            return [int(x) for x in json.load(f)]
    except (OSError, ValueError, TypeError):
        return []


def write_history(ids):
    tmp = HISTORY + ".tmp"
    with open(tmp, "w") as f:
        json.dump(ids[:KEEP], f)
    os.replace(tmp, HISTORY)


def daemon():
    os.makedirs(STATE, exist_ok=True)
    lock = open(LOCK, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return                                     # already running for this i3
    path = sock_path()
    while True:
        try:
            s = socket.socket(socket.AF_UNIX)
            s.connect(path)
            send(s, SUBSCRIBE, b'["window"]')
            f = s.makefile("rb")
            while True:
                typ, ev = recv(f)
                if typ != WINDOW_EV:
                    continue
                cid = ev.get("container", {}).get("id")
                if not cid:
                    continue
                ids = read_history()
                if ev.get("change") == "focus":
                    write_history([cid] + [i for i in ids if i != cid])
                elif ev.get("change") == "close" and cid in ids:
                    write_history([i for i in ids if i != cid])
        except (OSError, ValueError, EOFError):
            pass
        # i3 restarted in place (resubscribe) or exited (stop)
        time.sleep(1)
        if not os.path.exists(path):
            return


def windows(tree):
    """{con_id: workspace name} for every window, and the focused con_id."""
    found, focused = {}, None
    stack = [(tree, "")]
    while stack:
        node, ws = stack.pop()
        if node.get("type") == "workspace":
            ws = node.get("name", "")
        if node.get("window"):
            found[node["id"]] = ws
        if node.get("focused"):
            focused = node["id"]
        stack += [(n, ws) for n in node.get("nodes", []) + node.get("floating_nodes", [])]
    return found, focused


def jump(dry_run=False):
    s = socket.socket(socket.AF_UNIX)
    s.connect(sock_path())
    f = s.makefile("rb")
    send(s, GET_TREE)
    _, tree = recv(f)
    alive, current = windows(tree)
    target = next((i for i in read_history()
                   if i != current and i in alive and alive[i] != "__i3_scratch"), None)
    cmd = f"[con_id={target}] focus" if target else "workspace back_and_forth"
    if dry_run:
        print(cmd)
        return
    send(s, 0, cmd.encode())                       # 0 = RUN_COMMAND
    recv(f)


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "daemon":
        daemon()
    elif arg in ("", "--dry-run"):
        with contextlib.suppress(OSError, EOFError):
            jump(dry_run=arg == "--dry-run")
    else:
        sys.exit(__doc__)
