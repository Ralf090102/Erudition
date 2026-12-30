"""The look's and the settings' checks: themes, faces, the kept setting.

Run by scripts/ui_check.py, which gives every name used here."""

from __future__ import annotations

from playwright.sync_api import Error as PlaywrightError
from ui_check import *  # noqa: F403
from ui_checks.shell import ANSWER_503, RED_ALLOWED, add_line, another_version, expected_trouble, loads, settled, without_a_server
from ui_checks.views import NOTHING, THEIRS, caret, peek_of, typed_in, unaware

import erudition
from erudition.access import load_lock


def check_every_theme_reads_well(site: Callable[..., Site], shots: Path) -> None:
    """Each built-in theme, light and dark, beside a thread and at full width:
    it fits, axe finds nothing serious, the canvas is the theme's, and the
    thread panel's bar draws its parts in the panel's roles (v17/02, 07)."""
    for theme in themes.BUILT_IN:
        for scheme in ("light", "dark"):
            s = site(themed(theme), page_world, color_scheme=scheme)
            page = s.beside(SHOP)
            page.locator(KNOWN).wait_for(timeout=12_000)
            while (closed := page.locator("#fills .groups > li > .line .twisty[aria-expanded=false]")).count():
                closed.first.click()
            page.locator("#fills [role=switch]").first.wait_for()
            colours = themes.palette(themes.BUILT_IN[theme], scheme)  # type: ignore[arg-type]
            assert page.evaluate("getComputedStyle(document.body).backgroundColor") == rgb(colours["canvas"]), theme
            for part, role in ((".system", "panelContextSystem"), (".conversation", "panelContextConversation"), (".memory", "panelContextMemory")):
                drawn = style(page.locator(f".thread-panel .bar > {part}").first, "backgroundColor")
                assert drawn == rgb(colours[role]), (theme, scheme, part, drawn)
            for view in ("thread", "home"):
                if view == "home":
                    go(page, "#/")
                    title(page, "Tuesday 10 March")
                for width in (400, 1280):
                    page.set_viewport_size({"width": width, "height": 900})
                    page.wait_for_timeout(50)
                    fits(page, f"{theme} {view}")
                    page.screenshot(path=shots / f"theme-{theme}-{view}-{scheme}-{width}.png", full_page=True)
                no_findings(page)
            s.close()


def appearance_tab(s: Site, page: Page | None = None) -> Page:
    """The Settings view's Appearance tab, its controls drawn."""
    page = page or s.page
    go(page, "#/settings/appearance")
    page.get_by_role("radiogroup", name="Day or night").wait_for()
    return page


def accent_of_the_tab(page: Page) -> str:
    return page.evaluate("getComputedStyle(document.querySelector('.settings-tabs [aria-current=page]')).borderBottomColor")


def check_the_look_changes_at_once_and_is_kept(site: Callable[..., Site]) -> None:
    """Theme, day or night and accent from the Appearance tab: each shows at
    once, says Saved by its row, and is there after a reload."""
    s = site(dusky, page_world, color_scheme="light")
    page = appearance_tab(s)
    body = "getComputedStyle(document.body).backgroundColor"
    dusk = themes.theme_from("vault/Dusky", json.loads(DUSKY))
    theme = page.get_by_label("Theme", exact=True)
    assert inner_texts(theme.locator("option")) == ["Ridge", "Dusky"], inner_texts(theme.locator("option"))
    with page.expect_response("**/api/settings"):
        theme.select_option(label="Dusky")
    until(lambda: page.evaluate(body) == rgb(themes.palette(dusk, "light")["canvas"]))
    page.locator("#set-theme").get_by_text("Saved").wait_for()
    with page.expect_response("**/api/settings"):
        page.get_by_role("radio", name="Night").check()
    until(lambda: page.evaluate(body) == rgb(dusk.canvas or ""))
    with page.expect_response("**/api/settings"):
        page.get_by_role("radio", name="Blue").check()
    blue = themes.palette(dusk, "dark", themes.ACCENTS["Blue"])["accent"]
    until(lambda: accent_of_the_tab(page) == rgb(blue))
    assert threadpage.settings(s.vault, "personal") | {"open_in_threads": True} == {
        **threadpage.DEFAULTS, "open_in_threads": True, "theme": "vault/Dusky", "appearance": "dark", "accent": themes.ACCENTS["Blue"]}
    page.reload()
    page.wait_for_selector("#app[aria-busy=false]")
    assert page.evaluate(body) == rgb(dusk.canvas or "")
    assert theme.input_value() == "vault/Dusky"
    for name in ("Night", "Blue"):
        assert page.get_by_role("radio", name=name).is_checked(), name
    with page.expect_response("**/api/settings"):
        page.get_by_role("button", name="Use the theme's own accent").click()
    assert threadpage.settings(s.vault, "personal")["accent"] == ""
    with page.expect_response("**/api/settings"):
        theme.select_option(label="Ridge")
    until(lambda: page.evaluate(body) == rgb(themes.palette(themes.BUILT_IN["ridge"], "dark")["canvas"]))


def check_a_removed_built_in_draws_as_ridge(site: Callable[..., Site]) -> None:
    """A setting kept from 0.17 names a theme that is gone: the page draws
    Ridge and shows Ridge as the one chosen."""
    s = site(themed("dusk"), page_world, color_scheme="dark")
    ridge = themes.palette(themes.BUILT_IN["ridge"], "dark")
    assert s.page.evaluate("getComputedStyle(document.body).backgroundColor") == rgb(ridge["canvas"])
    assert appearance_tab(s).get_by_label("Theme", exact=True).input_value() == "ridge"


FACES = {"Anton": "84px Anton", "Montserrat": "600 13px Montserrat", "DM Mono": "10.5px 'DM Mono'"}


TOKENS = {"section-label": "Anton, Impact, sans-serif", "body": "Montserrat, system-ui, sans-serif",
          "mono-label": "DM Mono, ui-monospace, monospace"}


APPLIED = """async families => {
  const width = family => {
    const probe = document.body.appendChild(document.createElement('span'));
    probe.textContent = 'Ridge 87% full, 783k of 900k';
    probe.style.fontFamily = family;
    probe.style.fontSize = '40px';
    return probe;
  };
  const probes = families.map(family => [width(family), width(family.split(',').slice(1).join(','))]);
  await document.fonts.ready;
  const told = probes.map(([face, fallback]) => face.getBoundingClientRect().width !== fallback.getBoundingClientRect().width);
  probes.flat().forEach(probe => probe.remove());
  return told;
}"""


def check_the_three_faces_load_with_the_network_blocked(site: Callable[..., Site]) -> None:
    """The bundled fonts come from the server itself: with every other host
    refused, each face loads, tokens.css names it, and text set in a token's
    family is drawn in the face and not in its fallback."""
    s = site(shop, page_world)
    s.context.route(re.compile(r"^(?!" + re.escape(s.origin) + r")https?://"), lambda route: route.abort())
    page = s.open()
    for family, font in FACES.items():
        loaded = page.evaluate("font => document.fonts.load(font).then(faces => faces.map(face => face.status))", font)
        assert loaded == ["loaded"], (family, loaded)
        assert page.evaluate("font => document.fonts.check(font)", font), family
    declared = page.evaluate("""names => names.map(name =>
        getComputedStyle(document.documentElement).getPropertyValue(`--typography-${name}-font-family`).trim())""", list(TOKENS))
    assert declared == list(TOKENS.values()), declared
    assert page.evaluate(APPLIED, declared) == [True, True, True]


def check_a_broken_theme_file_is_named_and_the_page_goes_on(site: Callable[..., Site]) -> None:
    """A vault theme file with bad JSON is listed as unusable, with its
    reason, and can't be picked; the good one beside it can."""
    def broken(vault: Path) -> None:
        shop(vault)
        folder = vault / themes.FOLDER
        folder.mkdir(parents=True)
        (folder / "Half.json").write_text('{"name": "Half", "accent": ', encoding="utf-8")
        (folder / "Mine.json").write_text('{"name": "Mine", "canvas": "#f4f1fb", "accent": "#7a3cc2"}', encoding="utf-8")

    s = site(broken, page_world)
    theme = appearance_tab(s).get_by_label("Theme", exact=True)
    assert inner_texts(theme.locator("option:not([disabled])")) == ["Ridge", "Mine"]
    half = theme.locator("option[disabled]")
    assert inner_texts(half) == ["Half (can't be used)"], inner_texts(half)
    s.page.locator("#set-theme").get_by_text("Half.json can't be used: isn't JSON (line 1).").wait_for()
    assert half.is_disabled()
    try:
        theme.select_option("vault/Half", timeout=1500)
    except PlaywrightError:
        pass
    else:
        raise AssertionError("Half could be picked")
    assert theme.input_value() == "ridge" and threadpage.settings(s.vault, "personal")["theme"] == "ridge"


