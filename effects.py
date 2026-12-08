"""Patterns other than the carbon display, picked from the phone page.

Each pattern is a class built with (LED count, brightness, argument) whose
frame(strip, step) fills the strip for one step of the animation; lights.py
writes the strip out and waits DELAY_S between steps. Colours are already
dimmed to the brightness, as the carbon colours are.
"""
import random

WARM_WHITE = (255, 140, 40)


def scaled(colour, level):
    return (int(colour[0] * level), int(colour[1] * level), int(colour[2] * level))


def hsv(h, s, v):
    """Hue 0-1 (wraps), saturation and value 0-1, to an (r, g, b) tuple."""
    h = (h % 1.0) * 6
    i = int(h)
    f = h - i
    p, q, t = v * (1 - s), v * (1 - f * s), v * (1 - (1 - f) * s)
    r, g, b = ((v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q))[i % 6]
    return (int(r * 255), int(g * 255), int(b * 255))


class Rainbow:
    """The whole spectrum along the string, drifting slowly."""
    DELAY_S = 0.04

    def __init__(self, count, level, arg):
        self.count, self.level = count, level

    def frame(self, strip, step):
        n, v, shift = self.count, self.level, step * 0.004
        for i in range(n):
            strip[i] = hsv(i / n + shift, 1, v)


class Twinkle:
    """Dim warm white with lights brightening and fading at random."""
    DELAY_S = 0.04

    def __init__(self, count, level, arg):
        self.level = level
        self.glow = [0.0] * count

    def frame(self, strip, step):
        glow, level = self.glow, self.level
        for _ in range(2):
            i = random.randrange(len(glow))
            if glow[i] < 0.05:
                glow[i] = 1.0
        for i in range(len(glow)):
            g = glow[i]
            strength = 0.12 + 0.88 * g
            strip[i] = scaled(WARM_WHITE, level * strength)
            glow[i] = g * 0.93


class Fire:
    """Flickering reds, oranges and yellows, like embers."""
    DELAY_S = 0.05

    def __init__(self, count, level, arg):
        self.level = level
        self.heat = [random.random() for _ in range(count)]

    def frame(self, strip, step):
        heat, level = self.heat, self.level
        for i in range(len(heat)):
            # drift each light towards a new random heat, so it flickers smoothly
            h = heat[i] * 0.7 + random.random() * 0.3
            heat[i] = h
            strip[i] = (int(255 * level * (0.3 + 0.7 * h)), int(150 * level * h * h), 0)


class Christmas:
    """Blocks of red and green walking along the string."""
    DELAY_S = 0.15
    BLOCK = 5

    def __init__(self, count, level, arg):
        self.count = count
        self.red = scaled((255, 0, 0), level)
        self.green = scaled((0, 200, 0), level)

    def frame(self, strip, step):
        block = self.BLOCK
        for i in range(self.count):
            strip[i] = self.red if ((i + step) // block) % 2 else self.green


class Solid:
    """Every light one colour, given as six hex digits, e.g. solid:ff8800."""
    DELAY_S = 1

    def __init__(self, count, level, arg):
        try:
            colour = (int(arg[0:2], 16), int(arg[2:4], 16), int(arg[4:6], 16))
        except (ValueError, IndexError):
            colour = WARM_WHITE
        self.colour = scaled(colour, level)

    def frame(self, strip, step):
        strip.fill(self.colour)


class Off:
    """All lights off."""
    DELAY_S = 1

    def __init__(self, count, level, arg):
        pass

    def frame(self, strip, step):
        strip.fill((0, 0, 0))


class Find:
    """For finding the end of the string: light number N (from 1) bright
    white, with every tenth light glowing faintly blue to help count."""
    DELAY_S = 0.5

    def __init__(self, count, level, arg):
        self.target = int(arg) - 1
        self.white = scaled((255, 255, 255), max(level, 0.3))
        self.mark = scaled((0, 40, 255), max(level, 0.3) * 0.15)

    def frame(self, strip, step):
        strip.fill((0, 0, 0))
        for i in range(9, len(strip), 10):
            strip[i] = self.mark
        strip[self.target] = self.white


class Tags:
    """Where to tie the day tags: the light for each whole day back from now
    bright white, the now group green, the history very dim so you can see
    where it runs, and the lead and gap off."""
    DELAY_S = 1

    def __init__(self, count, level, arg):
        import control
        self.lay = control.layout()
        self.marks = control.day_marks()
        level = max(level, 0.3)
        self.mark = scaled((255, 255, 255), level)
        self.dim = scaled(WARM_WHITE, level * 0.06)
        self.now = scaled((0, 255, 0), level * 0.5)

    def frame(self, strip, step):
        lay = self.lay
        strip.fill((0, 0, 0))
        for i in range(lay["lead"], lay["lead"] + lay["history"]):
            strip[i] = self.dim
        for i in range(lay["total"] - lay["now"], lay["total"]):
            strip[i] = self.now
        for i in self.marks:
            strip[i] = self.mark


PATTERNS = {
    "rainbow": Rainbow,
    "twinkle": Twinkle,
    "fire": Fire,
    "christmas": Christmas,
    "solid": Solid,
    "off": Off,
    "find": Find,
    "tags": Tags,
}
