# Settings for the Pimoroni Plasma 2350 W.
# Copy this file to config.py, fill it in, and copy config.py to the board.
# config.py is git-ignored so the WiFi password stays out of the repo.

WIFI_SSID = "your-network-name"
WIFI_PASSWORD = "your-wifi-password"
WIFI_COUNTRY = "GB"
# Optional: more networks to fall back on, tried in order after the one above
# when it's out of range or won't let the board join.
# WIFI_NETWORKS = [("second-network", "its-password")]

LED_PIN = 15         # GP15: the board's DA screw terminal -> string data wire
LED_COUNT = 100      # LEDs on the string, one per half-hour period
BRIGHTNESS = 0.5     # 0.0 to 0.85; the board's USB-C input is limited to 3 A
USB_BRIGHTNESS = 0.2 # used instead while a computer, not a charger, is on the USB port
COLOUR_ORDER = "RGB" # this string is RGB; use "GRB" if test_leds.py shows red and green swapped

# Optional: after each update the pattern slides in from the board end, newest
# half-hour first, then holds. Seconds it takes, whatever the string's length.
# SLIDE_SECONDS = 3             # 0 for no slide

# Optional: on an external supply (set on the phone) the held colours are
# resent this often, to repair any glitch; every 5 s on USB power. They are
# also resent a second after a phone connects or leaves.
# RESEND_SECONDS = 60

# Optional, Plasma only: the status light shows the newest half-hour's colour.
# STATUS_COLOUR = True          # False: plain green light, on while updates work
# STATUS_BRIGHTNESS = 0.3

# --- Remote access and updates (both optional) ---

HOSTNAME = "carbon-plasma"   # the board answers to carbon-plasma.local on most networks

# Web page: the Pico serves index.html, which explains the lights, at
# http://carbon-plasma.local/ (or its IP address). Set to False to switch off.
WEB_PAGE = True

# Bluetooth remote: pick a pattern (carbon, rainbow, twinkle, fire, christmas,
# one colour, off) from control.html in Chrome on Android, within about 10 m.
# Works on networks that stop phones reaching the board over WiFi.
# BLUETOOTH = True
# BLUETOOTH_NAME = "carbon-plasma"   # shown in the phone's chooser; defaults to HOSTNAME

# WebREPL: push files to the Pico over the local network. 4 to 9 characters;
# leave empty to keep it switched off.
WEBREPL_PASSWORD = ""

# Self-update: the Pico installs new commits from this GitHub repo and branch
# at power-up and every half-hour. Leave UPDATE_REPO empty to switch it off.
UPDATE_REPO = ""             # e.g. "Decent-Energy/carbon-christmas-lights"
UPDATE_BRANCH = "plasma-2350"
GITHUB_TOKEN = ""            # private repos only: a token with read-only Contents access
