---
title: Status and roadmap
audience: users
kind: concept
summary: What netstead ships today (v1.0 beta), what is being built next, and what is designed but not started.
---

# Status and roadmap

## What it is

A one-page answer to "can I rely on this yet, and what is coming?". It summarizes the design
records that steer the project; those records live in the repository under
[`docs/design/`](https://github.com/e-lo/netstead/tree/main/docs/design) and are reviewed like
code, so this page follows them rather than the other way round.

## Why we have it

netstead is in public beta (`1.0.0b2`), installed from GitHub: neither `netstead` nor `dbcorral` is on PyPI yet.
The library surface (read, validate, scope, edit) is stable enough to build on; the Workbench grows by phases,
and each phase lands as one pull request. Knowing which phase is on `main` tells you which cookbook pages apply
to the version you installed.

## Mental model

Three layers, maturing at different speeds:

| Layer | Status | Where documented |
|---|---|---|
| **Library** (`netstead.Network`, validation, quality rules, scope, edit with rollback, GeoParquet I/O) | beta, API frozen for v1.0 | [Quickstart](quickstart.md), [Cookbook](cookbook/index.md), [API](reference/api.md) |
| **Builders and surfaces** (OSM and Overture builds, natural-language selection, CLI `--json`, HTTP server, MCP server) | beta | [Build a network](cookbook/build-from-osm.md), [Self-host](cookbook/serve-http.md), [MCP](cookbook/serve-mcp.md) |
| **Workbench** (`netstead app`) and its plugin API | beta; phased; the plugin API is provisional until v1.0 | [Explore in the Workbench](cookbook/workbench.md), [Write a plugin](cookbook/workbench-plugins.md) |

## Shipped

Everything below is on `main` and in the current beta.

- **Library.** DuckDB is the single compute engine (via ibis); pandas, polars and Arrow are
  in/out formats. Geometry is WKB in memory, WKT in CSV and GeoParquet on disk.
- **Builders.** `netstead build` from OpenStreetMap (place, bbox, point and buffer, or a local
  `.osm` file) and from Overture Maps.
- **Natural-language selection.** `netstead select` and the Workbench resolve a phrase such as
  "I-90 EB between Exit 85 and Exit 87" to links. Grammar first: an offline grammar and a street-name index read
  the common phrasings with no model at all; a model (Anthropic, OpenAI, Gemini or a local Ollama model; Claude
  Haiku 5.5 is the Anthropic default) handles the rest. Keys are write-only; nothing leaves the machine unless you
  choose a cloud provider, and `llm.allow_remote = false` turns cloud providers off entirely.
- **Workbench phases P0 to P3.** Open or import a network (local, URL, OSM, Overture) with
  estimate and approval; linked map and tables with foreign-key navigation; layered settings;
  validation grouped by finding type; selection verification with pinned anchors, saved selections and export;
  style, filter and navigate actions; the natural-language assistant with approved drafts. Every action is
  recorded and replayable as Python.
- **Workbench layout and editing, Phases 1 to 3.** A left rail of panes (Find, Changes, Validate, Assistant and
  plugin panes) with Details on the right as the record editor, a Layers and legend card on the map, and
  tooltips throughout. Edits are **staged** (applied in the session, outlined, undoable) until a saved copy or a
  card holds them; the Changes pane lists them with their state, and changes ticked there can be undone, saved or
  made into a ProjectCard.
- **First-run setup.** On first start the Workbench (or `netstead setup` in a terminal) checks which local model
  this machine can run, helps get Ollama or a cloud key working (with notes to forward to IT or a budget holder),
  asks a few settings, and offers a click tour on a copy of the sample network.
- **Plugins.** Python entry-point plugins with a versioned `Host` API (currently 1.11) and
  browser slots for workspaces, panels, commands, map layers and Details views.
- **Project cards plugin.** Lives in the repository at `plugins/project-cards` and authors
  [ProjectCards](https://github.com/network-wrangler/projectcard) from Workbench edits: the change
  model, draft cards written as YAML or JSON in Wrangler names, import of card files and of the
  offline edit log, the `project_cards.*` Actions (add a change, undo, commit, import, preview), a
  catalog of cards checked against the open network and applied with a session summary, the
  Cards pane, and **Make a card** from the Changes pane. See
  [Author ProjectCards in the Workbench](cookbook/workbench-project-cards.md).
- **AI surface.** `--json` on every data command, `llms.txt`, an MCP server with seven tools,
  and Claude Code skills in the repository.
- **Server container image.** `packages/netstead/Dockerfile` builds the HTTP server image with Podman or Docker;
  no prebuilt image is published. See [Self-host the HTTP server](cookbook/serve-http.md).

## Being built next

In order. None of these has a date, and none is on `main` yet, so no cookbook page describes them.

1. **Alpha release.** The first PyPI publish and release tags under the `netstead` / `dbcorral` names, after the
   remaining quality, engine and documentation debt is cleared.
2. **Chat-first Workbench.** Chat becomes the main way to work: the model translates, deterministic code does the
   work, and the Workbench raises likely problems itself. In the order the design schedules it:
    1. **Utterance eval** — done: `scripts/eval_nl_assistant.py` scores plans by complexity level, offline or
       against a model, and sets the routing defaults below.
    2. **Intent schema and verb lexicon** — a YAML lexicon of editing verbs ("widen", "road diet") that reads
       value forms such as "from 2 to 3 lanes" without asking, and learns from clarifying questions.
    3. **Chat as the primary left panel** — the rail stays and swaps the panel's content; Find merges into chat;
       staged changes show as receipts in the transcript.
    4. **Proactive findings** — validation on load and after each change, with rule suggestions (`suggest()`)
       arriving as staged, undoable changes, and a plausibility rule pack.
    5. **Model routing by complexity, with a cost guard** — per-level model lists picked by what is available,
       and any request estimated above a set amount (default $1, `assistant.cost_guard_usd`) held for approval.
    6. **Fix and Project** — telling a data fix from a project change, with a fix log re-applied on rebuild.
    7. **Minimal scenarios and MCP on the live session** — `Scenario(base, cards)` in Wrangler-compatible YAML, and
       the Workbench's Actions served over MCP so an MCP client can drive the open session.
    8. **Pycode** — changes that don't fit a declarative change type, written against a netstead editing API and
       tagged `pycode:netstead`.

## Designed, not scheduled

Moved back behind the chat-first work:

- Card registries (read and contribute; layout design Phase 5).
- The Workbench P4 Python console. MCP on the live session covers most of driving the app from outside.
- Compare (`diff_networks(a, b)` and a Compare workspace), until scenarios exist; then it is mostly "base vs.
  scenario".
- Transit (P6): a GTFS component beside the roadway network.

Also designed or requested, with no slot yet:

- Cross-linking and export in the data-table view (phase 2 of that scope).
- A nightly performance-regression job for the benchmark suite.
- Interactive geometry editing in the Workbench map (reshaping a link's path, moving a node).
- A global filter expression box in the table view, compiled to the same predicate the per-column
  filter popovers use.
- A GeoLibre plugin that mirrors the Workbench selection; see
  [The Workbench and other tools](workbench-and-other-tools.md).

## How it relates to ...

- The per-release detail is in the [changelog](changelog.md).
- Beta feedback goes through the
  [beta program](https://github.com/e-lo/netstead/blob/main/BETA.md).
- Breaking changes from v0.3 are in the [migration guide](migration/v0.3-to-v1.0.md).

## See also

- [Explore networks in the Netstead Workbench](cookbook/workbench.md)
- [The Workbench and other tools](workbench-and-other-tools.md)
- [What is GMNS?](what-is-gmns.md)
