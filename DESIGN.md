---
version: alpha
name: Erudition
description: The page beside each thread and the home screen, drawn as Ridge. A drafting sheet, black and paper, one red, big numbers, measured edges.
colors:
  primary: "#d0251c"
  on-primary: "#ffffff"
  neutral: "#f4f1ec"
  light:
    canvas: "#f4f1ec"
    surface: "#f9f8f5"
    text: "#1a1815"
    text-muted: "#5d5a56"
    border: "#cdcac5"
    input: "#888681"
    accent: "#d0251c"
    accent-foreground: "#ffffff"
    accent-surface: "#f4dfd8"
    accent-fill: "#d42a20"
    accent-fill-foreground: "#ffffff"
    focus: "#d0251c"
    error: "#b7191c"
    code-background: "#e8e5e0"
    change-background: "#dbd8d3"
    search-match-background: "#fae8a2"
    panel: "#0b0b0c"
    panel-text: "#ebebec"
    panel-muted: "#aaaaac"
    panel-accent: "#e23b2e"
    rule: "#888681"
    ok: "#2f8a57"
    context-conversation: "#141414"
    context-tool-results: "#b86e00"
    context-servers: "#3b569e"
    context-memory: "#4c8141"
    context-system: "#8d8881"
    panel-context-conversation: "#ededf0"
    panel-context-tool-results: "#e3a549"
    panel-context-servers: "#63afee"
    panel-context-memory: "#9bd38e"
    panel-context-system: "#76767e"
    context-setup: "#8d8881"
    context-notes: "#4c8141"
  dark:
    canvas: "#0b0b0c"
    surface: "#151516"
    text: "#ebebec"
    text-muted: "#aaaaac"
    border: "#29292a"
    input: "#636364"
    accent: "#ea4235"
    accent-foreground: "#111113"
    accent-surface: "#271412"
    accent-fill: "#d42a20"
    accent-fill-foreground: "#ffffff"
    focus: "#ea4235"
    error: "#f97770"
    code-background: "#1e1e1f"
    change-background: "#2b2b2c"
    search-match-background: "#5b4c0d"
    panel: "#f4f1ec"
    panel-text: "#1a1815"
    panel-muted: "#5d5a56"
    panel-accent: "#d0251c"
    rule: "#808081"
    ok: "#87cfa3"
    context-conversation: "#ededf0"
    context-tool-results: "#e3a549"
    context-servers: "#63afee"
    context-memory: "#9bd38e"
    context-system: "#76767e"
    panel-context-conversation: "#141414"
    panel-context-tool-results: "#b86e00"
    panel-context-servers: "#3b569e"
    panel-context-memory: "#4c8141"
    panel-context-system: "#8d8881"
    context-setup: "#76767e"
    context-notes: "#9bd38e"
