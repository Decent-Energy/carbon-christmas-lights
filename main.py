"""Start-up file for the Pico 2 W: MicroPython runs main.py at power-up.

It hands over to remote.py, which loads the lights program (clearing the
string), joins WiFi, picks up any new code and then runs the lights program
in lights.py.
"""
import machine

# Hold the string's data line low straight away. Until the lights program
# takes it over, the pin floats (and on the RP2350 an input can sit at about
# 2 V), so a string on its own power supply would show random colours.
try:
    import config
    machine.Pin(config.LED_PIN, machine.Pin.OUT, value=0)
except Exception:
    pass

import remote

remote.launch()
