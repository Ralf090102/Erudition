---
version: alpha
name: Erudition
description: The page beside each thread and the home screen. Calm, dense and quick to scan; one accent, everything else quiet.
colors:
  primary: "#4f5bd5"
  on-primary: "#ffffff"
  neutral: "#fafaf9"
  light:
    canvas: "#fafaf9"
    surface: "#ffffff"
    text: "#181818"
    text-muted: "#5b5b5a"
    border: "#d2d2d1"
    input: "#868685"
    accent: "#4f5bd5"
    accent-foreground: "#ffffff"
    accent-surface: "#e7ebf7"
    error: "#b7191c"
    code-background: "#eeeeed"
    change-background: "#e1e1e0"
    search-match: "#fae8a2"
    context-setup: "#6044b5"
    context-conversation: "#1a7acb"
    context-notes: "#c78600"
  dark:
    canvas: "#161615"
    surface: "#20201f"
    text: "#ebebea"
    text-muted: "#ababa9"
    border: "#353534"
    input: "#6c6c6b"
    accent: "#6a7bf8"
    accent-foreground: "#111113"
    accent-surface: "#1e2130"
    error: "#f97770"
    code-background: "#2a2a29"
    change-background: "#383837"
    search-match: "#5b4c0d"
    context-setup: "#876fe4"
    context-conversation: "#449df0"
    context-notes: "#efa831"
typography:
  title:
    fontFamily: system-ui
    fontSize: 22px
    fontWeight: 650
    lineHeight: 1.25
    letterSpacing: -0.015em
  heading:
    fontFamily: system-ui
    fontSize: 16px
    fontWeight: 620
    lineHeight: 1.5
    letterSpacing: -0.01em
  body:
    fontFamily: system-ui
    fontSize: 15px
    fontWeight: 400
    lineHeight: 1.5
    fontFeature: '"tnum"'
  note-body:
    fontFamily: system-ui
    fontSize: 15px
    fontWeight: 400
    lineHeight: 1.6
  small:
    fontFamily: system-ui
    fontSize: 13px
    fontWeight: 400
    lineHeight: 1.5
  code:
    fontFamily: ui-monospace
    fontSize: 13px
    fontWeight: 400
    lineHeight: 1.5
rounded:
  sm: 5px
  md: 8px
  lg: 12px
  full: 999px
spacing:
  xs: 4px
  sm: 8px
  md: 16px
  lg: 24px
  page-narrow: 14px
  page: 20px
  page-wide: 32px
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
  button-primary:
    backgroundColor: "{colors.light.accent}"
    textColor: "{colors.light.accent-foreground}"
    rounded: "{rounded.md}"
    padding: 6px 12px
  button-primary-dark:
    backgroundColor: "{colors.dark.accent}"
    textColor: "{colors.dark.accent-foreground}"
    rounded: "{rounded.md}"
  button-secondary:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.text}"
    rounded: "{rounded.md}"
    padding: 6px 12px
  button-secondary-dark:
    backgroundColor: "{colors.dark.surface}"
    textColor: "{colors.dark.text}"
  card:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.text}"
    rounded: "{rounded.lg}"
    padding: 16px
  card-dark:
    backgroundColor: "{colors.dark.surface}"
    textColor: "{colors.dark.text}"
  card-meta:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.text-muted}"
  card-meta-dark:
    backgroundColor: "{colors.dark.surface}"
    textColor: "{colors.dark.text-muted}"
  page:
    backgroundColor: "{colors.neutral}"
    textColor: "{colors.light.text}"
  page-dark:
    backgroundColor: "{colors.dark.canvas}"
    textColor: "{colors.dark.text}"
  link-accent:
    backgroundColor: "{colors.light.canvas}"
    textColor: "{colors.light.accent}"
  link-accent-dark:
    backgroundColor: "{colors.dark.canvas}"
    textColor: "{colors.dark.accent}"
  error-line:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.error}"
  error-line-dark:
    backgroundColor: "{colors.dark.surface}"
    textColor: "{colors.dark.error}"
  chip-selected:
    backgroundColor: "{colors.light.accent-surface}"
    textColor: "{colors.light.text}"
    rounded: "{rounded.full}"
  chip-selected-dark:
    backgroundColor: "{colors.dark.accent-surface}"
    textColor: "{colors.dark.text}"
  toast:
    backgroundColor: "{colors.light.text}"
    textColor: "{colors.light.canvas}"
    rounded: 10px
  toast-dark:
    backgroundColor: "{colors.dark.text}"
    textColor: "{colors.dark.canvas}"
  code-block:
    backgroundColor: "{colors.light.code-background}"
    textColor: "{colors.light.text}"
    typography: "{typography.code}"
    rounded: "{rounded.md}"
  code-block-dark:
    backgroundColor: "{colors.dark.code-background}"
    textColor: "{colors.dark.text}"
  search-hit:
    backgroundColor: "{colors.light.search-match}"
    textColor: "{colors.light.text}"
  search-hit-dark:
    backgroundColor: "{colors.dark.search-match}"
    textColor: "{colors.dark.text}"
  input-field:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.text}"
    rounded: "{rounded.md}"
  input-outline:
    backgroundColor: "{colors.light.input}"
    height: 1px
  input-field-dark:
    backgroundColor: "{colors.dark.surface}"
    textColor: "{colors.dark.text}"
  input-outline-dark:
    backgroundColor: "{colors.dark.input}"
    height: 1px
  divider:
    backgroundColor: "{colors.light.border}"
    height: 1px
  divider-dark:
    backgroundColor: "{colors.dark.border}"
    height: 1px
  diff-added:
    backgroundColor: "{colors.light.change-background}"
    textColor: "{colors.light.text}"
    typography: "{typography.code}"
  diff-added-dark:
    backgroundColor: "{colors.dark.change-background}"
    textColor: "{colors.dark.text}"
  context-setup:
    backgroundColor: "{colors.light.context-setup}"
    rounded: "{rounded.full}"
  context-setup-dark:
    backgroundColor: "{colors.dark.context-setup}"
  context-conversation:
    backgroundColor: "{colors.light.context-conversation}"
    rounded: "{rounded.full}"
  context-conversation-dark:
    backgroundColor: "{colors.dark.context-conversation}"
  context-notes:
    backgroundColor: "{colors.light.context-notes}"
    rounded: "{rounded.full}"
  context-notes-dark:
    backgroundColor: "{colors.dark.context-notes}"
