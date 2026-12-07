"""Choosing what the lights show, from a phone over Bluetooth.

The board advertises a Bluetooth Low Energy service with one characteristic,
the mode. control.html (hosted with the explainer page) connects to it from
Chrome on Android and writes a mode name such as "rainbow", or "solid:ff8800"
for one colour. The mode is kept in mode.txt, so it survives a restart.

Bluetooth is used because some networks (guest and IoT ones) stop phones
reaching devices on the same WiFi. It reaches about 10 metres.

lights.py calls start() once, checks `changed` between animation steps, and
calls take() to pick up a new mode.
"""
import config

try:
    import bluetooth
except ImportError:  # firmware without Bluetooth: the saved mode still applies
    bluetooth = None

MODES = ("carbon", "rainbow", "twinkle", "fire", "christmas", "solid", "off")
MODE_FILE = "mode.txt"

# Made up for this project; control.html uses the same ones.
SERVICE_UUID = "c4b0a7e0-5d1f-4c2a-9a37-1f0e6c3b2a10"
MODE_UUID = "c4b0a7e1-5d1f-4c2a-9a37-1f0e6c3b2a10"

_IRQ_CENTRAL_CONNECT = 1
_IRQ_CENTRAL_DISCONNECT = 2
_IRQ_GATTS_WRITE = 3

mode = "carbon"
changed = False     # set when the phone picks a new mode; cleared by take()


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
    return not arg


def _load():
    global mode
    try:
        with open(MODE_FILE) as f:
            text = f.read().strip()
    except OSError:
        return
    if valid(text):
        mode = text


def take():
    """Clear `changed` and save the mode. Returns the mode to show."""
    global changed
    if changed:
        changed = False
        try:
            with open(MODE_FILE, "w") as f:
                f.write(mode)
        except OSError as error:
            print("Could not save the mode:", error)
    return mode


def _field(kind, value):
    return bytes((len(value) + 1, kind)) + value


class _Peripheral:
    def __init__(self, name):
        self._ble = bluetooth.BLE()
        self._ble.active(True)
        self._ble.config(gap_name=name)
        self._ble.irq(self._irq)
        characteristic = (bluetooth.UUID(MODE_UUID),
                          bluetooth.FLAG_READ | bluetooth.FLAG_WRITE | bluetooth.FLAG_NOTIFY)
        ((self._handle,),) = self._ble.gatts_register_services(
            ((bluetooth.UUID(SERVICE_UUID), (characteristic,)),))
        self._ble.gatts_set_buffer(self._handle, 32)
        self._ble.gatts_write(self._handle, mode.encode())
        self._connections = set()
        # The service UUID goes in the advert, so the page can find the board;
        # the name won't fit alongside it, so it goes in the scan response.
        self._adv = _field(0x01, b"\x06") + _field(0x07, bytes(bluetooth.UUID(SERVICE_UUID)))
        self._resp = _field(0x09, name.encode()[:29])
        self._advertise()

    def _advertise(self):
        self._ble.gap_advertise(250000, adv_data=self._adv, resp_data=self._resp, connectable=True)

    def _irq(self, event, data):
        global mode, changed
        if event == _IRQ_CENTRAL_CONNECT:
            self._connections.add(data[0])
        elif event == _IRQ_CENTRAL_DISCONNECT:
            self._connections.discard(data[0])
            self._advertise()
        elif event == _IRQ_GATTS_WRITE and data[1] == self._handle:
            text = bytes(self._ble.gatts_read(self._handle)).decode().strip().lower()
            if valid(text) and text != mode:
                mode = text
                changed = True
                print("Mode from phone:", mode)
            # echo back what the lights are really doing, so the page stays right
            self._ble.gatts_write(self._handle, mode.encode())
            for conn in self._connections:
                try:
                    self._ble.gatts_notify(conn, self._handle)
                except OSError:
                    pass


_peripheral = None
_started = False


def start():
    """Load the saved mode and start Bluetooth. Safe to call more than once."""
    global _peripheral, _started
    if _started:
        return
    _started = True
    _load()
    if not bluetooth or not getattr(config, "BLUETOOTH", True):
        return
    name = getattr(config, "BLUETOOTH_NAME", getattr(config, "HOSTNAME", "carbon-lights"))
    try:
        _peripheral = _Peripheral(name)
        print("Bluetooth control on, as", name)
    except Exception as error:
        print("Bluetooth control not available:", error)
