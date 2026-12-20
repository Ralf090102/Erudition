"""The page's looks: built-in themes, the vault's own theme files, and the
palette each one gives in light and dark.

A theme is shaped like a T3 Code theme: `canvas` and `accent` in hex, from
which every other colour is derived; `colors` overrides single roles, and
`variants.light` or `variants.dark` does that for one appearance. The
top-level `canvas` is where the palette starts (its lightness is kept in
`CANVAS_BAND`); a canvas set by role is used as it is. A theme
holds colours only, so a theme file can't run or load anything.

Every derived pair the page draws passes WCAG AA, whatever the accent: text
4.5:1 on each background it sits on, and 3:1 for the borders of controls,
the focus ring and the context bar's parts. A colour a theme sets itself is
kept as it is, and `Theme.notes` says which pair it lets down.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from .access import AccountView

Appearance = Literal["light", "dark"]
APPEARANCES: tuple[Appearance, ...] = ("light", "dark")
FOLDER = "System/erudition-themes"
"""Where a vault keeps its own themes, one JSON file each."""
DEFAULT = "ridge"
DEFAULT_ACCENT = "#d42a20"
REMOVED = ("erudition", "paper", "slate", "moss", "dusk")
"""Built-ins before 0.18; a kept setting naming one gets `DEFAULT`."""
MAX_BYTES = 64 * 1024
MAX_FILES = 100
MAX_NAME = 40
_HEX = re.compile(r"#(?:[0-9a-fA-F]{3}){1,2}")
_STEM = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,59}")

BARS = ("contextConversation", "contextToolResults", "contextServers", "contextMemory", "contextSystem")
"""The context bar's five groups, in the bar's order."""
PANEL_BARS = tuple(f"panel{bar[0].upper()}{bar[1:]}" for bar in BARS)
"""The same five drawn on the panel."""
ALIASES = {"contextSetup": "contextSystem", "contextNotes": "contextMemory"}
"""0.17's bar roles, each answered by the role that replaced it; a theme
that sets one sets its replacement."""
ROLES = (
    "canvas", "surface", "text", "textMuted", "border", "input", "accent", "accentForeground", "accentSurface",
    "accentFill", "accentFillForeground",
    "focus", "error", "codeBackground", "changeBackground", "searchMatchBackground",
    "panel", "panelText", "panelMuted", "panelAccent", "rule", "ok", *BARS, *PANEL_BARS, *ALIASES,
)
"""Every colour the page uses. Names follow T3 Code's where they mean the
same thing; from `searchMatchBackground` on they are the page's own. The
panel is the one contrasting region of a view (paper on a dark canvas,
near-black on a light one), and the roles named `panel…` are drawn on it.
`accentFill` is the one filled button's ground, with white text in both
appearances; a focus ring on the panel is drawn in `panelAccent`."""

TEXT_ON = {
    "text": ("canvas", "surface", "codeBackground", "changeBackground", "searchMatchBackground", "accentSurface"),
    "textMuted": ("canvas", "surface", "codeBackground"),
    "accent": ("canvas", "surface"),
    "error": ("canvas", "surface"),
    "accentForeground": ("accent",),
    "accentFillForeground": ("accentFill",),
    "canvas": ("text", "error"),
    "panelText": ("panel",),
    "panelMuted": ("panel",),
    "panelAccent": ("panel",),
}
"""Each foreground, with every background the page puts it on (the toast and
the "gone" bar draw the canvas colour on text and on error)."""
SHAPES_ON = {
    "input": ("canvas", "surface"),
    "focus": ("canvas", "surface"),
    "rule": ("canvas", "surface"),
    "ok": ("canvas", "surface"),
    **dict.fromkeys(BARS, ("canvas", "surface")),
    **dict.fromkeys(PANEL_BARS, ("panel",)),
}
"""Each shape that must be seen, with the backgrounds it sits on."""
TEXT_RATIO, SHAPE_RATIO = 4.5, 3.0
CANVAS_BAND: dict[str, tuple[float, float]] = {"light": (0.94, 0.985), "dark": (0.13, 0.27)}
"""The OKLCH lightness a canvas may have: a theme's `canvas` outside it is
moved in, so that text and every tint above it can still be read."""
CANVAS_CHROMA = 0.04
PANEL_FAR = {"light": 0.94, "dark": 0.2}
"""The OKLCH lightness a panel reaches at least (light) or at most (dark)."""


@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    canvas: str | None = None
    accent: str | None = None
    colors: dict[str, str] = field(default_factory=dict)
    variants: dict[str, dict[str, str]] = field(default_factory=dict)
    source: Literal["built-in", "vault"] = "built-in"
    notes: tuple[str, ...] = ()


BUILT_IN = {
    theme.id: theme for theme in (
        Theme("ridge", "Ridge", "#0b0b0c", DEFAULT_ACCENT, variants={"light": {"canvas": "#f4f1ec"}}),
    )
}

ACCENTS = {
    "Red": DEFAULT_ACCENT, "Amber": "#b7791f", "Green": "#3d7a4f", "Blue": "#2f6fdb", "Violet": "#8458d8", "Rose": "#c2416b",
}
"""The swatches the page offers; any other hex colour works too."""


def is_hex(value: object) -> bool:
    return isinstance(value, str) and _HEX.fullmatch(value) is not None




@dataclass(frozen=True)
class Refused:
    """A vault theme file that couldn't be used, and why, in a few words."""

    id: str
    reason: str


