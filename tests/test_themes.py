"""Themes: the palette each gives, and which theme files an account sees."""

import json
import random

import pytest

from erudition import themes
from erudition.themes import APPEARANCES, BUILT_IN, ROLES, Theme, contrast, palette, shortfalls


def test_contrast_matches_the_wcag_examples():
    """Known values: black on white is 21:1, a colour on itself 1:1, and
    #767676 on white is the grey at the 4.5:1 line."""
    assert contrast("#000000", "#ffffff") == pytest.approx(21.0)
    assert contrast("#123456", "#123456") == pytest.approx(1.0)
    assert contrast("#767676", "#ffffff") == pytest.approx(4.54, abs=0.01)


@pytest.mark.parametrize("theme", list(BUILT_IN.values()), ids=list(BUILT_IN))
@pytest.mark.parametrize("appearance", APPEARANCES)
def test_every_built_in_passes_aa_in_both_appearances(theme, appearance):
    colours = palette(theme, appearance)
    assert set(colours) == set(ROLES)
    assert all(themes.is_hex(c) and len(c) == 7 for c in colours.values())
    assert shortfalls(colours) == []


def test_any_accent_and_canvas_still_passes_aa():
    """200 random accents over random canvases, light and dark: what the
    page derives always reads."""
    rng = random.Random(15)
    seen = []
    for _ in range(200):
        canvas = f"#{rng.randrange(1 << 24):06x}"
        accent = f"#{rng.randrange(1 << 24):06x}"
        theme = Theme("x", "X", canvas, accent)
        for appearance in APPEARANCES:
            seen += [f"{canvas} {accent} {appearance}: {s}" for s in shortfalls(palette(theme, appearance, accent))]
    assert seen == []


def test_light_and_dark_canvases_are_light_and_dark():
    for theme in BUILT_IN.values():
        assert contrast(palette(theme, "light")["canvas"], "#000000") > 15
        assert contrast(palette(theme, "dark")["canvas"], "#ffffff") > 12


def test_a_dark_theme_keeps_its_canvas_in_dark_and_gets_a_light_one():
    dusk = BUILT_IN["dusk"]
    assert palette(dusk, "dark")["canvas"] == dusk.canvas
    assert contrast(palette(dusk, "light")["canvas"], "#000000") > 15


def test_the_picked_accent_replaces_the_themes_own():
    theme = BUILT_IN["erudition"]
    teal = palette(theme, "light", "#13837a")["accent"]
    assert teal != palette(theme, "light")["accent"]
    assert contrast(teal, "#13837a") < 1.3


def test_a_set_colour_is_kept_and_a_low_pair_is_noted(tmp_path):
    folder = tmp_path / themes.FOLDER
    folder.mkdir(parents=True)
    (folder / "Low.json").write_text(json.dumps({"name": "Low", "colors": {"text": "#cccccc"},
                                                 "variants": {"dark": {"canvas": "#101010"}}}), encoding="utf-8")
    shown = themes.look(tmp_path, None, "vault/Low", "")
    assert shown["palettes"]["light"]["text"] == "#cccccc"
    assert shown["palettes"]["dark"]["canvas"] == "#101010"
    assert any(note.startswith("light: text on canvas") for note in shown["notes"])


BROKEN = {
    "notjson": ("{nope", "isn't JSON"),
    "list": ("[]", "isn't a JSON object"),
    "badcolour": ('{"accent": "blue"}', "accent isn't a hex colour"),
    "badrole": ('{"colors": {"text": "rgb(0,0,0)"}}', "colors.text isn't a hex colour"),
    "deep": ("[" * 20_000 + "]" * 20_000, "nested too deep"),
    "big": ('{"name": "' + "x" * (themes.MAX_BYTES + 1) + '"}', "larger than"),
    "binary": (b"\xff\xfe\x00", "isn't UTF-8"),
}


def test_broken_files_are_refused_with_a_reason_and_the_rest_load(tmp_path):
    folder = tmp_path / themes.FOLDER
    folder.mkdir(parents=True)
    for stem, (body, _) in BROKEN.items():
        (folder / f"{stem}.json").write_bytes(body if isinstance(body, bytes) else body.encode())
    (folder / "Good.json").write_text('{"name": "Good", "canvas": "#fafafa", "accent": "#336699"}', encoding="utf-8")
    found, refused = themes.available(tmp_path, None)
    assert [t.id for t in found] == [*BUILT_IN, "vault/Good"]
    reasons = {r.id.removeprefix("vault/"): r.reason for r in refused}
    for stem, (_, why) in BROKEN.items():
        assert why in reasons[stem] or stem == "deep" and reasons[stem] == "isn't a JSON object", (stem, reasons[stem])


