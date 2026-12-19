#!/usr/bin/env python3
"""Claude Code status line: model · account · context · 5h / weekly limits · project/branch.

Reads the status-line JSON from stdin (https://code.claude.com/docs/en/statusline).
Example:  Opus 5.5 · alex · ctx 34% · 5h 12% 2h13m · wk 69% 1d19h · myproj  feat/long…
The account is the e-mail name of the login in CLAUDE_CONFIG_DIR, one colour per
config dir. Project and branch come last and are shortened, so a narrow pane cuts
them rather than the limits. Before the first reply of a session Claude Code sends
no limits; then the last saved ones for this account are shown, dimmed.
Both limits show the time until they reset; refreshed every refreshInterval (60 s).
The 5h timer turns yellow/red when the current pace would use up the limit first.
The limits are also saved for hooks/limit_guard.py, which stops Claude near 99%.
"""
import json
import re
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
    "peach": (250, 179, 135),
    "teal":  (148, 226, 213),
    "sky":   (137, 220, 235),
}
ACCOUNT_COLOURS = ["peach", "teal", "sky", "yellow"]   # ~/.claude, ~/.claude-2, -3, …
DIR_MAX, BRANCH_MAX, ACCOUNT_MAX = 14, 18, 8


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


def shorten(s: str, n: int) -> str:
    """Cut s to n characters plus "…", at a - _ . or space boundary when one is near."""
    if len(s) <= n:
        return s
    cut = max(s.rfind(c, 0, n) for c in "-_. ")
    return s[: cut if cut >= n // 2 else n] + "…"


def short_branch(br: str) -> str:
    """feature/DCR-123-add-long-thing -> f/DCR-123-add-long…"""
    *prefix, last = br.split("/")
    prefix = [p[:1] for p in prefix]
    return "/".join(prefix + [shorten(last, BRANCH_MAX - sum(len(p) + 1 for p in prefix))])


def config_dir() -> str:
    return (os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")).rstrip("/")


def account() -> str:
    """Short, coloured name of the logged-in account: the part of its e-mail before @."""
    conf = config_dir()
    path = os.path.join(conf, ".claude.json")
    if not os.path.exists(path):          # default dir keeps it in ~/.claude.json
        path = os.path.expanduser("~/.claude.json")
    try:
        with open(path) as f:
            acc = json.load(f).get("oauthAccount") or {}
    except (OSError, ValueError):
        return ""
    name = (acc.get("emailAddress") or "").split("@")[0] or acc.get("displayName") or ""
    name = re.split(r"[._+-]", name)[0]   # alex.smith -> alex
    if not name:
        return ""
    num = conf.rsplit("-", 1)[-1]
    idx = int(num) - 1 if num.isdigit() else 0
    return col(ACCOUNT_COLOURS[idx % len(ACCOUNT_COLOURS)], shorten(name, ACCOUNT_MAX))


def limits_path() -> str:
    return os.path.join(LIMITS_DIR, os.path.basename(config_dir()) + ".json")


def load_limits() -> dict:
    """Last saved limits of this account, keeping only windows that have not reset yet."""
    try:
        with open(limits_path()) as f:
            limits = json.load(f).get("rate_limits") or {}
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in limits.items()
            if isinstance(v, dict) and (v.get("resets_at") or 0) > time.time()}


def save_limits(limits: dict) -> None:
    """Write rate_limits for limit_guard.py, one file per account (config dir)."""
    path = limits_path()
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

    acc = account()
    if acc:
        parts.append(acc)

    ctx = (data.get("context_window") or {}).get("used_percentage")
    if ctx is not None:
        parts.append(col("dim", "ctx ") + col(level(ctx), f"{ctx:.0f}%"))

    limits = data.get("rate_limits") or {}
    stale = not limits
    if limits:
        save_limits(limits)
    else:
        limits = load_limits()
    for key, label in (("five_hour", "5h"), ("seven_day", "wk")):
        win = limits.get(key) or {}
        pct = win.get("used_percentage")
        if pct is None:
            continue
        seg = col("dim", f"{label} ") + col("dim" if stale else level(pct), f"{pct:.0f}%")
        if win.get("resets_at"):
            tint = pace(pct, win["resets_at"], 5 * 3600) if key == "five_hour" else "dim"
            seg += col(tint, f" {until(win['resets_at'])}")
        parts.append(seg)

    cwd = data.get("cwd") or (data.get("workspace") or {}).get("current_dir") or os.getcwd()
    where = col("blue", shorten(os.path.basename(cwd.rstrip("/")) or "/", DIR_MAX))
    br = branch(cwd)
    if br:
        where += " " + col("dim", f" {short_branch(br)}")
    parts.append(where)

    print(col("dim", " · ").join(parts))


if __name__ == "__main__":
    main()
