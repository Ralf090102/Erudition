"""The paired machine with a page of its own, `desk-pc`: a second world that is
built like the first, with a vault, a remote and a home of its own, and a
second server, whose door the first machine's page leads to through the played
tailnet.

It is built once, when a walk first has Erudition start there, and set anew
for each walk that does. The two vaults share no remote: what is done on one
machine never comes to the other. The clock, the net and the browser are the
walk's, so time goes on in both at once."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from walks import world
from walks.ground import Lost, Machine

if TYPE_CHECKING:
    from contextlib import AbstractContextManager

    from walks.stage import Stage, Tab


class There(Machine):
    name = world.DESK

    def __init__(self, stage: Stage):
        self.stage = stage
        root = stage.root / "desk"
        shutil.rmtree(root, ignore_errors=True)  # that of a walk that broke off
        root.mkdir()
        for shared in ("clock", "held"):
            (root / shared).symlink_to(stage.root / shared)
        super().__init__(root, world.pages_beside(stage.first_port), stage.net.environment(self.name), builds=True)
        assert self.breeder.stdout
        if json.loads(self.breeder.stdout.readline() or "{}") != {"built": True}:
            raise Lost("the world of the other machine couldn't be built")

    def anew(self) -> None:
        """Its world as it was at first, with its server: the switch is on
        there, so that opens the door."""
        self.clear()
        world.again(self.root)
        self.begins()
        self.net.desk.becomes(serve={})
        self.broken = self.stage.broken
        self.start()

    def kill(self) -> None:
        super().kill()
        self.stage.cuts(self.name)

    @property
    def is_open(self) -> bool:
        """Whether its page answers other machines: it runs, and its switch is on."""
        return bool(self.pid) and self.door["on"] is True and bool(self.net.desk.is_now["online"])

    def knows(self, machine: str) -> bool:
        """Whether that machine is paired with it."""
        return any(one["name"] == machine for one in self.door["pairings"])

    @property
    def door(self) -> dict[str, Any]:
        """Its switch, and who is paired with it, as its file has them."""
        return dict(json.loads((self.vault / world.SWITCH).read_text(encoding="utf-8")))

    @property
    def tabs(self) -> list[Tab | None]:
        return self.stage.tabs

    # --- the walk's own -------------------------------------------------------

    @property
    def net(self) -> Any:  # type: ignore[override]
        return self.stage.net

    @property
    def elapsed(self) -> float:  # type: ignore[override]
        return self.stage.elapsed

    @property
    def jumped(self) -> float:  # type: ignore[override]
        return self.stage.jumped

    @property
    def later(self) -> list[tuple[float, Callable[[], None]]]:  # type: ignore[override]
        return self.stage.later

    @property
    def patience(self) -> int:  # type: ignore[override]
        return self.stage.patience

    @patience.setter
    def patience(self, given: int) -> None:
        self.stage.patience = given

    def _tell_time(self) -> None:
        self.stage._tell_time()

    def pass_time(self, seconds: float, only: Tab | None = None) -> None:
        self.stage.pass_time(seconds, only)

    def settle(self, seconds: float = 0.0) -> None:
        self.stage.settle(seconds)

    def lets_time_go_on(self, does: Callable[[], Any]) -> Any:
        return self.stage.lets_time_go_on(does)

    def reference(self, tab: Tab, at: str) -> AbstractContextManager[Tab]:
        return self.stage.reference(tab, at)

    # --- what its owner does there ----------------------------------------------

    def does(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        """What comes of it when the owner does this in a page of that machine's own."""
        link = (self.order("login-link", {"account": "personal", "thread": None}) or {})["link"]
        said = self._asked("/api/login", {"token": link.partition("#login=")[2]})
        try:
            return self._asked(path, body, said["key"])
        finally:
            self._asked("/api/bye", {"page": "its-own", "sign_out": True}, said["key"])

    def _asked(self, path: str, body: dict[str, Any], key: str = "") -> dict[str, Any]:
        return dict(self.stage.lets_time_go_on(lambda: self.post(path, body, {"X-Erudition-Key": key} if key else {})))

