#!/usr/bin/env python3
"""Claude Code status line: model · context · project/branch · 5h / weekly limits.

Reads the status-line JSON from stdin (https://code.claude.com/docs/en/statusline).
Example:  Opus 5.5 · ctx 34% · myproj  main · 5h 12% 2h13m · wk 69% 1d19h
Both limits show the time until they reset; refreshed every refreshInterval (60 s).
The 5h timer turns yellow/red when the current pace would use up the limit first.
The limits are also saved for hooks/limit_guard.py, which stops Claude near 99%.
"""
import json
import os
import subprocess
import sys
import tempfile
import time

LIMITS_DIR = os.path.expanduser("~/.cache/claude-limits")

# Catppuccin Mocha, matching tmux / i3
C = {
    "text":  (205, 214, 244),
    "dim":   (108, 112, 134),
    "blue":  (137, 180, 250),
    "mauve": (203, 166, 247),
    "green": (166, 227, 161),
    "yellow": (249, 226, 175),
    "red":   (243, 139, 168),
}


def col(name: str, s: str) -> str:
    r, g, b = C[name]
    return f"\033[38;2;{r};{g};{b}m{s}\033[0m"


def level(pct: float) -> str:
    return "red" if pct >= 85 else "yellow" if pct >= 60 else "green"


def until(epoch: float) -> str:
    secs = max(int(epoch - time.time()), 0)
    d, rem = divmod(secs, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d:
        return f"{d}d{h}h"
    return f"{h}h{m:02d}m" if h else f"{m}m"


def pace(pct: float, resets_at: float, window_secs: int) -> str:
    """Colour for the reset timer: will usage at this rate run out before the reset?

    Projects the usage so far linearly to the end of the window. Grey while on
    track, yellow when heading past 80%, red when it would hit 100% first.
    The first 10% of the window is too early to tell, so it stays grey.
    """
    left = max(resets_at - time.time(), 0)
    elapsed = 1 - left / window_secs
    if elapsed < 0.1:
        return "dim"
    projected = pct / elapsed
    return "red" if projected >= 100 else "yellow" if projected >= 80 else "dim"


def branch(cwd: str) -> str:
    try:
        out = subprocess.run(
            ["git", "-C", cwd, "branch", "--show-current"],
            capture_output=True, text=True, timeout=1,
        )
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def save_limits(limits: dict) -> None:
    """Write rate_limits for limit_guard.py, one file per account (config dir)."""
    conf = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    path = os.path.join(LIMITS_DIR, os.path.basename(conf.rstrip("/")) + ".json")
    try:
        os.makedirs(LIMITS_DIR, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=LIMITS_DIR, suffix=".tmp")
        with os.fdopen(fd, "w") as f:
            json.dump({"rate_limits": limits, "saved": time.time()}, f)
        os.replace(tmp, path)
    except OSError:
        pass


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except ValueError:
        data = {}

    parts = []

    model = (data.get("model") or {}).get("display_name")
    if model:
        parts.append(col("mauve", model))

    ctx = (data.get("context_window") or {}).get("used_percentage")
    if ctx is not None:
        parts.append(col("dim", "ctx ") + col(level(ctx), f"{ctx:.0f}%"))

    cwd = data.get("cwd") or (data.get("workspace") or {}).get("current_dir") or os.getcwd()
    where = col("blue", os.path.basename(cwd.rstrip("/")) or "/")
    br = branch(cwd)
    if br:
        where += " " + col("dim", f" {br}")
    parts.append(where)

    limits = data.get("rate_limits") or {}
    if limits:
        save_limits(limits)
    for key, label in (("five_hour", "5h"), ("seven_day", "wk")):
        win = limits.get(key) or {}
        pct = win.get("used_percentage")
        if pct is None:
            continue
        seg = col("dim", f"{label} ") + col(level(pct), f"{pct:.0f}%")
        if win.get("resets_at"):
            tint = pace(pct, win["resets_at"], 5 * 3600) if key == "five_hour" else "dim"
            seg += col(tint, f" {until(win['resets_at'])}")
        parts.append(seg)

    print(col("dim", " · ").join(parts))


if __name__ == "__main__":
    main()
