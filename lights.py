"""Carbon intensity Christmas lights for the Raspberry Pi Pico 2 W (MicroPython).

Shows recent half-hour periods of GB grid carbon intensity on a WS2812B
string: one LED per period, oldest first, coloured by the Carbon Intensity
API's index. 100 LEDs (the last 50 hours) unless the phone or config.py says
otherwise.

main.py starts this at power-up, through remote.py. To run it by hand:
`mpremote run lights.py`.
"""
import gc
import time

import machine
import neopixel
import ntptime

try:
    import requests
except ImportError:  # older MicroPython builds
    import urequests as requests

import remote  # WiFi, WebREPL and updates from GitHub; also checks config.py exists
import config
import control  # the mode, light count and brightness picked from a phone over Bluetooth
import effects  # the patterns other than the carbon display
import web     # serves index.html, the page that explains the lights

PERIOD_S = 30 * 60          # the API reports in half-hour periods
# After each update the pattern slides in from the board end, newest
# half-hour first, taking about SLIDE_S whatever the length of the string,
# then holds still. config.py can change it (0 for no slide).
SLIDE_S = getattr(config, "SLIDE_SECONDS", 3)
SLIDE_FRAME_S = 0.04
RETRY_DELAY_S = 60          # wait after a failed update
SETTLE_S = 90               # wait after a period starts before asking for it
NTP_RESYNC_S = 12 * 60 * 60
REWRITE_S = 5              # resend the held colours this often (see hold)
EXTERNAL_REWRITE_S = getattr(config, "RESEND_SECONDS", 60)
                           # less often on an external supply: no USB dips to recover from,
                           # and each resend is a chance for a weak data line to garble them
REPAIR_S = 1               # resend this long after a phone connects or leaves
SEND_GAP_MS = 30           # gap between the two sends of held colours; 406 lights take ~12 ms

# Colours as (red, green, blue) at full brightness, by API index.
INDEX_COLOURS = {
    "very low": (0, 110, 0),     # dark green
    "low": (90, 255, 0),         # light green
    "moderate": (255, 180, 0),   # yellow
    "high": (255, 120, 0),       # amber
    "very high": (255, 0, 0),    # red
}
OFF = (0, 0, 0)


def usb_host_attached():
    """True when a computer, not a charger, is on the USB port: only a computer
    gives the board a USB address (the USB controller's ADDR_ENDP register,
    at the same place on the RP2040 and RP2350)."""
    return machine.mem32[0x50110000] & 0x7F != 0


def brightness():
    """The brightness set on the phone (or config.BRIGHTNESS), capped at
    config.USB_BRIGHTNESS while a computer's USB port, which supplies less
    current than a charger, is powering the string. A string on an external
    supply doesn't draw from the USB port, so isn't capped."""
    level = control.brightness()
    usb = getattr(config, "USB_BRIGHTNESS", None)
    if usb is not None and not control.external_supply() and usb_host_attached():
        return min(level, usb)
    return level


def scale(colour, brightness):
    """Dim a colour; the neopixel driver has no brightness setting of its own."""
    return tuple(int(c * brightness) for c in colour)


def period_window(now_s, count):
    """Return (start, end) epoch seconds covering the last `count` periods."""
    end = now_s - now_s % PERIOD_S
    return end - count * PERIOD_S, end


def iso_minute(epoch_s):
    t = time.gmtime(epoch_s)
    return "%04d-%02d-%02dT%02d:%02dZ" % (t[0], t[1], t[2], t[3], t[4])


def intensity_url(now_s, count):
    start, end = period_window(now_s, count)
    return "https://api.carbonintensity.org.uk/intensity/%s/%s" % (iso_minute(start), iso_minute(end))


def colours_from_entries(entries, count, brightness):
    """Turn API entries into one colour per LED, keeping the newest `count`."""
    colours = []
    for entry in entries[-count:]:
        index = (entry.get("intensity") or {}).get("index")
        colours.append(scale(INDEX_COLOURS.get(index, OFF), brightness))
    return colours


# --- hardware ---------------------------------------------------------------

try:
    import plasma  # Pimoroni firmware only
except ImportError:
    plasma = None