def check_the_setting_is_kept(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    go(s.page, "#/settings/home")
    box = s.page.get_by_label("Open the page beside every new thread")
    assert box.is_checked()
    with s.page.expect_response("**/api/settings"):
        box.uncheck()
    s.page.locator("#set-open_in_threads").get_by_text("Saved").wait_for()
    s.page.reload()
    s.page.wait_for_selector("#app[aria-busy=false]")
    assert not box.is_checked() and threadpage.settings(s.vault, "personal")["open_in_threads"] is False


# --- the Settings view (v17/09) -------------------------------------------------

TABS = {"appearance": "Appearance", "home": "Home", "context": "Context window", "access": "Account and access",
        "machines": "Machines", "about": "About"}
KEPT_LINE = "Kept for this account, on this machine."


def settings_tabs(page: Page) -> Locator:
    return page.locator("#app").get_by_role("navigation", name="Settings")


def current_tab(page: Page) -> str:
    return settings_tabs(page).locator("[aria-current=page]").inner_text()


def check_each_settings_tab_has_its_own_address(site: Callable[..., Site]) -> None:
    """A tab is in the address: it can be linked, it survives a reload, and
    Back goes to the tab before it."""
    s = site(shop, page_world)
    page = s.page
    go(page, "#/settings")
    assert inner_texts(settings_tabs(page).get_by_role("link")) == list(TABS.values())
    assert current_tab(page) == "Appearance"
    for slug, name in TABS.items():
        settings_tabs(page).get_by_role("link", name=name, exact=True).click()
        page.wait_for_url(f"**/#/settings/{slug}")
        soon(page, lambda name=name: current_tab(page) == name)
        page.locator("#app").get_by_role("heading", name=name, exact=True).wait_for()
    page.reload()
    page.wait_for_selector("#app[aria-busy=false]")
    assert current_tab(page) == "About"
    page.go_back()
    page.wait_for_url("**/#/settings/machines")
    soon(page, lambda: current_tab(page) == "Machines")
    page.locator("#app").get_by_role("heading", name="Machines", exact=True).wait_for()


SAMPLE_ACCENT = "ground => getComputedStyle(document.querySelector(`.sample[data-ground=${ground}] .numeral`)).color"


def held_saves(page: Page) -> list[Route]:
    """Every `/api/settings` the page sends waits in the browser until the
    check lets it go with `continue_()`."""
    held: list[Route] = []
    page.route("**/api/settings", held.append)
    return held


def check_the_preview_takes_the_accent_before_the_save(site: Callable[..., Site]) -> None:
    """A swatch, or a hex colour as it is typed, shows in the preview's night
    and day cards while nothing is saved; the tab bar takes the accent once
    the server has it."""
    s = site(shop, page_world, color_scheme="dark")
    page = appearance_tab(s)
    ridge = themes.BUILT_IN["ridge"]
    for ground, appearance in (("dark", "dark"), ("light", "light")):
        assert page.evaluate(SAMPLE_ACCENT, ground) == rgb(themes.palette(ridge, appearance)["accent"]), ground
    before = accent_of_the_tab(page)
    held = held_saves(page)
    page.get_by_role("radio", name="Green").check()
    soon(page, lambda: len(held) == 1)
    soon(page, lambda: page.evaluate(SAMPLE_ACCENT, "dark") == rgb(themes.ACCENTS["Green"]))
    assert page.evaluate(SAMPLE_ACCENT, "light") == rgb(themes.ACCENTS["Green"])
    assert accent_of_the_tab(page) == before
    held[0].continue_()
    soon(page, lambda: accent_of_the_tab(page) == rgb(themes.palette(ridge, "dark", themes.ACCENTS["Green"])["accent"]))
    page.locator("#set-accent").get_by_text("Saved").wait_for()
    page.get_by_label("Accent as a hex colour").fill("#8458d8")
    soon(page, lambda: page.evaluate(SAMPLE_ACCENT, "light") == rgb("#8458d8"))
    assert len(held) == 1 and threadpage.settings(s.vault, "personal")["accent"] == themes.ACCENTS["Green"]


def check_an_invalid_hex_is_refused_in_place(site: Callable[..., Site]) -> None:
    """The typed text stays to be put right, the row says why, and nothing
    is sent: the stored accent is the one before."""
    s = site(themed("ridge", accent=themes.ACCENTS["Blue"]), page_world)
    page = appearance_tab(s)
    held = held_saves(page)
    field = page.get_by_label("Accent as a hex colour")
    assert field.input_value() == themes.ACCENTS["Blue"]
    field.fill("#12345z")
    field.press("Enter")
    page.locator("#set-accent").get_by_text("Not a colour: write it as #rrggbb, like #d42a20.").wait_for()
    assert field.input_value() == "#12345z" and field.get_attribute("aria-invalid") == "true"
    page.wait_for_timeout(400)
    assert not held and threadpage.settings(s.vault, "personal")["accent"] == themes.ACCENTS["Blue"]
    assert page.get_by_role("radio", name="Blue").is_checked()


def check_a_colour_that_is_wrong_is_told_whatever_comes_of_the_one_before(site: Callable[..., Site]) -> None:
    """The one before is on its way as the next is typed. That it was saved
    says nothing of what stands in the field, and that it failed is told too."""
    s = site(themed("ridge", accent=themes.ACCENTS["Blue"]), page_world)
    page, wrong = appearance_tab(s), "Not a colour: write it as #rrggbb, like #d42a20."
    field, how, said = page.get_by_label("Accent as a hex colour"), page.locator("#set-accent .how .said"), page.locator("#said")
    for end, tells, to_all in ((None, wrong, ""), (ANSWER_503, f"Not saved: Another program is writing to the vault. Try again. {wrong}", "Not saved: ")):
        held = list[Route]()
        page.route("**/api/settings", held.append)
        page.evaluate("document.getElementById('said').textContent = ''")
        for text in ("#00ff88", "red"):
            field.fill(text)
            field.press("Enter")
            soon(page, lambda text=text: len(held) == 1 or text == "red")
        assert how.inner_text() == wrong
        held[0].fulfill(**end) if end else held[0].continue_()
        page.wait_for_timeout(500)
        assert how.inner_text() == tells and field.input_value() == "red" and field.get_attribute("aria-invalid") == "true"
        assert said.inner_text().startswith(to_all) and "Saved" not in said.inner_text(), said.inner_text()
        page.unroute("**/api/settings")
    assert threadpage.settings(s.vault, "personal")["accent"] == "#00ff88"
    field.fill("#00ff99")
    field.press("Enter")
    how.filter(has_text=re.compile("^Saved$")).wait_for()
    expected_trouble(s, "503")


def check_a_refused_save_puts_the_control_back(site: Callable[..., Site]) -> None:
    """With the settings route failing the choice returns to the stored one
    and its row says why; a number the server refuses is put back with the
    server's rule."""
    s = site(shop, page_world)
    page = appearance_tab(s)
    page.route("**/api/settings", lambda route: route.fulfill(status=500, json={"error": "The disk is full."}))
    page.get_by_role("radio", name="Night").check()
    page.locator("#set-appearance").get_by_text("Not saved: The disk is full.").wait_for()
    day_or_night = page.get_by_role("radiogroup", name="Day or night")
    assert day_or_night.get_by_role("radio", name="System").is_checked() and not day_or_night.get_by_role("radio", name="Night").is_checked()
    page.unroute("**/api/settings")
    go(page, "#/settings/home")
    hours = page.get_by_label("Idle threads")
    hours.fill("30")
    hours.press("Enter")
    page.locator("#set-idle_hours").get_by_text("Not saved: give a whole number from 0 to 24.").wait_for()
    assert hours.input_value() == "2" and threadpage.settings(s.vault, "personal")["idle_hours"] == 2
    hours.fill("6")
    hours.press("Enter")
    page.locator("#set-idle_hours").get_by_text("Saved").wait_for()
    assert threadpage.settings(s.vault, "personal")["idle_hours"] == 6
    s.trouble[:] = [text for text in s.trouble if not re.search(r"status of (400|500)\b", text)]


ACCENT_NOW = """(() => {
  const probe = document.body.appendChild(document.createElement('i'));
  probe.style.color = 'var(--accent)';
  const colour = getComputedStyle(probe).color;
  probe.remove();
  return colour;
})()"""


def check_the_rails_switch_and_the_appearance_control_agree(site: Callable[..., Site]) -> None:
    """D9: one setting, two controls; each shows what the other chose."""
    s = site(shop, page_world, color_scheme="light")
    page = appearance_tab(s)
    switch = page.locator("#rail").get_by_role("group", name="Day or night")
    day_or_night = page.get_by_role("radiogroup", name="Day or night")
    with page.expect_response("**/api/settings"):
        switch.get_by_role("button", name="Night").click()
    soon(page, lambda: day_or_night.get_by_role("radio", name="Night").is_checked())
    with page.expect_response("**/api/settings"):
        day_or_night.get_by_role("radio", name="Day").check()
    soon(page, lambda: switch.get_by_role("button", name="Day").get_attribute("aria-pressed") == "true")
    assert switch.get_by_role("button", name="Night").get_attribute("aria-pressed") == "false"
    assert threadpage.settings(s.vault, "personal")["appearance"] == "light"


def check_a_second_tab_takes_a_changed_accent_within_10_s(site: Callable[..., Site]) -> None:
    """There is no push from the server: the other tab of the account
    re-reads the look while it is shown, and paints the new accent within
    10 s of the save."""
    s = site(shop, page_world, color_scheme="dark")
    other = s.open(s.new_link())
    page = appearance_tab(s)
    blue = rgb(themes.palette(themes.BUILT_IN["ridge"], "dark", themes.ACCENTS["Blue"])["accent"])
    assert other.evaluate(ACCENT_NOW) != blue
    with page.expect_response("**/api/settings"):
        page.get_by_role("radio", name="Blue").check()
    saved = time.monotonic()
    until(lambda: other.evaluate(ACCENT_NOW) == blue, within=10)
    print(f"  the other tab took it after {time.monotonic() - saved:.1f} s")


def check_the_themes_follow_the_vault(site: Callable[..., Site]) -> None:
    """A theme's file comes and goes while Appearance is open. A colour that
    is half typed stays as it is, with the caret in it."""
    s = site(shop, page_world)
    page = appearance_tab(s)
    dusky_there = page.get_by_label("Theme", exact=True).locator("option", has_text="Dusky")
    assert dusky_there.count() == 0
    ui_world.write(s.vault, f"{themes.FOLDER}/Dusky.json", DUSKY)
    dusky_there.wait_for(state="attached", timeout=WITHIN)
    field = page.get_by_label("Accent as a hex colour")
    field.fill("#84")
    page.keyboard.press("ArrowLeft")
    now = "[document.activeElement.getAttribute('aria-label'), document.activeElement.value, document.activeElement.selectionStart]"
    before, element = page.evaluate(now), field.element_handle()
    assert before == ["Accent as a hex colour", "#84", 2]
    (s.vault / themes.FOLDER / "Dusky.json").unlink()
    page.wait_for_timeout(WITHIN + 500)
    assert page.evaluate(now) == before and element.evaluate("el => el === document.activeElement")
    page.keyboard.press("Tab")
    dusky_there.wait_for(state="detached", timeout=WITHIN)
    assert field.input_value() == "#84"


def check_settings_that_cant_be_loaded_say_why(site: Callable[..., Site]) -> None:
    """A tab that changes settings shows no guessed value: it says why it
    has none and offers Try again."""
    s = site(shop, page_world)
    page = s.page
    page.route("**/api/look", lambda route: route.fulfill(status=500, json={"error": "The vault can't be read."}))
    for tab in ("appearance", "home", "context"):
        go(page, f"#/settings/{tab}")
        page.locator("#app").get_by_text("Settings couldn't be loaded.").wait_for()
        page.locator("#app").get_by_text("The vault can't be read.").wait_for()
        assert page.locator("#app").locator("input, select").count() == 0, tab
        assert page.locator(".settings-tab > :not(h2)").first.text_content() == KEPT_LINE, tab
    page.unroute("**/api/look")
    page.get_by_role("button", name="Try again").click()
    page.get_by_label("Near its limit").wait_for()
    assert page.get_by_label("Near its limit").input_value() == "80"
    s.trouble[:] = [text for text in s.trouble if "status of 500" not in text]


def check_a_deleted_theme_file_is_named(site: Callable[..., Site]) -> None:
    """The theme kept for the account loses its file: the list shows Ridge
    in use and one line names the file that is gone, in this tab and in a
    tab of a new login that never saw it chosen (09's report)."""
    s = site(dusky, page_world, color_scheme="dark")
    page = appearance_tab(s)
    with page.expect_response("**/api/settings"):
        page.get_by_label("Theme", exact=True).select_option(label="Dusky")
    (s.vault / themes.FOLDER / "Dusky.json").unlink()
    page.reload()
    page.wait_for_selector("#app[aria-busy=false]")
    theme = appearance_tab(s).get_by_label("Theme", exact=True)
    assert theme.input_value() == "ridge"
    page.locator("#set-theme").get_by_text("Dusky.json is gone from the vault's themes folder, so Ridge is used.").wait_for()
    ridge = themes.palette(themes.BUILT_IN["ridge"], "dark")
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == rgb(ridge["canvas"])
    fresh = appearance_tab(s, s.open(s.new_link()))
    fresh.locator("#set-theme").get_by_text("Dusky.json is gone from the vault's themes folder, so Ridge is used.").wait_for(timeout=3000)


def band(page: Page) -> list[tuple[str, str]]:
    cells = page.locator("#bar .counts > div")
    return [(cell.locator("dt").text_content() or "", cell.locator("dd").text_content() or "") for cell in cells.all()]


def tab_text(page: Page, tab: str) -> str:
    go(page, f"#/settings/{tab}")
    page.locator("#app").get_by_role("heading", name=TABS[tab], exact=True).wait_for()
    return squeeze(page.locator(".settings-tab").inner_text())


def check_the_read_only_tabs_show_what_the_server_gives(site: Callable[..., Site]) -> None:
    """The header band names the vault, the account and the version (whom
    the settings are kept for is said on the tabs they live on, v18/02);
    Account and access, Machines and About show the server's answer in
    words."""
    s = site(shop, page_world)
    page = s.page
    go(page, "#/settings")
    soon(page, lambda: len(band(page)) == 3)
    assert band(page) == [("Vault", s.vault.name), ("Account", "Personal"), ("Version", erudition.__version__)], band(page)
    access = tab_text(page, "access")
    for said in ("Account Personal", "Reads Everything in the vault", "Writes Everything in the vault"):
        assert said in access, (said, access)
    machines = tab_text(page, "machines")
    for said in ("my-laptop This machine · last reported 10 Mar, 07:00 Failed checks · 3 threads",
                 "attic No report yet Never reported", "desk-pc Last reported 9 Mar, 21:00 Failed checks",
                 "old-pc Last reported 1 Mar, 08:00 Silent"):
        assert said in machines, (said, machines)
    about = tab_text(page, "about")
    for said in (f"Version Erudition {erudition.__version__}. This vault pins 0.13.0.", "Health 9 to fix",
                 "Anton, Montserrat and DM Mono are bundled with Erudition under the SIL Open Font License 1.1."):
        assert said in about, (said, about)
    assert [link.get_attribute("href") for link in page.locator(".settings-tab a").all()] == [
        "#/health", "/fonts/anton-OFL.txt", "/fonts/montserrat-OFL.txt", "/fonts/dm-mono-OFL.txt"]
    page.locator(".settings-tab").get_by_role("link", name="9 to fix").click()
    title(page, "Health")


PLANTED = ("Secret-Launch-7f3a", "Private-Journal-7f3a", "Therapy-Notes-7f3a", "Hidden-7f3a", "shared/recipes", "Garden")
"""Personal folders, notes and a theme acme may not read, a zone waiting
for approval that isn't acme's, and the personal account's project."""


def check_a_work_account_sees_only_its_own_access(site: Callable[..., Site]) -> None:
    """As acme, no tab of Settings names a folder, note, theme or zone it
    may not see; Account and access lists its own zone and says where
    access is changed."""
    def planted(vault: Path) -> None:
        shop(vault)
        ui_world.write(vault, "01-Projects/Secret-Launch-7f3a/Secret-Launch-7f3a.md", ui_world.project("active", "", "- [ ] Launch\n"))
        ui_world.write(vault, "Private-Journal-7f3a/Therapy-Notes-7f3a.md", "# Notes\n")
        ui_world.write(vault, f"{themes.FOLDER}/Hidden-7f3a.json", '{"name": "Hidden-7f3a", "canvas": "#101010", "accent": "#d42a20"}')

    s = site(planted, page_world)
    theirs = s.beside("thread-bakery", "acme", at="#/settings")
    texts = {tab: tab_text(theirs, tab) for tab in TABS}
    shown = " ".join([*texts.values(), squeeze(theirs.locator("#bar").inner_text()), theirs.title()])
    assert not [name for name in PLANTED if name.casefold() in shown.casefold()], [name for name in PLANTED if name.casefold() in shown.casefold()]
    for said in ("Account Acme", "Reads professional/acme", "Writes professional/acme",
                 "Access is set in the vault's machine manifest and approved from the personal account. It can't be changed from this page."):
        assert said in texts["access"], (said, texts["access"])
    assert ("Account", "Acme") in band(theirs) and 2 <= len(band(theirs)) <= 3, band(theirs)
    assert "Kept for" not in [label for label, _ in band(theirs)]
    assert "Hidden-7f3a" in squeeze(tab_text(s.page, "appearance")), "the personal account lists the planted theme"


def check_machine_names_stay_out_of_element_ids(site: Callable[..., Site]) -> None:
    """A machine's name is text a machine chose: with a space, a quote or a
    name two machines share it never goes raw into an element's id, and
    every id on the tab is one of a kind (09's critic)."""
    names = ["Mac mini", "Mac mini", 'desk"pc', "set-appearance"]

    def machines(home: dict) -> None:
        home["rail"]["machines"] = [{"name": name, "state": "ok", "threads": None, "last_seen": None} for name in names]

    s = site(shop, page_world)
    answers(s.context, "/api/home", machines)
    page = s.open(s.new_link())
    go(page, "#/settings/machines")
    page.locator(".settings-tab .set").first.wait_for()
    assert page.locator(".settings-tab .set[id^=set-machine-]").count() == len(names)
    ids = page.evaluate("[...document.querySelectorAll('[id]')].map(el => el.id)")
    assert len(ids) == len(set(ids)), sorted(ids)
    assert not [id for id in ids if any(name.lower().replace(" ", "-") in id.lower() or name in id for name in names[:3])], ids
    no_findings(page)


def check_sign_out_leaves_the_signed_out_view(site: Callable[..., Site]) -> None:
    """Sign out says goodbye through `/api/bye`, forgets the tab's key and
    shows the signed-out view; from then on the page sends nothing with a
    key, and a call it makes is refused before it leaves the page. The
    server ends the key too, so a copy of it opens nothing (09's report)."""
    s = site(shop, page_world)
    page = s.page
    go(page, "#/settings/about")
    key = page.evaluate("sessionStorage.getItem('key')")
    keyed: list[str] = []
    page.on("request", lambda request: keyed.append(request.url) if request.headers.get("x-erudition-key") else None)
    with page.expect_request("**/api/bye"):
        page.get_by_role("button", name="Sign out of this page").click()
    page.get_by_text("You signed out of this page.", exact=False).wait_for()
    assert page.locator("#rail").is_hidden() and page.locator("#bar").is_hidden()
    assert page.evaluate("Object.keys(sessionStorage).filter(name => ['key', 'look'].includes(name))") == []
    keyed.clear()
    page.clock.fast_forward(61_000)
    page.wait_for_timeout(300)
    assert page.evaluate("import('/server.js').then(server => server.call('/api/look', {}))") == {"error": "no answer"}
    assert not keyed, keyed
    page.reload()
    page.get_by_text(LOGGED_OUT).wait_for()
    assert not keyed, keyed
    refused = page.evaluate("""key => fetch('/api/look', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Erudition-Key': key},
        body: '{}'}).then(answer => answer.status)""", key)
    s.trouble[:] = [text for text in s.trouble if "403" not in text]
    assert refused == 403, refused


def with_a_broken_theme(vault: Path) -> None:
    dusky(vault)
    (vault / themes.FOLDER / "Half.json").write_text('{"name": "Half", "accent": ', encoding="utf-8")


def check_every_settings_tab_reads_well(site: Callable[..., Site], shots: Path) -> None:
    """axe finds nothing serious on any tab, night or day; at 400, 560 and
    1280 px nothing scrolls sideways but the tab bar, inside itself."""
    for scheme, name in (("dark", "night"), ("light", "day")):
        s = site(with_a_broken_theme, page_world, color_scheme=scheme)
        page = s.page
        for tab in TABS:
            tab_text(page, tab)
            no_findings(page)
            for width in WIDTHS:
                page.set_viewport_size({"width": width, "height": 900})
                page.wait_for_timeout(50)
                fits(page, f"settings {tab} {name}")
                bar = page.evaluate("(el => [el.scrollWidth, el.clientWidth])(document.querySelector('.settings-tabs'))")
                assert bar[0] > bar[1] if width == 400 else width == 560 or bar[0] <= bar[1], (tab, width, bar)
                page.screenshot(path=shots / f"settings-{name}-{tab}-{width}.png", full_page=True)
            page.set_viewport_size({"width": 1280, "height": 900})
        s.close()


def stops(page: Page, limit: int = 40) -> list[str]:
    """What Tab reaches in the view, from the first tab of the bar on."""
    page.locator(".settings-tabs a").first.focus()
    found = [focused(page)]
    for _ in range(limit):
        page.keyboard.press("Tab")
        if not page.evaluate("document.getElementById('app').contains(document.activeElement)"):
            break
        found.append(focused(page))
    return found


def check_every_settings_control_works_by_keyboard(site: Callable[..., Site]) -> None:
    """Every control of a tab is a Tab stop, a radio group moves with the
    arrows, a tab is chosen with Enter and keeps the focus on the bar."""
    s = site(shop, page_world)
    page = appearance_tab(s)
    reached = stops(page)
    assert reached == [*(f"tab {slug}" for slug in TABS), "appearance system", "accent Red", "accent hex", "theme", "motion system"], reached
    page.get_by_role("radiogroup", name="Day or night").get_by_role("radio", name="System").focus()
    with page.expect_response("**/api/settings"):
        page.keyboard.press("ArrowLeft")
    soon(page, lambda: threadpage.settings(s.vault, "personal")["appearance"] == "dark")
    page.get_by_role("radio", name="Red", exact=True).focus()
    with page.expect_response("**/api/settings"):
        page.keyboard.press("ArrowRight")
    soon(page, lambda: threadpage.settings(s.vault, "personal")["accent"] == themes.ACCENTS["Amber"])
    page.locator(".settings-tabs a", has_text="Context window").focus()
    page.keyboard.press("Enter")
    page.wait_for_url("**/#/settings/context")
    soon(page, lambda: current_tab(page) == "Context window")
    page.get_by_label("Near its limit").wait_for()
    assert focused(page) == "tab context", focused(page)
    reached = stops(page)
    assert reached[6:] == ["near_limit", "breakdown_open largest"], reached
    go(page, "#/settings/home")
    assert stops(page)[6:] == ["idle_hours", "today_lines", "open_in_threads"]
    page.get_by_label("Open the page beside every new thread").focus()
    with page.expect_response("**/api/settings"):
        page.keyboard.press("Space")
    soon(page, lambda: threadpage.settings(s.vault, "personal")["open_in_threads"] is False)
    go(page, "#/settings/about")
    assert stops(page)[6:] == ["new_versions daily", "about health", "licence anton", "licence montserrat", "licence dm-mono", "sign out"]


def check_looking_for_new_versions_can_be_switched_off(site: Callable[..., Site]) -> None:
    """v21/10: on the About tab, beside the version. The row says who is
    asked and that one account's "off" is everyone's here."""
    s = site(shop, page_world)
    page = s.page
    about = tab_text(page, "about")
    assert "once a day while this page is open" in about and "Off for one account is off for all on this machine." in about, about
    look = page.get_by_role("radiogroup", name="Look for new versions")
    look.get_by_role("radio", name="Daily").focus()
    with page.expect_response("**/api/settings"):
        page.keyboard.press("ArrowRight")
    soon(page, lambda: threadpage.settings(s.vault, "personal")["new_versions"] == "off")
    page.locator("#set-new_versions").get_by_text("Saved", exact=True).wait_for()
    page.reload()
    soon(page, lambda: look.get_by_role("radio", name="Off").is_checked())


# --- v18/02: where the settings are kept ----------------------------------


def check_the_kept_tabs_say_where_their_settings_live(site: Callable[..., Site]) -> None:
    """The line the band's fourth tile used to hold opens the tabs whose
    settings it is about, also while they load and when they failed."""
    s = site(shop, page_world)
    page = s.page
    for tab, kept in (("appearance", True), ("home", True), ("context", True), ("access", False), ("machines", False), ("about", False)):
        go(page, f"#/settings/{tab}")
        page.locator("#app").get_by_role("heading", name=TABS[tab], exact=True).wait_for()
        soon(page, lambda: "Loading" not in page.locator(".settings-tab").inner_text())
        first = page.locator(".settings-tab > :not(h2)").first.text_content()
        assert (first == KEPT_LINE) == kept, (tab, first)
        assert page.locator(".settings-tab").get_by_text(KEPT_LINE).count() == int(kept), tab
    version = page.locator("#bar .counts > div").last
    assert version.locator("dt").text_content() == "Version"
    face = style(version.locator("dd"), "fontFamily")
    assert face == style(page.locator("#bar .counts dd").first, "fontFamily"), face



# --- v21/05: signing out with an approval that is still held -----------------


NO_ANSWER_MS = 5_000


def approved_then_about(site: Callable[..., Site]) -> tuple[Site, Page, Locator]:
    """One draft approved on Home, its undo time still running, and the tab
    moved on to where Sign out is."""
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Approve").click()
    go(s.page, "#/settings/about")
    return s, s.page, s.page.get_by_role("button", name="Sign out of this page")


def has_key(page: Page) -> bool:
    return bool(page.evaluate("sessionStorage.getItem('key')"))


def check_signing_out_sends_a_held_approval(site: Callable[..., Site]) -> None:
    """The key ends only once the approval's slow answer is there."""
    s, page, sign_out = approved_then_about(site)
    slow: list[Route] = []
    page.route("**/api/drafts", slow.append)
    sign_out.click()
    soon(page, lambda: len(slow) == 1)
    page.wait_for_timeout(300)
    assert has_key(page) and sign_out.is_visible(), "it didn't wait for the answer"
    slow[0].continue_()
    page.get_by_text("You signed out of this page.", exact=False).wait_for()
    assert not has_key(page)
    assert D2 in log_of(s, MARCH_10) and D2 not in waiting_in(s, MARCH_10)


def check_signing_out_without_an_answer_is_asked_twice(site: Callable[..., Site]) -> None:
    """No answer within 5 s: the page says so and stays; asked again it goes."""
    s, page, sign_out = approved_then_about(site)
    slow: list[Route] = []
    page.route("**/api/drafts", slow.append)
    sign_out.click()
    soon(page, lambda: len(slow) == 1)
    page.clock.fast_forward(NO_ANSWER_MS - 1_000)
    page.wait_for_timeout(100)
    told = page.locator("#set-sign_out").get_by_text("A draft wasn't sent", exact=False)
    assert told.count() == 0
    page.clock.fast_forward(1_500)
    told.wait_for()
    assert has_key(page) and sign_out.is_visible()
    sign_out.click()
    page.get_by_text("You signed out of this page.", exact=False).wait_for()
    assert not has_key(page) and len(slow) == 1


def given_up(site: Callable[..., Site]) -> tuple[Site, Page, Route, Locator]:
    """The page after 5 s without an answer: the approval still on its way, and what the page says of it."""
    s, page, sign_out = approved_then_about(site)
    slow: list[Route] = []
    page.route("**/api/drafts", slow.append)
    sign_out.click()
    soon(page, lambda: len(slow) == 1)
    page.clock.fast_forward(NO_ANSWER_MS + 500)
    told = page.locator("#set-sign_out .bad")
    told.get_by_text("A draft wasn't sent", exact=False).wait_for()
    return s, page, slow[0], told


def check_a_late_answer_takes_the_sign_out_message_back(site: Callable[..., Site]) -> None:
    """It said the draft wasn't sent, and then the draft was saved."""
    s, page, slow, told = given_up(site)
    slow.continue_()
    soon(page, lambda: told.count() == 0)
    assert has_key(page) and D2 in log_of(s, MARCH_10)
    page.get_by_role("button", name="Sign out of this page").click()
    page.get_by_text("You signed out of this page.", exact=False).wait_for()


def check_a_late_refusal_says_where_the_draft_is(site: Callable[..., Site]) -> None:
    s, page, slow, told = given_up(site)
    slow.fulfill(**ANSWER_503)
    told.get_by_text("A draft wasn't saved. It is back on Home", exact=False).wait_for()
    assert told.count() == 1 and D2 in waiting_in(s, MARCH_10)
    expected_trouble(s, "503")


def check_a_refused_draft_is_named_beside_a_silent_one(site: Callable[..., Site]) -> None:
    """Two are held, one is refused and the other gets no answer: the page
    says both, and still says the first when the second was saved after all."""
    s = reviewing(site)
    page, slow = s.page, []

    def answer(route: Route) -> None:
        if "Planned" in (route.request.post_data or ""):
            route.fulfill(**ANSWER_503)
        else:
            slow.append(route)

    page.route("**/api/drafts", answer)
    for words in ("Planned", "Labelled"):
        draft(s, words).get_by_role("button", name="Approve").click()
    go(page, "#/settings/about")
    page.get_by_role("button", name="Sign out of this page").click()
    soon(page, lambda: len(slow) == 1)
    page.clock.fast_forward(NO_ANSWER_MS + 500)
    told = page.locator("#set-sign_out .bad")
    told.get_by_text("A draft wasn't sent", exact=False).wait_for()
    assert "A draft wasn't saved. It is back on Home" in told.inner_text()
    slow[0].continue_()
    soon(page, lambda: "wasn't sent" not in told.inner_text())
    assert "A draft wasn't saved. It is back on Home" in told.inner_text() and has_key(page)
    assert D1 in waiting_in(s, MARCH_5) and D2 in log_of(s, MARCH_10)
    expected_trouble(s, "503")


def check_clicking_sign_out_again_and_again_says_goodbye_once(site: Callable[..., Site]) -> None:
    s, page, sign_out = approved_then_about(site)
    slow: list[Route] = []
    goodbyes: list[str] = []
    page.route("**/api/drafts", slow.append)
    page.on("request", lambda request: goodbyes.append(request.url) if request.url.endswith("/api/bye") else None)
    sign_out.click(click_count=3)
    soon(page, lambda: len(slow) == 1)
    sign_out.click()
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url.split("/", 3)[3]) if request.headers.get("x-erudition-key") else None)
    slow[0].continue_()
    page.get_by_text("You signed out of this page.", exact=False).wait_for()
    assert len(goodbyes) == 1, goodbyes
    assert asked == ["api/bye"], "it asked for more while its login ended"
    assert D2 in log_of(s, MARCH_10)