def available(vault: Path, view: AccountView | None) -> tuple[list[Theme], list[Refused]]:
    """The built-ins, then the vault's themes that the account may read (all
    of them for personal, `view` None), by name. A broken file is refused
    with a reason; the others still load."""
    found: list[Theme] = []
    refused: list[Refused] = []
    folder = vault / FOLDER
    try:
        files = sorted(p for p in folder.iterdir() if p.suffix.lower() == ".json" and p.is_file())
    except OSError:
        files = []
    for path in files[:MAX_FILES]:
        if not _STEM.fullmatch(path.stem) or (view is not None and not view.may(f"{FOLDER}/{path.name}", "read")):
            continue
        id = f"vault/{path.stem}"
        try:
            found.append(_parsed(id, path))
        except ValueError as exc:
            refused.append(Refused(id, str(exc)))
    return [*BUILT_IN.values(), *sorted(found, key=lambda t: t.name.casefold())], refused


def find(vault: Path, view: AccountView | None, id: str) -> Theme:
    """The theme `id` names when the account may use it, else the default."""
    if id in BUILT_IN or id in REMOVED:
        return BUILT_IN.get(id, BUILT_IN[DEFAULT])
    themes, _ = available(vault, view)
    return next((theme for theme in themes if theme.id == id), BUILT_IN[DEFAULT])


def _parsed(id: str, path: Path) -> Theme:
    try:
        if path.stat().st_size > MAX_BYTES:
            raise ValueError(f"larger than {MAX_BYTES // 1024} KB")
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        raise ValueError("can't be read") from None
    except UnicodeDecodeError:
        raise ValueError("isn't UTF-8 text") from None
    except RecursionError:
        raise ValueError("is nested too deep") from None
    except json.JSONDecodeError as exc:
        raise ValueError(f"isn't JSON (line {exc.lineno})") from None
    if not isinstance(data, dict):
        raise ValueError("isn't a JSON object")
    return theme_from(id, data, "vault")


def theme_from(id: str, data: dict[str, object], source: Literal["built-in", "vault"] = "vault") -> Theme:
    """A theme from a parsed file. A colour that isn't hex refuses the file;
    an unknown key or role is left out, and the theme notes it."""
    notes: list[str] = []
    name = data.get("name", id.rsplit("/", 1)[-1])
    if not isinstance(name, str) or not name.strip():
        raise ValueError("its name isn't text")
    name = " ".join(name.split())[:MAX_NAME]
    for key in ("canvas", "accent"):
        if key in data and not is_hex(data[key]):
            raise ValueError(f"its {key} isn't a hex colour")
    colors = _roles(data.get("colors", {}), "colors", notes)
    raw_variants = data.get("variants", {})
    if not isinstance(raw_variants, dict):
        raise ValueError("its variants aren't an object")
    variants = {}
    for appearance, roles in raw_variants.items():
        if appearance not in APPEARANCES:
            notes.append(f"variant {str(appearance)[:20]!r} isn't light or dark")
            continue
        variants[appearance] = _roles(roles, f"variants.{appearance}", notes)
    unknown = sorted(str(k)[:20] for k in data if k not in {"name", "canvas", "accent", "colors", "variants"})
    if unknown:
        notes.append(f"left out: {', '.join(unknown)}")
    canvas, accent = data.get("canvas"), data.get("accent")
    return Theme(id, name, canvas if isinstance(canvas, str) else None, accent if isinstance(accent, str) else None,
                 colors, variants, source, tuple(notes))


