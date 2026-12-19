"""What v17's page reads that 0.17 didn't give (erudition/threadpage.py,
erudition/home.py, erudition/ui.py): active threads and their state, the
five context groups, the rail, Waiting on you, the settings keys and the
mark of what is new. The routes' whole answers are in
tests/fixtures/page/; the account sweep is tests/test_canary_v6.py."""

from __future__ import annotations

import http.client
import json
import sys
import threading

import pytest

import page_world
import ui_world
from erudition import threadpage, ui


@pytest.fixture
def vault(tmp_path, monkeypatch):
    return page_world.build(tmp_path, monkeypatch)


def test_old_settings_without_the_new_keys_load_with_their_defaults(vault):
    (vault / ".erudition/ui-settings.json").write_text(json.dumps({"personal": {"theme": "ridge", "idle_hours": 25}}),
                                                       encoding="utf-8")
    kept = threadpage.settings(vault, "personal")
    assert {name: kept[name] for name in ("idle_hours", "today_lines", "near_limit", "motion", "breakdown_open")} == {
        "idle_hours": 2, "today_lines": 12, "near_limit": 80, "motion": "system", "breakdown_open": "largest"}
    assert "linked_machines" not in kept


@pytest.mark.parametrize("name, good, bad", [
    ("idle_hours", [0, 24], [25, -1, 2.5, True, "2"]),
    ("today_lines", [5, 50], [4, 51]),
    ("near_limit", [50, 95], [0, 49, 96]),
    ("motion", ["system", "on", "reduced"], ["off", ""]),
    ("breakdown_open", ["largest", "all", "none"], ["some"]),
])
def test_each_new_setting_takes_only_its_values(name, good, bad):
    assert [threadpage.valid_setting(name, value) for value in good] == [True] * len(good)
    assert [threadpage.valid_setting(name, value) for value in bad] == [False] * len(bad)


class Page:
    """`erudition ui` in this process, `account` logged in. Its doctor is a
    stand-in that prints nothing; no sync runs."""

    def __init__(self, account: str = "personal", **limits: float):
        self.server = ui.Server(ui_world.config(), ui.Limits(**limits), (sys.executable, "-c", "print('{}')"))
        self.server.syncer.ask = lambda *args, **kwargs: None  # type: ignore[method-assign]
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.key, _ = self.server.session.log_in(self.server.session.new_token(account))

    def ask(self, path: str, body: object = None) -> tuple[int, dict]:
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=30)
        headers = {"X-Erudition-Key": self.key, "Origin": self.server.origin, "Content-Type": "application/json"}
        connection.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), headers)
        answer = connection.getresponse()
        try:
            return answer.status, json.loads(answer.read())
        finally:
            connection.close()

    def close(self) -> None:
        self.server.finish()


@pytest.fixture
def page(vault):
    opened: list[Page] = []

    def _page(account: str = "personal", **limits: float) -> Page:
        opened.append(Page(account, **limits))
        return opened[-1]

    yield _page
    for one in opened:
        one.close()


@pytest.mark.parametrize("body, said", [
    ({"idle_hours": 25}, "idle_hours is a whole number from 0 to 24."),
    ({"near_limit": 0}, "near_limit is a whole number from 50 to 95."),
    ({"theme": "ridge", "linked_machines": True}, "There's no setting linked_machines."),
])
def test_settings_refuse_a_wrong_value_and_an_unknown_key_with_the_rule(vault, page, body, said):
    before = threadpage.settings(vault, "personal")
    assert page().ask("/api/settings", body) == (400, {"error": said})
    assert threadpage.settings(vault, "personal") == before
