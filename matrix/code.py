import gc
import os
import time
import traceback

import adafruit_connection_manager
import adafruit_requests
import board
import busio
import displayio
import microcontroller
from adafruit_bitmap_font import bitmap_font
from adafruit_display_text import label
from adafruit_esp32spi import adafruit_esp32spi
from adafruit_matrixportal.matrix import Matrix
from digitalio import DigitalInOut
from watchdog import WatchDogMode

import faultlog
from planes import flight_text, merge, next_plane
from secrets import DATA_SOURCE, NE_CORNER, SW_CORNER

## CONSTANTS (times in seconds)

FLIGHT_CHANGE = 5  # how long each plane is shown
FETCH_INTERVAL = 10
STALE_AFTER = 60  # clear the planes after this long without a successful fetch
MEMORY_REPORT_INTERVAL = 60
MAX_PLANES = 16  # memory safeguard

REQUEST_TIMEOUT = 3
WIFI_TIMEOUT = 8
WATCHDOG_TIMEOUT = 16  # the longest the M4 supports
FAILURES_BEFORE_WIFI_RESET = 3

OFF, WHITE, PURPLE, GREEN = range(4)

# 2x2 marker for the receiver's own location, at the center of the 32x32 grid.
RECEIVER_PIXELS = ((15, 15), (16, 15), (15, 16), (16, 16))


## DISPLAY

display = Matrix().display
# Only draw() updates the screen, so half-finished changes are never visible.
display.auto_refresh = False

palette = displayio.Palette(4)
palette[OFF] = 0x000000
palette[WHITE] = 0xFFFFFF
palette[PURPLE] = 0xA102D6  # plane currently described by the labels
palette[GREEN] = 0x00FF00  # receiver location

font = bitmap_font.load_font("/fonts/6x9.bdf")
dots = displayio.Bitmap(64, 32, 4)
orig_label = label.Label(font=font, text="", color=0x00FF00, x=40, y=5)
dest_label = label.Label(font=font, text="", color=0x00FF00, x=40, y=12)
flight_label = label.Label(font=font, text="", color=0x0000FF, x=34, y=26)

root = displayio.Group()
root.append(displayio.TileGrid(dots, pixel_shader=palette))
root.append(orig_label)
root.append(dest_label)
root.append(flight_label)
display.root_group = root


def get_loc(lat, long, num_pix_x=32, num_pix_y=32):
    pix_y = int((NE_CORNER[0] - lat) / (NE_CORNER[0] - SW_CORNER[0]) * num_pix_y) - 1
    pix_x = num_pix_x - int((NE_CORNER[1] - long) / (NE_CORNER[1] - SW_CORNER[1]) * num_pix_x)
    return (min(num_pix_x - 1, max(0, pix_x)), min(num_pix_y - 1, max(0, pix_y)))


def draw_dot(plane, color):
    x, y = get_loc(plane["latitude"], plane["longitude"])
    dots[x, y] = color


def draw(queue, current):
    """Redraw everything, then show it in a single update."""
    dots.fill(OFF)
    for x, y in RECEIVER_PIXELS:
        dots[x, y] = GREEN
    for plane in queue:
        draw_dot(plane, WHITE)

    if current is None:
        orig_label.text = dest_label.text = flight_label.text = ""
    else:
        draw_dot(current, PURPLE)
        orig_label.text = current["orig_icao"]
        dest_label.text = current["dest_icao"]
        flight_label.text = flight_text(current)

    display.refresh()


## NETWORK

if "SCK1" in dir(board):
    spi = busio.SPI(board.SCK1, board.MOSI1, board.MISO1)
else:
    spi = busio.SPI(board.SCK, board.MOSI, board.MISO)
esp = adafruit_esp32spi.ESP_SPIcontrol(
    spi,
    DigitalInOut(board.ESP_CS),
    DigitalInOut(board.ESP_BUSY),
    DigitalInOut(board.ESP_RESET),
)
pool = adafruit_connection_manager.get_radio_socketpool(esp)
connection_manager = adafruit_connection_manager.get_connection_manager(pool)
ssl_context = adafruit_connection_manager.get_radio_ssl_context(esp)
requests = adafruit_requests.Session(pool, ssl_context)

