"""Tests for erudition/inputs.py: the `### Inputs` block of a project note
(v20/02). Its lint rule, L16, is tested in test_lint.py."""

import pytest

import pace
from erudition import inputs, lint
from erudition.inputs import Input, Target

EXAMPLE = """\
## Links
### Inputs
- always: [[my-app-Gotchas]], the traps
- when planning, version, backlog: `specs/board.md`, `specs/vN/plan.md`, what is decided and open
- when release, publish: `README.md#Releasing`
### Other
- [[Another-Note]]: what it is
"""


def _note(body, kind="project"):
    text = f"---\ntype: {kind}\n---\n# my-app\n\n{body}"
    return lint.parse_note("01-Projects/my-app/my-app.md", text, len(text))


def _one(line):
    (found,) = inputs.declared(_note(f"## Links\n### Inputs\n{line}\n"))
    return found


def _repo(path, heading="", said=""):
    return Target("repo", path, heading, said or f"`{path}`")


# --- the format ---------------------------------------------------------------------------


def test_the_example_reads_as_written_out_by_hand():
    assert inputs.declared(_note(EXAMPLE)) == [
        Input(7, (), (Target("note", "my-app-Gotchas", "", "[[my-app-Gotchas]]"),), "the traps", "always"),
        Input(8, ("planning", "version", "backlog"),
              (Target("repo", "specs/board.md", "", "`specs/board.md`"),
               Target("repo", "specs/vN/plan.md", "", "`specs/vN/plan.md`")),
              "what is decided and open", "when planning, version, backlog"),
        Input(9, ("release", "publish"), (Target("repo", "README.md", "Releasing", "`README.md#Releasing`"),), "",
              "when release, publish"),
    ]


@pytest.mark.parametrize("line, targets", [
    ("- always: `a.md` and the current `specs/vN/plan.md`", [_repo("a.md"), _repo("specs/vN/plan.md")]),
    ("- when x: `a.md`, `b.md`, the current `specs/vN/plan.md`", [_repo("a.md"), _repo("b.md"), _repo("specs/vN/plan.md")]),
    ("- always: `a.md`, [[Traps]]", [_repo("a.md"), Target("note", "Traps", "", "[[Traps]]")]),
    ("- always: [[Traps|the traps]]", [Target("note", "Traps", "", "[[Traps|the traps]]")]),
    ("- always: [[Dir/Traps#On Windows]]", [Target("note", "Dir/Traps", "On Windows", "[[Dir/Traps#On Windows]]")]),
    ("- always: [[Traps#On Windows#Paths|x]]", [Target("note", "Traps", "Paths", "[[Traps#On Windows#Paths|x]]")]),
    ("- always: [[Traps#^b1]]", [Target("note", "Traps", "", "[[Traps#^b1]]")]),
    ("- always: `README.md#How to release`", [_repo("README.md", "How to release", "`README.md#How to release`")]),
    ("- always: `specs\\board.md`", [_repo("specs/board.md", said="`specs\\board.md`")]),
    ("- always: `./specs//board.md`", [_repo("specs/board.md", said="`./specs//board.md`")]),
    ("- always: ``a.md``, `b.md`", [_repo("a.md"), _repo("b.md")]),
    ("- always: `Makefile`, `Dockerfile`, `LICENSE`, `src/app`", [_repo(p) for p in ("Makefile", "Dockerfile", "LICENSE", "src/app")]),
    ("- always: `a.md`, before a `release` of `0.20.0` or `#top`", [_repo("a.md")]),
    ("- always: `a.md`, read before `b.md`", [_repo("a.md"), _repo("b.md")]),
    ("- always: `a b.md`", []),
    ("- always: `../x.md`", []),
    ("- always: `a/../../x.md`", []),
    ("- always: `~/x`", []),
    ("- always: `/etc/x`", []),
    ("- always: `C:\\x`", []),
    ("- always: `./`", []),
    ("- always: `[[Traps]]`, [[#Here]]", []),
])
def test_targets(line, targets):
    assert list(_one(line).targets) == targets


@pytest.mark.parametrize("line, why", [
    ("- always: `a.md`", ""),
    ("- always: `a.md`, the traps", "the traps"),
    ("- always: `a.md`: the traps", "the traps"),
    ("- always: `a.md` the traps", "the traps"),
    ("- always: `a.md`, one thing: the traps, all of them", "one thing: the traps, all of them"),
    ("- always: `a.md`, before a `release`", "before a `release`"),
    ("- always: `a.md`, as `b.md` says, first", "says, first"),
])
def test_why_is_what_follows_the_last_target(line, why):
    assert _one(line).why == why