typography:
  section-label:
    fontFamily: Anton, Impact, sans-serif
    fontSize: 20px
    fontWeight: 400
    lineHeight: 0.95
    letterSpacing: 0.03em
  brand:
    fontFamily: Anton, Impact, sans-serif
    fontSize: 19px
    fontWeight: 400
    lineHeight: 0.95
    letterSpacing: 0.04em
  numeral-page:
    fontFamily: Anton, Impact, sans-serif
    fontSize: 84px
    fontWeight: 400
    lineHeight: 0.95
    letterSpacing: 0.01em
  numeral-panel:
    fontFamily: Anton, Impact, sans-serif
    fontSize: 76px
    fontWeight: 400
    lineHeight: 0.95
    letterSpacing: 0.01em
  numeral-setting:
    fontFamily: Anton, Impact, sans-serif
    fontSize: 40px
    fontWeight: 400
    lineHeight: 0.95
    letterSpacing: 0.01em
  numeral-card:
    fontFamily: Anton, Impact, sans-serif
    fontSize: 34px
    fontWeight: 400
    lineHeight: 0.95
    letterSpacing: 0.01em
  numeral-count:
    fontFamily: Anton, Impact, sans-serif
    fontSize: 30px
    fontWeight: 400
    lineHeight: 0.95
    letterSpacing: 0.01em
  tile:
    fontFamily: Anton, Impact, sans-serif
    fontSize: 12px
    fontWeight: 400
    lineHeight: 1
  view-title:
    fontFamily: Montserrat, system-ui, sans-serif
    fontSize: 22px
    fontWeight: 600
    lineHeight: 1.2
  card-title:
    fontFamily: Montserrat, system-ui, sans-serif
    fontSize: 15px
    fontWeight: 600
    lineHeight: 1.25
  body:
    fontFamily: Montserrat, system-ui, sans-serif
    fontSize: 13px
    fontWeight: 400
    lineHeight: 1.45
    fontFeature: '"tnum"'
  small:
    fontFamily: Montserrat, system-ui, sans-serif
    fontSize: 12px
    fontWeight: 400
    lineHeight: 1.45
  button:
    fontFamily: Montserrat, system-ui, sans-serif
    fontSize: 12px
    fontWeight: 600
    lineHeight: 1
  mono-label:
    fontFamily: DM Mono, ui-monospace, monospace
    fontSize: 10.5px
    fontWeight: 400
    lineHeight: 1.45
    letterSpacing: 0.12em
rounded:
  card: 8px
  control: 4px
  key: 3px
  bar: 2px
spacing:
  hair: 2px
  xs: 4px
  sm: 8px
  md: 12px
  lg: 16px
  xl: 22px
  gutter: 28px
  page-narrow: 16px
  page: 36px
  ruler:
    depth: 14px
    minor-depth: 7px
    minor: 10px
    major: 50px
    edge: 1px
  hatch:
    line: 1px
    period: 4px
    period-wide: 6px
  bar:
    height: 10px
    gap: 2px
  timeline:
    dot: 9px
    line: 1px
    time: 50px
    indent: 22px
  focus:
    width: 2px
    offset: 2px
motion:
  quick:
    duration: 140ms
    timingFunction: cubic-bezier(0.2, 0.7, 0.2, 1)
  calm:
    duration: 220ms
    timingFunction: cubic-bezier(0.2, 0.7, 0.2, 1)
  fill:
    duration: 600ms
    timingFunction: cubic-bezier(0.2, 0.7, 0.2, 1)