watchdog = microcontroller.watchdog


def now():
    # Whole seconds: time.monotonic() is a float that gets coarser with uptime.
    return time.monotonic_ns() // 1_000_000_000


def connect_wifi():
    """Make one attempt to join the WiFi network."""
    print("Connecting to WiFi...")
    watchdog.feed()
    try:
        esp.connect_AP(
            os.getenv("CIRCUITPY_WIFI_SSID"),
            os.getenv("CIRCUITPY_WIFI_PASSWORD"),
            timeout_s=WIFI_TIMEOUT,
        )
        print("Connected, IP address", esp.ipv4_address)
    except Exception as e:
        print("WiFi connection failed:", repr(e))
    watchdog.feed()


def fetch():
    watchdog.feed()
    response = requests.get(DATA_SOURCE, timeout=REQUEST_TIMEOUT)
    if response.status_code != 200:
        raise RuntimeError("API returned status " + str(response.status_code))
    return response.json()["data"]


def recover_network(failures):
    """Clean up after a failed fetch so that the next one can succeed."""
    global requests
    watchdog.feed()
    try:
        # A half-read response would otherwise block every later request with
        # "An existing socket is already connected".
        adafruit_connection_manager.connection_manager_close_all(pool)
    except Exception as e:
        print("closing sockets failed:", repr(e))
    # The old session still holds the failed response, and would try to release
    # its closed socket on every later request ("Socket not managed").
    requests = adafruit_requests.Session(pool, ssl_context)

    watchdog.feed()
    try:
        connected = esp.is_connected
    except Exception as e:
        print("WiFi status check failed:", repr(e))
        connected = False

    if not connected or failures % FAILURES_BEFORE_WIFI_RESET == 0:
        esp.reset()
        connect_wifi()


## MAIN LOOP


def main():
    queue = []
    failures = 0
    last_fetch = -FETCH_INTERVAL
    last_success = now()
    last_memory_report = -MEMORY_REPORT_INTERVAL

    draw(queue, None)
    connect_wifi()

    while True:
        # The current plane stays on screen while this runs.
        if now() - last_fetch >= FETCH_INTERVAL:
            last_fetch = now()
            try:
                queue = merge(queue, fetch(), MAX_PLANES)
                last_success = now()
                failures = 0
            except Exception as e:  # includes OutOfRetries and MemoryError
                failures += 1
                print("fetch failed:", repr(e))
                recover_network(failures)

        if now() - last_success >= STALE_AFTER:
            queue = []

        current = next_plane(queue)
        if current is not None:
            print("Showing", current["icao"], flight_text(current), "of", len(queue))
        draw(queue, current)

        gc.collect()
        if now() - last_memory_report >= MEMORY_REPORT_INTERVAL:
            last_memory_report = now()
            print("Uptime", now(), "s, free memory", gc.mem_free(), ", open sockets", connection_manager.available_socket_count, " of ", connection_manager.managed_socket_count)

        for _ in range(FLIGHT_CHANGE):
            watchdog.feed()
            time.sleep(1)


reset_reason = microcontroller.cpu.reset_reason
print("Last reset:", reset_reason)
if reset_reason in (
    microcontroller.ResetReason.WATCHDOG,
    microcontroller.ResetReason.BROWNOUT,
    microcontroller.ResetReason.UNKNOWN,
):
    faultlog.add(microcontroller.nvm, "restart: " + str(reset_reason))
print("Failure log, newest first:")
print(faultlog.read(microcontroller.nvm) or "(empty)")

watchdog.timeout = WATCHDOG_TIMEOUT
watchdog.mode = WatchDogMode.RESET
try:
    main()
except Exception as e:
    traceback.print_exception(e)
    faultlog.add(microcontroller.nvm, "error: " + repr(e))
    watchdog.feed()
    time.sleep(5)
    microcontroller.reset()
finally:
    # Reached on Ctrl-C or a file save: don't restart the board mid-edit.
    watchdog.mode = None
