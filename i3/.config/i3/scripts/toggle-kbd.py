#!/usr/bin/env python3
"""Toggle keyboard layout between group 0 (us) and group 1 (ua) via XKB.

    toggle-kbd.py       toggle (click on the bar; the key is in hop.py)
    toggle-kbd.py us    switch to us (lock.sh)
"""
import subprocess
import sys

from Xlib import display

import xkb   # scripts/xkb.py, next to this file

d = display.Display()
op = xkb.init(d)
xkb.lock_group(d, op, 0 if sys.argv[1:] == ['us'] else 1 - xkb.group(d, op))
# refresh the layout block in every bar now (pkill -x: quiet when none runs)
subprocess.run(['pkill', '-USR1', '-x', 'i3status'], stderr=subprocess.DEVNULL)
