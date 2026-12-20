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
    dusk = Theme("dusk", "Dusk", "#15161e", "#9d8cf5")
    assert palette(dusk, "dark")["canvas"] == dusk.canvas
    assert contrast(palette(dusk, "light")["canvas"], "#000000") > 15


def test_the_picked_accent_replaces_the_themes_own():
    theme = BUILT_IN[themes.DEFAULT]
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


def test_design_md_holds_the_default_theme():
    """The design record is what `themes.py` derives for the built-in
    default. (`style.css` keeps 0.17's first-paint colours until v17/04
    redraws it; the server's look replaces them before the page shows.)"""
    import re

    design = (ROOT / "DESIGN.md").read_text(encoding="utf-8").split("\n---\n", 1)[0]
    for appearance in APPEARANCES:
        colours = palette(BUILT_IN[themes.DEFAULT], appearance)
        block = design.split(f"\n  {appearance}:\n", 1)[1].split("\n  dark:\n", 1)[0]
        kept = dict(re.findall(r'^    ([a-z-]+): "(#[0-9a-f]{6})"$', block, re.M))
        for role in ROLES:
            assert kept[re.sub(r"([A-Z])", lambda m: "-" + m[1].lower(), role)] == colours[role], (appearance, role)


def test_the_stylesheet_names_no_colour_outside_its_defaults():
    import re

    css = (ROOT / "erudition/ui_static/style.css").read_text(encoding="utf-8")
    loose = [line for line in css.splitlines() if re.search(r"#[0-9a-fA-F]{3,8}\b", line) and "light-dark(" not in line]
    assert loose == []


def test_the_views_sheet_takes_its_body_size_and_its_shade_from_tokens():
    """A size the type scale has is its token, and a shade of the text is a
    variable style.css derives, so a theme or the scale moves them (10's
    critic)."""
    import re

    css = (ROOT / "erudition/ui_static/views.css").read_text(encoding="utf-8")
    body = re.search(r"--typography-body-font-size:\s*(\d+)px", (ROOT / "erudition/ui_static/tokens.css").read_text(encoding="utf-8"))
    assert body
    assert [line for line in css.splitlines() if f"font-size: {body[1]}px" in line or "color-mix(" in line] == []


# --- Ridge (v17/02) -------------------------------------------------------------------

RIDGE_NIGHT, RIDGE_DAY, RED = "#0b0b0c", "#f4f1ec", "#d42a20"
NEW_TEXT = {"panelText", "panelMuted", "panelAccent"}
BARS = ("contextConversation", "contextToolResults", "contextServers", "contextMemory", "contextSystem")
NEW_SHAPES = {"rule", "ok", *BARS, *(f"panel{bar[0].upper()}{bar[1:]}" for bar in BARS)}


def test_ridge_is_the_one_built_in_with_its_grounds_swapped_by_day():
    """T1 and D16: night is near-black with a paper panel, day the two
    grounds swapped; red is the default accent."""
    assert list(BUILT_IN) == ["ridge"] and themes.DEFAULT == "ridge" and themes.DEFAULT_ACCENT == RED
    night, day = palette(BUILT_IN["ridge"], "dark"), palette(BUILT_IN["ridge"], "light")
    assert (night["canvas"], night["panel"]) == (RIDGE_NIGHT, RIDGE_DAY)
    assert (day["canvas"], day["panel"]) == (RIDGE_DAY, RIDGE_NIGHT)
    assert contrast(night["panelAccent"], RED) < 1.05, "the frames' red on paper is 4.49:1, so it moves only a hair"


def test_the_swatches_are_the_six_named():
    assert list(themes.ACCENTS) == ["Red", "Amber", "Green", "Blue", "Violet", "Rose"]
    assert themes.ACCENTS["Red"] == RED


def test_every_new_role_is_held_to_a_ratio():
    """T2's roles each sit in the pairs that are checked: text at 4.5:1 on the
    panel, shapes at 3:1 on what they're drawn on."""
    assert NEW_TEXT | NEW_SHAPES <= set(ROLES)
    assert all(themes.TEXT_ON[role] == ("panel",) for role in NEW_TEXT)
    assert {role for role in NEW_SHAPES if role.startswith("panel")} == {r for r, on in themes.SHAPES_ON.items() if on == ("panel",)}
    assert {role for role in NEW_SHAPES if not role.startswith("panel")} <= {r for r, on in themes.SHAPES_ON.items() if "canvas" in on}


@pytest.mark.parametrize("accent", list(themes.ACCENTS.values()), ids=list(themes.ACCENTS))
@pytest.mark.parametrize("appearance", APPEARANCES)
def test_every_swatch_on_ridge_passes_aa(accent, appearance):
    assert shortfalls(palette(BUILT_IN["ridge"], appearance, accent)) == []


