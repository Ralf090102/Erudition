"""The context bar's five colours, told apart by colour-blind eyes.

For the built-in default theme, in light and dark, on the canvas and on the
panel, each colour is seen as with protanopia, deuteranopia and tritanopia
(Machado, Oliveira and Fernandes 2009, severity 1, applied to linear sRGB),
and each neighbour in the bar's order must stay at least `MIN_DELTA_E` apart
(CIEDE2000). The table is printed; a miss exits 1.

  python scripts/palette_check.py
  python scripts/palette_check.py --colours '#ededf0,#e3a548,#6fb1ea,#86cfa4,#77777f'
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from erudition import themes  # noqa: E402

MIN_DELTA_E = 12.0
SIMULATIONS = {
    "protanopia": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    "deuteranopia": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
    "tritanopia": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900)),
}
LABELS = ("conversation", "tools", "servers", "memory", "system")

Lab = tuple[float, float, float]


def _linear(colour: str) -> tuple[float, float, float]:
    def one(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return one(int(colour[1:3], 16) / 255), one(int(colour[3:5], 16) / 255), one(int(colour[5:7], 16) / 255)


def seen(colour: str, kind: str | None) -> tuple[float, float, float]:
    rgb = _linear(colour)
    if kind is None:
        return rgb
    return tuple(min(max(sum(m * c for m, c in zip(row, rgb, strict=True)), 0.0), 1.0)  # type: ignore[return-value]
                 for row in SIMULATIONS[kind])


def lab(rgb: tuple[float, float, float]) -> Lab:
    r, g, b = rgb
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883

    def f(t: float) -> float:
        return t ** (1 / 3) if t > (6 / 29) ** 3 else t / (3 * (6 / 29) ** 2) + 4 / 29
    return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


def delta_e(one: Lab, two: Lab) -> float:
    """CIEDE2000 (Sharma, Wu and Dalal 2005)."""
    l1, a1, b1 = one
    l2, a2, b2 = two
    c_mean = (math.hypot(a1, b1) + math.hypot(a2, b2)) / 2
    g = 0.5 * (1 - math.sqrt(c_mean ** 7 / (c_mean ** 7 + 25 ** 7)))
    a1, a2 = a1 * (1 + g), a2 * (1 + g)
    c1, c2 = math.hypot(a1, b1), math.hypot(a2, b2)
    h1 = math.degrees(math.atan2(b1, a1)) % 360 if c1 else 0.0
    h2 = math.degrees(math.atan2(b2, a2)) % 360 if c2 else 0.0
    dh = 0.0 if c1 * c2 == 0 else (h2 - h1 + 180) % 360 - 180
    dl, dc = l2 - l1, c2 - c1
    big_dh = 2 * math.sqrt(c1 * c2) * math.sin(math.radians(dh / 2))
    l_mean, c_mean = (l1 + l2) / 2, (c1 + c2) / 2
    if c1 * c2 == 0:
        h_mean = h1 + h2
    elif abs(h1 - h2) <= 180:
        h_mean = (h1 + h2) / 2
    else:
        h_mean = (h1 + h2 + 360) / 2 if h1 + h2 < 360 else (h1 + h2 - 360) / 2
    t = (1 - 0.17 * math.cos(math.radians(h_mean - 30)) + 0.24 * math.cos(math.radians(2 * h_mean))
         + 0.32 * math.cos(math.radians(3 * h_mean + 6)) - 0.20 * math.cos(math.radians(4 * h_mean - 63)))
    sl = 1 + 0.015 * (l_mean - 50) ** 2 / math.sqrt(20 + (l_mean - 50) ** 2)
    sc, sh = 1 + 0.045 * c_mean, 1 + 0.015 * c_mean * t
    rt = (-2 * math.sqrt(c_mean ** 7 / (c_mean ** 7 + 25 ** 7))
          * math.sin(math.radians(60 * math.exp(-(((h_mean - 275) / 25) ** 2)))))
    return math.sqrt((dl / sl) ** 2 + (dc / sc) ** 2 + (big_dh / sh) ** 2 + rt * (dc / sc) * (big_dh / sh))


def gaps(colours: list[str], kind: str | None) -> list[float]:
    labs = [lab(seen(c, kind)) for c in colours]
    return [delta_e(labs[i], labs[i + 1]) for i in range(len(labs) - 1)]


def sets() -> dict[str, list[str]]:
    theme = themes.BUILT_IN[themes.DEFAULT]
    found = {}
    for appearance in themes.APPEARANCES:
        colours = themes.palette(theme, appearance)
        found[f"{appearance} on canvas"] = [colours[role] for role in themes.BARS]
        found[f"{appearance} on panel"] = [colours[role] for role in themes.PANEL_BARS]
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--colours", help="five hex colours, comma-separated, in the bar's order, in place of the theme's")
    args = parser.parse_args(argv)
    checked = {"given": args.colours.split(",")} if args.colours else sets()
    neighbours = " ".join(f"{a[:5]}-{b[:5]}".rjust(12) for a, b in zip(LABELS, LABELS[1:], strict=False))
    print(f"CIEDE2000 between neighbours; a miss is under {MIN_DELTA_E:g}.\n")
    print(f"{'set':<18} {'seen as':<13} {neighbours}")
    misses = 0
    for name, colours in checked.items():
        print(f"{name:<18} {'colours':<13} " + " ".join(c.rjust(12) for c in colours))
        for kind in (None, *SIMULATIONS):
            row = gaps(colours, kind)
            low = [d < MIN_DELTA_E for d in row]
            misses += sum(low) if kind else 0
            print(f"{'':<18} {kind or 'normal':<13} " + " ".join(f"{d:5.1f}{' miss' if bad else '':5}".rjust(12)
                                                                  for d, bad in zip(row, low, strict=True)))
    print(f"\n{misses} miss{'es' if misses != 1 else ''}.")
    return 1 if misses else 0


if __name__ == "__main__":
    sys.exit(main())
