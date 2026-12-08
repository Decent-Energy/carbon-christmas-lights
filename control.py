"""Choosing what the lights show, from a phone over Bluetooth.

The board advertises a Bluetooth Low Energy service that control.html (hosted
with the explainer page) connects to from Chrome on Android. It has two
characteristics:

- mode: a name such as "rainbow", "solid:ff8800" for one colour,
  "find:120" to light only light 120 while finding the end of the string, or
  "tags" to light the lights where the day tags go. Kept in mode.txt (except
  find and tags), so it survives a restart.
- settings: "count=150" (lights on the string, one half-hour each),
  "brightness=40" (per cent of full output) or "amps=20" (the lights run from
  an external supply of that many amps; 0 for the board's own USB-C) or
  "end=1796700000" (the newest light shows the half-hour ending at this UTC
  time, in seconds since 1970; 0 for live, the latest half-hour), and the
  layout: "hist=336" (half-hours of history; 0 fills the string), "now=20"
  (lights at the far end showing the current half-hour; 0 for none) and
  "gap=1" (unlit lights between the history and the now group). Lights left
  over at the board end stay dark, as a lead to the tree. Kept in
  settings.txt, overriding LED_COUNT and BRIGHTNESS in config.py. The board
  answers with all of them, e.g. "count=150;brightness=40;amps=0;max=56",
  where max is the highest brightness the supply allows for that many lights.

Bluetooth is used because some networks (guest and IoT ones) stop phones
reaching devices on the same WiFi. It reaches about 10 metres.

lights.py reads led_count() and brightness(), calls start() once, checks
`changed` between animation steps, calls take() to pick up a new mode, and
restarts the board when `restart` is set (a new light count).
"""
import config

try:
    import bluetooth
except ImportError:  # firmware without Bluetooth: the saved choices still apply
    bluetooth = None

MODES = ("carbon", "rainbow", "twinkle", "fire", "christmas", "solid", "off", "find", "tags")
UNSAVED = ("find", "tags")   # setup aids: a restart goes back to the last real mode
MODE_FILE = "mode.txt"
SETTINGS_FILE = "settings.txt"

MAX_COUNT = 500          # 250 hours; 400 periods measured at ~160 KB of the board's ~410 KB free
MAX_AMPS = 100
MAX_NOW = 60
MAX_GAP = 10
PERIODS_PER_DAY = 48
EARLIEST_END = 1514764800   # 2018-01-01: the Carbon Intensity API's history starts in late 2017
LATEST_END = 4102444800     # 2100: the board's clock may not be set yet when settings load
BOARD_AMPS = 3           # the Plasma's USB-C input
MAX_BRIGHTNESS = 0.85    # the most on the board's own supply: 100 lights at this level fit in 3 A
# Brightness x lights each amp allows, from that: fewer lights or a bigger
# supply can go brighter, more lights must go dimmer.
PER_AMP = MAX_BRIGHTNESS * 100 / BOARD_AMPS

# Made up for this project; control.html uses the same ones.
SERVICE_UUID = "c4b0a7e0-5d1f-4c2a-9a37-1f0e6c3b2a10"
MODE_UUID = "c4b0a7e1-5d1f-4c2a-9a37-1f0e6c3b2a10"
SETTINGS_UUID = "c4b0a7e2-5d1f-4c2a-9a37-1f0e6c3b2a10"

_IRQ_CENTRAL_CONNECT = 1
_IRQ_CENTRAL_DISCONNECT = 2
_IRQ_GATTS_WRITE = 3

mode = "carbon"
changed = False     # set when the phone picks a new mode; cleared by take()
restart = False     # set when the phone picks a new light count
restyle = False     # set when the brightness or supply changes: redraw at the new brightness
replay = False      # set when the phone asks to see the start-up slide again
repair = False      # set when a phone connects or leaves: resend the colours shortly after,
                    # in case the radio's burst of traffic garbled the string
_saved = {}         # "count", "brightness", "amps" and "end" chosen on the phone


# --- the mode ---------------------------------------------------------------

def valid(text):
    name, _, arg = text.partition(":")
    if name not in MODES:
        return False
    if name == "solid":
        try:
            int(arg, 16)
        except ValueError:
            return False
        return len(arg) == 6
    if name == "find":   # find:N lights only light N, to find the end of the string
        try:
            return 1 <= int(arg) <= MAX_COUNT
        except ValueError:
            return False
    return not arg