def check_signing_out_stops_for_an_approval_that_came_back(site: Callable[..., Site]) -> None:
    """A refused approval is back on Home, the inbox field still takes a line,
    and the next sign-out goes through."""
    s, page, sign_out = approved_then_about(site)
    page.route("**/api/drafts", lambda route: route.fulfill(**ANSWER_503))
    sign_out.click()
    page.locator("#set-sign_out").get_by_text("A draft wasn't saved", exact=False).wait_for()
    assert has_key(page)
    go(page, "#/")
    assert "Not saved: Another program is writing to the vault" in draft(s, "Labelled").inner_text()
    assert D2 in waiting_in(s, MARCH_10)
    go(page, "#/settings/about")
    sign_out.click()
    page.get_by_text("You signed out of this page.", exact=False).wait_for()
    expected_trouble(s, "503")


def check_a_sign_out_that_the_server_didnt_take_is_said(site: Callable[..., Site]) -> None:
    """The login is still good then. The page stays and works on; asked again
    it goes, and says what became of the login."""
    s = reviewing(site)
    page = s.page
    page.route("**/api/bye", lambda route: route.fulfill(**ANSWER_503))
    go(page, "#/settings/about")
    sign_out, told = page.get_by_role("button", name="Sign out of this page"), page.locator("#set-sign_out .bad")
    sign_out.click()
    told.get_by_text("this login hasn't ended", exact=False).wait_for()
    assert has_key(page)
    add_line(page, "Buy string")
    toast(page, "Added to inbox")
    go(page, "#/")
    draft(s, "Labelled").get_by_role("button", name="Approve").click()
    toast(page, "Approved.")
    go(page, "#/settings/about")
    sign_out.click()
    page.get_by_text("its login ends by itself within 7 days", exact=False).wait_for()
    assert not has_key(page) and D2 in log_of(s, MARCH_10)
    expected_trouble(s, "503")


