# Carbon Christmas Lights

A string of 100 fairy lights that shows how clean or dirty Great Britain's
electricity has been over the last 50 hours. Each light is one half-hour.
Green means the power was low-carbon; red means it was carbon-heavy.

Built by [Decent Energy](https://www.decentenergy.io).

## What you are looking at

| Light colour | Code on the web page | Carbon intensity band |
|---|---|---|
| Dark green | DG | Very low |
| Light green | LG | Low |
| Yellow | Y | Moderate |
| Amber | A | High |
| Red | R | Very high |

- The first light on the string is 50 hours ago; the last is the most recent
  half-hour. Read along the string and you are reading two days of the
  electricity grid.
- Every half-hour the lights fetch new data. The pattern runs round the
  string four times to show it has updated, then holds still.
- The Pico also serves a web page that explains, in a sentence or two, why
  the lights are the colour they are right now. See
  [The explainer page](#the-explainer-page).

## Why it is worth a second look

**Electricity is not equally clean all day.** Carbon intensity is the CO₂
released to generate one kilowatt-hour of electricity. In Great Britain it
can be several times higher at one moment than another, depending on what is
generating. The lights make that visible without a single number.

**The weather is written on the tree.** A windy couple of days turns the
string green, because wind farms are doing most of the work. A still, grey
spell under high pressure, which forecasters call anticyclonic gloom, leaves
turbines and solar panels idle; gas power stations fill the gap and the
string turns amber and red. You can often guess the weather of the last two
days from the colours alone.

**You can see the daily rhythm.** Demand peaks in the early evening, when
the last and least efficient power stations are switched on, and falls
overnight. On a mixed day the string shows that as a repeating pattern of
warmer and cooler colours, roughly every 48 lights.

**It makes the case for flexibility.** If the same kettle, car charge or
battery cycle causes less carbon at a green moment than a red one, then
*when* we use electricity matters as much as how much we use. Shifting
demand into the cleaner half-hours is the idea behind Decent Energy's work:
decarbonise energy demand, not just supply.

**It is honest about bad days.** The lights do not flatter. A week of red in
December is a fair picture of how much the grid still leans on gas when the
wind drops, and a good conversation starter about storage, interconnectors
and demand that can move.

Questions the tree tends to prompt:

- Why is it red at teatime and green at 3 am?
- What was the weather doing when that amber stretch happened?
- How much of the string was green this time last year? The bands are set by
  the Carbon Intensity API and tighten year by year as the grid decarbonises.

## Where the data comes from

The [Carbon Intensity API](https://carbonintensity.org.uk/) is run by the
National Energy System Operator. For every half-hour it publishes the carbon
intensity of electricity in Great Britain, in grams of CO₂ per kilowatt-hour,
and sorts it into five bands from "very low" to "very high". It also
publishes the generation mix: how much came from gas, wind, nuclear, solar,
imports and so on. The API is free and needs no account.

The lights use the band for each of the last 100 half-hours. The explainer
page uses the bands and the generation mix.

## How it works

1. At power-up the Pico joins WiFi and sets its clock from the internet.
2. It asks the API for the last 100 half-hours and turns each band into a
   colour.
3. It writes those 100 colours to the LED string, scrolls them round four
   times, then holds them in place.
4. About 90 seconds after each new half-hour begins, it does it again.
5. Between steps it answers requests for the explainer page.
6. If a refresh fails, the string keeps its last colours and the Pico tries
   again a minute later.

| File | What it does |
|---|---|
| `main.py` | Start-up file; hands over to `remote.py` |
| `remote.py` | WiFi, WebREPL and self-updating, then runs the lights |
| `lights.py` | The lights program: fetches the data and drives the string |
| `web.py` | Small web server that serves the explainer page |
| `index.html` | The explainer page |
| `test_leds.py` | Wiring and colour test |
| `wifi_test.py` | WiFi diagnostic |
| `config.py` | Your settings; not in git |

## The explainer page

`index.html` is a single-screen display designed for a foyer monitor, in
Decent Energy's brand style. It shows:

- a headline question, such as "Why are the lights amber and red?"
- a short answer worked out from the live generation mix, for example that
  gas is generating most of the power because there has been little wind
- the current carbon intensity, with a bulb in the matching colour
- the string of 100 lights drawn as one continuous strand, from the oldest
  at the bottom right to the newest at the end of the top row, with tags for
  when it starts, 36, 24, 12 and 6 hours ago, and now; each light is marked
  with its code (DG, LG, Y, A or R) so the colours can be told apart without
  relying on red and green, and a key that gives each code's band with
  its colour name beneath
- where the electricity is coming from right now, headed with the half-hour
  it covers: one bar split by source, running from cleanest to dirtiest like
  the colour key, coloured with the lights' own colours by how carbon-heavy
  each kind is (dark green DG for low carbon, amber A for imports and
  biomass, red R for fossil fuels), with totals for each kind above it

The page fetches its data in the viewer's browser, straight from the Carbon
Intensity API, and refreshes itself every half-hour. The data does not
include the weather, so anything the page says about wind or sun is inferred
from how much the turbines and panels are producing.

Three ways to show it:

- **From Vercel (recommended):** the `site/` folder is a standalone copy of
  the page for hosting on the web. Use this when the board is on an IoT or
  guest network that stops devices talking to each other, which blocks the
  board's own page. See [Hosting on Vercel](#hosting-on-vercel).
- **From the board:** browse to `http://carbon-plasma.local/`, or to the IP
  address the board prints at start-up. The viewing device must be on the
  same network as the board, that network must let devices reach each
  other, and the viewer needs internet access.
- **From a file:** open `index.html` or `site/index.html` in a browser.
  Nothing else is needed.

The page loads its fonts from Google Fonts and falls back to system fonts
without them.

### Hosting on Vercel

The lights and the page both read the Carbon Intensity API directly, so the
hosted page needs nothing from the board and shows the same colours.

1. In Vercel, add a new project and import this repository.
2. Set **Root Directory** to `site`. Leave the framework as **Other** and the
   build and output settings empty: there is no build step.
3. Under **Settings → Git**, set the production branch to the branch you
   deploy from (for example `plasma-2350`).
4. Point the foyer screen at the project's URL.

Or, from the `site` folder, run `vercel --prod` with the Vercel CLI.

`site/index.html` is separate from the board's `index.html`, so it can grow
without regard to the board's memory. A screen left open reloads the page
once a day to pick up new deployments. `site/vercel.json` sets the security
headers; if the page starts loading anything from a new domain, add it to
the `Content-Security-Policy` there.

## Hardware

This branch (`plasma-2350`) is for the Pimoroni Plasma 2350 W. The
Raspberry Pi Pico 2 W version, with its separate power wiring, is on the
other branch.

- [Pimoroni Plasma 2350 W](https://shop.pimoroni.com/products/plasma-2350-w):
  the same RP2350 chip and WiFi as a Pico 2 W, with a USB-C socket and screw
  terminals for the LED string
- A 5 V WS2812B fairy string: 100 LEDs, 10 m
- A USB-C charger rated 5 V 3 A, and a USB-C cable

One USB-C cable powers the board and the string. The board's USB-C input is
limited to 3 A, which covers these lights up to a `BRIGHTNESS` of about
0.85. At the default 0.5 the string draws under 2 A.

## Wiring

| String wire | Board screw terminal |
|---|---|
| 5 V | `5V` |
| Data | `DA` (GP15) |
| Ground | `-` |

The `CL` terminal is not used. Check which wire is which on your string
before connecting; colours vary between makers.

- If the far end of the string dims or changes colour, lower `BRIGHTNESS`.
- Plugging the board into a computer powers the string from that computer's
  USB port, which may supply well under 1 A. For testing that way, lower
  `BRIGHTNESS` to about 0.2; use the charger for normal running.

## Setup

1. Put the board in bootloader mode: hold **BOOT** and tap **RST**. A drive
   called `RP2350` appears.
2. Download the latest Plasma 2350 W firmware from
   <https://github.com/pimoroni/plasma/releases/latest>. Take the file whose
   name starts `plasma_2350_w` and does **not** end `-with-filesystem`, and
   drag it onto the drive.
3. Copy `config.example.py` to `config.py` and set the WiFi name and password.
4. Copy the code, the page and your config to the board, with Thonny or:

   ```bash
   mpremote cp main.py remote.py lights.py web.py index.html test_leds.py wifi_test.py config.py :
   ```

5. Check the wiring and colours: `mpremote run test_leds.py` wipes the string
   red, green, blue, then shows each carbon intensity colour in turn and all
   of them side by side. If red and green are swapped, change `COLOUR_ORDER`
   in `config.py` between `"RGB"` and `"GRB"`.
6. Reset the board (`mpremote reset`, or tap **RST**). `main.py` starts on its
   own at power-up.

The board's small status light shows green: blinking while joining WiFi,
steady while updates succeed, and off if an update fails (it retries every
minute). If it never connects, `mpremote run wifi_test.py` shows whether the
network is in range and where joining fails.

The board joins 2.4 GHz networks that use a shared password (WPA2 or WPA3
Personal). It cannot join networks that need a username as well as a
password, such as eduroam, or ones with a sign-in web page.

## Updating without a cable

Both methods are off until you add their settings to `config.py` (see
`config.example.py`) and copy it to the Pico once over USB.

### Self-update from GitHub

Set `UPDATE_REPO` and `UPDATE_BRANCH`, plus `GITHUB_TOKEN` if the repo is
private (a fine-grained token with read-only Contents access to this repo).
At power-up and before each half-hourly refresh, the Pico compares the
branch's latest commit with the one it is running. If it differs, it
downloads the files listed in `update_files.txt` and restarts.

- Push to the branch, then wait up to half an hour or power-cycle the Pico.
- Code with a syntax error is refused. Code that crashes, or that hasn't
  completed a refresh within three starts, is replaced by the previous
  version, and that commit is skipped until a newer one arrives.
- `main.py`, `remote.py` and `config.py` are never updated this way.
- GitHub becomes the source of truth: files copied by hand are overwritten
  by the next commit.

### WebREPL

Set `WEBREPL_PASSWORD` (4 to 9 characters). The Pico then accepts file
uploads and a remote prompt from computers on the same network, at
`carbon-plasma.local` or the IP address it prints at start-up.

Get `webrepl_cli.py` from <https://github.com/micropython/webrepl>, then:

```bash
python webrepl_cli.py -p YOUR_PASSWORD lights.py carbon-plasma.local:/lights.py
```

Restart the Pico to run the new file: open the prompt with
`python webrepl_cli.py -p YOUR_PASSWORD carbon-plasma.local`, press Ctrl-C,
then enter `import machine; machine.reset()`.

WebREPL is unencrypted and guarded only by that password, so use it on a
network you trust.
