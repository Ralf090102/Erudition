"""The look's and the settings' checks: themes, faces, the kept setting.

Run by scripts/ui_check.py, which gives every name used here."""

from __future__ import annotations

from playwright.sync_api import Error as PlaywrightError
from ui_check import *  # noqa: F403
from ui_checks.shell import ANSWER_503, add_line, expected_trouble

import erudition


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
    assert page.locator(".settings-tab .set").count() == len(names)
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
