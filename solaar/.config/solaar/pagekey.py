#!/usr/bin/python3 -S
"""Hold-to-repeat for MX Master side buttons (called from Solaar rules.yaml).

  pagekey.py press Prior|Next   keep tapping the key while held (the first
                                tap comes from Solaar's own KeyPress action)
  pagekey.py release            stop

Taps (press+release) instead of holding the key down, so a lost release
can never leave a key stuck; the repeat loop also stops after MAX_HOLD s.
"""
import os
import sys
import time

DELAY, INTERVAL, MAX_HOLD = 0.30, 0.07, 15.0
STATE = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "solaar-pagekey")
RELEASED = STATE + ".released"


def main():
    t0 = time.time()
    if sys.argv[1] == "release":
        with open(RELEASED, "w") as f:
            f.write(str(t0))
        return

    with open(STATE, "w") as f:
        f.write(str(os.getpid()))

    sys.path.append("/usr/lib/python3/dist-packages")
    from Xlib import X, XK, display
    from Xlib.ext import xtest
    d = display.Display()
    code = d.keysym_to_keycode(XK.string_to_keysym(sys.argv[2]))

    def tap():
        xtest.fake_input(d, X.KeyPress, code)
        xtest.fake_input(d, X.KeyRelease, code)
        d.sync()

    def held():
        try:
            if open(STATE).read() != str(os.getpid()):
                return False            # a newer press took over
            # release written after (or just before) this process started
            return float(open(RELEASED).read()) < t0 - 0.3
        except (OSError, ValueError):
            return True                 # no release recorded yet

    time.sleep(max(0.0, t0 + DELAY - time.time()))
    while held() and time.time() - t0 < MAX_HOLD:
        tap()
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