class Strip:
    """The string, behind the neopixel interface.

    The driver has room for control.MAX_COUNT lights, so the phone's "find the
    end" tool can light any of them; everything else uses the first
    `length`, the count set on the phone. Lights past the length are kept off.

    On the Plasma 2350 W the neopixel module's signal does not reach the
    string (it stays white), so Pimoroni's PIO driver (plasma.WS2812) is used
    there. Colours are held here and sent to the string in one go on write().
    """

    def __init__(self, pin, length, order):
        capacity = max(control.MAX_COUNT, length)
        if plasma:
            orders = {"RGB": plasma.COLOR_ORDER_RGB, "GRB": plasma.COLOR_ORDER_GRB}
            leds = plasma.WS2812(capacity, dat=pin, color_order=orders.get(order, plasma.COLOR_ORDER_GRB))
            self._set, self._send = leds.set_rgb, leds.update
        else:
            if order == "RGB":
                neopixel.NeoPixel.ORDER = (0, 1, 2, 3)
            leds = neopixel.NeoPixel(machine.Pin(pin), capacity)
            self._set = lambda i, r, g, b: leds.__setitem__(i, (r, g, b))
            self._send = leds.write
        self._buf = [OFF] * capacity
        self._length = length
        self._used = capacity   # lights that may be lit, so all are cleared first

    def __len__(self):
        return self._length

    def set_length(self, length):
        self._length = min(length, len(self._buf))

    def __setitem__(self, i, colour):
        if i < self._length:
            self._buf[i] = colour

    def __getitem__(self, i):
        return self._buf[i]

    def fill(self, colour):
        for i in range(self._length):
            self._buf[i] = colour

    def write(self, twice=False):
        """Send the colours. With `twice`, send them again 30 ms later: busy
        WiFi or Bluetooth can garble a send, and the second one replaces it
        before it can be seen. For held colours, not for animation frames."""
        buf, length = self._buf, self._length
        for i in range(max(length, self._used)):
            if i >= length:
                buf[i] = OFF   # past the end: clear anything left from a longer length
            r, g, b = buf[i]
            self._set(i, r, g, b)
        self._used = length
        self._send()
        if twice:
            time.sleep_ms(SEND_GAP_MS)
            self._send()


COLOUR_ORDER = getattr(config, "COLOUR_ORDER", "GRB")

LED_COUNT = control.led_count()   # set on the phone, or config.LED_COUNT
strip = Strip(config.LED_PIN, LED_COUNT, COLOUR_ORDER)
strip.write()   # clear every position at once: a string on its own supply may show noise from start-up


class ColourStatus:
    """The Plasma's colour status light, showing the newest half-hour's colour,
    so the board can be tested without the string. Each of its red, green and
    blue parts lights when its pin is low."""

    def __init__(self, level):
        self._level = level
        self._pwm = [machine.PWM(machine.Pin(name), freq=1000) for name in ("LED_R", "LED_G", "LED_B")]
        self.show(OFF)

    def show(self, colour):
        for pwm, c in zip(self._pwm, colour):
            # gamma-correct so amber and yellow look different on a single LED
            pwm.duty_u16(65535 - int(65535 * self._level * (c / 255) ** 2.2))


# On the Plasma the status light shows the newest period's colour, or goes off
# when an update fails; on the Pico it is the plain green LED, on while working.
colour_status = None
if getattr(config, "STATUS_COLOUR", True) and hasattr(machine.Pin.board, "LED_R"):
    try:
        colour_status = ColourStatus(getattr(config, "STATUS_BRIGHTNESS", 0.3))
    except Exception as error:
        print("Colour status light not available:", error)


def status_ok(index):
    if colour_status:
        colour_status.show(INDEX_COLOURS.get(index, OFF))
    else:
        remote.status_led.on()


def status_failed():
    if colour_status:
        colour_status.show(OFF)
    else:
        remote.status_led.off()


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def clock_from_web():
    """Set the clock from the Date header of an HTTPS reply, for networks that
    block NTP (UDP port 123), as some guest networks do. Good to a second or
    so, which is plenty for asking the API for half-hour periods."""
    response = requests.get("https://api.carbonintensity.org.uk/intensity", timeout=20)
    try:
        date = response.headers.get("Date") or response.headers.get("date")
    finally:
        response.close()
    if not date:
        raise RuntimeError("no Date header to set the clock from")
    # e.g. "Sat, 21 Nov 2026 17:35:09 GMT"
    _, day, month, year, hms, _ = date.split()
    hour, minute, second = (int(part) for part in hms.split(":"))
    year, month, day = int(year), MONTHS.index(month) + 1, int(day)
    weekday = time.gmtime(time.mktime((year, month, day, 0, 0, 0, 0, 0)))[6]
    machine.RTC().datetime((year, month, day, weekday, hour, minute, second, 0))