def take():
    """Clear `changed` and save the mode. Returns the mode to show. Finding
    the end of the string is not saved, so a restart goes back to the last
    real mode."""
    global changed
    if changed:
        changed = False
        if mode.partition(":")[0] not in UNSAVED:
            _write(MODE_FILE, mode)
    return mode


# --- the settings -----------------------------------------------------------

def led_count():
    return _saved.get("count") or config.LED_COUNT


def supply_amps():
    """The external supply's amps, or 0 when the lights run from the board."""
    return _saved.get("amps", 0)


def layout():
    """Where things go on the string, from the board end: a dark lead, the
    history (oldest first), a gap, then the now group at the far end."""
    total = led_count()
    now = min(_saved.get("now", 0), total)
    gap = min(_saved.get("gap", 0), total - now) if now else 0
    room = total - now - gap
    history = min(_saved.get("hist", 0) or room, room)
    return {"total": total, "lead": room - history, "history": history, "gap": gap, "now": now}


def day_marks():
    """Lights (from 0) showing the half-hour that started 1, 2, 3... days
    before the current one, newest first: where the day tags go."""
    lay = layout()
    newest = lay["lead"] + lay["history"] - 1   # the half-hour just before the current one
    marks = []
    day = 1
    while newest - (PERIODS_PER_DAY * day - 1) >= lay["lead"]:
        marks.append(newest - (PERIODS_PER_DAY * day - 1))
        day += 1
    return marks


def end_time():
    """The UTC time the newest light ends at, or 0 for live."""
    return _saved.get("end", 0)


def external_supply():
    return supply_amps() > 0


def max_brightness(count=None, amps=None):
    """The most the supply allows for this many lights, in whole per cent so
    the page's slider and the board agree. On an external supply the lights
    can go to full brightness if it is big enough."""
    amps = supply_amps() if amps is None else amps
    ceiling = 1.0 if amps else MAX_BRIGHTNESS
    level = PER_AMP * (amps or BOARD_AMPS) / (count or led_count())
    return int(min(ceiling, level) * 100) / 100


def brightness():
    """The chosen brightness, 0 to 1, within what the supply allows."""
    level = _saved.get("brightness")
    if level is None:
        level = config.BRIGHTNESS
    return min(level, max_brightness())


def settings_text():
    lay = layout()
    return "count=%d;brightness=%d;amps=%d;max=%d;end=%d;hist=%d;now=%d;gap=%d" % (
        led_count(), round(brightness() * 100), supply_amps(), int(max_brightness() * 100), end_time(),
        lay["history"] if _saved.get("hist") else 0, lay["now"], lay["gap"])


def _parse(text):
    """Settings from "count=150;brightness=40", ignoring anything invalid."""
    found = {}
    for part in text.replace("\n", ";").split(";"):
        key, _, value = part.strip().partition("=")
        try:
            number = int(value)
        except ValueError:
            continue
        if key == "count" and 1 <= number <= MAX_COUNT:
            found["count"] = number
        elif key == "brightness" and 1 <= number <= 100:
            found["brightness"] = number / 100
        elif key == "amps" and 0 <= number <= MAX_AMPS:
            found["amps"] = number
        elif key == "end" and (number == 0 or EARLIEST_END <= number <= LATEST_END):
            found["end"] = number
        elif key == "hist" and 0 <= number <= MAX_COUNT:
            found["hist"] = number
        elif key == "now" and 0 <= number <= MAX_NOW:
            found["now"] = number
        elif key == "gap" and 0 <= number <= MAX_GAP:
            found["gap"] = number
    return found


def apply_settings(text):
    """Take new settings from the phone. Returns True if anything changed."""
    global changed, restart, restyle
    new = _parse(text)
    if "amps" in new and new["amps"] != supply_amps():
        _saved["amps"] = new["amps"]
        restyle = True   # the brightness limit moves with the supply
    else:
        new.pop("amps", None)
    if "end" in new and new["end"] != end_time():
        _saved["end"] = new["end"]
        changed = True   # fetch and show the new stretch of time
    else:
        new.pop("end", None)
    for key in ("hist", "now", "gap"):
        if key in new and new[key] != _saved.get(key, 0):
            _saved[key] = new[key]
            changed = True   # fetch and lay out the string again
        else:
            new.pop(key, None)
    if "brightness" in new and new["brightness"] != brightness():
        _saved["brightness"] = min(new["brightness"], max_brightness(new.get("count")))
        restyle = True   # redraw the current mode at the new brightness
    if "count" in new and new["count"] != led_count():
        _saved["count"] = new["count"]
        restart = changed = True   # the string is set up once, at start-up
    else:
        new.pop("count", None)
    if new:
        _write(SETTINGS_FILE, "count=%d;brightness=%d;amps=%d;end=%d;hist=%d;now=%d;gap=%d" % (
            led_count(), round(brightness() * 100), supply_amps(), end_time(),
            _saved.get("hist", 0), _saved.get("now", 0), _saved.get("gap", 0)))
        print("Settings from phone:", settings_text())
    return bool(new)