def _roles(value: object, where: str, notes: list[str]) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ValueError(f"its {where} isn't an object")
    roles: dict[str, str] = {}
    for role, colour in value.items():
        if role in ALIASES and is_hex(colour):
            notes.append(f"{where}: {role} is now {ALIASES[role]}")
            roles.setdefault(ALIASES[role], _long(colour))
        elif role not in ROLES:
            notes.append(f"{where}: no role {str(role)[:30]!r}")
        elif not is_hex(colour):
            raise ValueError(f"{where}.{role} isn't a hex colour")
        else:
            roles[role] = _long(colour)  # type: ignore[arg-type]
    return roles




def palette(theme: Theme, appearance: Appearance, accent: str | None = None) -> dict[str, str]:
    """Every role in `ROLES` as `#rrggbb`. `accent` replaces the theme's own.
    Derived colours keep each pair in `TEXT_ON` and `SHAPES_ON` at AA."""
    dark = appearance == "dark"
    own = {**theme.colors, **theme.variants.get(appearance, {})}
    accent_hex = accent if is_hex(accent) else theme.accent or DEFAULT_ACCENT
    accent_lch = _lch(accent_hex)  # type: ignore[arg-type]
    canvas = _canvas(theme, appearance, accent_lch)
    p: dict[str, str] = {}

    def put(role: str, colour: str) -> str:
        p[role] = own.get(role, colour)
        return p[role]

    base = _lch(put("canvas", canvas))
    hue, tint = base[2], min(base[1], 0.02)
    put("surface", _hex((min(base[0] + 0.045, 0.99), tint, hue)) if dark else _hex((min(base[0] + 0.02, 1.0), tint * 0.5, hue)))
    put("codeBackground", _hex((base[0] + (0.085 if dark else -0.035), tint, hue)))
    put("changeBackground", _hex((base[0] + (0.14 if dark else -0.075), tint, hue)))
    put("border", _hex((base[0] + (0.13 if dark else -0.12), tint, hue)))
    put("searchMatchBackground", _hex((0.42, 0.08, 95) if dark else (0.93, 0.09, 95)))
    put("accentSurface", _hex(_mix(base, accent_lch, 0.16 if dark else 0.1)))
    backs = [p["canvas"], p["surface"]]
    put("text", _ensure(_hex((0.94 if dark else 0.21, min(tint, 0.012), hue)), [*backs, p["codeBackground"], p["changeBackground"],
                                                                            p["searchMatchBackground"], p["accentSurface"]], 7.0))
    put("textMuted", _ensure(_hex((0.74 if dark else 0.47, min(tint, 0.015), hue)), [*backs, p["codeBackground"]], TEXT_RATIO))
    put("input", _ensure(_hex((0.5 if dark else 0.62, tint, hue)), backs, SHAPE_RATIO))
    put("accent", _ensure(_hex(accent_lch), backs, TEXT_RATIO))
    put("accentForeground", _on(p["accent"]))
    if contrast(p["accent"], p["accentForeground"]) < TEXT_RATIO and "accent" not in own:
        p["accent"] = _ensure(p["accent"], [p["accentForeground"]], TEXT_RATIO)
    fill = put("accentFill", _ensure(_hex(accent_lch), ["#ffffff"], TEXT_RATIO))
    put("accentFillForeground", "#ffffff" if contrast("#ffffff", fill) >= TEXT_RATIO else _on(fill))
    put("focus", p["accent"])
    put("error", _ensure(_hex((0.72, 0.16, 25) if dark else (0.5, 0.19, 27)), backs, TEXT_RATIO))
    put("rule", _ensure(_hex((0.6 if dark else 0.62, tint, hue)), backs, SHAPE_RATIO))
    put("ok", _ensure(_hex(_GREEN[dark]), backs, SHAPE_RATIO))
    for role, colour in zip(BARS, _bars(dark, hue), strict=True):
        put(role, _ensure(colour, backs, SHAPE_RATIO))
    panel_dark = _luminance(p["canvas"]) >= 0.18
    put("panel", _panel(_canvas(theme, "dark" if panel_dark else "light", accent_lch), panel_dark))
    ground = _lch(p["panel"])
    put("panelText", _ensure(_hex((0.94 if panel_dark else 0.21, min(ground[1], 0.012), ground[2])), [p["panel"]], 7.0))
    put("panelMuted", _ensure(_hex((0.74 if panel_dark else 0.47, min(ground[1], 0.015), ground[2])), [p["panel"]], TEXT_RATIO))
    put("panelAccent", _ensure(_hex(accent_lch), [p["panel"]], TEXT_RATIO))
    for role, colour in zip(PANEL_BARS, _bars(panel_dark, ground[2]), strict=True):
        put(role, _ensure(colour, [p["panel"]], SHAPE_RATIO))
    for old, new in ALIASES.items():
        p[old] = p[new]
    return {role: p[role] for role in ROLES}


