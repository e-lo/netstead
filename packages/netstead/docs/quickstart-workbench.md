---
title: "Quickstart: the Workbench"
audience: users
kind: tutorial
summary: Open the bundled Leavenworth network in the browser Workbench — select, validate, fix, replay as Python, save a copy. Ten minutes, no code.
---


# Quickstart: the Workbench

Prefer code? → [Quickstart: Python](quickstart.md) does the same work from a Python session.

## What you'll build

![Sixty-second walkthrough: open, select, validate, fix, replay](assets/screenshots/workbench-walkthrough.gif){ .screenshot }
*The whole tutorial in a minute: open, select, validate, fix, replay.*

In ten minutes, with nothing but a browser, you will:

1. Open the bundled Leavenworth, WA network (339 links, 121 nodes) in the Workbench.
2. Pick a link on the map and see its row in the table, and the other way round.
3. Select a street by name, then resolve a selection the resolver found **ambiguous**.
4. Validate the network against the GMNS spec and the quality rules.
5. Fix a finding, see the edit tracked, and undo it.
6. See every step as a Python script you can run again.
7. Save the edited network as a copy, with the original untouched.

Everything runs on your machine. With `--provider stub` the selection box uses an offline pattern parser, so
nothing leaves your computer and you need no API key.

## Prerequisites

Python 3.11 or newer, and `netstead` with four extras: `[server]` is the Workbench itself, `[graph]` runs the
quality rules inside validation and the path search behind "between", `[nl]` adds the language-model
providers you can switch to later (the offline parser needs none of them), and `[osm]` powers Open → Place search
and building a network from OpenStreetMap. If anything below fails to
install or start, see [Install and troubleshoot](install.md).

## Steps

### 1. Install and open the network

