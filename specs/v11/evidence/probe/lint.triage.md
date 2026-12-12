# Triage: lint group (lint)

Survivors from `lint.survivors.tsv` (clean rerun), lines at 9a62a4a (`erudition/lint.py` identical to 440a32d).
Verdicts: **dead** (delete it), **gap-high** / **gap-low** (user-visible change no test pins; add the test),
**equivalent** (performance, unread wording, or pinned elsewhere), **caught** (timeout).

Every row was rerun in a scratch harness that replaces the statement with `pass` in a copy of the module and
compares the output on the input named below.

Facts the verdicts lean on:
- Interface folders (`[folders]` in the note interface) are not normalised by `interface._parse`: a value written
  as `"04-Archive/"` reaches lint as is. The exempt list uses trailing slashes (`"00-Inbox/"`), so a trailing slash
  on a folder is a natural thing to write.
- `parse_note` has three callers: `scan_vault` (lint.py:269) and `suggest.py:191` read with `Path.read_text`, whose
  universal-newline mode already turns `\r\n` and `\r` into `\n`; `hooks._project_note` (hooks.py:734) replaces
  `\r\n` itself before calling.
- `parse_frontmatter` also serves `access._is_project` (which note is a project's note) and
  `access_cli._touched_names` (which notes an account touched), so a parse change reaches those too.
- `lint` is a report: a lint gap gives a wrong finding, a crash or a wrong exit code, never a wrong write. None is high.

## erudition/lint.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 127-128 | gap-low | Without the first-line check, a note with no frontmatter but a `---` rule later reads the lines before the rule as frontmatter: `parse_frontmatter("# T\nkey: v\n---\nbody")` gives `({'key': 'v'}, 3)` instead of `({}, 0)`; headings above the rule are dropped (L2 false warnings), and `access._is_project` can take a plain note with `type: project` above a rule for a project note. | `test_lint.py::test_frontmatter_subset`: `assert parse_frontmatter("# T\nkey: v\n---\nbody") == ({}, 0)`. |
| 128 | gap-low | Same as 127-128 (the `if` with a `pass` body). | Same assertion. |
| 133 | gap-low | Frontmatter whose first key line is indented (`---\n  x: 1\na: b\n---`) reaches `key is None` before any assignment: `UnboundLocalError`, lint crashes. | `test_frontmatter_subset`: `parse_frontmatter("---\n  x: 1\nstatus\nlinks:\n  - https://x\n---")[0] == {"links": ["https://x"]}`. |
| 139-140 | gap-low | Same input: an indented line before any key indexes `data[None]` → `KeyError`, lint crashes. | Same assertion. |
| 145 | gap-low | A block-list item holding a colon falls through to the mapping branch: `links:\n  - https://x` becomes `{'links': {'- https': '//x'}}` instead of `['https://x']`. | Same assertion. |
| 147-148 | gap-low | A frontmatter line with no colon becomes a key: `---\nstatus\n---` gives `{'status': ''}`, so a required field (`status`) counts as present. | Same assertion. |
| 167 | dead | Every caller passes text without `\r\n`: `scan_vault` and `suggest.py:191` read with `Path.read_text` (universal newlines), `hooks.py:734` replaces `\r\n` first. Harness: no difference on any CRLF input through `scan_vault`. | Delete line 167. |
| 175 | gap-low | The closing fence line lands in `prose`. A backtick fence is blanked by `_INLINE_CODE_RE` (harmless), but a `~~~` fence is not: a `~~~` block inside `## Log` gives a false L4 and L5 on the closing `~~~` line (and inside `## Log (pending)` a false L14). | `test_lint.py::test_log_lines`: add `~~~`, `not a log line`, `~~~` to the lines; the asserted findings stay the same. |
| 223-224 | gap-low | `[[/Notes/b]]` and `[[./Notes/b]]` stop resolving: a false L7 (and `suggest` reports them unresolved). | `test_lint.py::test_l7_link_forms`: add `[[/01-Projects/Alpha/Alpha]]` and `[[./01-Projects/Alpha/Alpha]]`; L7 list unchanged. |
| 225-226 | gap-low | Only differs when the vault holds a file named exactly `.md` (basename `.md`): `[[/]]` or `![](./)` then resolves to it. No other file can match an empty target (`_names` keys are basenames, never empty). | Fringe: a `.md` file plus `[[/]]` → L7. |
| 226 | gap-low | Same as 225-226. | Same. |
| 238 | equivalent | Returns `None` instead of `[]`; both callers test truthiness (`resolve` at 217, `suggest.py:199`), so no output changes. `mypy erudition` fails on it (`Missing return statement`), so the gates catch it. | None. |
| 279 | gap-low | `render.build_model` (render.py:153, 169) passes `interface.folders.projects`/`areas` unstripped: with `projects = "01-Projects/"` the dashboard and CURRENT list no projects. Harness: `child_folders(scan, "P/", 1)` gives `[]` instead of `['a']`. (`_project_folders` strips its root itself.) | `test_lint.py::test_l13_project_folder_without_its_note`: `assert lint.child_folders(lint.scan_vault(vault), "01-Projects/", depth=1) == ["Alpha", "Legacy"]`. |
| 290 | gap-low | `archive`, `attachments` and `memory` reach `_under` unstripped (296, 497, 508): with `archive = "04-Archive/"` archived notes are linted (L1/L3/L7 on the archive), with `attachments = "Attachments/"` L9 never fires. | `test_lint.py::test_archive_exempt_and_rendered_files_produce_nothing`: rewrite the interface with `archive = "04-Archive/"` → still `_lint(vault) == []`. |
| 344 | gap-low | Without `seen.add`, a note linking the same missing note twice gets two identical L7 findings (and two output lines). | `test_l7_link_forms`: add a second `[[Missing Note]]`; L7 list unchanged. |
| 398-399 | gap-low | The threads file (`Memory/threads.md`, inside the memory folder) is measured against the `memory` tier: a 4 KB threads file gets an L3 error. | `test_lint.py::test_l11_threads`: a one-line 4200-byte threads file → no L3. |
| 399 | gap-low | Same as 398-399. | Same. |
| 631-633 | gap-low | `--vault` naming a missing folder: `load_manifest` returns defaults, no interface, so it prints `Lint is off…` and exits 0 instead of `Not a folder: …` on stderr, exit 2. No subprocess test passes a missing vault. | `test_lint.py::test_cli_with_a_broken_interface_exits_2`: `lint.run(["--vault", str(vault / "missing")]) == 2`, `"Not a folder" in err`. |

Tally (18 rows): dead 1 (167), gap-high 0, gap-low 16, equivalent 1 (238), caught 0.

No gap-high rows.