---

# Erudition

These tokens are the built-in "Erudition" theme. Every other theme, built in or from the vault, gives the same roles: `erudition/themes.py` derives them from a canvas and an accent and keeps each pair the page draws at WCAG AA. The page reads only roles (`erudition/ui_static/style.css`), so a value here changes in `themes.py` first, then here. `DIRECTION.md` holds the reasons and where a change may wander.

## Overview

A working page beside a chat, read in glances between messages. It should feel calm and exact: neutral surfaces, one accent that marks what can be done, and colour that carries meaning only where it must (the context bar's parts, errors, search hits). Dense without crowding; nothing decorates.

## Colors

- **Canvas and surface:** the page sits on the canvas; cards are one step up (white in light, a lighter grey in dark).
- **Text and muted text:** text is near black or near white; muted text carries dates, counts and hints and still reads at 4.5:1 on every background it meets.
- **Accent (Indigo #4f5bd5):** the one colour that means "you can act": the main button, the chosen chip, links on hover, the focus ring, the story's dots and the growth line. The user can pick any accent; the theme's own is the default.
- **Context parts:** set-up (violet), conversation (blue) and vault notes (amber) stay the same hues in every theme, so the bar reads the same everywhere. Each is at least 3:1 on the surface.
- **Error:** red, for what failed. Never for decoration.

## Typography

The system font, at 15 px with 1.5 line height; notes read at 1.6. Titles are 22 px and semibold with slight negative tracking. Numbers are tabular so counts and times line up. Code and diffs use the system monospace at 13 px.

## Layout

One column of at most 800 px beside a thread; Home gets a second, 340 px column from 900 px. The page works from 400 px (the panel beside a thread) to a full window: padding narrows to 14 px below 600 px, the story's time column shrinks, and nothing scrolls sideways except wide tables and code.

## Elevation & Depth

Cards have a hairline border and a soft shadow in light; in dark the shadow is nearly invisible and the surface step does the work. Toasts float with a larger shadow. Nothing else is raised.

## Shapes

Controls are 8 px round, cards 12 px, chips, the search box and the context bar fully round. One radius per kind of thing.

## Motion & Micro-interaction

Quick (140 ms) for hover, press and focus; calm (220 ms) for folds, a new view fading in and toasts rising; the context bar fills over 600 ms the first time a view shows it. Presses scale to 0.97. A redraw never replays an animation. With reduced motion asked for, nothing moves at all.

## Components

- **Buttons:** primary is the accent with its foreground colour; the rest are surface with a border that darkens on hover. Text buttons are underlined words.
- **Chips:** the Appearance choices. The chosen one has the accent's border and a tinted surface.
- **Segmented control:** System / Light / Dark; the chosen part is filled with the accent.
- **Cards:** the waiting list, objectives, what fills the context, a note.
- **Context bar:** a rounded track with a 2 px gap between parts and a free part that is empty.
- **Story:** a line with dots; the newest dot is filled with the accent, the rest are rings.

## Do's and Don'ts

- Do use the accent for what can be done, and nothing else.
- Do take colours from roles only; a literal colour in the stylesheet is a bug.
- Don't animate on a redraw: only on a change the person made or a new view.
- Don't let a theme set CSS: themes set colours, so a theme file can't run or load anything.
- Do keep every pair at AA in both appearances; `themes.py` checks derived pairs and notes the ones a theme sets itself.