Install with the tool you already use. `netstead` 1.0.0b2 is not on PyPI yet, so the beta installs from
GitHub, both packages in one command (`pip install` takes the same two arguments). The quotes matter on
macOS (zsh): see [Install and troubleshoot](install.md#zsh-quote-the-brackets).

```bash
uv init --bare
uv add \
  "dbcorral @ git+https://github.com/e-lo/netstead.git@main#subdirectory=packages/corral" \
  "netstead[server,graph,nl,osm] @ git+https://github.com/e-lo/netstead.git@main#subdirectory=packages/netstead"
```

`uv init --bare` makes a new folder a uv project, which `uv add` needs; skip it when you add netstead to a project you already have.

(Once the PyPI release is out: `uv add 'netstead[server,graph,nl,osm]'`.)

The Leavenworth fixture ships inside the `netstead` wheel, so there is nothing to download. Ask Python where
it landed and keep the path in a shell variable:

```bash
LV=$(uv run python -c "from netstead.fixtures import leavenworth; print(leavenworth.csv_dir())")
echo "$LV"
```

Start the Workbench on that folder. `--provider stub` picks the offline parser so the tutorial works without
a network connection or a key.

```bash
uv run netstead app "$LV" --provider stub
```

Open <http://127.0.0.1:8850> in your browser.

The first time the Workbench starts on this computer, a **Set up netstead** dialog opens over it (Welcome, AI,
Settings, Tour). This tutorial needs none of it: press the skip icon (**Skip setup: keep working without it**), or
step through it and answer **Not now** on the AI step. You can come back to it from the Help menu (the life-buoy
icon): **Run setup again**, or **Take the click tour** for a three-minute guided tour on a copy of this network.

![The Set up netstead dialog on its Welcome step](assets/screenshots/workbench-00-setup.png){ .screenshot }
*The first-run **Set up netstead** dialog: Welcome, AI, Settings and Tour. Skip it for this tutorial.*

(You can also start `uv run netstead app` with nothing open and pick **Leavenworth, WA** from **Included examples**
in the Open / Import wizard (**Open → Browse / import…**); the path above is only needed to pass the fixture on the
command line. **Included examples** also lists RDU I-40, NC and **Market Street, San Francisco**, a small Overture-derived
network with GERS ids (`overture_segment_id`, `overture_connector_id`) for trying the Find tab's Overture GERS id system.)

You should see the **Netstead Workbench** header with the network picker showing `leavenworth`, the count
**339 links · 121 nodes**, the **Map / Split / Table** view buttons, and the map below. If the map opens zoomed
out, press the map's **Zoom to full network** button (the second of the small buttons on the map) and the
downtown Leavenworth grid fills the view. The rail of icons on the left opens the panes — **Find**,
**Changes**, **Validate** and **Assistant**, plus **Cards** when the project-cards plugin is installed — in a
drawer beside it (click an icon again to close it); the selection box with **Select** and **Ask AI** lives in the
**Find** pane, not the header. What the map draws (links, nodes, the selection, color by, width by, a filter, the
legend) is in the **Layers and legend** card in the map's top-left corner, and a record's fields open in the
**Details** panel on the right.

![The Workbench with the Leavenworth network open](assets/screenshots/workbench-01-open.png){ .screenshot }
*The Workbench with the Leavenworth network open: header, network picker, counts, and the map.*

### 2. Link the map and the table

Press **Split** in the header. The map stays on top and the `link` table opens below it (drag the bar between
them to resize), with a rail beside the table listing every table in the network and its row count.

Click a link on the map. The **Details** panel opens on the right and shows that link's record (its
`facility_type`, `free_speed`, `lanes`, and so on), and the table outlines its row and scrolls to it, on
whichever page it sits. Now click a different row in the table: it becomes the focused record and the map flies
to it.

Clicking never changes the selection; focus is just a view. That matters in step 3, where the selection is the
thing the Workbench records.

![Split view: a link picked on the map, its row focused in the table](assets/screenshots/workbench-02-split.png){ .screenshot }
*Split view: a link picked on the map, its row focused in the table, its record in Details.*

### 3. Select a street by name

Open the **Find** tab in the side panel. With the offline pattern parser it shows a small form: leave **Find** on
**Street**, start typing `Ski Hill Drive` in **Street** (the open network's street names are suggested), and press
**Select** (or Enter). The sentence it sends, `Ski Hill Drive`, shows under the form. (With a language model chosen
with the robot icon in the header, the Find tab has a free-text box instead.)

Twenty links light up in the selection color, and the **Find** tab shows the status `resolved`, the phrase you
typed, a diagnostic line `facility ['Ski Hill Drive']: 20 link(s)`, and the **Fragment**: the GMNS selection
fragment as JSON (as a **Segment**, the street name plus its from and to nodes; switch to **Link list** for the
twenty `link_id`s, and use the copy button to take it elsewhere). In the table bar, **Show → Selection** lists just those rows.
The strip at the bottom of the window now reads `app.do(Select(utterance='Ski Hill Drive'))`: the same
selection as Python, which step 7 comes back to.

![Ski Hill Drive selected from the Find pane](assets/screenshots/workbench-03-select.png){ .screenshot }
*Ski Hill Drive selected: 20 links on the map, the status and fragment in the Find tab.*

### 4. Resolve an ambiguous selection

Set **Find** to **Street between two cross streets**, then choose **Street** `Cherry Street`, **From cross street**
`Prospect Street` and **To cross street** `West Center Street` (once the street is chosen, the cross streets offered
are the ones that meet it), and press **Select**. The sentence under the form reads
`Cherry Street between Prospect Street and West Center Street`.

This time the status is **ambiguous** and the Find tab's badge shows `?`. Under **Anchors**, the `from`
anchor resolved cleanly (`Prospect Street → node 53 · intersection`), but the `to` anchor has more than one
intersection that could be "West Center Street": the resolver picked the nearest, node 60, and lists the other
candidate, node 61, after **Or:**. The candidates are drawn as rings on the map (the **Anchor candidates**
overlay), and the diagnostics say why: `multiple intersection candidates; picked nearest (see candidates)`.

Pin the anchor to settle it. Click `node 61` to choose the other intersection, or press **Pin node 60** to keep
the resolver's choice. The selection is resolved again: the status becomes `resolved`, the rings disappear, and
three links of Cherry Street are selected between the two pinned intersections. **Unpin** returns to the
resolver's choice. The strip shows `app.do(PinAnchor(role='to', node_id=60))`, so the pin is part of the
recorded selection, not a one-off click.

![An ambiguous selection: candidate nodes for the anchor, as rings on the map](assets/screenshots/workbench-04-ambiguous.png){ .screenshot }
*An ambiguous selection: the `to` anchor's candidate nodes drawn as rings, with Pin buttons in the Find tab.*

### 5. Validate the network

Open the **Validate** pane from the rail and press the run icon (**Run validation**). It runs as a background job (the
jobs count in the header ticks while it works) and takes a few seconds on Leavenworth.

When it finishes the status line reads `Validated v0: 271 warnings, 16 info`. That is two reports in one
list. The spec checks find **0 errors, 0 warnings and 16 info**: the 16 info findings are
`structural.missing_optional_resource`, one per optional GMNS table that is absent. The quality rules add
**271 warnings** of `quality.high_speed_residential`: residential links whose `free_speed` of 40 is above the
default 35 mph threshold. The **Severity**, **Table** and **Type** filters show the same counts, for example
`quality.high_speed_residential (271)`.

The list has one collapsible row per finding type, most severe first:
`quality.high_speed_residential · warning · 271` with its fix hint under it, then
`structural.missing_optional_resource · info · 16` naming the absent tables. Expand a row to load its findings.
Every located finding is also a dot on the map. Click one in the list: the map flies to its link (or use the
**Zoom to** icon on the finding), Details shows the record, and the table scrolls to its row and marks it. The
missing-table findings have no place on the map, so they have no **Zoom to**.

![The Validate panel after Run validation](assets/screenshots/workbench-05-issues.png){ .screenshot }
*The Validate panel after Run validation: 271 warnings and 16 info, each located issue a dot on the map.*

### 6. Fix a finding

Expand the `quality.high_speed_residential` row, pick any finding and press its **Fix** button. The fix editor opens at the top
of the Validate panel on that link and that column (`link 1 · free_speed`, for the first one), with the current
value `40` filled in and the issue text as the edit's note. Replace the note with your own reason if you like
(`Residential street: posted 35 mph`); it is kept with the edit.

Change `free_speed` to `35` and press **Apply**. One edit is sent with only the value you changed. Three things
update at once:

- The **Changes** pane lists the edit (`#1 link 1: free_speed = 35.0 (Residential street: posted 35 mph)`,
  `1 link · Staged`), the status reads `1 staged`, the network picker reads `leavenworth • 1 staged`, the header's
  Save icon and the Changes rail icon show `1`, and the undo icon is enabled. In Details and in the table the
  `free_speed` value has a yellow outline: it is **staged**, applied in this session but not saved. The network's
  version moved from `v0` to `v1`; nothing on disk changed. The header's validity light turns amber-outlined
  (`Validated v0; the network changed since: re-run validation`).
- The rows you touched are re-checked straight away: a value the spec disagrees with would appear under **Edit
  warnings** at the bottom of the Changes pane, with its own **Fix** button. This one is fine, so the count stays
  at 0. The stored validation is now stale, and the Validate pane's run icon becomes **Re-run validation**; the
  list stays so you can work down it.
- The strip shows the edit as Python:
  `app.do(EditCells(ids=[1], values={'free_speed': 35}, note='Residential street: posted 35 mph'))`.

Press the undo icon and the value goes back to 40, recorded as `app.do(UndoEdit())`. A redo icon beside it
becomes active and would reapply the edit (`app.do(RedoEdit())`); instead, edit it in Details this time: with
link 1 focused, double-click its `free_speed` field in the Details panel (or press Enter on it, or click its pencil),
type `35` and press Enter (or Cmd/Ctrl+Enter; Escape would cancel), so there is an edit to save in step 8. Details
is where you edit a record: its **Edit all fields…** icon opens the full form, empty fields included.

![Fix on a finding: the editor opens on link 1's free_speed with the finding as the note](assets/screenshots/workbench-06-fix.png){ .screenshot }
*Fix on a finding: the editor opens on the finding's record and column, prefilled, with the finding as the edit's note.*

![The Changes pane after Apply: one staged edit, with undo and redo](assets/screenshots/workbench-06b-changes.png){ .screenshot }
*After **Apply**: the Changes pane lists the staged edit, the header's network picker reads `1 staged`, and the validity light turns amber until you re-run validation.*

### 7. Replay the session as Python

The strip at the bottom always shows the last action as Python, with its sequence number (`#8`); **Copy**
copies that one line. Press the code icon at the right of the strip (tooltip "Session as Python") to see the whole
session as a script: the imports, then `app = Session()`, then one `app.do(...)` line per action you took,
from `OpenNetwork(source=…)` through the selects, the pin, the validation, the edit, the undo and the edit
again. **Copy all** puts it on the clipboard.

Run that script with `uv run python` and it repeats your session without the browser. Everything in the
Workbench is a typed action, so there is no "export" step to remember.

![Session as Python: the whole session as a replayable script](assets/screenshots/workbench-07-python.png){ .screenshot }
*Session as Python: the whole session as a replayable script.*

### 8. Save a copy

Press the **Save** icon in the header (tooltip "Save a copy… (1 staged change)") to open the **Save a copy**
dialog. Name it (`leavenworth-fixed`) and pick the format **Parquet folder**. Under **Folder**, the dialog's file
browser lists your home folder: move to a folder inside it and press **Use this folder** (or **Use** beside a
folder), then **Save**.

The save runs as a job. When it finishes, a toast reads `Saved a copy to <folder>/leavenworth-fixed (1 edit).`
and names the tables that differ from the source (`link`). In the Changes pane the edit now reads `Saved`, the
staged count clears and the yellow outline goes. The folder you opened in step 1 is untouched: the Workbench never writes to the
network it opened, and never overwrites an existing copy. A folder outside your home directory is refused
(`… is outside the allowed folders`), which `io.allowed_roots` can widen: see
[Which folders the app can read and write](cookbook/workbench.md#which-folders-the-app-can-read-and-write).

![Save a copy: the edited network written to a new folder](assets/screenshots/workbench-08-save.png){ .screenshot }
*Save a copy: the edited network written to a new folder; the original stays as it was.*

The Changes pane can do the same for only some of your changes: tick them, and the bar above the list offers
**Undo selected**, **Save a copy** and **Make a card**. Make a card turns the ticked changes into a
[ProjectCard](cookbook/workbench-project-cards.md); it needs the project-cards plugin, and is disabled without it.

![Make a card: the ticked change, the card's fields, the check and where to write it](assets/screenshots/workbench-09-make-card.png){ .screenshot }
*Make a card from the Changes pane: the ticked change becomes a `roadway_property_change`, checked before it is written.*

Stop the server with Ctrl+C in the terminal when you are done.

## Next steps

* [Visual tour](visual-tour.md) — the same eight steps, with more on what you are looking at and why it matters.
* [Explore networks in the Netstead Workbench](cookbook/workbench.md) — every panel and command: open or build
  a network, highlights and related records, filters and styling, the assistant, settings, language models.
* [Quickstart: Python](quickstart.md) — load, validate, quality-check and scope the same fixture from Python.
* [Validate a network](cookbook/validate-network.md) and [Triage and fix findings](cookbook/fix-findings.md) —
  the validation and quality passes in depth, from the CLI and Python.
* [Install and troubleshoot](install.md) — extras, `netstead doctor`, and the common first-run errors.
