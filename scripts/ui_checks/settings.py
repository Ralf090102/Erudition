"""The look's and the settings' checks: themes, faces, the kept setting.

Run by scripts/ui_check.py, which gives every name used here."""

from __future__ import annotations

from ui_check import *  # noqa: F403


def check_every_theme_reads_well(site: Callable[..., Site], shots: Path) -> None:
    """Each built-in theme, light and dark, beside a thread and at full width:
    it fits, axe finds nothing serious, the canvas is the theme's, and the
    0.17 bar's parts draw in the roles that answer for them (v17/02)."""
    for theme in themes.BUILT_IN:
        for scheme in ("light", "dark"):
            s = site(themed(theme), page_world, color_scheme=scheme)
            page = s.beside(SHOP)
            page.locator(".setup").wait_for()
            page.get_by_role("button", name="Show what fills it").click()
            page.locator("#fills .items").wait_for()
            for twisty in page.locator("#fills .items > .tree > li > .line .twisty").all():
                twisty.click()
            page.locator("#fills .setting").first.wait_for()
            colours = themes.palette(themes.BUILT_IN[theme], scheme)  # type: ignore[arg-type]
            assert page.evaluate("getComputedStyle(document.body).backgroundColor") == rgb(colours["canvas"]), theme
            for part, role in ((".setup", "contextSystem"), (".conversation", "contextConversation"), (".notes", "contextMemory")):
                drawn = page.locator(f".part{part}").first.evaluate("el => getComputedStyle(el).backgroundColor")
                assert drawn == rgb(colours[role]), (theme, scheme, part, drawn)
            for view in ("thread", "home"):
                if view == "home":
                    go(page, "#/")
                    title(page, "Today")
                for width in (400, 1280):
                    page.set_viewport_size({"width": width, "height": 900})
                    page.wait_for_timeout(50)
                    fits(page, f"{theme} {view}")
                    page.screenshot(path=shots / f"theme-{theme}-{view}-{scheme}-{width}.png", full_page=True)
                no_findings(page)
            s.close()


def check_the_look_changes_at_once_and_is_kept(site: Callable[..., Site]) -> None:
    s = site(dusky, page_world, color_scheme="light")
    page = s.page
    body = "getComputedStyle(document.body).backgroundColor"
    dusk = themes.theme_from("vault/Dusky", json.loads(DUSKY))
    with page.expect_response("**/api/settings"):
        page.get_by_role("radio", name="Dusky").check()
    until(lambda: page.evaluate(body) == rgb(themes.palette(dusk, "light")["canvas"]))
    with page.expect_response("**/api/settings"):
        page.get_by_role("radio", name="Dark").check()
    until(lambda: page.evaluate(body) == rgb(dusk.canvas or ""))
    with page.expect_response("**/api/settings"):
        page.get_by_role("radio", name="Blue").check()
    blue = themes.palette(dusk, "dark", themes.ACCENTS["Blue"])["accent"]
    until(lambda: page.evaluate("getComputedStyle(document.querySelector('.segmented .choice:has(:checked)')).backgroundColor") == rgb(blue))
    assert threadpage.settings(s.vault, "personal") | {"open_in_threads": True} == {
        **threadpage.DEFAULTS, "open_in_threads": True, "theme": "vault/Dusky", "appearance": "dark", "accent": themes.ACCENTS["Blue"]}
    page.reload()
    page.wait_for_selector("#app[aria-busy=false]")
    assert page.evaluate(body) == rgb(dusk.canvas or "")
    for name in ("Dusky", "Dark", "Blue"):
        assert page.get_by_role("radio", name=name).is_checked(), name
    with page.expect_response("**/api/settings"):
        page.get_by_role("radio", name="Theme's own").check()
    assert threadpage.settings(s.vault, "personal")["accent"] == ""
    with page.expect_response("**/api/settings"):
        page.get_by_role("radio", name="Ridge").check()
    until(lambda: page.evaluate(body) == rgb(themes.palette(themes.BUILT_IN["ridge"], "dark")["canvas"]))


def check_a_removed_built_in_draws_as_ridge(site: Callable[..., Site]) -> None:
    """A setting kept from 0.17 names a theme that is gone: the page draws
    Ridge and shows Ridge as the one chosen."""
    s = site(themed("dusk"), page_world, color_scheme="dark")
    ridge = themes.palette(themes.BUILT_IN["ridge"], "dark")
    assert s.page.evaluate("getComputedStyle(document.body).backgroundColor") == rgb(ridge["canvas"])
    assert s.page.get_by_role("radio", name="Ridge").is_checked()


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
    def broken(vault: Path) -> None:
        shop(vault)
        folder = vault / themes.FOLDER
        folder.mkdir(parents=True)
        (folder / "Half.json").write_text('{"name": "Half", "accent": ', encoding="utf-8")
        (folder / "Mine.json").write_text('{"name": "Mine", "canvas": "#f4f1fb", "accent": "#7a3cc2"}', encoding="utf-8")

    s = site(broken, page_world)
    assert s.page.get_by_role("radio", name="Mine").count() == 1
    s.page.get_by_text("Not used: Half (isn't JSON (line 1)).").wait_for()


def check_the_setting_is_kept(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    box = s.page.get_by_label("Open this page in every new thread")
    assert box.is_checked()
    with s.page.expect_response("**/api/settings"):
        box.uncheck()
    s.page.reload()
    s.page.wait_for_selector("#app[aria-busy=false]")
    assert not box.is_checked() and threadpage.settings(s.vault, "personal")["open_in_threads"] is False


# --- the Settings view (v17/09) -------------------------------------------------

TABS = {"appearance": "Appearance", "home": "Home", "context": "Context window", "access": "Account and access",
        "machines": "Machines", "about": "About"}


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
    assert settings_tabs(page).get_by_role("link").all_inner_texts() == list(TABS.values())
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
