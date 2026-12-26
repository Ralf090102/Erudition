# 09 one-look

However many tabs are open, the page's server looks at the vault once for all of them (D10, D11).

## Why

In 15.7 hours the real server walked the vault 391,279 times and built 406,849 documents, of which 5,354 were sent. The questions of one moment already share a look (`Documents.look`). But each document that has to be built again on a look that was shared takes a new one of its own (`Documents.ask`: `if look.kept: look = self.look()`), a walk through the whole vault.

It does so for a reason: whose a file is, is judged by a look, and what is read is read right after it. If a file is swapped for another account's in between, that account's text must not go out.

## Behaviour

1. While tabs ask, the vault is walked at most once per look: once a second (`look_every`), and once in 0.3 s while something changes (`look_lively`), however many documents are built on it. A walk more is allowed only for a load that a person made, for one document whose check (rule 2) failed, and for what the server has just changed itself.
2. **Nobody sees more than today.** A document that is built on a shared look is checked once it is read and before it is kept or sent: each thing outside the vault's own scan that it named is asked of the disk anew. If one lies elsewhere, belongs to another or is another file, what was built is thrown away and built on a look of its own, as today. Another way is fine if checks 2 to 4 hold for it.
3. A document that was checked this way counts as sure (`_Slot.is_sure`) in the same cases as today, so that a load which follows a question still gets what the question built.
4. As new as today: a change shows in an open, used page within about two seconds, and the four targets of `scripts/page_speed.py` hold.
5. What the tabs get is the same, byte for byte, but for the moment of the answer.
6. `CLAUDE.md`'s lines on `changes.py` say what holds now (written here, since the rule about looks is there).

## Non-goals

Fewer questions (10); quicker builders; a push from the server to the tabs (a browser holds six connections to one address, and 18 tabs would need 18); keeping documents on the disk.

## Files

**May touch:** `erudition/changes.py`, `erudition/vaultscan.py`, `erudition/ui.py` (`tags`, `ask`, `Limits`, `stats`), `tests/test_changes.py`, `tests/test_vaultscan.py`, `tests/test_ui_server.py`, `tests/test_page_speed.py`, `tests/page_world.py`, `tests/ui_world.py`, `CLAUDE.md`.
**Must not touch:** `erudition/access.py`, `erudition/filesight.py`, `erudition/ui_static/`, the modules that build documents (`home.py`, `threadpage.py`, `project.py`, `roadmap.py`, `inputsread.py`).

## Depends on

08.