def set_clock():
    """Set the clock to UTC, which the API expects: by NTP, or from the web."""
    try:
        ntptime.settime()
    except Exception as error:
        print("NTP failed (%s); setting the clock from the web instead" % error)
        clock_from_web()
    print("Clock set: %04d-%02d-%02d %02d:%02d:%02d UTC" % time.gmtime()[:6])


def show(colours, offset=0, twice=False):
    n = len(strip)
    strip.fill(OFF)
    for i, colour in enumerate(colours):
        strip[(i + offset) % n] = colour
    strip.write(twice)


def fetch_colours():
    """Fetch the half-hours the layout needs: the history, plus the current
    half-hour (a forecast) when there's a now group. Live, they end now; or at
    the time set on the phone. Returns the string's colours and the newest
    half-hour's index."""
    lay = control.layout()
    periods = lay["history"] + (1 if lay["now"] else 0)
    end = control.end_time()
    if not end:
        end = time.time() + (PERIOD_S if lay["now"] else 0)   # include the half-hour in progress
    url = intensity_url(end, periods)
    print("Fetching", url)
    gc.collect()
    response = requests.get(url, headers={"Accept": "application/json"}, timeout=20)
    try:
        if response.status_code != 200:
            raise RuntimeError("API returned status %d" % response.status_code)
        entries = response.json().get("data")
    finally:
        response.close()
    if not entries:
        raise RuntimeError("API returned no data")
    _carbon["indexes"] = [(entry.get("intensity") or {}).get("index") for entry in entries[-periods:]]
    counts = {}
    for index in _carbon["indexes"]:
        counts[index] = counts.get(index, 0) + 1
    print("Periods by index:", counts, "| layout:", lay)
    latest = (entries[-1].get("intensity") or {}).get("index")
    del entries
    gc.collect()
    print("Brightness", brightness())
    return carbon_colours(), latest


_carbon = {"indexes": None}   # the latest periods' indexes, to redraw at a new brightness


def carbon_colours():
    """One colour per light, laid out as control.layout() says: a dark lead,
    the history oldest first, a dark gap, then the now group."""
    level = brightness()
    lay = control.layout()
    indexes = _carbon["indexes"]
    frame = [OFF] * lay["total"]
    if lay["now"] and indexes:
        now = scale(INDEX_COLOURS.get(indexes[-1], OFF), level)
        for i in range(lay["total"] - lay["now"], lay["total"]):
            frame[i] = now
        indexes = indexes[:-1]
    history = indexes[-lay["history"]:] if lay["history"] else []
    start = lay["lead"] + lay["history"] - len(history)   # short data: oldest lights stay dark
    for k, index in enumerate(history):
        frame[start + k] = scale(INDEX_COLOURS.get(index, OFF), level)
    return frame


def hold(seconds):
    """Keep the current colours on the string for `seconds`, resending them
    every REWRITE_S. The LEDs go dark if their 5 V supply dips, as it can on a
    computer's USB port, and only light again when they get fresh data.
    Returns early if a new mode arrives from the phone."""
    deadline = time.ticks_add(time.ticks_ms(), int(seconds * 1000))
    every = EXTERNAL_REWRITE_S if control.external_supply() else REWRITE_S
    next_write = time.ticks_add(time.ticks_ms(), every * 1000)
    while not control.changed:
        remaining = time.ticks_diff(deadline, time.ticks_ms())
        if remaining <= 0:
            return
        web.sleep(min(remaining, 250) / 1000)
        if control.restyle:   # new brightness from the phone: redraw now
            control.restyle = False
            if _carbon["indexes"] is not None:
                show(carbon_colours(), twice=True)
        if getattr(control, "replay", False):   # the phone asked to see the slide again
            control.replay = False
            if _carbon["indexes"] is not None:
                animate(carbon_colours())
                next_write = time.ticks_add(time.ticks_ms(), every * 1000)
        if getattr(control, "repair", False):   # the radio was busy: resend soon, in case it garbled the string
            control.repair = False
            soon = time.ticks_add(time.ticks_ms(), REPAIR_S * 1000)
            if time.ticks_diff(next_write, soon) > 0:
                next_write = soon
        if time.ticks_diff(time.ticks_ms(), next_write) >= 0:
            strip.write(True)
            next_write = time.ticks_add(time.ticks_ms(), every * 1000)