def check_signing_out_takes_no_approval_it_cant_send(site: Callable[..., Site]) -> None:
    """While a line for the inbox is on its way nothing more is approved, and
    when that line is refused approving works again."""
    s = reviewing(site)
    page, slow = s.page, []
    go(page, "#/settings/about")
    page.route("**/api/capture", slow.append)
    add_line(page, "A line")
    page.get_by_role("button", name="Sign out of this page").click()
    soon(page, lambda: len(slow) == 1)
    go(page, "#/")
    draft(s, "Labelled").get_by_role("button", name="Approve").click()
    toast(page, "Signing out").wait_for()
    assert draft(s, "Labelled").count() == 1
    slow[0].fulfill(**ANSWER_503)
    toast(page, "Not added to the inbox").wait_for()
    draft(s, "Labelled").get_by_role("button", name="Approve").click()
    toast(page, "Approved.").wait_for()
    assert draft(s, "Labelled").count() == 0
    expected_trouble(s, "503")


# --- who may do what (v21/20) -----------------------------------------------------

OTHER_ZONES = '\n[zones."shared/recipes"]\nnotes = ["01-Projects/Garden"]\n\n[zones."shared/tools"]\nnotes = ["01-Projects/Tools"]\n'
WAITING_GRANT = ', { zone = "shared/recipes", allow = ["read"] }'
BOTH_OPENED = {"professional/acme": ("read", "write", "log"), "shared/recipes": ("read", "write")}
NOT_KNOWN = "No answer came, so it isn't known whether this was done."


def manifest_of(vault: Path) -> Path:
    return vault / ui_world.DEFAULT_MANIFEST_PATH


def approve_all(vault: Path) -> None:
    ui_world.write_lock(vault, load_manifest(vault).access)


def granting(vault: Path) -> None:
    """Nothing waits. acme has its own zone and nobody the other two; the
    garden's note links to a note of the one and to one in no zone, which
    holds a mail address."""
    text = manifest_of(vault).read_text(encoding="utf-8")
    ui_world.write(vault, "System/machines.toml", text.replace(WAITING_GRANT, "").replace(ui_world.RECIPES, OTHER_ZONES))
    garden = vault / "01-Projects/Garden/Garden.md"
    ui_world.write(vault, "01-Projects/Garden/Garden.md", garden.read_text(encoding="utf-8") + "\nSee [[Compost plan]] and [[Tools]].\n")
    ui_world.write(vault, "01-Projects/Garden/Beds.md", "# Beds\n\nAsk someone@example.com about the wood.\n")
    ui_world.write(vault, "Ideas/Compost plan.md", "# Compost plan\n\nWritten with someone@example.com.\n")
    ui_world.write(vault, "01-Projects/Tools/Tools.md", ui_world.project("active", "", "- [ ] Sharpen the spade\n"))
    approve_all(vault)
    if (vault / ".git").is_dir():
        page_world.git(vault, "add", "-A")
        page_world.git(vault, "commit", "-qm", "more notes")
        page_world.git(vault, "push", "-q")


