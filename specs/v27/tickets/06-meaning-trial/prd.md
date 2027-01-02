# 06 meaning-trial

A trial outside the product: how many more questions does a search find that compares meaning, and what does it cost?

## Why

D3 and D16: it is built only when it puts the right passage into the first five for at least four more of the 40 questions, each search under a second.

## Behaviour

1. **Words first.** On the 20 questions that tune, the trial settles how passages are ranked by words alone: what a heading weighs, how many passages one note may give, how passages that hold only some of the words follow. 07 takes this ranking over. Its score is what meaning has to beat.
2. **Then meaning,** with at least three small models that run on the machine without a graphics card: one of fixed word vectors (numpy alone), and two small transformers (through onnxruntime), at least one of them for several languages. Each alone, and together with words by their ranks. Every way ranks the same passages, those of `erudition.passages.cut`, and gives them whole and unchanged: only the order may differ, else length is compared instead of finding. The bench gets each passage as a result of its own: many in one find twice as much for the same five.
3. **Then once over the 40:** the best way by words, and the best with meaning.
4. **For each model it measures,** on the Mac: questions found; time for one search in a running server and for the first after its start; time to go through the whole vault and through one changed note; size of the download, of what it installs and of the vectors; memory; its licence; whether its packages have wheels for macOS, Windows and Linux on every Python that Erudition supports.
5. **The network** is used to fetch packages and models, and for nothing else. The searches run with it off.
6. **The result is a page:** the table, which questions only meaning finds and why, the questions won and lost against words alone one by one, and one recommendation: build it with this model, or don't. If it passes the mark of D16, 11 is written out and built (the owner's word at the sign-off); else it is struck, and the owner gets the page.

## Non-goals

Anything in the product; models in the cloud; rewriting queries with a model; a reranker.

## Edge cases

A model that can't be installed here (named, with the reason); a tie (the smaller one); a gain of four or five (the page shows each question that was won and each that was lost, since four won and none lost says more than nine won and five lost); a model that wins on the 20 and not on the 40 (the 40 count).

## Files

**May touch:** `specs/v27/`. Outside the repo: a scratch folder with an environment of its own.
**Must not touch:** `erudition/`, `scripts/`, `tests/`, `pyproject.toml`, `uv.lock`, `README.md`, `specs/board.md`.

## Depends on

04, 05.
