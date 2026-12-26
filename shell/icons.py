"""The icons of our apps. They come from four real icon packs; each theme takes the pack that suits it and gets it in its own colors."""
import math, re

import themes

PACKS = themes.ASSETS / "packs"
OURS = {"nord": "papirus", "gruvbox": "papirus", "everforest": "papirus", "flexoki-light": "papirus", "retro-82": "papirus", "miasma": "papirus",
        "tokyo-night": "whitesur", "ristretto": "whitesur", "ethereal": "whitesur", "matte-black": "whitesur", "vantablack": "whitesur", "last-horizon": "whitesur",
        "catppuccin": "colloid", "catppuccin-latte": "colloid", "kanagawa": "colloid", "hackerman": "colloid", "jade-horse": "colloid", "rose-pine": "colloid",
        "white": "mactahoe", "solitude": "mactahoe", "lumon": "mactahoe", "starship": "mactahoe", "lupine": "mactahoe"}
COLOR = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})(?![0-9a-zA-Z])(?!\))")


def to_lch(c):
    """A color as lightness, strength and hue the way eyes see them (Oklab)."""
    r, g, b = ((v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4) for v in (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    l, m, s = (.4122214708 * r + .5363325363 * g + .0514459929 * b) ** (1 / 3), (.2119034982 * r + .6806995451 * g + .1073969566 * b) ** (1 / 3), (.0883024619 * r + .2817188376 * g + .6299787005 * b) ** (1 / 3)
    x, y = 1.9779984951 * l - 2.428592205 * m + .4505937099 * s, .0259040371 * l + .7827717662 * m - .808675766 * s
    return .2104542553 * l + .793617785 * m - .0040720468 * s, math.hypot(x, y), math.atan2(y, x)


def from_lch(light, strength, hue):
    x, y = strength * math.cos(hue), strength * math.sin(hue)
    l, m, s = (light + .3963377774 * x + .2158037573 * y) ** 3, (light - .1055613458 * x - .0638541728 * y) ** 3, (light - .0894841775 * x - 1.291485548 * y) ** 3
    out = 4.0767416621 * l - 3.3077115913 * m + .2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s, -.0041960863 * l - .7034186147 * m + 1.707614701 * s
    return "#" + "".join(f"{round(255 * min(1, max(0, v * 12.92 if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055))):02x}" for v in out)


class Paint:
    """Turns any color of a pack into the one that plays its part in the theme."""
    def __init__(self, colors):
        ends = sorted((colors["darker_background"], colors["bright_foreground"]), key=themes.light)
        (l0, *a), (l1, *b) = map(to_lch, ends)
        self.dark, self.bright = (min(l0, .27), *a), (max(l1, .93), *b)  # soft text colors would make gray soup of the icons
        self.inks = [to_lch(colors[k]) for k in ("red", "orange", "yellow", "green", "cyan", "blue", "magenta", "accent") if k in colors]
        self.known = {}

    def __call__(self, color):
        if color not in self.known:
            self.known[color] = self.turn("#" + "".join(ch * 2 for ch in color[1:]) if len(color) == 4 else color)
        return self.known[color]

    def turn(self, color):
        light, strength, hue = to_lch(color)
        (l0, s0, h0), (l1, s1, h1) = self.dark, self.bright
        x, y = ((1 - light) * s0 * math.cos(h0) + light * s1 * math.cos(h1)), ((1 - light) * s0 * math.sin(h0) + light * s1 * math.sin(h1))
        gray = l0 + (l1 - l0) * light, x, y
        # the theme's colors, the ones with a similar hue counting most
        near = [(math.exp(4.5 * (math.cos(hue - h) - 1) / .35), l, s * math.cos(h), s * math.sin(h)) for l, s, h in self.inks]
        total = sum(n[0] for n in near) or 1
        l, x, y = (sum(n[0] * n[i] for n in near) / total for i in (1, 2, 3))
        lively = min(1, strength / .11)
        l = min(.98, max(.1, light + (l - .66) * .55))
        mixed = [g + (c - g) * lively for g, c in zip(gray, (l, x, y))]
        return from_lch(mixed[0], math.hypot(*mixed[1:]), math.atan2(mixed[2], mixed[1]))


def pack(theme):
    """The pack that suits a theme. Ours were matched by hand; for the others the colors decide."""
    if theme["id"] in OURS:
        return OURS[theme["id"]]
    c = theme["colors"]
    lively = sum(to_lch(c[k])[1] for k in ("red", "yellow", "green", "magenta", "accent")) / 5
    if theme["mode"] == "light" or lively < .045:
        return "mactahoe"
    _, _, hue = to_lch(c["background"])
    return "papirus" if lively < .1 and math.cos(hue - 1.4) > 0 else "colloid" if lively < .115 else "whitesur"


def has(icon):
    return isinstance(icon, str) and (PACKS / "papirus" / f"{icon}.svg").exists()


def svg(icon, theme):
    """The icon as an SVG in the colors of the theme."""
    turn = Paint(theme["colors"])
    return COLOR.sub(lambda m: turn(m[0]), (PACKS / pack(theme) / f"{icon}.svg").read_text(encoding="utf-8"))