def _panel(ground: str, dark: bool) -> str:
    """The other appearance's canvas, taken to the far end of its band."""
    l, c, h = _lch(ground)
    far = min(l, PANEL_FAR["dark"]) if dark else max(l, PANEL_FAR["light"])
    return ground if far == l else _hex((far, c, h))


_GREEN = {True: (0.795, 0.096, 157.0), False: (0.566, 0.117, 155.0)}


def _bars(dark: bool, hue: float) -> list[str]:
    """The five groups' colours on a dark or a light ground, before contrast:
    the conversation in the text's tone, tool results amber, servers blue,
    memory green, the system a grey. Blue and green differ in lightness as
    well as hue, so scripts/palette_check.py tells them apart for
    colour-blind eyes."""
    if dark:
        return [_hex(lch) for lch in ((0.947, 0.004, hue), (0.764, 0.13, 74), (0.73, 0.12, 246), (0.81, 0.11, 140), (0.57, 0.012, hue))]
    return [_hex(lch) for lch in ((0.191, 0.0, hue), (0.606, 0.136, 65), (0.47, 0.12, 266), (0.55, 0.11, 140), (0.63, 0.013, hue))]


def shortfalls(colours: dict[str, str]) -> list[str]:
    """Each pair the page draws that is below AA, as `role on role 3.1:1`."""
    pairs = [(f, b, TEXT_RATIO) for f, backs in TEXT_ON.items() for b in backs]
    pairs += [(f, b, SHAPE_RATIO) for f, backs in SHAPES_ON.items() for b in backs]
    return [f"{f} on {b} {contrast(colours[f], colours[b]):.1f}:1" for f, b, need in pairs
            if contrast(colours[f], colours[b]) < need]


def _gone(vault: Path, view: AccountView | None, theme_id: str, listed: list[str]) -> str | None:
    """The kept vault theme `theme_id` when its file has gone from a folder
    the account may read; a file it may not read is never named."""
    stem = theme_id.removeprefix("vault/")
    if stem == theme_id or not _STEM.fullmatch(stem) or theme_id in listed:
        return None
    if view is not None and not view.may(f"{FOLDER}/{stem}.json", "read"):
        return None
    return theme_id


def look(vault: Path, view: AccountView | None, theme_id: str, accent: str) -> dict[str, object]:
    """What the page needs to draw itself: the palette in both appearances,
    and every theme it may offer."""
    theme = find(vault, view, theme_id)
    themes, refused = available(vault, view)
    palettes = {a: palette(theme, a, accent or None) for a in APPEARANCES}
    notes = [*theme.notes, *(f"{a}: {s}" for a in APPEARANCES for s in shortfalls(palettes[a]))]
    return {
        "theme": theme.id, "palettes": palettes, "notes": notes,
        "missing": _gone(vault, view, theme_id, [t.id for t in themes] + [r.id for r in refused]),
        "themes": [{"id": t.id, "name": t.name, "source": t.source,
                    "swatch": [palette(t, "light")["canvas"], palette(t, "dark")["canvas"], t.accent or DEFAULT_ACCENT]}
                   for t in themes],
        "refused": [{"id": r.id, "reason": r.reason} for r in refused],
        "accents": ACCENTS, "default_accent": theme.accent or DEFAULT_ACCENT,
    }