def access_files(s: Site) -> tuple[bytes, bytes]:
    return manifest_of(s.vault).read_bytes(), (s.vault / ui_world.LOCK_PATH).read_bytes()


def has_now(s: Site, account: str = "acme") -> dict[str, tuple[str, ...]]:
    """What the manifest grants `account`, once that is what was approved."""
    table = load_manifest(s.vault).access
    assert table is not None and load_lock(s.vault) == table, "the manifest and what is approved differ"
    return {grant.zone: grant.allow for grant in table.accounts[account].grants}


def access_tab(s: Site, page: Page | None = None) -> Page:
    page = page or s.page
    go(page, "#/settings/access")
    page.get_by_role("heading", name="Other accounts").wait_for()
    return page


def box(page: Page, zone: str, action: str, account: str = "acme") -> Locator:
    return page.get_by_role("checkbox", name=f"{account}: {action} {zone}", exact=True)


def access_part(page: Page, name: str) -> Locator:
    return page.locator(".access-part", has=page.get_by_role("heading", name=name, exact=True))


def look_at_it(page: Page) -> str:
    """The plan's words, once "See what changes" brought it."""
    page.get_by_role("button", name="See what changes").click()
    access_part(page, "What changes").wait_for()
    return squeeze(access_part(page, "What changes").inner_text())


def apply_it(page: Page) -> str:
    page.get_by_role("button", name="Apply", exact=True).click()
    access_part(page, "Applied").wait_for()
    return squeeze(access_part(page, "Applied").inner_text())


def told(page: Page, words: str) -> None:
    """The tab says why something came to nothing, in the bad colour, and it
    is read out."""
    page.locator(".settings-tab .bad", has_text=words).wait_for()
    assert words in page.locator("#said").inner_text(), page.locator("#said").inner_text()


def in_order(text: str, *words: str) -> None:
    at = [text.find(word) for word in words]
    assert -1 not in at and at == sorted(at), (dict(zip(words, at, strict=True)), text)


def seen_at_every_width(page: Page, shots: Path, name: str) -> None:
    """The tab night and day at three widths: it fits, axe finds nothing
    serious, and nothing is red but what DIRECTION.md and a plan may mark."""
    for scheme in ("dark", "light"):
        page.emulate_media(color_scheme=scheme)
        for width in (1280, 768, 400):
            page.set_viewport_size({"width": width, "height": 900})
            page.wait_for_timeout(50)
            fits(page, f"{name} {scheme}")
            page.screenshot(path=shots / f"access-{name}-{scheme}-{width}.png", full_page=True)
        no_findings(page)
        stray = [use for use in red_uses(page, RED_ALLOWED) if not use["allowed"]]
        assert not stray, (name, scheme, stray)
    page.set_viewport_size({"width": 1280, "height": 900})


def check_access_is_granted_from_the_page(site: Callable[..., Site], shots: Path) -> None:
    """Two ticks, the plan in words with what was found first, one linked
    file ticked, Apply: the manifest and the approval hold just that, and
    acme's open tab reads the note."""
    s = site(granting, page_world)
    page, before = access_tab(s), access_files(s)
    theirs = s.beside("thread-bakery", "acme", at="#/note/01-Projects/Garden/Garden.md")
    not_found(s)
    assert "The oven" not in theirs.locator("body").inner_text() and "Check the two beds" not in theirs.locator("body").inner_text()
    assert box(page, "professional/acme", "read").is_checked() and not box(page, "shared/recipes", "read").is_checked()
    assert page.get_by_role("button", name="See what changes").count() == 0, "nothing is ticked and nothing waits"
    seen_at_every_width(page, shots, "table")
    box(page, "shared/recipes", "read").check()
    box(page, "shared/recipes", "write").check()
    assert page.get_by_text("Changed here, not applied yet").count() == 1
    seen_at_every_width(page, shots, "ticked")

    text = look_at_it(page)
    in_order(text, "Your change", "acme gets access to shared/recipes: read, write", "Look at", "someone@example.com", "acme can read",
             "acme can change", "Linked from what becomes readable, and closed", "Let acme read all of shared/tools",
             "Add Ideas/Compost plan.md to shared/recipes", "Apply")
    assert "This waited" not in text
    offers = access_part(page, "What changes").get_by_role("checkbox")
    assert offers.count() == 2 and not any(one.is_checked() for one in offers.all())
    assert focused(page) == "access plan", focused(page)
    seen_at_every_width(page, shots, "plan")
    assert access_files(s) == before, "a look wrote something"

    offers.nth(1).check()
    said = apply_it(page)
    assert "The new access is in force." in said and focused(page) == "access done", (said, focused(page))
    assert has_now(s) == BOTH_OPENED
    zone = load_manifest(s.vault).access.zones  # type: ignore[union-attr]
    assert zone["shared/recipes"].notes == ("01-Projects/Garden", "Ideas/Compost plan.md") and zone["shared/tools"].notes == ("01-Projects/Tools",)
    soon(page, lambda: box(page, "shared/recipes", "write").is_checked())
    assert page.get_by_text("Changed here, not applied yet").count() == 0
    seen_at_every_width(page, shots, "applied")
    theirs.reload()
    theirs.get_by_text("Check the two beds").first.wait_for()


def check_until_apply_is_pressed_it_says_that_nothing_changed(site: Callable[..., Site]) -> None:
    """Beside the button, as long as that is so."""
    s = site(granting)
    page, before = access_tab(s), access_files(s)
    box(page, "shared/recipes", "read").check()
    look_at_it(page)
    beside = page.locator(".acts", has=page.get_by_role("button", name="Apply", exact=True)).get_by_text("Nothing has changed yet.", exact=True)
    assert beside.is_visible() and access_files(s) == before
    held: list[Route] = []
    page.route("**/api/access/apply", held.append)
    page.get_by_role("button", name="Apply", exact=True).click()
    page.get_by_role("button", name="Applying…").wait_for()
    soon(page, lambda: len(held) == 1)
    assert beside.count() == 0 and page.get_by_text("Nothing has changed yet.").count() == 0, "said of an apply that is on its way"
    held[0].continue_()
    access_part(page, "Applied").wait_for()
    assert page.get_by_text("Nothing has changed yet.").count() == 0 and has_now(s)["shared/recipes"] == ("read",)


def granting_a_shelf(vault: Path) -> None:
    """Beside `granting`'s zones one without a project, and one that acme
    may log to and that has none any more."""
    granting(vault)
    text = manifest_of(vault).read_text(encoding="utf-8")
    ui_world.write(vault, "System/machines.toml", text.replace('"log"] }]', '"log"] }, { zone = "shared/attic", allow = ["read", "log"] }]')
                   + '\n[zones."shared/shelf"]\nnotes = ["Ideas"]\n\n[zones."shared/attic"]\nnotes = ["01-Projects/Attic"]\n')
    ui_world.write(vault, "01-Projects/Attic/Boxes.md", "# Boxes\n")
    approve_all(vault)


def check_log_has_a_box_only_where_it_does_something(site: Callable[..., Site], shots: Path) -> None:
    """In a zone with a project, and where the right is there already, to
    take it back. A project that comes brings the box."""
    s = site(granting_a_shelf)
    page = access_tab(s)
    boxes = {zone: [action for action in ("read", "write", "log") if box(page, zone, action).count()]
             for zone in ("professional/acme", "shared/recipes", "shared/tools", "shared/shelf", "shared/attic")}
    assert boxes == {**dict.fromkeys(boxes, ["read", "write", "log"]), "shared/shelf": ["read", "write"]}, boxes
    row = page.locator(".access-of tbody tr", has_text="shared/shelf")
    assert row.locator("td").count() == 3 and "No project to log about" in (row.locator("td").last.text_content() or "")
    page.get_by_text("A zone without a project has no box for Log.").wait_for()
    seen_at_every_width(page, shots, "no-log-box")
    box(page, "shared/attic", "log").uncheck()
    assert box(page, "shared/attic", "log").count() == 1 and page.get_by_text("Changed here, not applied yet").count() == 1
    text = look_at_it(page)
    assert "acme's access to shared/attic changes to: read (before: read, add Log lines)" in text, text
    apply_it(page)
    assert has_now(s)["shared/attic"] == ("read",)
    soon(page, lambda: box(page, "shared/attic", "log").count() == 0)


def check_what_waits_is_seen_before_it_is_approved(site: Callable[..., Site], shots: Path) -> None:
    """A change somebody made to the manifest waits. It leads from Home to
    the tab, is listed before anything is ticked and first in every plan;
    "Not now" approves nothing, Apply takes both."""
    s = site(granting_and_waiting, page_world)
    page, before = s.page, access_files(s)
    item = page.locator("#needs li", has_text="An access change waits for your approval")
    assert "New zone" not in item.inner_text() and "acme gets access to shared/recipes: read" in item.inner_text(), item.inner_text()
    assert item.get_by_role("button", name="Copy command").count() == 0
    item.get_by_role("link", name="Look at it").click()
    page.wait_for_url("**/#/settings/access")
    access_part(page, "Waiting for your approval").wait_for()
    assert "acme gets access to shared/recipes: read" in access_part(page, "Waiting for your approval").inner_text()
    assert "Waits for your approval. In force now: nothing" in squeeze(page.locator(".access-of tbody tr", has_text="shared/recipes").inner_text())
    seen_at_every_width(page, shots, "waiting")

    box(page, "shared/tools", "read").check()
    text = look_at_it(page)
    in_order(text, "This waited for your approval already", "acme gets access to shared/recipes: read", "And this is your change",
             "acme gets access to shared/tools: read", "acme can read", "Add Ideas/Compost plan.md to shared/recipes", "Apply")
    seen_at_every_width(page, shots, "waiting-plan")
    page.get_by_role("button", name="Not now").click()
    assert access_part(page, "What changes").count() == 0 and focused(page) == "access look", focused(page)
    assert access_files(s) == before, "Not now wrote something"

    page.get_by_role("button", name="Undo the ticks").click()
    assert not box(page, "shared/tools", "read").is_checked()
    text = look_at_it(page)
    assert "shared/tools: read" not in text and "Your change" not in text, text
    apply_it(page)
    assert has_now(s) == {"professional/acme": ("read", "write", "log"), "shared/recipes": ("read",)}
    soon(page, lambda: access_part(page, "Waiting for your approval").count() == 0)
    go(page, "#/")
    soon(page, lambda: page.locator("#needs li", has_text="An access change").count() == 0)


def granting_and_waiting(vault: Path) -> None:
    granting(vault)
    ui_world.write(vault, "System/machines.toml", manifest_of(vault).read_text(encoding="utf-8").replace(
        'allow = ["read", "write", "log"] }]', f'allow = ["read", "write", "log"] }}{WAITING_GRANT}]'))


