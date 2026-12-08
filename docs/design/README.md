# Design records — index

This folder is the one place for netstead / corral planning: decisions, product requirements,
feature designs, implementation plans and scoping studies. It is internal (excluded from the
published sites by `exclude_docs` in the root `mkdocs.yml`) but lives in git, so every record is
reviewed in a PR like code.

**What lives where**

| Question | Source of truth |
|---|---|
| How is the software built *today*? | [`packages/corral/docs/architecture.md`](../../packages/corral/docs/architecture.md) |
| Why did we choose X over Y? | an **ADR** here |
| What should a feature do, and for whom? | a **PRD** or **Design** here |
| How do we build it, step by step? | a **Plan** here |
| Is X worth doing, and how big is it? | a **Scope** here |
| What exactly is left to do? | GitHub issues, linked from the record |
| What shipped in a release? | `packages/*/CHANGELOG.md` |

On conflict: architecture.md > accepted ADRs > PRDs / designs > plans > issue bodies > code comments.
When a decision changes, write a new ADR (or amend the old one's status), then update
architecture.md and this index in the same PR.

## Conventions

- **File name:** `YYYY-MM-DD-<slug>-<kind>.md`, e.g. `2026-10-01-geometry-encoding-adr.md`.
  Kinds: `adr`, `prd`, `design`, `plan`, `scope`. A few older records predate this rule; they
  keep their names because other records link to them.
- **Status line** right under the title:
  `Status: **<status>** (<PRs>) · Date: … · Owner: …`. Statuses:
  - `proposed` — open for review
  - `accepted` — agreed, not yet built
  - `implemented` — merged; cite the PRs
  - `superseded` — replaced; link the replacement
  - `abandoned` — not pursued
- **Mark, don't delete.** When a record is done or overtaken, update its status and add a short
  note at the top saying what changed. The reasoning is the value; don't rewrite history in the body.
- **Plans** close out by setting `implemented` in the PR that finishes them.
- Update the table below in the same PR as any status change.

## Records on `main`

### Decisions (ADRs)

| Record | Date | Status | Implemented in | Open follow-ups |
|---|---|---|---|---|
| [Engine strategy: DuckDB-only, stay on ibis](2026-10-01-engine-strategy-reevaluation.md) | 10-01 | implemented | #195, #198 | — |
| [Geometry encoding: WKB in memory, WKT CSV, GeoParquet](2026-10-01-geometry-encoding-adr.md) | 10-01 | implemented | #201, #202 | regenerate committed fixtures with GeoParquet `geo` metadata |
| [Foreign keys: report, don't enforce](2026-10-01-fk-constraints-adr.md) | 10-01 | accepted | — (records current behavior) | opt-in "trusted store" export with native constraints: backlog, no issue |
| [Workbench UI style](workbench-ui-style.md) | 11-19 | standing | #269 | add each new UI correction here |

### Product requirements and feature designs

| Record | Kind | Date | Status | Implemented in | Notes |
|---|---|---|---|---|---|
| [NL selection](2026-09-23-nl-selection-design.md) | design | 09-23 | implemented | #194 | extended by NL providers |
| [Network viewer (`netstead.viz`)](2026-09-30-network-viewer-prd.md) | PRD | 09-30 | accepted; P1–P2 implemented | #194 | P3 (diff) and P4 (multimodal / GTFS) roll up under the Workbench design |
| [Workbench (`netstead app`)](2026-10-02-netstead-workbench-design.md) | design | 10-02 | accepted; P0, P1a, P1b, P2, P3a, P3b implemented | #211, #212, #225, #226, #227 | P2 is validate + edit, core only (the P2 plan's "Deviations" section lists what changed in review); P3 is selection verification (P3a) and the NL assistant (P3b); next: P4 Python live session. Its change-log part is superseded by the plugins design: ProjectCards move to the cards plugin |
| [Workbench plugins](2026-10-05-workbench-plugins-design.md) | design | 10-05 | accepted; Parts 1 and 2 implemented | #222, #223 (recorded in #217) | entry-point plugin API (`netstead.workbench.plugins`); core owns the network nouns; the in-core `changes/` package is superseded |
| [NL providers (Anthropic / OpenAI / Gemini / Ollama)](2026-10-02-nl-providers-design.md) | design | 10-02 | implemented | #211 | `qwen3:4b` default not yet tested live |

### Implementation plans

| Plan | Parent | Status | Implemented in |
|---|---|---|---|
| [Viewer P1: core render path](2026-09-30-viz-p1-plan.md) | viewer PRD | implemented | #194 |
| [Viewer P2: inspect & style](2026-09-30-viz-p2-plan.md) | viewer PRD | implemented | #194 |
| [DuckDB-only engine consolidation](2026-10-01-engine-consolidation-plan.md) | engine ADR | implemented | #195 |
| [Workbench P0: foundations](2026-10-02-workbench-p0-plan.md) | Workbench design | implemented | #211 |
| [Workbench P1a: Open / Import wizard](2026-10-02-workbench-p1a-plan.md) | Workbench design | implemented | #211 |
| [Workbench P1b: inspect + settings](2026-10-05-workbench-p1b-plan.md) | Workbench design | implemented | #212 |
| [NL providers](2026-10-02-nl-providers-plan.md) | NL providers design | implemented | #211 |
| [Workbench plugins Part 1: Python plugin core](2026-10-05-workbench-plugins-p1-plan.md) | plugins design | implemented | #222 |
| [Workbench plugins Part 2: front-end slots](2026-10-08-workbench-plugins-p2-plan.md) | plugins design | implemented | #223 |
| [Project cards plugin (ProjectCard authoring)](2026-10-19-cards-plugin-plan.md) | cards scope | implemented (#228, #229, #237) | #228, #229, #237 |
| [Workbench P2: validate + edit (core only)](2026-10-07-workbench-p2-plan.md) | Workbench design | implemented | #225 |
| [Workbench P3: selection verification (P3a) + NL assistant (P3b)](2026-10-16-workbench-p3-plan.md) | Workbench design | implemented | #226, #227 |
| [Workbench beta feedback](2026-10-20-workbench-beta-feedback-plan.md) | Workbench design | implemented (PR pending) | (PR pending) |

### Scopes

| Scope | Date | Status | Implemented in | Open follow-ups |
|---|---|---|---|---|
| [Data-table exploration view](data-table-exploration-scope.md) | 09-30 | Phases 0–1 implemented | #194 | Phase 2+ (cross-linking, export) not scheduled |
| [Overture → GMNS pipeline](overture-to-gmns-pipeline-scope.md) | 09-30 | implemented | #196 | "Phase 2" attribute refinements listed in the scope |
| [Benchmarking suite](benchmarking-suite-scope.md) | 09-30 | implemented (DuckDB-only) | #197 | nightly perf regression job: [#100](https://github.com/e-lo/netstead/issues/100) |
| [Project cards plugin (ProjectCard authoring)](2026-10-07-cards-plugin-scope.md) | 10-07 | implemented (#228, #229, #237) | #228, #229, #237 | Host API (EditingError, rollback hook, edit id, lineage, readable, compact tools); edit-log writer; transit (P6); see the scope's "Follow-ups" |
| [Documentation assessment and refresh](2026-10-19-docs-assessment-scope.md) | 10-19 | implemented (refresh); recommendations open | — | screenshots, a Workbench quickstart, CLI and HTTP API reference pages, harness coverage of accordion blocks |

## In flight (not on `main` yet)

Records on a branch go here, then move to the tables above when they merge.

| Record | Kind | Date | Status | Notes |
|---|---|---|---|---|
| [First-run setup and tours](2026-12-08-first-run-onboarding-design.md) | design | 12-08 | accepted; Phase 1 implemented (PR pending) | setup wizard (AI, settings), IT and budget notes, click tour now; chat tour with the chat panel |
| [First-run setup and click tour, Phase 1](2026-12-08-first-run-onboarding-plan.md) | plan | 12-08 | implemented (PR pending) | 12 tasks |

| Record | Kind | Branch | Status | Notes |
|---|---|---|---|---|
| [Workbench layout, editing states and cards-from-changes](2026-10-26-workbench-layout-and-editing-design.md) | design | `design/workbench-layout-and-editing` | accepted | map-attached Layers & legend card, left rail, right detail panel, Staged edits, change log with selection, card dialog, checks before applying, git-repository card registries |
| [Chat-first Workbench](2026-11-20-chat-first-scope.md) | scope | `claude/netstead-chat-first-strategy-ead784` | proposed | chat as the primary left panel (Pillar-style), routing by complexity with a cost guard, learning verb lexicon, proactive findings, `pycode:netstead`, scenarios and MCP-on-session pulled forward; re-sequences the layout design's phases |

## Gaps to close

- **No product-level PRD.** #98 was closed in favour of this index plus architecture.md §1. If a
  roadmap to GA and past it is wanted, add it here as `YYYY-MM-DD-netstead-prd.md`.
- ~~**Workbench LAN exposure:** `netstead app --host 0.0.0.0` with an empty `io.allowed_roots` lets
  anyone on the network browse the home directory.~~ Closed: the CLI now refuses a non-loopback host
  until `io.allowed_roots` is set explicitly (#240). Still open: the Workbench has no
  authentication, so an exposed bind with explicit roots exposes those folders.
- **Quality-rule backlog** from pre-v1 issues: partially overlapping segments (#5) and unique
  natural-key combinations such as `link_id` + `time_day` (#7).
