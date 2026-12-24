"""scripts/corrections.py, through its command line, on built transcripts (v21 ticket 16).

The record shapes are those of Claude Code 2.1 and T3 Code as read on 2026-12-23; no real prompt is stored.
What green doesn't prove: that the word list finds a real person's corrections. That is measured by reading
100 random prompts it left out, and stands in the evidence."""

import importlib.util
import json
import os
import secrets
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "corrections.py"


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("corrections", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    # platform: Python 3.11's dataclasses look their module up in sys.modules while the class is made
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def user(text, day="2026-12-10", **extra):
    return {"type": "user", "timestamp": f"{day}T12:00:00.000Z", "cwd": "/code/widget",
            "message": {"role": "user", "content": text}, **extra}


def assistant(text, day="2026-12-10"):
    return {"type": "assistant", "timestamp": f"{day}T12:00:00.000Z", "cwd": "/code/widget",
            "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def session(account: Path, name: str, *records) -> Path:
    path = account / "projects" / "-code-widget" / f"{name}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def account(tmp_path):
    folder = tmp_path / "account"
    folder.mkdir()
    return folder


@pytest.fixture
def pick(script, account, tmp_path):
    """Runs `pick` on the account and gives what the reader gets."""

    def run(*options: str) -> str:
        assert script.main(["pick", str(account), "--out", str(tmp_path / "out"), *options]) == 0
        return (tmp_path / "out" / "candidates.txt").read_text(encoding="utf-8")

    return run


def test_a_typed_correction_is_picked_with_the_two_messages_before_it(account, pick):
    session(account, "s1", user("rename the button"), assistant("Looking."), assistant("Renamed the header."),
            user("no, I said the button"), assistant("Done now."))
    text = pick()
    assert "no, I said the button" in text
    assert "rename the button" in text
    assert "Renamed the header." in text
    assert "Done now." not in text
    assert "2026-12-10" in text


@pytest.mark.parametrize("record", [
    user('[T3 Code: the agent in T3 thread "abc" sent this message, not the user.]\n\nno, wrong again'),
    user("<task-notification>\n<result>no, wrong again</result>\n</task-notification>"),
    user("<command-name>/ticket</command-name>\n<command-args>no, wrong again</command-args>"),
    user("[Request interrupted by user]"),
    user("no, wrong again", isMeta=True),
    user("no, wrong again", isSidechain=True),
    user("no, wrong again", isCompactSummary=True),
    user([{"type": "tool_result", "tool_use_id": "t1", "content": "no, wrong again"}]),
    user("no, wrong again", cwd="/private/tmp/trial"),
    user("no, wrong again", cwd="/private/var/folders/aa/bb/T/trial"),
    user("no, wrong again", cwd="C:\\Users\\sam\\AppData\\Local\\Temp\\trial"),
    user('Delegated task "check the build" [failed] (…0b7c): no, wrong again'),
    user("Delegated task node:delegated-task:1 (Check) [completed]:\nno, wrong again"),
    user("The thread you launched, [Check](t3-thread://v2/1/2), ended: no, wrong again"),
    user("Update on pull request #4 (https://example.com/pull/4): no, wrong again"),
    user("Pull request #4 (https://example.com/pull/4) was merged; no, wrong again"),
    user("Note: the T3 server restarted, and this background work was cancelled. no, wrong again"),
    user("Continue where you left off. Your last turn was cut short, so no, wrong again"),
    user("The user linked laptop with full access. no, wrong again"),
    user("Context handoff (delta): no, wrong again"),
], ids=["relayed", "task-report", "slash-command", "interruption", "meta", "subagent", "compaction", "tool-result",
        "headless-tmp", "headless-mac", "headless-windows", "t3-delegate", "t3-delegate-node", "t3-thread-ended",
        "t3-pr-update", "t3-pr-merged", "t3-restart", "t3-continue", "t3-linked", "t3-handoff"])
def test_what_no_person_typed_is_not_counted(account, pick, capsys, record):
    session(account, "s1", assistant("Done."), record)
    assert "wrong again" not in pick()
    assert "0 typed prompts" in capsys.readouterr().out


def test_a_prompt_typed_while_the_agent_works_is_picked(account, pick):
    queued = {"type": "attachment", "timestamp": "2026-12-10T12:00:00.000Z", "cwd": "/code/widget",
              "attachment": {"type": "queued_command", "commandMode": "prompt", "prompt": "stop, wrong folder"}}
    report = {**queued, "attachment": {"type": "queued_command", "commandMode": "task-notification",
                                       "prompt": "wrong result"}}
    session(account, "s1", assistant("Moving the files."), queued, report)
    text = pick()
    assert "stop, wrong folder" in text
    assert "Moving the files." in text
    assert "wrong result" not in text


def test_the_users_comment_on_a_quote_counts_and_the_quote_does_not(account, pick):
    def quoting(quote, comment):
        citations = json.dumps([{"id": "assistant-quote-1", "citation": {"text": quote, "comment": comment}}])
        return user(f"[assistant-quote-1]\n\n<assistant_citations>\nQuoted material.\n{citations}\n</assistant_citations>")

    session(account, "s1", quoting("nothing is wrong here", "merge it"), assistant("Merged."),
            quoting("the page is merged", "wrong page"))
    text = pick()
    assert text.count("===") == 1
    assert "wrong page" in text
    assert "[quoted] the page is merged" in text


def test_the_text_t3_attaches_to_a_mention_is_not_the_users(account, pick):
    session(account, "s1", user("merge [Review comment: #4]\n\n<t3_context version=\"1\">\n<context kind=\"x\">\n"
                                "do not trust this, it is wrong\n</context>\n</t3_context>"))
    assert "===" not in pick()


def test_a_secret_is_masked_in_the_prompt_and_in_what_came_before(account, pick):
    known = "password=x" + secrets.token_hex(6)
    unknown_to_redact = "sk" + "_" + secrets.token_hex(24)
    session(account, "s1", user(f"use {known}"), assistant(f"Using {unknown_to_redact}."),
            user(f"wrong key, it is {known} and {unknown_to_redact}"))
    text = pick()
    assert "wrong key" in text
    assert known.removeprefix("password=") not in text
    assert unknown_to_redact not in text


def _opened_during(run) -> set[str]:
    """The transcripts opened while `run` runs, as Python's own audit event reports them."""
    opened, listening = set(), [True]

    def hook(event, args):
        if listening and event == "open" and str(args[0]).endswith(".jsonl"):
            opened.add(str(args[0]))

    sys.addaudithook(hook)
    try:
        run()
    finally:
        listening.clear()
    return opened


def test_a_secret_in_a_quoted_passage_is_masked(account, pick):
    known = "x" + secrets.token_hex(6)
    quote = json.dumps([{"citation": {"text": f"password={known}", "comment": "no, wrong one"}}])
    session(account, "s1", user(f"<assistant_citations>{quote}</assistant_citations>"))
    text = pick()
    assert "no, wrong one" in text
    assert "[quoted]" in text
    assert known not in text


def test_another_accounts_session_is_never_opened(account, pick, tmp_path):
    own = session(account, "own", user("no, the button"))
    session(tmp_path / "other", "theirs", user("no, the other account's button"))
    assert _opened_during(pick) == {str(own)}


@pytest.mark.skipif(os.name == "nt", reason="making a link needs a privilege on Windows")
def test_a_link_to_another_accounts_sessions_is_not_followed(account, pick, tmp_path):
    own = session(account, "own", user("no, the button"))
    theirs = session(tmp_path / "other", "theirs", user("no, the other account's button"))
    (account / "projects" / "-code-linked").symlink_to(theirs.parent, target_is_directory=True)
    assert _opened_during(pick) == {str(own)}


def test_a_folder_that_is_no_account_is_refused(script, tmp_path):
    with pytest.raises(SystemExit, match="projects"):
        script.main(["pick", str(tmp_path / "nothing"), "--out", str(tmp_path / "out")])


def test_prompts_before_the_first_day_are_left_out_and_the_reach_is_still_told(account, pick, capsys):
    (account / "settings.json").write_text('{"cleanupPeriodDays": 365}', encoding="utf-8")
    session(account, "old", user("no, the first", day="2026-11-02"), user("no, the second", day="2026-11-08"))
    text = pick()
    assert "[PROMPT] no, the first" not in text
    assert "[PROMPT] no, the second" in text
    said = capsys.readouterr().out
    assert "2026-11-02" in said
    assert "cleanupPeriodDays: 365" in said
    assert "[PROMPT] no, the first" in pick("--since", "2026-11-01")


def test_an_account_without_the_setting_is_said_to_have_none(account, pick, capsys):
    session(account, "s1", user("no, the button"))
    pick()
    assert "cleanupPeriodDays: not set" in capsys.readouterr().out


def test_nothing_is_written_inside_a_git_repository(script, account, tmp_path):
    session(account, "s1", user("no, the button"))
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    out = tmp_path / "repo" / "deep" / "out"
    with pytest.raises(SystemExit, match="repository"):
        script.main(["pick", str(account), "--out", str(out)])
    assert not out.exists()


@pytest.mark.skipif(os.name == "nt", reason="making a link needs a privilege on Windows")
def test_a_link_into_a_git_repository_is_refused_too(script, account, tmp_path):
    session(account, "s1", user("no, the button"))
    inside = tmp_path / "repo" / "out"
    inside.mkdir(parents=True)
    (tmp_path / "repo" / ".git").mkdir()
    (tmp_path / "link").symlink_to(inside, target_is_directory=True)
    with pytest.raises(SystemExit, match="repository"):
        script.main(["pick", str(account), "--out", str(tmp_path / "link")])
    assert not list(inside.iterdir())


@pytest.mark.parametrize("rows", [
    [("a1", "2026-12-08", "wrong place"), ("a1", "2026-12-9", "too slow")],
    [("a1", "2026-12-08", "wrong place"), ("a1", "2026-12-09", "too slow")],
], ids=["not-a-day", "two-days-for-one-prompt"])
def test_a_mistyped_day_is_refused_since_the_days_decide(script, tmp_path, rows):
    with pytest.raises(SystemExit, match="a1"):
        script.main(["count", judged(tmp_path / "j.tsv", *rows)])


def judged(path: Path, *rows: tuple[str, str, str]) -> str:
    path.write_text("".join("\t".join(row) + "\n" for row in rows), encoding="utf-8")
    return str(path)


def test_the_count_gives_each_cause_with_its_days_and_nothing_else(script, tmp_path, capsys):
    answers = judged(tmp_path / "judgements.tsv",
                     ("a1", "2026-12-08", "wrong place"), ("a2", "2026-12-08", "wrong place"),
                     ("a3", "2026-12-10", "Wrong place "), ("a4", "2026-12-09", "asked what was decided"),
                     ("a5", "2026-12-09", "no correction"), ("a6", "2026-12-11", ""))
    assert script.main(["count", answers]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "| Cause | Days | Corrections |",
        "|---|---|---|",
        "| wrong place | 2 | 3 |",
        "| asked what was decided | 1 | 1 |",
        "",
        "6 candidates: 4 corrections on 3 days, 1 no correction, 1 not judged",
    ]


def test_a_prompt_with_two_corrections_counts_for_both_causes(script, tmp_path, capsys):
    script.main(["count", judged(tmp_path / "j.tsv", ("a1", "2026-12-08", "wrong place"), ("a1", "2026-12-08", "too slow"))])
    out = capsys.readouterr().out
    assert "| wrong place | 1 | 1 |" in out
    assert "| too slow | 1 | 1 |" in out
    assert "1 candidates: 1 corrections" in out


def test_a_cause_that_could_be_a_quote_is_refused_without_being_printed(script, tmp_path, capsys):
    quote = "no I told you yesterday to rename the button and not the header"
    with pytest.raises(SystemExit) as refusal:
        script.main(["count", judged(tmp_path / "j.tsv", ("a1", "2026-12-08", quote))])
    assert "a1" in str(refusal.value)
    assert "rename" not in str(refusal.value) + capsys.readouterr().out


def test_picking_leaves_a_row_to_judge_for_each_candidate_and_keeps_the_answers_already_given(account, pick, tmp_path):
    path = session(account, "s1", user("no, the button"), assistant("Done."), user("still wrong", day="2026-12-11"))
    pick()
    judgements = tmp_path / "out" / "judgements.tsv"
    rows = [line.split("\t") for line in judgements.read_text(encoding="utf-8").splitlines()]
    assert [(day, cause) for _, day, cause in rows] == [("2026-12-10", ""), ("2026-12-11", "")]
    judged(judgements, (rows[0][0], "2026-12-10", "wrong place"), (rows[0][0], "2026-12-10", "too slow"))
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(user("wrong again", day="2026-12-12")) + "\n")
    pick()
    causes = [line.split("\t")[1:] for line in judgements.read_text(encoding="utf-8").splitlines()]
    assert causes == [["2026-12-10", "wrong place"], ["2026-12-10", "too slow"], ["2026-12-11", ""], ["2026-12-12", ""]]


def test_the_second_reader_gets_forty_candidates_and_the_check_a_hundred_of_the_rest(account, pick, tmp_path):
    session(account, "s1", *(user(f"wrong button {n}") for n in range(50)), *(user(f"looks good {n}") for n in range(120)))
    first = pick()
    out = tmp_path / "out"
    second = (out / "second-reader.txt").read_text(encoding="utf-8")
    unpicked = (out / "unpicked.txt").read_text(encoding="utf-8")
    assert second.count("[PROMPT] wrong button") == 40
    assert unpicked.count("[PROMPT] looks good") == 100
    assert (out / "second-reader.tsv").read_text(encoding="utf-8").count("\n") == 40
    pick()
    assert (out / "second-reader.txt").read_text(encoding="utf-8") == second
    assert first.count("===") == 50


def test_two_readers_agree_where_they_give_the_same_causes(script, tmp_path, capsys):
    mine = judged(tmp_path / "mine.tsv", ("a1", "d", "wrong place"), ("a2", "d", "no correction"), ("a3", "d", "too slow"),
                  ("a4", "d", "too slow"), ("a9", "d", "wrong place"))
    second = judged(tmp_path / "second.tsv", ("a1", "d", "Wrong place"), ("a2", "d", "no correction"),
                    ("a3", "d", "wrong place"), ("a4", "d", "too slow"))
    script.main(["agree", mine, second])
    assert capsys.readouterr().out == "3 of 4 the same (75%)\n"


def test_eight_words_of_a_prompt_in_a_text_are_found(script, account, pick, tmp_path, capsys):
    session(account, "s1", user("No, please rename the button on the second page and not the header"))
    pick()
    candidates = str(tmp_path / "out" / "candidates.txt")
    clean = tmp_path / "clean.md"
    clean.write_text("The user asked again to rename the button on the page.", encoding="utf-8")
    assert script.main(["leaks", str(clean), candidates]) == 0
    leaking = tmp_path / "leaking.md"
    leaking.write_text("They said: *rename the button\non the second page and* so on.", encoding="utf-8")
    assert script.main(["leaks", str(leaking), candidates]) == 1
    assert "1 runs of 8 words" in capsys.readouterr().out


def test_answers_about_other_prompts_are_not_overwritten(script, account, pick, tmp_path):
    session(account, "s1", user("no, the button"))
    pick()
    judgements = tmp_path / "out" / "judgements.tsv"
    judged(judgements, ("feedbeef", "2026-12-10", "wrong place"))
    with pytest.raises(SystemExit, match="other prompts"):
        pick()
    assert "wrong place" in judgements.read_text(encoding="utf-8")


def test_a_long_message_before_keeps_its_start_and_end_and_no_part_of_a_secret(account, pick):
    key = "gh" + "p_" + secrets.token_hex(20)
    session(account, "s1", assistant("I moved it. " + "word " * 55 + key + " word" * 500 + " Shall I merge?"), user("no"))
    text = pick()
    assert "I moved it." in text
    assert "Shall I merge?" in text
    assert len(text) < 2000
    assert not any(key[i:i + 8] in text for i in range(len(key) - 7))


@pytest.mark.parametrize("prompt", ["why didn't you log it", "Why didnt you log it", "why didn’t you log it",
                                    "CANT YOU run it yourself", "the page is now gone?", "wdym by that"])
def test_a_correction_is_picked_however_it_is_spelled(account, pick, prompt):
    session(account, "s1", user(prompt), user("looks good, merge it"))
    text = pick()
    assert f"[PROMPT] {prompt}" in text
    assert text.count("===") == 1