def _canvas(theme: Theme, appearance: Appearance, accent: tuple[float, float, float]) -> str:
    own = theme.variants.get(appearance, {}).get("canvas")
    if own:
        return own
    low, high = CANVAS_BAND[appearance]
    usual = high if appearance == "light" else 0.2
    if theme.canvas:
        l, c, h = _lch(theme.canvas)
        if (l < 0.55) != (appearance == "dark"):
            return _hex((usual, min(c, 0.012), h))
        if low <= l <= high and c <= CANVAS_CHROMA:
            return _long(theme.canvas)
        return _hex((min(max(l, low), high), min(c, CANVAS_CHROMA), h))
    return _hex((usual, 0.004, accent[2]))


def _on(background: str) -> str:
    """White or near black, whichever reads better on `background`."""
    light, dark = "#ffffff", "#111113"
    return light if contrast(light, background) >= contrast(dark, background) else dark


def _ensure(colour: str, backgrounds: list[str], ratio: float) -> str:
    """`colour` moved in lightness, hue and chroma kept where they fit, until
    it reaches `ratio` on every background: away from them, darker on light
    ones and lighter on dark ones."""
    if all(contrast(colour, b) >= ratio for b in backgrounds):
        return colour
    l, c, h = _lch(colour)
    lighter = sum(_luminance(b) for b in backgrounds) / len(backgrounds) < 0.18
    step = 0.01 if lighter else -0.01
    while 0.0 <= l <= 1.0:
        l += step
        candidate = _hex((min(max(l, 0.0), 1.0), c, h))
        if all(contrast(candidate, b) >= ratio for b in backgrounds):
            return candidate
    return "#ffffff" if lighter else "#000000"


def _mix(a: tuple[float, float, float], b: tuple[float, float, float], share: float) -> tuple[float, float, float]:
    la, aa, ba = _lab_of(a)
    lb, ab, bb = _lab_of(b)
    return _lch_of((la + (lb - la) * share, aa + (ab - aa) * share, ba + (bb - ba) * share))




def _long(colour: str) -> str:
    colour = colour.lower()
    return "#" + "".join(ch * 2 for ch in colour[1:]) if len(colour) == 4 else colour


def _rgb(colour: str) -> tuple[float, float, float]:
    colour = _long(colour)
    return tuple(int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5))  # type: ignore[return-value]


def _linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gamma(c: float) -> float:
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _luminance(colour: str) -> float:
    r, g, b = (_linear(c) for c in _rgb(colour))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    """The WCAG 2 contrast ratio of two colours, 1 to 21."""
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _lab(colour: str) -> tuple[float, float, float]:
    r, g, b = (_linear(c) for c in _rgb(colour))
    l_ = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m_ = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s_ = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
            1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
            0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_)


def _lch_of(lab: tuple[float, float, float]) -> tuple[float, float, float]:
    l, a, b = lab
    return l, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def _lab_of(lch: tuple[float, float, float]) -> tuple[float, float, float]:
    l, c, h = lch
    return l, c * math.cos(math.radians(h)), c * math.sin(math.radians(h))


def _lch(colour: str) -> tuple[float, float, float]:
    return _lch_of(_lab(colour))


def _srgb(lab: tuple[float, float, float]) -> tuple[float, float, float]:
    l, a, b = lab
    l_ = (l + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (l - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (l - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
            -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
            -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)


def _hex(lch: tuple[float, float, float]) -> str:
    """The OKLCH colour in sRGB, its chroma lowered until it fits."""
    l, c, h = min(max(lch[0], 0.0), 1.0), max(lch[1], 0.0), lch[2]
    rgb = _srgb(_lab_of((l, c, h)))
    low, high = 0.0, c
    if any(not -1e-4 <= x <= 1 + 1e-4 for x in rgb):
        for _ in range(24):
            mid = (low + high) / 2
            if all(-1e-4 <= x <= 1 + 1e-4 for x in _srgb(_lab_of((l, mid, h)))):
                low = mid
            else:
                high = mid
        rgb = _srgb(_lab_of((l, low, h)))
    return "#" + "".join(f"{round(min(max(_gamma(min(max(x, 0.0), 1.0)), 0.0), 1.0) * 255):02x}" for x in rgb)