components:
  sheet:
    backgroundColor: "{colors.neutral}"
    textColor: "{colors.light.text}"
  page:
    backgroundColor: "{colors.light.canvas}"
    textColor: "{colors.light.text}"
  page-meta:
    backgroundColor: "{colors.light.canvas}"
    textColor: "{colors.light.text-muted}"
  card:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.text}"
    rounded: "{rounded.card}"
    padding: 16px
  card-meta:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.text-muted}"
  panel:
    backgroundColor: "{colors.light.panel}"
    textColor: "{colors.light.panel-text}"
    rounded: "{rounded.card}"
    padding: 18px
  panel-meta:
    backgroundColor: "{colors.light.panel}"
    textColor: "{colors.light.panel-muted}"
  panel-number:
    backgroundColor: "{colors.light.panel}"
    textColor: "{colors.light.panel-accent}"
    typography: "{typography.numeral-panel}"
  section-label:
    backgroundColor: "{colors.light.canvas}"
    textColor: "{colors.light.text}"
    typography: "{typography.section-label}"
  waiting-count:
    backgroundColor: "{colors.light.canvas}"
    textColor: "{colors.light.accent}"
    typography: "{typography.numeral-count}"
  mono-label:
    backgroundColor: "{colors.light.canvas}"
    textColor: "{colors.light.text-muted}"
    typography: "{typography.mono-label}"
  button:
    backgroundColor: "{colors.light.canvas}"
    textColor: "{colors.light.text}"
    typography: "{typography.button}"
    rounded: "{rounded.control}"
    padding: 8px 12px
  button-filled:
    backgroundColor: "{colors.light.accent-fill}"
    textColor: "{colors.light.accent-fill-foreground}"
    typography: "{typography.button}"
    rounded: "{rounded.control}"
    padding: 8px 12px
  tile:
    backgroundColor: "{colors.light.text}"
    textColor: "{colors.light.canvas}"
    typography: "{typography.tile}"
    rounded: "{rounded.control}"
    size: 20px
  error-line:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.error}"
  code-block:
    backgroundColor: "{colors.light.code-background}"
    textColor: "{colors.light.text}"
    rounded: "{rounded.control}"
  search-hit:
    backgroundColor: "{colors.light.search-match-background}"
    textColor: "{colors.light.text}"
  ruler:
    backgroundColor: "{colors.light.rule}"
    width: "{spacing.ruler.edge}"
  working-dot:
    backgroundColor: "{colors.light.ok}"
    size: 7px
  divider:
    backgroundColor: "{colors.light.border}"
    height: 1px
  input-outline:
    backgroundColor: "{colors.light.input}"
    height: 1px
  focus-ring:
    backgroundColor: "{colors.light.focus}"
    width: "{spacing.focus.width}"
  chosen:
    backgroundColor: "{colors.light.accent-surface}"
    textColor: "{colors.light.text}"
    rounded: "{rounded.control}"
  diff-added:
    backgroundColor: "{colors.light.change-background}"
    textColor: "{colors.light.text}"
  context-setup-alias:
    backgroundColor: "{colors.light.context-setup}"
    height: "{spacing.bar.height}"
  context-notes-alias:
    backgroundColor: "{colors.light.context-notes}"
    height: "{spacing.bar.height}"
  context-bar:
    height: "{spacing.bar.height}"
    rounded: "{rounded.bar}"
  context-conversation:
    backgroundColor: "{colors.light.context-conversation}"
    height: "{spacing.bar.height}"
  context-tool-results:
    backgroundColor: "{colors.light.context-tool-results}"
    height: "{spacing.bar.height}"
  context-servers:
    backgroundColor: "{colors.light.context-servers}"
    height: "{spacing.bar.height}"
  context-memory:
    backgroundColor: "{colors.light.context-memory}"
    height: "{spacing.bar.height}"
  context-system:
    backgroundColor: "{colors.light.context-system}"
    height: "{spacing.bar.height}"
  panel-context-conversation:
    backgroundColor: "{colors.light.panel-context-conversation}"
    height: "{spacing.bar.height}"
  panel-context-tool-results:
    backgroundColor: "{colors.light.panel-context-tool-results}"
    height: "{spacing.bar.height}"
  panel-context-servers:
    backgroundColor: "{colors.light.panel-context-servers}"
    height: "{spacing.bar.height}"
  panel-context-memory:
    backgroundColor: "{colors.light.panel-context-memory}"
    height: "{spacing.bar.height}"
  panel-context-system:
    backgroundColor: "{colors.light.panel-context-system}"
    height: "{spacing.bar.height}"
  page-dark:
    backgroundColor: "{colors.dark.canvas}"
    textColor: "{colors.dark.text}"
  page-meta-dark:
    backgroundColor: "{colors.dark.canvas}"
    textColor: "{colors.dark.text-muted}"
  card-dark:
    backgroundColor: "{colors.dark.surface}"
    textColor: "{colors.dark.text}"
    rounded: "{rounded.card}"
    padding: 16px
  card-meta-dark:
    backgroundColor: "{colors.dark.surface}"
    textColor: "{colors.dark.text-muted}"
  panel-dark:
    backgroundColor: "{colors.dark.panel}"
    textColor: "{colors.dark.panel-text}"
    rounded: "{rounded.card}"
    padding: 18px
  panel-meta-dark:
    backgroundColor: "{colors.dark.panel}"
    textColor: "{colors.dark.panel-muted}"
  panel-number-dark:
    backgroundColor: "{colors.dark.panel}"
    textColor: "{colors.dark.panel-accent}"
    typography: "{typography.numeral-panel}"
  section-label-dark:
    backgroundColor: "{colors.dark.canvas}"
    textColor: "{colors.dark.text}"
    typography: "{typography.section-label}"
  waiting-count-dark:
    backgroundColor: "{colors.dark.canvas}"
    textColor: "{colors.dark.accent}"
    typography: "{typography.numeral-count}"
  mono-label-dark:
    backgroundColor: "{colors.dark.canvas}"
    textColor: "{colors.dark.text-muted}"
    typography: "{typography.mono-label}"
  button-dark:
    backgroundColor: "{colors.dark.canvas}"
    textColor: "{colors.dark.text}"
    typography: "{typography.button}"
    rounded: "{rounded.control}"
    padding: 8px 12px
  button-filled-dark:
    backgroundColor: "{colors.dark.accent-fill}"
    textColor: "{colors.dark.accent-fill-foreground}"
    typography: "{typography.button}"
    rounded: "{rounded.control}"
    padding: 8px 12px
  tile-dark:
    backgroundColor: "{colors.dark.text}"
    textColor: "{colors.dark.canvas}"
    typography: "{typography.tile}"
    rounded: "{rounded.control}"
    size: 20px
  error-line-dark:
    backgroundColor: "{colors.dark.surface}"
    textColor: "{colors.dark.error}"
  code-block-dark:
    backgroundColor: "{colors.dark.code-background}"
    textColor: "{colors.dark.text}"
    rounded: "{rounded.control}"
  search-hit-dark:
    backgroundColor: "{colors.dark.search-match-background}"
    textColor: "{colors.dark.text}"
  ruler-dark:
    backgroundColor: "{colors.dark.rule}"
    width: "{spacing.ruler.edge}"
  working-dot-dark:
    backgroundColor: "{colors.dark.ok}"
    size: 7px
  divider-dark:
    backgroundColor: "{colors.dark.border}"
    height: 1px
  input-outline-dark:
    backgroundColor: "{colors.dark.input}"
    height: 1px
  focus-ring-dark:
    backgroundColor: "{colors.dark.focus}"
    width: "{spacing.focus.width}"
  chosen-dark:
    backgroundColor: "{colors.dark.accent-surface}"
    textColor: "{colors.dark.text}"
    rounded: "{rounded.control}"
  diff-added-dark:
    backgroundColor: "{colors.dark.change-background}"
    textColor: "{colors.dark.text}"
  context-setup-alias-dark:
    backgroundColor: "{colors.dark.context-setup}"
    height: "{spacing.bar.height}"
  context-notes-alias-dark:
    backgroundColor: "{colors.dark.context-notes}"
    height: "{spacing.bar.height}"
  context-bar-dark:
    height: "{spacing.bar.height}"
    rounded: "{rounded.bar}"
  context-conversation-dark:
    backgroundColor: "{colors.dark.context-conversation}"
    height: "{spacing.bar.height}"
  context-tool-results-dark:
    backgroundColor: "{colors.dark.context-tool-results}"
    height: "{spacing.bar.height}"
  context-servers-dark:
    backgroundColor: "{colors.dark.context-servers}"
    height: "{spacing.bar.height}"
  context-memory-dark:
    backgroundColor: "{colors.dark.context-memory}"
    height: "{spacing.bar.height}"
  context-system-dark:
    backgroundColor: "{colors.dark.context-system}"
    height: "{spacing.bar.height}"
  panel-context-conversation-dark:
    backgroundColor: "{colors.dark.panel-context-conversation}"
    height: "{spacing.bar.height}"
  panel-context-tool-results-dark:
    backgroundColor: "{colors.dark.panel-context-tool-results}"
    height: "{spacing.bar.height}"
  panel-context-servers-dark:
    backgroundColor: "{colors.dark.panel-context-servers}"
    height: "{spacing.bar.height}"
  panel-context-memory-dark:
    backgroundColor: "{colors.dark.panel-context-memory}"
    height: "{spacing.bar.height}"
  panel-context-system-dark:
    backgroundColor: "{colors.dark.panel-context-system}"
    height: "{spacing.bar.height}"
