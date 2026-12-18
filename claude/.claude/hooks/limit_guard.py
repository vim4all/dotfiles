#!/usr/bin/env python3
"""Claude Code hook: stop working when the 5h or weekly limit is nearly used up.

On a company account extra usage can't be switched off, so past the plan
limits Claude would keep going on paid credits. This hook stops it first.

Hooks get no usage data, but the status line does: statusline.py saves the
latest `rate_limits` to ~/.cache/claude-limits/<config dir>.json (one file per
account, ~/.claude or ~/.claude-N). Each hook call here reads that file and,
if either window is at or above the threshold and has not reset yet, answers
{"continue": false} — Claude stops the turn and shows the reason.

Wired to UserPromptSubmit (a new prompt is refused) and PreToolUse (a running
turn stops before its next tool call).

  CLAUDE_LIMIT_PCT=95     threshold in percent (default 99)
  CLAUDE_LIMIT_GUARD=0    turn the guard off for this session
"""
import json
import os
import sys
import time

CACHE_DIR = os.path.expanduser("~/.cache/claude-limits")
LABELS = {"five_hour": "5-hour", "seven_day": "weekly"}


def account_file() -> str:
    conf = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    return os.path.join(CACHE_DIR, os.path.basename(conf.rstrip("/")) + ".json")


def until(epoch: float) -> str:
    secs = max(int(epoch - time.time()), 0)
    d, rem = divmod(secs, 86400)
    h, m = rem // 3600, rem % 3600 // 60
    return f"{d}d{h}h" if d else f"{h}h{m:02d}m"


def main() -> None:
    if os.environ.get("CLAUDE_LIMIT_GUARD") == "0":
        return
    try:
        threshold = float(os.environ.get("CLAUDE_LIMIT_PCT", "99"))
    except ValueError:
        threshold = 99.0
    try:
        with open(account_file()) as f:
            limits = json.load(f).get("rate_limits") or {}
    except (OSError, ValueError):
        return  # no data yet: never block on a guess

    now = time.time()
    hit = []
    for key, label in LABELS.items():
        win = limits.get(key) or {}
        pct, resets = win.get("used_percentage"), win.get("resets_at")
        if pct is None or pct < threshold:
            continue
        if resets and resets <= now:
            continue  # window has reset since the reading
        hit.append(f"{label} limit at {pct:.0f}%"
                   + (f", resets in {until(resets)}" if resets else ""))
    if not hit:
        return

    reason = ("Usage guard: " + "; ".join(hit)
              + f". Stopped to avoid extra-usage credits (threshold {threshold:g}%)."
              " Override: CLAUDE_LIMIT_GUARD=0 claude")
    print(json.dumps({"continue": False, "stopReason": reason,
                      "systemMessage": reason}))


if __name__ == "__main__":
    main()