@pytest.mark.parametrize("line, label, words", [
    ("- always: `a.md`", "always", ()),
    ("- Always: `a.md`", "always", ()),
    ("* WHEN Planning,version : `a.md`", "when Planning,version", ("planning", "version")),
    ("1. when planning a version, Release,, : `a.md`", "when planning a version, Release,,", ("release",)),
    ("- when: `a.md`", "when", ()),
    ("- when planning a version: `a.md`", "when planning a version", ()),
])
def test_the_label_is_as_written_and_words_are_single_and_casefolded(line, label, words):
    found = _one(line)
    assert (found.label, found.words) == (label, words)


@pytest.mark.parametrize("line", [
    "- [[Traps]]", "- always [[Traps]]", "- whenever x: `a.md`", "- [ ] always: `a.md`", "  - always: `a.md`",
    "\t- always: `a.md`", "always: `a.md`", "```\n- always: `a.md`\n```", "-", "### Other\n- always: `a.md`",
    "## Other\n- always: `a.md`",
])
def test_what_is_no_input(line):
    assert inputs.declared(_note(f"## Links\n### Inputs\n{line}\n")) == []


def test_only_the_block_directly_under_links_of_a_project_note_is_read():
    line = "### Inputs\n- always: `a.md`\n"
    assert len(inputs.declared(_note(f"## Links\n### Other\n- [[x]]\n{line}#### Later\n- always: `b.md`\n"))) == 2
    assert inputs.declared(_note(f"## Why\n{line}## Links\n")) == []
    assert inputs.declared(_note(line)) == []
    assert inputs.declared(_note("## Links\n- always: `a.md`\n#### Inputs\n- always: `a.md`\n")) == []
    assert inputs.declared(_note(EXAMPLE, kind="area")) == []
    assert inputs.declared(_note("## Why\nBecause.\n")) == []