def check_a_tick_takes_the_place_of_what_waited(site: Callable[..., Site]) -> None:
    """What a tick replaces is named, not shown as approved."""
    s = site(granting_and_waiting)
    page = access_tab(s)
    box(page, "shared/recipes", "read").uncheck()
    text = look_at_it(page)
    in_order(text, "This waited too, and your change takes its place", "acme gets access to shared/recipes: read")
    assert "This waited for your approval already" not in text, text
    page.get_by_role("button", name="Apply", exact=True).click()
    access_part(page, "Applied").get_by_text("What waited is taken back. Access stays as it was approved.").wait_for()
    assert has_now(s) == {"professional/acme": ("read", "write", "log")}


def check_access_is_taken_away_from_the_page(site: Callable[..., Site], shots: Path) -> None:
    """The same steps the other way: what closes is named, and acme's open
    tab is out at its next request for the note it had."""
    s = site(granting, page_world)
    page = access_tab(s)
    theirs = s.beside("thread-bakery", "acme", at=f"#/note/{BAKERY_NOTE}")
    theirs.get_by_text("Holiday menu page").first.wait_for()
    for action in ("read", "write", "log"):
        box(page, "professional/acme", action).uncheck()
    text = look_at_it(page)
    in_order(text, "Your change", "acme loses its access to professional/acme: read, write, add Log lines", "acme can no longer read",
             "It opens nothing on this machine that is closed now.", "Apply")
    assert access_part(page, "What changes").get_by_role("checkbox").count() == 0
    seen_at_every_width(page, shots, "revoke")
    apply_it(page)
    assert has_now(s) == {}
    theirs.reload()
    theirs.wait_for_selector("#app[aria-busy=false]")
    assert "Holiday menu page" not in theirs.locator("body").inner_text()
    expected_trouble(s, "404", "403")


def check_what_an_account_may_no_longer_see_is_gone_from_its_open_views(site: Callable[..., Site]) -> None:
    """Four tabs of acme's, open side by side: in one a person has chosen
    words of the note, in another they type. The owner takes the project away
    in another program, and then the account's own folder."""
    s = site(shop, page_world)
    at = {"note": f"#/note/{BAKERY}", "other note": f"#/note/{OVEN}", "objectives": "#/objectives", "memories": "#/memories"}
    tabs = {name: s.beside("thread-bakery", "acme", at=hash) for name, hash in at.items()}
    words = {"note": "Holiday menu page", "other note": "220 degrees", "objectives": "Holiday menu page"}
    for name, word in words.items():
        tabs[name].get_by_text(word).first.wait_for()
    memory(tabs["memories"], "Deploying the shop").wait_for()
    tabs["note"].locator(".note .text p").first.select_text()
    typing = tabs["objectives"]
    typing.locator(".project-objectives", has_text="Bakery").get_by_role("button", name="Add an objective").first.click()
    typing.keyboard.type("Half a thought")
    typing.keyboard.press("ArrowLeft")
    before = caret(typing)
    typing.wait_for_timeout(WITHIN)

    def approved(old: str, new: str) -> float:
        manifest_of(s.vault).write_text(re.sub(old, new, manifest_of(s.vault).read_text(encoding="utf-8"), count=1, flags=re.MULTILINE), encoding="utf-8")
        approve_all(s.vault)
        return time.monotonic()

    def gone(what: dict[str, str], since: float) -> None:
        left, took = dict(what), {}
        while left:
            assert time.monotonic() - since < 6, f"still there after 6 s: {left}"
            for name in [*left]:
                try:
                    is_gone = left[name] not in tabs[name].evaluate(HELD)
                except PlaywrightError:  # the page is made anew just now
                    continue
                if is_gone:
                    took[name] = time.monotonic() - since
                    del left[name]
            typing.wait_for_timeout(20)
        print("  gone after " + ", ".join(f"{seconds:.1f} s ({name})" for name, seconds in took.items()))
        assert max(took.values()) < WITHIN / 1000 + 0.5, took

    gone(words, approved("^grants = .*$", 'grants = [{ zone = "shared/recipes", allow = ["read"] }]'))
    assert typed_in(typing) == ["Half a thought"] and typing.get_by_text(THEIRS).count() == 1
    assert caret(typing) == before, "they can't go on where they were"
    for name in ("note", "other note"):
        tabs[name].get_by_text(NOTHING).wait_for(timeout=1_000)
    gone({"memories": "Deploying the shop"}, approved("claude-acme", "claude-baker"))
    expected_trouble(s, "404")


RIGHTS = "This account's access may have changed. This page reloads once your text is saved."


def check_what_is_lost_goes_while_a_person_types(site: Callable[..., Site]) -> None:
    """The garden was lent to acme and is taken back. Where a line is typed,
    the garden goes from around it, the text and the caret stay, and the page
    is made anew once that is given up; elsewhere it is at once, with the note
    beside the view."""
    s = site(shop, page_world)
    approve_all(s.vault)
    typing, reading = s.beside("thread-bakery", "acme", at="#/"), s.beside("thread-bakery", "acme", at="#/search/seeds")
    gardens = typing.locator("#rail").get_by_role("link", name="Garden")
    gardens.wait_for()
    typing.locator("#app [data-k^='edit ']").first.click()
    typing.keyboard.type(" and more")
    typing.keyboard.press("ArrowLeft")
    before = caret(typing), typed_in(typing)
    noting = s.beside("thread-bakery", "acme", at=f"#/note/{BAKERY}")
    noting.get_by_role("button", name="Add an objective").first.click()
    noting.keyboard.type("Half a thought")
    reading.locator(".hit a").first.click()
    peek_of(reading).get_by_text("Order seeds").first.wait_for()
    for page in (typing, noting, reading):
        settled(page)
    left, new = loads(typing), loads(reading)
    manifest_of(s.vault).write_text(manifest_of(s.vault).read_text(encoding="utf-8").replace(WAITING_GRANT, ""), encoding="utf-8")
    approve_all(s.vault)
    gardens.wait_for(state="hidden", timeout=WITHIN + 500)
    noting.locator("#rail").get_by_role("link", name="Garden").wait_for(state="hidden", timeout=1_500)
    assert typed_in(noting) == ["Half a thought"]
    typing.locator("#gone", has_text=RIGHTS).wait_for(timeout=1_000)
    assert "Order seeds" not in typing.evaluate(HELD) and (caret(typing), typed_in(typing)) == before
    soon(reading, lambda: len(new) == 1)
    settled(reading)
    assert "Order seeds" not in reading.evaluate(HELD) and peek_of(reading).count() == 0 and reading.locator("#gone").is_hidden()
    assert not left, "the text went with a reload"
    typing.get_by_role("button", name="Cancel").first.click()
    soon(typing, lambda: len(left) == 1)
    typing.locator("#rail").get_by_role("link", name="Bakery").wait_for()
    assert gardens.count() == 0 and typing.locator("#gone").is_hidden()


HERBS = "01-Projects/Garden/Herbs.md"


def lends_a_plan(vault: Path) -> None:
    shop(vault)
    ui_world.write(vault, HERBS, "---\ntype: note\n---\n\n# Mint under the window\n\nWater it.\n")


def garden_is_taken_back(s: Site) -> None:
    manifest_of(s.vault).write_text(manifest_of(s.vault).read_text(encoding="utf-8").replace(WAITING_GRANT, ""), encoding="utf-8")
    approve_all(s.vault)


def check_the_way_back_names_a_note_by_its_file_alone(site: Callable[..., Site]) -> None:
    """A title would stand there on, and in the browser's history, once the
    account lost the garden: while a text holds back the reload and after it.
    The way still leads back, to the page's refusal."""
    s = site(lends_a_plan, page_world)
    approve_all(s.vault)
    typing, reading = (s.beside("thread-bakery", "acme", at=f"#/note/{HERBS}") for _ in range(2))
    for page in (typing, reading):
        title(page, "Mint under the window")
        go(page, f"#/note/{BAKERY}")
        page.locator("#bar .crumbs").get_by_role("link", name="Herbs").wait_for(timeout=1_000)
    typing.get_by_role("button", name="Add an objective").first.click()
    typing.keyboard.type("Half a thought")
    typing.keyboard.press("ArrowLeft")
    before = caret(typing), typed_in(typing)
    settled(typing)
    settled(reading)
    left, new = loads(typing), loads(reading)
    garden_is_taken_back(s)
    typing.locator("#gone", has_text=RIGHTS).wait_for()
    soon(reading, lambda: len(new) == 1)
    settled(reading)
    for page in (typing, reading):
        page.locator("#bar .crumbs").get_by_role("link", name="Herbs").wait_for(timeout=1_000)
        assert "Mint" not in page.evaluate(HELD) + page.evaluate("JSON.stringify(history.state)")
    assert (caret(typing), typed_in(typing)) == before and not left
    reading.locator("#bar .crumbs").get_by_role("link", name="Herbs").click()
    reading.get_by_text(NOTHING).wait_for()
    title(reading, "Herbs")
    expected_trouble(s, "404")


def check_a_card_that_a_text_keeps_shows_nothing_that_was_lost(site: Callable[..., Site], shots: Path) -> None:
    """Home keeps the card of a thread that is off its list while a text for
    its compaction isn't sent, and it is sent from there. Its chart named a
    note of a folder for which the account gets another one: nothing else on
    Home changes by that. The answer to Home's list stands in for a day later."""
    s = site(shop, page_world)

    def lends(folder: str) -> None:
        text = manifest_of(s.vault).read_text(encoding="utf-8")
        manifest_of(s.vault).write_text(re.sub(r'(?<=\[zones."shared/recipes"\]\nnotes = ).*', f'["{folder}"]', text), encoding="utf-8")
        approve_all(s.vault)

    lends("Ideas")
    lent, sent = [True], list[Route]()

    def told(said: dict) -> None:
        marks = [{"at": "2026-03-10T07:30:00Z", "tokens": 30_000, "label": "Read Shelf.md", "kind": "step"}]
        ridge = {"points": [["2026-03-10T07:20:00Z", 20_000], ["2026-03-10T07:30:00Z", 30_000], ["2026-03-10T07:49:00Z", 49_000]], "marks": marks}
        said.update(threads=[{**row, "ridge": ridge} for row in said["threads"]] if lent else [])

    answers(s.context, "/api/active", told)
    s.context.route("**/api/compact", sent.append)
    page = s.beside("thread-bakery", "acme", at="#/")
    card, text = page.locator("#working .feature"), page.get_by_label("What the compaction should keep, if anything")
    card.get_by_text("Bakery · my-laptop").wait_for()
    assert "Shelf.md" in page.evaluate(HELD)
    text.click()
    page.keyboard.type("keep the prices")
    page.get_by_role("link", name="Whole log").focus()
    lent.clear()
    poll(page)
    card.get_by_text("Not running any more").wait_for()
    text.click()
    page.keyboard.press("End")
    page.keyboard.press("ArrowLeft")
    before = caret(page), typed_in(page)
    settled(page)
    left = loads(page)
    assert "Shelf.md" in page.evaluate(HELD)
    lends("Attic")
    page.locator("#gone", has_text=RIGHTS).wait_for()
    page.wait_for_timeout(300)
    page.screenshot(path=shots / "home-card-kept-by-a-text.png")
    held = page.evaluate(HELD)
    assert "Shelf.md" not in held and card.locator(".ridge").count() == 0 and "Bakery" not in card.inner_text()
    assert card.locator("h3").inner_text() == "Order form" and (caret(page), typed_in(page)) == before and not left
    page.keyboard.press("Enter")
    soon(page, lambda: len(sent) == 1)
    assert sent[0].request.post_data_json == {"thread": "thread-bakery", "instructions": "keep the prices"}
    sent[0].abort()
    s.context.unroute_all(behavior="ignoreErrors")
    expected_trouble(s, "ERR_FAILED")