---

# Erudition

These tokens are the built-in theme, Ridge (`ridge`), as the accepted frames in `specs/v17/design/` draw it. Every theme, built in or from the vault, gives the same roles: `erudition/themes.py` derives them from a canvas and an accent and keeps each pair the page draws at WCAG AA, so a colour here changes in `themes.py` first, then here. The page reads only roles (as custom properties set by `look.js`) and the non-colour tokens in `erudition/ui_static/tokens.css`. `DIRECTION.md` holds the reasons and where a change may wander.

## Overview

A drafting sheet beside a chat: black and paper, one red, big numbers, measured edges. A view has one contrasting panel for the thing that leads it, numbers set large in a condensed face, and areas divided by rulers with ticks. It is read in glances at about 400 px and for longer in a full window, in night and day.

## Colors

- **Canvas** is near-black at night (`#0b0b0c`) and warm paper by day (`#f4f1ec`), plain: nothing is drawn behind the page. **Surface** is one step off the canvas, for cards.
- **Panel** is the far end from the canvas: paper at night, near-black by day (the two grounds swapped). One panel a view, for what leads it. `panelText`, `panelMuted` and `panelAccent` are drawn on it.
- **Text and muted text**: muted carries dates, counts and mono labels and still reads at 4.5:1.
- **Accent (Red #d42a20):** marks three things only: what waits on you, where you are, and the one action of a view. It is also the fullness number of a thread near its limit, the ridge line, the square before a section label and the newest timeline dot; DIRECTION.md's "What the accent may mark" lists every use. It has a canvas form (`accent`) and a panel form (`panelAccent`), each AA on its ground; the frames' `#d42a20` is 4.49:1 on paper, so the derived red sits a hair darker there.
- **Rule:** the ruler's edge and ticks, 3:1 on the canvas.
- **Ok:** the dot of a working thread.
- **Context groups:** conversation (the text's tone), tool results (amber), connected servers (blue), memory and notes (green), system (grey), in that order on the bar, each with a canvas form and a panel form. They pass 3:1 on their ground, stay apart under protanopia, deuteranopia and tritanopia (`scripts/palette_check.py`), and never carry meaning alone: the legend, the order and the labels say the same. 0.17's `contextSetup` and `contextNotes` are gone; a theme file that sets one sets `contextSystem` or `contextMemory`, with a note.
- **Error:** what failed. Never for decoration.

## Typography

Three faces, bundled with the page (`erudition/ui_static/fonts/`, SIL Open Font License): **Anton** for numbers and short section labels, **Montserrat** for text, **DM Mono** for small spaced labels.

- Section label: Anton 20 px, capitals, 0.03em, after a 7 px accent square.
- Numerals: Anton at 84 px (the thread page), 76 px (the panel on Home), 40 px (a setting's value), 34 px (a card), 30 px (a count in the header band), line height 0.95.
- View title 22/600; card title 15/600; body 13 with tabular figures; small 12; button 12/600.
- Mono label: DM Mono 10.5 px, capitals, 0.12em, also where it is a button or a link.

No sentence headline: the top of a view is its name at text size and up to four counts.

## Layout

Spacing steps are 2, 4, 8, 12, 16, 22 and 28 px; a page has 36 px sides in a full window and 16 px at 400 px. The ground is plain, and the **ruler** is the one divider between areas: a 1 px edge in the rule role with ticks every 10 px (7 px deep, faint) and every 50 px (14 px deep), the ridge chart's axis reused. Settings uses tabs across the full width and no rulers. The page works from 400 px to a full window with no sideways scrolling. The header band sets three or more counts beside the name; with less than 760 px of room they have a row of their own under it, and under 900 px of window two rows.

A view with a **wide form** has it from 1100 px of room (the window without the rail and the page's two sides), and grows with the window up to 1640 px from its left edge; lines of text stay at most 880 px long. A thread's wide form: the panel over the whole width, its first half 380 px, a hairline between the two, the chart 220 px high with letters of 9 px at every width; under it the Story, and beside it a column of 36 % of the width, from 420 to 600 px, that stays 16 px under the window's upper edge and scrolls by itself when it is the higher one. Memories' wide form: the list at 42 % of the width, the ruler upright, and the reader in the rest, which stays in the same way beside a list of any length; its lines are at most 820 px long, and with a full window no more than 60 px are left beside them.

## Elevation & Depth

Nothing is raised. Depth comes from value: the canvas, the outlined card one step off it, and the panel at the far end. Hatching (135°, 1 px lines every 4 to 6 px) marks what is held back: the reserve on the context bar and the area under the ridge.

## Shapes

Cards and the panel are 8 px round, controls and tiles 4 px, keys 3 px, the context bar 2 px. No pills, no fully round controls; dots are the only circles.

## Motion & Micro-interaction

Quick (140 ms) for hover, press and focus; calm (220 ms) for folds and a new view; the context bar fills over 600 ms the first time a view shows it. A redraw never replays an animation. With reduced motion asked for, nothing moves.

What changes by itself never moves under a person: while one types, selects, holds a button or a key, or has a drop-down's list open, the redraw waits until they let go. A person's own click draws at once. The focus stays on its control, and a message that says the same words is left alone, so a screen reader doesn't read it again.

## Components

- **Buttons:** plain is outlined in the text colour, 4 px corners, 8 by 12 px, Montserrat 12/600. One filled accent button a view at most, for the view's one action. Compact is always plain.
- **A question before an action** stands in place, on its own line above two plain buttons; Escape and Not now lead back to the button.
- **A button that loads what it opens** reads "Loading" until it is there. A failure is said under the list, which stays.
- **Bar over the page:** `error` when nobody answers or another program has the address, `panel` with `panel-text` when it was updated, an update that this tab saw begin installs, or the account's access may have changed, and it waits for the person's text. It says nothing of an install while the install's window does.
- **Install window:** surface, a 1 px border, 8 px corners, 16 px padding, no shadow; 320 px wide, 16 px from the lower right corner, under 600 px the whole width at the page's foot with its border on top only. The title and the step at work in 600, times in mono at the right edge, what is to come in muted text. A tick, a filled dot, a ring or a cross stands before each step; red for the failed step and its reason alone. Its buttons are plain. It comes in once, as a toast does. It lies over the view and under the toasts, the peek and the open rail; a toast that would meet it stands above it, and the end of each view can be scrolled above it. What is too high scrolls inside it.
- **Page seen from another machine:** a strip on top with the host's name and the link back.
- **Card:** surface, a 1 px border, 8 px corners, 16 px padding.
- **Group card:** a thread card with a twisty before its name. Open, it spans the row and holds its threads' cards on the canvas colour. No divider of its own.
- **Panel:** the contrasting region, 18 px padding, one a view. A project's spans its three columns, what leads at the left and the last days at the right, 40 px between them; one side alone has the whole width, and with less than 980 px of room the days stand under the text. What leads is at view-title size when wide, at card-title size otherwise. A field, a tag or a button in the panel takes the panel's roles.
- **Day bars:** one bar for each of the last 28 days, today at the right, 64 px high at the fullest and the others by their share of it, 2 px at least, 2 px between them. Bars are `panel-text`; a day without an entry is a 1 px line in `panel-muted`. Never red. A mono label under them says the sum. The day under the pointer or the focus has a 18 % ground and a tip.
- **A line that opens** (a decision, a log entry, an objective, a project's Why): one line that ends in "…", its day or time before it in mono. A press opens it in place, and what belongs to it comes under it in muted text. Hairlines between decisions and between objectives, none between entries. An objective's box has 32 px to hit, and "More" stands at the right edge in mono, beside its day.
- **Context bar:** 10 px high, 2 px gaps between five parts, then the hatched reserve; a legend under it.
- **Name at a jump:** in the wide form's chart, DM Mono 9 px in `panel-muted` with a rim of the panel's ground, up to 28 characters and its size, beside the step's dot. It lies over no label, dot, other name or edge.
- **Timeline** (Today and the Roadmap): a 1 px line with 9 px dots, the time in a 50 px mono column; the newest dot is filled with the accent, the rest are rings.
- **Story:** a file outside the vault is its name in text and its folder muted after " · ", never a link. In "How it got here" a shell command's file without a known place stands in quotes, without a link. Routine commands are mono in muted text, in their places by time; the underlined text button that brings them ends the list.
- **Text the page didn't write** (names, folders, commands, Log lines) stands in `<bdi>`.
- **Roadmap:** the timeline without its time column, a dot for each version; the accent fills those being built. A closed version is one line, its title cut; an open one holds its tickets, hairlines between them.
- **A list with sizes inside the Story** (what a compaction's summary doesn't name) keeps the number and ≈ in the last two columns, at the right edge. A muted line below says the unit and what ≈ means; each number has its unit for a screen reader.
- **How it got here:** the list of What fills it, swapped in place by a text button in the section's head. A turn is a row with the page's twisty, its time in mono, what started it in 600, its count and tokens at the right edge; hairlines between turns. An item stands under it with what brought it in as one muted line below its name. A guess carries ≈ and no colour.
- **Inputs:** a declared input is its label in 600 with the why muted, then a line per target with its size at the right edge and its count in mono below; hairlines between inputs. "never read" is ordinary text: nothing here is red.
- **Peek:** a note read beside the view that names it: surface, 480 px wide at the right edge with a 1 px border on its left, the whole width under 900 px, over a scrim of the canvas at 60 %. Its two or three plain buttons stay at the top while it scrolls. It lies over the page and under the toasts, and casts no shadow.
- **Add to inbox:** a second field under Search, on the rail's own ground; over the last 100 of its 500 characters, a muted count at its right end.
- **A list with a reader** (Memories' wide form): a row is its title in 600, two lines at most, over a mono line of what it is, its project and its day; hairlines between rows. The chosen row is on the hover ground with a 2 px accent line at its left edge, as the rail marks the place you are at. The reader has the same mono line, the title at card-title size, and "Why" and "What it beat" as muted heads of 600. "Mark all n seen" and "All n" are mono text buttons, and "Next" is the last plain button.
- **To tidy:** a card with one fold, its count in the head; in Memories' wide form a row of the list, its groups in the reader. Memories of a group stand side by side from 230 px each, the group's Keep at the right edge above them; hairlines between groups. Red only on the Delete that confirms and on Save.
- **Who may do what:** a table for each account, a zone a row with hairlines between, Read, Write and Log in 64 px columns at the right edge (48 px at 400 px), each box with a 24 px target. The plan stands under the tables: what is approved first and never folded, what it opens in the accent colour, names in muted text folded after 20. Apply is the view's one filled button once there is a plan; before it, "See what changes" is.
- **Project tile:** a 20 px square in the text colour with the project's letter in Anton.
- **Focus ring:** 2 px in the focus role, 2 px off the element, on every control.

## Do's and Don'ts

- Do spend the accent on what waits on you, where you are and the one action; nothing else.
- Do take colours from roles only; a literal colour in a stylesheet is a bug.
- Don't add a second panel to a view, a second accent, or a sentence as a headline.
- Don't let a colour carry meaning alone: the bar has its legend and labels.
- Don't animate on a redraw, and move nothing under reduced motion.
- Do keep every pair at AA in both appearances; `themes.py` checks what it derives and notes the pairs a theme sets itself.
