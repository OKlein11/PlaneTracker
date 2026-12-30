"""Runs instead of code.py after a hard crash: log the reason, then restart.

CircuitPython skips this file when safe mode is requested with the reset
button, so that is always a way to stop a restart loop.
"""
import time

import microcontroller
import supervisor

import faultlog

try:
    faultlog.add(microcontroller.nvm, "safe mode: " + str(supervisor.runtime.safe_mode_reason))
finally:
    time.sleep(10)
    microcontroller.reset()