BAKERY_NOTE = "01-Projects/Bakery/Bakery.md"


def check_a_change_made_after_the_look_ends_the_plan(site: Callable[..., Site], shots: Path) -> None:
    """Somebody edits the manifest while a plan is open: Apply is refused and
    writes nothing, and a page that hears of it first takes the plan away.
    The ticks stay."""
    s = site(granting)
    page = access_tab(s)
    box(page, "shared/tools", "read").check()
    look_at_it(page)
    text = manifest_of(s.vault).read_text(encoding="utf-8")
    with unaware(page):
        ui_world.write(s.vault, "System/machines.toml", text.replace('"log"] }]', f'"log"] }}{WAITING_GRANT}]'))
        before = access_files(s)
        page.get_by_role("button", name="Apply", exact=True).click()
        told(page, "Access changed since you looked. Look again.")
    expected_trouble(s, "409")
    assert access_files(s) == before and access_part(page, "What changes").count() == 0
    assert box(page, "shared/tools", "read").is_checked()
    access_part(page, "Waiting for your approval").wait_for()
    seen_at_every_width(page, shots, "changed-meanwhile")

    in_order(look_at_it(page), "This waited for your approval already", "shared/recipes", "And this is your change", "shared/tools")
    ui_world.write(s.vault, "System/machines.toml", text)
    poll(page)
    told(page, "Access changed since you looked. Look again.")
    assert access_part(page, "What changes").count() == 0 and box(page, "shared/tools", "read").is_checked()


def check_the_table_follows_the_vault(site: Callable[..., Site]) -> None:
    """Without a plan and without a press: a grant that another program writes
    into the manifest waits here, and is gone when it is taken out; a zone
    whose project is one no longer loses its box for Log. A box that was
    ticked meanwhile stays ticked."""
    s = site(granting)
    page = access_tab(s)
    box(page, "shared/tools", "read").check()
    text = manifest_of(s.vault).read_text(encoding="utf-8")
    for now, is_there in ((text.replace('"log"] }]', f'"log"] }}{WAITING_GRANT}]'), "visible"), (text, "detached")):
        ui_world.write(s.vault, "System/machines.toml", now)
        access_part(page, "Waiting for your approval").wait_for(state=is_there, timeout=WITHIN)
        assert box(page, "shared/tools", "read").is_checked()
    tools, log = s.vault / "01-Projects/Tools/Tools.md", box(page, "shared/tools", "log")
    text = tools.read_text(encoding="utf-8")
    for now, is_there in ((text.replace("type: project", "type: note"), "detached"), (text, "visible")):
        tools.write_text(now, encoding="utf-8", newline="\n")
        log.wait_for(state=is_there, timeout=WITHIN)
        assert box(page, "shared/tools", "read").is_checked()


def check_a_plan_that_is_over_says_so(site: Callable[..., Site]) -> None:
    """The server keeps one plan for a login: another look, asked behind the
    page's back, ends the first as ten minutes do."""
    s = site(granting)
    page = access_tab(s)
    box(page, "shared/tools", "read").check()
    look_at_it(page)
    before = access_files(s)
    status = page.evaluate("""fetch('/api/access/plan', {method: 'POST', body: '{"grants": []}',
        headers: {'X-Erudition-Key': sessionStorage.getItem('key'), 'Content-Type': 'application/json'}}).then(answer => answer.status)""")
    assert status == 200, status
    page.get_by_role("button", name="Apply", exact=True).click()
    told(page, "This is no longer good: it was applied already, another tab looked since, 10 minutes went by, or the page's server started again. Look again.")
    assert access_files(s) == before
    expected_trouble(s, "409")


def check_a_busy_button_takes_no_second_press(site: Callable[..., Site]) -> None:
    """Looking and applying say so, are asked once, and hold the boxes that
    are being applied. A tick made while a look is on its way ends it."""
    s = site(granting)
    page, held = access_tab(s), []
    box(page, "shared/tools", "read").check()
    page.route("**/api/access/plan", held.append)
    page.get_by_role("button", name="See what changes").click()
    busy = page.get_by_role("button", name="Looking…")
    busy.click()
    busy.press("Enter")
    page.wait_for_timeout(200)
    assert len(held) == 1, len(held)
    box(page, "shared/tools", "log").check()
    held[0].continue_()
    page.get_by_role("button", name="See what changes").wait_for()
    page.wait_for_timeout(200)
    assert access_part(page, "What changes").count() == 0, "a plan for other ticks is shown"
    page.unroute("**/api/access/plan")
    held.clear()
    look_at_it(page)
    page.route("**/api/access/apply", held.append)
    page.get_by_role("button", name="Apply", exact=True).click()
    busy = page.get_by_role("button", name="Applying…")
    busy.click()
    busy.press("Enter")
    page.wait_for_timeout(200)
    assert len(held) == 1 and box(page, "shared/tools", "read").is_disabled(), len(held)
    assert page.get_by_role("button", name="Not now").count() == 0
    held[0].continue_()
    access_part(page, "Applied").wait_for()
    assert has_now(s)["shared/tools"] == ("read", "log")


def check_an_apply_without_an_answer_says_it_isnt_known(site: Callable[..., Site], shots: Path) -> None:
    """The answer is lost after the server did it, and before. Either way the
    page says it isn't known, and shows the table as it is now."""
    s = site(granting)
    page = access_tab(s)

    def lost(route: Route) -> None:
        route.fetch()
        route.abort()

    for handle, zone, is_done in ((lost, "shared/tools", True), (lambda route: route.abort(), "shared/recipes", False)):
        box(page, zone, "read").check()
        look_at_it(page)
        page.route("**/api/access/apply", handle)
        page.get_by_role("button", name="Apply", exact=True).click()
        told(page, NOT_KNOWN)
        page.unroute("**/api/access/apply")
        soon(page, lambda zone=zone, is_done=is_done: (page.get_by_text("Changed here, not applied yet").count() == 0) is is_done)
        assert (zone in has_now(s)) is is_done and access_part(page, "Applied").count() == 0
    seen_at_every_width(page, shots, "no-answer")
    expected_trouble(s, "ERR_FAILED")


def check_what_wasnt_done_is_said_first(site: Callable[..., Site], shots: Path) -> None:
    """The failed line is made up here; tests/test_accesspage.py has the real one."""
    s = site(granting)
    page = access_tab(s)
    approved = [True]
    answers(page, "/api/access/apply", lambda said: said.update(
        approved=approved[0], failed=["The rules for acme's Claude folder couldn't be written: it is open in another program."]))
    box(page, "shared/tools", "read").check()
    look_at_it(page)
    said = apply_it(page)
    in_order(said, "couldn't be written: it is open in another program", "The new access is in force, but this part of it wasn't done.", "erudition access")
    failed = access_part(page, "Applied").locator("p.bad").first
    assert style(failed, "color") == page.evaluate("""() => { const probe = document.createElement('i'); probe.style.color = 'var(--error)';
        document.body.append(probe); const said = getComputedStyle(probe).color; probe.remove(); return said; }""")
    seen_at_every_width(page, shots, "failed-line")
    approved[0] = False
    box(page, "shared/tools", "read").uncheck()
    look_at_it(page)
    in_order(apply_it(page), "couldn't be written: it is open in another program", "Access stays as it was approved, but this wasn't done.", "erudition access")


def one_account(vault: Path) -> None:
    text = manifest_of(vault).read_text(encoding="utf-8")
    ui_world.write(vault, "System/machines.toml", text[:text.index("[accounts.acme]")])
    approve_all(vault)


def thirty_zones(vault: Path) -> None:
    more = "".join(f'\n[zones."shared/area-{n:02}"]\nlabel = "Area {n}"\nnotes = ["Areas/{n:02}", "Areas/{n:02}-more", "Areas/{n:02}-old", "Areas/{n:02}-new"]\n' for n in range(28))
    granting(vault)
    ui_world.write(vault, "System/machines.toml", manifest_of(vault).read_text(encoding="utf-8") + more)
    for n in range(28):
        ui_world.write(vault, f"Areas/{n:02}/Area {n}.md", f"# Area {n}\n")
    for n in range(30):
        ui_world.write(vault, f"Areas/27/A long name for note number {n} of this area.md", "# A note\n")
    approve_all(vault)


def check_a_vault_without_another_account_says_so(site: Callable[..., Site], shots: Path) -> None:
    s = site(one_account)
    page = access_tab(s)
    text = squeeze(page.locator(".settings-tab").inner_text())
    assert "There's no other account yet, so nobody else reads anything here." in text and page.get_by_role("checkbox").count() == 0, text
    assert page.get_by_role("button", name="See what changes").count() == 0
    seen_at_every_width(page, shots, "no-other-account")


def check_a_vault_that_approved_nothing_yet(site: Callable[..., Site], shots: Path) -> None:
    """Without a lock all there would be is listed and nothing is in force;
    an unreadable one is approved anew the same way."""
    for name, change in (("no-lock", lambda vault: (vault / ui_world.LOCK_PATH).unlink()), ("broken-lock", ui_world.break_lock)):
        def before(vault: Path, change: Callable[[Path], object] = change) -> None:
            granting(vault)
            change(vault)

        s = site(before)
        page = access_tab(s)
        waits = access_part(page, "Waiting for your approval")
        waits.wait_for()
        assert "so this lists all the access there would be." in waits.inner_text(), waits.inner_text()
        assert box(page, "professional/acme", "read").is_checked()
        assert "Waits for your approval. In force now: nothing" in squeeze(page.locator(".access-of tbody tr", has_text="professional/acme").inner_text())
        seen_at_every_width(page, shots, name)
        text = look_at_it(page)
        in_order(text, "This waited for your approval already", "acme gets access to professional/acme", "acme can read")
        assert waits.count() == 0, "what waits stands in the plan, once"
        apply_it(page)
        assert has_now(s) == {"professional/acme": ("read", "write", "log")}


def check_a_broken_manifest_gives_its_reason_and_no_boxes(site: Callable[..., Site], shots: Path) -> None:
    s = site(granting)
    page, text = access_tab(s), manifest_of(s.vault).read_text(encoding="utf-8")
    ui_world.write(s.vault, "System/machines.toml", text + "\n[zones.\n")
    poll(page)
    page.get_by_text("Access can't be changed here until the vault's list of accounts", exact=False).wait_for()
    shown = squeeze(page.locator(".settings-tab").inner_text())
    assert "System/machines.toml" in shown and "line" in shown and page.get_by_role("checkbox").count() == 0, shown
    seen_at_every_width(page, shots, "broken-manifest")
    with unaware(page):
        ui_world.write(s.vault, "System/machines.toml", text)
        page.get_by_role("button", name="Try again").click()
        box(page, "shared/tools", "read").wait_for()