# --- files ------------------------------------------------------------------

def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def _write(path, text):
    try:
        with open(path, "w") as f:
            f.write(text)
    except OSError as error:
        print("Could not save", path, error)


def _load():
    global mode
    text = _read(MODE_FILE)
    if text and valid(text):
        mode = text
    text = _read(SETTINGS_FILE)
    if text:
        _saved.update(_parse(text))


_load()  # now, so lights.py sets up the string with the saved light count


# --- Bluetooth --------------------------------------------------------------

def _field(kind, value):
    return bytes((len(value) + 1, kind)) + value


class _Peripheral:
    def __init__(self, name):
        self._ble = bluetooth.BLE()
        self._ble.active(True)
        self._ble.config(gap_name=name)
        self._ble.irq(self._irq)
        flags = bluetooth.FLAG_READ | bluetooth.FLAG_WRITE | bluetooth.FLAG_NOTIFY
        ((self._mode, self._settings),) = self._ble.gatts_register_services(
            ((bluetooth.UUID(SERVICE_UUID),
              ((bluetooth.UUID(MODE_UUID), flags), (bluetooth.UUID(SETTINGS_UUID), flags))),))
        self._ble.gatts_set_buffer(self._mode, 32)
        self._ble.gatts_set_buffer(self._settings, 128)
        self._ble.gatts_write(self._mode, mode.encode())
        self._ble.gatts_write(self._settings, settings_text().encode())
        self._connections = set()
        # The service UUID goes in the advert, so the page can find the board;
        # the name won't fit alongside it, so it goes in the scan response.
        self._adv = _field(0x01, b"\x06") + _field(0x07, bytes(bluetooth.UUID(SERVICE_UUID)))
        self._resp = _field(0x09, name.encode()[:29])
        self._advertise()

    def _advertise(self):
        self._ble.gap_advertise(250000, adv_data=self._adv, resp_data=self._resp, connectable=True)

    def _publish(self, handle, text):
        """Set a value and tell connected phones, so their page stays right."""
        self._ble.gatts_write(handle, text.encode())
        for conn in self._connections:
            try:
                self._ble.gatts_notify(conn, handle)
            except OSError:
                pass

    def _irq(self, event, data):
        global mode, changed, repair, replay
        if event == _IRQ_CENTRAL_CONNECT:
            self._connections.add(data[0])
            repair = True
        elif event == _IRQ_CENTRAL_DISCONNECT:
            self._connections.discard(data[0])
            self._advertise()
            repair = True
        elif event == _IRQ_GATTS_WRITE and data[1] == self._mode:
            text = bytes(self._ble.gatts_read(self._mode)).decode().strip().lower()
            if text == "replay":   # run the start-up slide again; from another mode, carbon slides in anyway
                if mode == "carbon":
                    replay = True
                else:
                    text = "carbon"
            if valid(text) and text != mode:
                mode = text
                changed = True
                print("Mode from phone:", mode)
            self._publish(self._mode, mode)
        elif event == _IRQ_GATTS_WRITE and data[1] == self._settings:
            apply_settings(bytes(self._ble.gatts_read(self._settings)).decode())
            self._publish(self._settings, settings_text())


_peripheral = None


def start():
    """Start Bluetooth. Safe to call more than once."""
    global _peripheral
    if _peripheral or not bluetooth or not getattr(config, "BLUETOOTH", True):
        return
    name = getattr(config, "BLUETOOTH_NAME", getattr(config, "HOSTNAME", "carbon-lights"))
    try:
        _peripheral = _Peripheral(name)
        print("Bluetooth control on, as", name)
    except Exception as error:
        print("Bluetooth control not available:", error)