def test_the_panel_is_the_far_end_from_the_canvas():
    """Paper on a dark canvas, near-black on a light one, whatever the canvas."""
    rng = random.Random(17)
    for _ in range(200):
        theme = Theme("x", "X", f"#{rng.randrange(1 << 24):06x}", f"#{rng.randrange(1 << 24):06x}")
        for appearance in APPEARANCES:
            colours = palette(theme, appearance)
            dark_ground = contrast(colours["canvas"], "#ffffff") > contrast(colours["canvas"], "#000000")
            assert contrast(colours["panel"], "#000000" if dark_ground else "#ffffff") > 15, (theme.canvas, appearance)


@pytest.mark.parametrize("removed", ["erudition", "paper", "slate", "moss", "dusk"])
def test_a_kept_setting_naming_a_removed_built_in_gets_ridge(tmp_path, removed):
    assert themes.find(tmp_path, None, removed).id == "ridge"
    assert themes.look(tmp_path, None, removed, "")["theme"] == "ridge"


def test_the_two_old_bar_roles_answer_as_their_aliases():
    """Until v17/13 the 0.17 page draws `contextSetup` and `contextNotes`."""
    for appearance in APPEARANCES:
        colours = palette(BUILT_IN["ridge"], appearance)
        assert colours["contextSetup"] == colours["contextSystem"]
        assert colours["contextNotes"] == colours["contextMemory"]


def test_a_theme_written_for_0_17_loads_with_one_note(tmp_path):
    folder = tmp_path / themes.FOLDER
    folder.mkdir(parents=True)
    (folder / "Old.json").write_text(json.dumps({"name": "Old", "canvas": "#fafaf9", "accent": "#4f5bd5",
                                                 "colors": {"contextSetup": "#6044b5"}}), encoding="utf-8")
    shown = themes.look(tmp_path, None, "vault/Old", "")
    assert shown["theme"] == "vault/Old" and shown["refused"] == []
    assert shown["palettes"]["light"]["contextSystem"] == shown["palettes"]["light"]["contextSetup"] == "#6044b5"
    assert [note for note in shown["notes"] if "contextSetup" in note] == ["colors: contextSetup is now contextSystem"]
    assert len(themes.find(tmp_path, None, "vault/Old").notes) == 1


def test_every_role_reaches_the_page_as_a_custom_property():
    """look.js paints each role the server derives; one left out would leave
    the page on its stylesheet's fallback."""
    import re

    script = (ROOT / "erudition/ui_static/look.js").read_text(encoding="utf-8")
    table = script.split("const ROLE_VARS = {", 1)[1].split("};", 1)[0]
    painted = dict(re.findall(r'(\w+): "([a-z-]+)"', table))
    assert set(painted) == set(ROLES)
    assert len(set(painted.values())) == len(painted)


def _design_tokens() -> dict[str, str]:
    """DESIGN.md's front matter flattened to the custom property names
    `design.md export` gives (`spacing.ruler.depth` is `--spacing-ruler-depth`)."""
    import re

    front = (ROOT / "DESIGN.md").read_text(encoding="utf-8").split("\n---\n", 1)[0].removeprefix("---\n")
    category = {"colors": "color"}
    path: list[tuple[int, str]] = []
    found = {}
    for line in front.splitlines():
        indent, key, value = re.match(r"^( *)([\w.-]+):\s*(.*)$", line).groups()  # type: ignore[union-attr]
        path = [(i, k) for i, k in path if i < len(indent)]
        if value:
            names = [category.get(k, k) for _, k in path] + [key]
            found["--" + "-".join(re.sub(r"([A-Z])", lambda m: "-" + m[1].lower(), n) for n in names)] = (value[1:-1] if value[:1] == value[-1:] and value[:1] in "\"'" else value)
        else:
            path.append((len(indent), key))
    return found


def test_every_token_in_tokens_css_is_in_design_md():
    import re

    css = (ROOT / "erudition/ui_static/tokens.css").read_text(encoding="utf-8")
    declared = dict(re.findall(r"^\s*(--[\w-]+):\s*([^;]+);", css, re.M))
    assert declared, "tokens.css declares nothing"
    design = _design_tokens()
    assert {name: value for name, value in declared.items() if design.get(name) != value} == {}
    assert not any(name.startswith("--color-") for name in declared), "colours reach the page as roles, through look.js"


def test_a_filled_button_keeps_white_text_on_the_accent_in_both_appearances():
    """The user's answer (2026-12-19): the frames' filled button, the raw
    accent with white text, at night too, where `accent` itself is lighter."""
    for appearance in ("dark", "light"):
        colours = themes.palette(themes.BUILT_IN["ridge"], appearance)
        assert colours["accentFillForeground"] == "#ffffff"
        assert themes.contrast(colours["accentFill"], "#ffffff") >= themes.TEXT_RATIO
    assert themes.palette(themes.BUILT_IN["ridge"], "dark")["accentFill"] == themes.DEFAULT_ACCENT


def test_a_light_accent_is_darkened_until_white_reads_on_its_fill():
    colours = themes.palette(themes.BUILT_IN["ridge"], "dark", "#ffd84a")
    assert themes.contrast(colours["accentFill"], colours["accentFillForeground"]) >= themes.TEXT_RATIO