def check_many_zones_stay_readable(site: Callable[..., Site], shots: Path) -> None:
    """Thirty zones: the account's own first, ten of them, the rest a click
    away, and a ticked one stays in sight. A long list of notes is counted,
    named in part, and opens to the rest."""
    s = site(thirty_zones)
    page = access_tab(s)
    rows = page.locator(".access-of tbody tr")
    assert rows.count() == 10 and "professional/acme" in rows.first.inner_text(), rows.count()
    seen_at_every_width(page, shots, "thirty-zones")
    page.get_by_role("button", name="Show all (31)").click()
    assert rows.count() == 31, rows.count()
    box(page, "shared/area-27", "read").check()
    text = look_at_it(page)
    assert "acme can read 31 more notes" in text and "Show all (31)" in text, text
    gained = access_part(page, "What changes").locator(".counted", has_text="acme can read 31 more notes")
    assert gained.locator("li").count() == 20
    seen_at_every_width(page, shots, "thirty-zones-plan")
    gained.get_by_role("button", name="Show all (31)").click()
    assert gained.locator("li").count() == 31


def check_many_linked_files_are_counted(site: Callable[..., Site], shots: Path) -> None:
    """Twenty of thirty linked files are drawn, the rest a click away, and
    one that was ticked is applied though it wasn't among the first."""
    def linking(vault: Path) -> None:
        granting(vault)
        ui_world.write(vault, "01-Projects/Tools/Tools.md", "# Tools\n\n" + "".join(f"[[Idea {n:02}]]\n" for n in range(30)))
        for n in range(30):
            ui_world.write(vault, f"Ideas/Idea {n:02}.md", f"# Idea {n}\n")

    s = site(linking)
    page = access_tab(s)
    box(page, "shared/tools", "read").check()
    look_at_it(page)
    plan = access_part(page, "What changes")
    assert plan.get_by_role("checkbox").count() == 20 and plan.get_by_text("Linked from what becomes readable, and closed, 30").count() == 1
    plan.get_by_role("button", name="Show all (30)").click()
    assert plan.get_by_role("checkbox").count() == 30
    plan.get_by_label("Add Ideas/Idea 27.md to shared/tools").check()
    seen_at_every_width(page, shots, "many-offers")
    apply_it(page)
    zone = load_manifest(s.vault).access.zones["shared/tools"]  # type: ignore[union-attr]
    assert zone.notes == ("01-Projects/Tools", "Ideas/Idea 27.md"), zone.notes


def check_a_plan_folds_nothing_that_is_approved(site: Callable[..., Site], shots: Path) -> None:
    """All that Apply approves is in sight before it is pressed, however long
    the list is, and so is what opens beside the notes. A tick after the look
    ends the plan. The long lists are made up here; tests/test_accesspage.py
    has the real ones."""
    s = site(granting)
    page = access_tab(s)
    long = {"waiting": 25, "yours": 24, "dropped": 23}

    def longer(said: dict) -> None:
        for word, count in long.items():
            said[word] = [f"{word} number {n}" for n in range(count)]
        said["opens"] = ["~/code/oven opens to acme: it was in no zone.", "~/code/scales opens to acme: it was in no zone."]
        said["gains"] = [{"says": "acme can read 250 more notes", "names": [f"Areas/{n:03}.md" for n in range(200)], "count": 250}]
        said["others"] = [{"says": "1 linked file can't be added here:", "names": ["Ideas/Gone.md: it isn't there"], "count": 1}]

    answers(page, "/api/access/plan", longer)
    box(page, "shared/tools", "read").check()
    text = look_at_it(page)
    plan = access_part(page, "What changes")
    in_order(text, "This waited for your approval already, 25", "waiting number 0", "waiting number 24", "And this is your change, 24", "yours number 23",
             "This waited too, and your change takes its place, 23", "dropped number 22", "~/code/oven opens to acme", "~/code/scales opens to acme",
             "acme can read 250 more notes", "1 linked file can't be added here:", "Ideas/Gone.md: it isn't there", "Apply")
    assert plan.get_by_role("button", name="Show all").count() == 1, "only the names of the notes are folded"
    assert "aren't named here" not in text, text
    plan.get_by_role("button", name="Show all (200)").click()
    plan.get_by_text("And 50 more, which aren't named here.").wait_for()
    seen_at_every_width(page, shots, "long-plan")
    box(page, "shared/tools", "log").check()
    assert plan.count() == 0, "a plan stays though another box was ticked"


def check_a_plan_that_opens_nothing_says_so(site: Callable[..., Site], shots: Path) -> None:
    """A zone whose folder isn't there yet: granted, and nothing opens."""
    def empty(vault: Path) -> None:
        granting(vault)
        shutil.rmtree(vault / "01-Projects/Tools")

    s = site(empty)
    page = access_tab(s)
    box(page, "shared/tools", "read").check()
    text = look_at_it(page)
    in_order(text, "acme gets access to shared/tools: read", "It opens nothing on this machine that is closed now.", "Apply")
    seen_at_every_width(page, shots, "opens-nothing")


def check_a_work_sessions_page_changes_no_access_until_taken_over(site: Callable[..., Site], shots: Path) -> None:
    """The server a work session started tells the owner's tab how to take
    over; once `erudition ui` ran in the owner's terminal the same tab has
    the boxes, and acme's tab is still acme's."""
    s = site(granting)
    folder = str(Path(os.environ["HOME"]) / ".claude-acme")
    s.kill()
    s.env["CLAUDE_CONFIG_DIR"] = folder
    s.start()
    theirs, works = s.open(s.link), s.process
    page = s.page
    page.reload()
    go(page, "#/settings/access")
    page.get_by_text("Access can't be changed here: this page was started by a work session. Run erudition ui in your own terminal, and this page takes over.").wait_for()
    assert page.get_by_role("checkbox").count() == 0 and "Reads Everything in the vault" in squeeze(page.locator(".settings-tab").inner_text())
    seen_at_every_width(page, shots, "work-sessions-page")
    del s.env["CLAUDE_CONFIG_DIR"]
    s.start()
    works.wait(15)
    box(page, "shared/tools", "read").wait_for()
    assert "Access is set in the vault's machine manifest and approved from the personal account." in tab_text(theirs, "access")
    assert theirs.get_by_role("checkbox").count() == 0
    without_a_server(s)


def check_no_address_and_no_other_key_changes_access(site: Callable[..., Site]) -> None:
    """Opening the tab by any address asks for nothing but the table; Enter
    on a box does nothing. Then the whole of it by keyboard alone."""
    s = site(granting)
    page, before, asked = s.page, access_files(s), []
    page.on("request", lambda request: asked.append(request.url) if "/api/access/" in request.url else None)
    for at in ("#/settings/access", "#/settings/access/plan", "#/settings/access?apply=1", "#/settings/access/shared/tools/read"):
        go(page, at)
        page.wait_for_timeout(100)
        assert not any(one.is_checked() for one in page.get_by_role("checkbox", name=re.compile("shared")).all()), at
    access_tab(s)
    box(page, "shared/tools", "read").focus()
    page.keyboard.press("Enter")
    page.wait_for_timeout(100)
    assert not asked and not box(page, "shared/tools", "read").is_checked() and access_files(s) == before

    page.keyboard.press("Space")
    assert focused(page) == "tick acme shared/tools read" and box(page, "shared/tools", "read").is_checked()
    page.keyboard.press("Enter")
    for _ in range(12):
        page.keyboard.press("Tab")
        if focused(page) == "access look":
            break
    page.keyboard.press("Enter")
    access_part(page, "What changes").wait_for()
    soon(page, lambda: focused(page) == "access plan")
    for _ in range(12):
        page.keyboard.press("Tab")
        if focused(page) == "access apply":
            break
    assert access_files(s) == before and len(asked) == 1
    page.keyboard.press("Enter")
    access_part(page, "Applied").wait_for()
    soon(page, lambda: focused(page) == "access done")
    assert has_now(s)["shared/tools"] == ("read",) and len(asked) == 2


def check_ticks_hold_back_the_reload_for_another_version(site: Callable[..., Site]) -> None:
    """What is ticked and not applied is an open edit: it stays while the
    person looks elsewhere, and another version waits for it."""
    s = site(granting)
    page = access_tab(s)
    box(page, "shared/tools", "read").check()
    go(page, "#/")
    access_tab(s)
    assert box(page, "shared/tools", "read").is_checked()
    reloads = loads(page)
    with another_version(s, page):
        pass
    page.wait_for_timeout(3_000)
    assert not reloads and box(page, "shared/tools", "read").is_checked()
    box(page, "shared/tools", "read").uncheck()
    until(lambda: page.wait_for_timeout(50) or len(reloads) == 1, 9)
    without_a_server(s)


def check_a_tab_that_was_reloaded_shows_what_is_true(site: Callable[..., Site]) -> None:
    """A plan doesn't outlive the page that asked for it. The browser asks
    first, as with any open edit; this tab answers yes."""
    s = site(granting)
    page, before = s.context.new_page(), access_files(s)
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto(s.new_link())
    page.wait_for_selector("#app[aria-busy=false]")
    access_tab(s, page)
    box(page, "shared/tools", "read").check()
    look_at_it(page)
    page.reload()
    page.get_by_role("heading", name="Other accounts").wait_for()
    assert not box(page, "shared/tools", "read").is_checked() and access_part(page, "What changes").count() == 0
    assert access_files(s) == before


def check_the_page_that_hears_of_its_own_apply_says_applied(site: Callable[..., Site]) -> None:
    """The change is on the disk before the answer is here, and the page asks
    in between what changed: that is no change of somebody else."""
    s = site(granting)
    page, done = access_tab(s), []
    box(page, "shared/tools", "read").check()
    look_at_it(page)
    page.route("**/api/access/apply", lambda route: done.append((route, route.fetch())))
    page.get_by_role("button", name="Apply", exact=True).click()
    soon(page, lambda: len(done) == 1)
    with page.expect_response("**/api/access"):
        poll(page)
    page.wait_for_timeout(200)
    assert page.get_by_role("button", name="Applying…").count() == 1 and box(page, "shared/tools", "read").is_disabled()
    route, answer = done[0]
    route.fulfill(response=answer)
    access_part(page, "Applied").wait_for()
    page.wait_for_timeout(200)
    assert page.get_by_text("Access changed since you looked").count() == 0


def check_an_apply_that_failed_says_nothing_was_approved(site: Callable[..., Site]) -> None:
    """The folder of the manifest can't be written, as when another program
    holds the file: nothing is approved, the ticks stay, and the reason is
    read out."""
    s = site(granting)
    page, before = access_tab(s), access_files(s)
    box(page, "shared/tools", "read").check()
    look_at_it(page)
    folder = manifest_of(s.vault).parent
    folder.chmod(0o500)
    try:
        page.get_by_role("button", name="Apply", exact=True).click()
        told(page, "Nothing was approved.")
    finally:
        folder.chmod(0o700)
    assert access_files(s) == before and box(page, "shared/tools", "read").is_checked()
    expected_trouble(s, "500", "503", "409")