def test_unknown_keys_and_roles_are_left_out_and_noted():
    theme = themes.theme_from("vault/x", {"name": "X", "css": "body{}", "colors": {"sidebar": "#000000", "text": "#111"},
                                          "variants": {"dim": {}}})
    assert theme.colors == {"text": "#111111"}
    assert set(theme.variants) == set()
    assert any("css" in note for note in theme.notes)
    assert any("sidebar" in note for note in theme.notes)
    assert any("dim" in note for note in theme.notes)


def test_a_t3_code_theme_file_mostly_works():
    """T3 Code's own shape: canvas, accent, colors and variants by role."""
    t3 = {"name": "Grove-like", "canvas": "#f6f5ef", "accent": "#2f7a52",
          "colors": {"surface": "#ffffff", "sidebar": "#eeeeee"}, "variants": {"dark": {"canvas": "#121412", "accent": "#5fc08a"}}}
    theme = themes.theme_from("vault/g", t3)
    assert palette(theme, "light")["surface"] == "#ffffff"
    assert palette(theme, "dark")["canvas"] == "#121412"


def test_an_account_sees_only_the_theme_files_it_may_read(tmp_path):
    folder = tmp_path / themes.FOLDER
    folder.mkdir(parents=True)
    for stem in ("Mine", "Theirs"):
        (folder / f"{stem}.json").write_text(json.dumps({"name": stem, "accent": "#336699"}), encoding="utf-8")

    class View:
        def may(self, rel, action):
            return action == "read" and rel == f"{themes.FOLDER}/Mine.json"

    found, _ = themes.available(tmp_path, View())  # type: ignore[arg-type]
    assert [t.id for t in found if t.source == "vault"] == ["vault/Mine"]
    assert themes.find(tmp_path, View(), "vault/Theirs").id == themes.DEFAULT  # type: ignore[arg-type]
    assert themes.find(tmp_path, None, "vault/Theirs").id == "vault/Theirs"


def test_a_file_name_that_is_not_a_plain_name_is_skipped(tmp_path):
    folder = tmp_path / themes.FOLDER
    folder.mkdir(parents=True)
    (folder / ".hidden.json").write_text("{}", encoding="utf-8")
    (folder / "a\u202eb.json").write_text("{}", encoding="utf-8")
    found, refused = themes.available(tmp_path, None)
    assert [t.source for t in found] == ["built-in"] * len(BUILT_IN) and refused == []


def test_no_folder_gives_the_built_ins(tmp_path):
    found, refused = themes.available(tmp_path, None)
    assert [t.id for t in found] == list(BUILT_IN) and refused == []


ROOT = __import__("pathlib").Path(__file__).resolve().parent.parent
CSS_NAMES = {
    "canvas": "canvas", "surface": "surface", "text": "text", "textMuted": "text-muted", "border": "border", "input": "input",
    "accent": "accent", "accentForeground": "accent-fg", "accentSurface": "accent-surface", "focus": "focus", "error": "error",
    "codeBackground": "code-bg", "changeBackground": "change-bg", "searchMatchBackground": "match-bg",
    "contextSetup": "ctx-setup", "contextConversation": "ctx-conversation", "contextNotes": "ctx-notes",
}


def test_the_stylesheet_and_design_md_hold_the_default_theme():
    """The page's first look, and the design record, are what `themes.py`
    derives for the built-in default: none drifts from the others."""
    import re

    light, dark = (palette(BUILT_IN[themes.DEFAULT], a) for a in APPEARANCES)
    css = (ROOT / "erudition/ui_static/style.css").read_text(encoding="utf-8")
    for role, name in CSS_NAMES.items():
        assert f"--{name}: light-dark({light[role]}, {dark[role]});" in css, role
    design = (ROOT / "DESIGN.md").read_text(encoding="utf-8").split("\n---\n", 1)[0]
    for appearance, colours in (("light", light), ("dark", dark)):
        block = design.split(f"\n  {appearance}:\n", 1)[1].split("\n  dark:\n", 1)[0]
        kept = dict(re.findall(r'^    ([a-z-]+): "(#[0-9a-f]{6})"$', block, re.M))
        for role in ("canvas", "surface", "text", "textMuted", "accent", "error"):
            assert kept[re.sub(r"([A-Z])", lambda m: "-" + m[1].lower(), role)] == colours[role], (appearance, role)


def test_the_stylesheet_names_no_colour_outside_its_defaults():
    import re

    css = (ROOT / "erudition/ui_static/style.css").read_text(encoding="utf-8")
    loose = [line for line in css.splitlines() if re.search(r"#[0-9a-fA-F]{3,8}\b", line) and "light-dark(" not in line]
    assert loose == []