def animate(colours, seconds=None):
    """Slide the pattern in from the first light: the newest half-hour enters
    there and travels to the last light, the older ones following it, until
    every light is in place. Moves several lights a step on a long string, so
    it takes about `seconds` whatever the length."""
    seconds = SLIDE_S if seconds is None else seconds
    n = len(colours)
    frames = max(1, int(seconds / SLIDE_FRAME_S))
    step = max(1, -(-n // frames))   # lights moved per frame, rounded up
    shown = 0
    while seconds > 0 and shown < n:
        if control.changed:
            return
        if control.restyle:
            control.restyle = False
            colours = carbon_colours()
        shown = min(n, shown + step)
        show(colours[n - shown:])    # the newest `shown`, from the first light
        web.sleep(SLIDE_FRAME_S)
    show(colours, twice=True)  # settle with the oldest period on the first LED


def run_pattern(mode, seconds):
    """Run one of the patterns in effects.py for `seconds`, or until a new
    mode arrives from the phone."""
    name, _, arg = mode.partition(":")
    if name == "find":   # may light past the set count, up to the longest string allowed
        strip.set_length(control.MAX_COUNT)
    pattern = effects.PATTERNS[name](len(strip), brightness(), arg)
    deadline = time.ticks_add(time.ticks_ms(), int(seconds * 1000))
    step = 0
    while not control.changed and time.ticks_diff(deadline, time.ticks_ms()) > 0:
        if control.restyle:   # new brightness from the phone: same pattern, redrawn brighter or dimmer
            control.restyle = False
            pattern = effects.PATTERNS[name](len(strip), brightness(), arg)
        pattern.frame(strip, step)
        strip.write()
        step += 1
        web.sleep(pattern.DELAY_S)
    strip.set_length(LED_COUNT)


_net = {"serving": False, "clock": None, "chores": None}


def network_chores():
    """Join WiFi, start the web page, set the clock and install any new code
    from GitHub. Raises if something fails."""
    _net["chores"] = time.ticks_ms()
    remote.connect_wifi()
    if not _net["serving"] and getattr(config, "WEB_PAGE", True):
        _net["serving"] = web.start(getattr(config, "WEB_PORT", 80))
        if _net["serving"]:
            print("Web page at http://%s/" % remote.wlan.ifconfig()[0])
    if _net["clock"] is None or time.time() - _net["clock"] > NTP_RESYNC_S:
        set_clock()
        _net["clock"] = time.time()
    remote.check_for_update()  # restarts the Pico if it installs new code


def show_carbon():
    """Fetch the latest periods, show them and hold them until just after the
    next half-hour starts. Returns True once it has shown fresh data."""
    try:
        network_chores()
        colours, latest = fetch_colours()
    except Exception as error:  # keep the current display and try again
        print("Update failed:", error)
        status_failed()
        hold(RETRY_DELAY_S)
        return False

    remote.confirm()  # a full refresh worked, so keep any newly installed code
    status_ok(latest)
    animate(colours)

    # Hold the display until shortly after the next half-hour begins.
    now = time.time()
    wait = PERIOD_S - now % PERIOD_S + SETTLE_S
    print("Next update in", wait, "seconds")
    hold(wait)
    return True


def show_pattern(mode):
    """Run a pattern, keeping up the network chores every half-hour."""
    last = _net["chores"]
    if last is None or time.ticks_diff(time.ticks_ms(), last) > PERIOD_S * 1000:
        try:
            network_chores()
            remote.confirm()  # the new code runs and reached GitHub: keep it
        except Exception as error:  # the pattern doesn't need the network
            print("Network chores failed:", error)
    print("Showing", mode)
    run_pattern(mode, PERIOD_S)


def main():
    control.start()
    show([])  # clear whatever the string powered up showing
    while True:
        if control.restart:  # a new light count: the string is set up at start-up
            print("Restarting for", control.led_count(), "lights")
            show([])  # clear the old length first, in case the string got shorter
            time.sleep(0.5)
            # leave WiFi cleanly so the router lets the board straight back in;
            # boards with an older remote.py (it never updates itself) just reset
            getattr(remote, "restart", machine.reset)()
        mode = control.take()
        if mode == "carbon":
            show_carbon()
        else:
            show_pattern(mode)


if __name__ == "__main__":
    main()