def hostile_note(size: int) -> str:
    lines = ["- always: " + part * (size // len(part)) for part in ("`", "[[", "[[a", "`a``", "` a", "``` ")]
    lines += ["- when" + " " * size, "- when " + "a b," * (size // 4) + ":", "- always: `x." + "a" * size + "-`"]
    return _note("## Links\n### Inputs\n" + "\n".join(lines) + f"\n{LAST}" + "\n### Inputs" * (size // 10))


LAST = "- always: `last.md`"


def test_a_hostile_note_is_read_in_time_that_grows_with_its_length():
    """And what stands after its lines is found. The time is the next test's."""
    assert inputs.declared(hostile_note(600))[-1].targets == inputs.declared(_note(f"## Links\n### Inputs\n{LAST}"))[0].targets != ()


@pytest.mark.speed
def test_a_hostile_note_is_read_in_no_time(within):
    note = hostile_note(60_000)
    found = within.passes(lambda: inputs.declared(note), pace.SLOW)
    assert found[-1].targets == inputs.declared(_note(f"## Links\n### Inputs\n{LAST}"))[0].targets


# --- the words ----------------------------------------------------------------------------


@pytest.mark.parametrize("words, prompt, match", [
    (("planning",), "Planning v20.", "planning"),
    (("planning",), "It was planned, and the replanning too", None),
    (("pre-release",), "a Pre-Release, then", "pre-release"),
    (("release",), "a pre-release, then", "release"),
    (("pre-release",), "pre release", None),
    (("version", "planning"), "planning a version", "version"),
    (("résumé",), "Write my RÉSUMÉ", "résumé"),
    (("résumé",), "Write my re\u0301sume\u0301", "résumé"),
    (("planning",), "", None),
    ((), "always planning", None),
])
def test_a_word_matches_a_whole_word_of_the_prompt(words, prompt, match):
    assert inputs.matched(Input(1, words, (), "", "when"), inputs.prompt_words(prompt)) == match


def test_a_word_written_with_a_combining_accent_matches_the_composed_one():
    found = _one("- when re\u0301sume\u0301: `a.md`")
    assert inputs.matched(found, inputs.prompt_words("the résumé")) == found.words[0]


def test_prompt_words_are_the_whole_words_and_the_parts_of_a_hyphened_one():
    assert inputs.prompt_words("Fix the pre-release: ui_static -- v20's -x-") == {
        "fix", "the", "pre-release", "pre", "release", "ui_static", "v20", "s", "x"}
    assert inputs.prompt_words("") == set()


# --- vN -----------------------------------------------------------------------------------


def _files(root, *rels):
    for rel in rels:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("x", encoding="utf-8")
    return root


def test_vn_is_the_highest_version_that_holds_the_file(tmp_path):
    repo = _files(tmp_path / "repo", *(f"specs/{v}/plan.md" for v in ("v2", "v9", "v10")), "specs/board.md")
    assert inputs.versioned("specs/vN/plan.md", repo) == "specs/v10/plan.md"
    _files(repo, "specs/v11/other.md", "specs/v12-old/plan.md", "specs/v9/v1/deep.md")
    (repo / "specs/v13/plan.md").mkdir(parents=True)
    assert inputs.versioned("specs/vN/plan.md", repo) == "specs/v10/plan.md"
    assert inputs.versioned("specs/board.md", repo) == "specs/board.md"
    for nowhere in ("specs/vN/none.md", "none/vN/plan.md", "specs/vNext/plan.md", "specs", "none.md", "a\0b.md", "vN/\0.md"):
        assert inputs.versioned(nowhere, repo) is None, nowhere


def test_a_file_that_leaves_the_repo_is_not_there(tmp_path):
    away = _files(tmp_path / "repo-away", "plan.md")
    repo = _files(tmp_path / "repo", "specs/v1/plan.md")
    try:
        (repo / "specs/v2").symlink_to(away, target_is_directory=True)
        (repo / "out.md").symlink_to(away / "plan.md")
        (repo / "in.md").symlink_to(repo / "specs/v1/plan.md")
        (tmp_path / "link").symlink_to(repo, target_is_directory=True)
    except OSError:
        pytest.skip("this machine makes no symlinks")
    assert inputs.versioned("out.md", repo) is None
    assert inputs.versioned("../repo-away/plan.md", repo) is None
    assert inputs.versioned(str(away / "plan.md"), repo) is None
    assert inputs.versioned("specs/vN/plan.md", repo) == "specs/v1/plan.md"
    assert inputs.versioned("in.md", repo) == "in.md"
    assert inputs.versioned("in.md", tmp_path / "link") == "in.md"


# --- a heading ----------------------------------------------------------------------------


@pytest.mark.parametrize("heading, is_there", [
    ("Releasing", True), ("releasing", True), ("On  Windows", True), ("How ui.py serves", True), ("How `ui.py` serves", True),
    ("Then stop", True), ("Then: stop", True), ("Last", True), ("Releas", False), ("In code", False), ("Still in code", False),
    ("nospace", False), ("", False),
])
def test_a_heading_is_found_as_a_link_spells_it(heading, is_there):
    text = ("## Releasing\n### On Windows ##\n#### How `ui.py` serves\n## **Then**: stop\n#nospace\n"
            "```\n## In code\n~~~\n## Still in code\n  ```\n## Last\n")
    assert inputs.holds_heading(text, heading) is is_there


# --- the hint -----------------------------------------------------------------------------


def test_the_hint_names_the_word_the_targets_and_why():
    assert inputs.hint_line("my-app", "planning", ["`specs/board.md`", "`specs/v20/plan.md`"], "what is decided and open") == (
        '[[my-app]] declares for "planning": `specs/board.md`, `specs/v20/plan.md` (what is decided and open). '
        "Read what you need.")
    assert inputs.hint_line("my-app", "release", ["[[Traps]]"], "") == (
        '[[my-app]] declares for "release": [[Traps]]. Read what you need.')


def test_a_long_hint_loses_its_why_first_and_then_whole_targets_from_the_end():
    line = inputs.hint_line("my-app", "planning", ["`a.md`", "`b.md`"], "why " * 100)
    assert len(line) == 300
    assert line.startswith('[[my-app]] declares for "planning": `a.md`, `b.md` (why why')
    assert line.endswith("…). Read what you need.")
    long = [f"`{letter * 100}.md`" for letter in "abc"]
    assert inputs.hint_line("my-app", "planning", long, "why " * 100) == (
        f'[[my-app]] declares for "planning": {long[0]}, {long[1]}. Read what you need.')
    fits = "`" + "a" * (300 - len('[[my-app]] declares for "x": ``. Read what you need.')) + "`"
    assert len(inputs.hint_line("my-app", "x", [fits], "why")) == 300
    assert inputs.hint_line("my-app", "x", ["`b" + fits[1:], "`c.md`"], "why") == ""


def test_a_hint_is_known_by_its_line():
    for targets, why in ((["`a.md`"], ""), (["[[Traps]]"], "why " * 100), ([f"`{'a' * 100}.md`"] * 3, "why")):
        line = inputs.hint_line("my-app", "planning", targets, why)
        said = line.removeprefix('[[my-app]] declares for "planning": ').removesuffix(". Read what you need.")
        assert inputs.hinted(line) == said != ""
        assert inputs.hinted(f"Another hook's [[Line]].\n{line}\r\nAnd one more.\n{line}") == f"{said}\n{said}"
    for other in ("", "Scope tundra · repo Shop → [[my-app]]", "Declared in [[my-app]] for every session, read what you need:",
                  f"The note says {line}", line.removesuffix(" Read what you need."), line.replace(". Read", ".\nRead")):
        assert inputs.hinted(other) == "", other
