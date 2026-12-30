"""Short failure log, newest first, kept in memory that survives power loss.

`nvm` is microcontroller.nvm on the board; any bytearray works in tests.
"""

SIZE = 240
MAX_ENTRY = 78


def read(nvm):
    # Unused flash reads as 0xFF, so keep only printable ASCII and newlines.
    return "".join(chr(b) for b in bytes(nvm[0:SIZE]) if b == 10 or 32 <= b < 127)


def add(nvm, message):
    entry = "".join(c if " " <= c <= "~" else "?" for c in message)[:MAX_ENTRY]
    old = read(nvm)
    # Skip repeats of the newest entry, so a restart loop can't wear out the flash.
    if old.startswith(entry + "\n"):
        return
    data = (entry + "\n" + old)[:SIZE].encode()
    nvm[0:SIZE] = data + bytes(SIZE - len(data))
