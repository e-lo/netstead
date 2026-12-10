# First-run setup and tours

Status: **accepted; Phase 1 implemented (PR pending)** · Date: 2026-12-08 · Owner: Elizabeth Sall

Related: [NL providers](2026-10-02-nl-providers-design.md) (keys, catalog, Ollama pulls) ·
[Chat-first scope](2026-11-20-chat-first-scope.md) (routing levels, cost guard, chat panel) ·
[Layout and editing](2026-10-26-workbench-layout-and-editing-design.md) · [UI style](workbench-ui-style.md)

## Intent

A modeler at an agency installs netstead and runs `netstead app`. Today nothing tells them whether the AI parts
work, what to set, or how the Workbench is used. They find out later, one error at a time.

This design adds three things:

1. **Setup:** on first launch, the Workbench walks them through getting a language model working (Ollama, an
   API key, or neither yet) and asks the few settings that matter.
2. **Click tour:** an optional guided tour of the Workbench by clicking, on the bundled Leavenworth network.
3. **Chat tour:** an optional guided tour of the chat panel, once the chat-first panel exists.

**Who it is for.** Agency modelers who launch the Workbench and then work in the browser. Their usual obstacles
are that **they can't install Ollama themselves** (IT manages the laptop) and **an API key has to be paid for**
(someone has to approve the spend). Typical hardware: 16 GB RAM, no GPU, sometimes a shared or remote desktop.

## Goals

- A new user can do useful work in the first five minutes **with no model and no key**.
- Setup recommends the AI option that fits this machine and what the user is allowed to do, and says why.
- When the obstacle is IT or budget, setup hands the user a ready-to-forward note, then waits and picks up again
  when the thing it was waiting on appears.
- The two tours teach by doing, on a sample network, and never touch the user's own data.
- Everything can be skipped, closed, resumed later and restarted from Help.

## Non-goals

- Installing Ollama or any other software. Setup links and explains; it never runs an installer.
- New provider kinds. Azure OpenAI and Bedrock remain out of scope (NL providers design); an agency gateway that
  speaks the OpenAI-compatible API works through the existing `base_url` override.
- A settings editor. Setup asks four things; the rest stays in Settings.
- Analytics on how users move through setup.

## Anti-goals (a failure even if it works)

- A user who can't install anything gets stuck, or feels the product is broken.
- Any data or key leaves the machine before the user chose a provider.
- The tour edits, saves or validates the user's own network.
- Walls of text. Each step is one line plus an ⓘ tooltip, per the [UI style](workbench-ui-style.md).
- The tour breaks quietly when the layout changes.

## Constraints

- **Keys:** env var, then OS keyring, never a file (NL providers design). With no keyring (remote desktops,
  containers), setup can only say which env var to set and offer the text to send to IT.
- **Exposed bind:** when the server listens beyond loopback, key writes are off. Setup skips key entry and says
  to use `netstead llm set-key` or env vars on the server.
- **Container image (Docker and Podman):** Ollama runs on the host. Setup sets `llm.ollama.base_url` to the host
  address instead of offering an install.
- **Model pulls are several GB:** the size is shown and the user agrees before any pull.
- **The chat panel ships after the alpha** (chat-first scope, re-sequencing). The chat tour waits for it.
- **The bundled Leavenworth network** (339 links, OSM-derived) is the sample for both tours.

## Approaches

Setup had one sensible shape: a modal wizard on first launch in the Workbench, plus a thin `netstead setup` CLI
for people who launch from scripts. A CLI-first setup was dropped because the users work in the browser.

For the tour, three were considered:

| | What | Trade-off |
|---|---|---|
| **A. Spotlight overlay** | Dim the page, highlight one control, a bubble explains it | Familiar, cheap; teaches where things are more than how; fragile to layout changes |
| B. Checklist | A card of steps that tick off when done | Teaches by doing; less hand-holding |
| **C. Chat-led** | Scripted chat messages (no model) say what to type, with "Do it for me" buttons and spotlights | Teaches chat-first use; needs the chat panel |

**Picked: A and C, as two separate tours.** A introduces the Workbench by clicking and exploring; C introduces the
chat interface. C reuses A's spotlight piece. B's idea of advancing on real actions is folded into both: a step
that asks the user to do something finishes when they do it.

## Design

### 1. When setup appears

Setup state lives in `onboarding.json` in the directory of `user_config_path()` (beside `config.toml`, so
`NETSTEAD_CONFIG_DIR` relocates it too; not a setting, so it stays out of `config.toml` and out of `SetSetting`
history). The browser writes it through `PUT /api/setup/state`, under the same loopback guard as the other
`/api/llm` writes:

```json
{"version": 1, "setup": "done | skipped | waiting", "waiting_on": "ollama | key | null",
 "tours": {"click": "done | skipped | step:<n> | null", "chat": "…"}}
```

- **First launch** = no `onboarding.json`. The Workbench opens the setup wizard over the start screen.
- **`waiting`:** the header's model-status robot shows the waiting state in its tooltip ("Waiting on IT to install
  Ollama") and clicking it resumes setup at the AI step. Each launch re-checks; when the awaited thing is found,
  a one-line toast offers to finish setup.
- **Help menu:** today `#help-link` is a plain link to the docs. It becomes a `life-buoy` icon button that opens a
  small menu: Documentation, Run setup again, Take the click tour, Take the chat tour. *(My call.)*
- **Exposed bind:** the browser wizard is not shown; a one-line notice points to `netstead setup` on the server.
- **State can't be written** (read-only home): the wizard says so once and treats the session as `skipped`, so it
  doesn't reopen on every launch of that session.
- State is per OS user, which is per person on a shared or remote desktop.

### 2. The machine check

`GET /api/setup/probe` returns, with no network call except to `localhost`:

| Field | How |
|---|---|
| `os`, `arch` | `platform` |
| `ram_gb`, `gpu` | no new dependency: `os.sysconf` (Linux), `sysctl hw.memsize` (macOS), `GlobalMemoryStatusEx` via `ctypes` (Windows); Apple Silicon counts unified memory; NVIDIA via `nvidia-smi` if on PATH; unknown is allowed and gives the smallest recommendation |
| `disk_free_gb` | free space where Ollama stores models (`OLLAMA_MODELS`, else its default) |
| `ollama.installed` | binary on PATH or in the platform's standard install location |
| `ollama.running`, `ollama.models` | existing `list_models()` on the configured `base_url` |
| `keyring` | `corral.io.credentials.system_keyring()` |
| `container` | `/run/.containerenv` (Podman) or `/.dockerenv` |
| `exposed` | the server's bind is not loopback |
| `providers` | the existing `/api/llm/providers` rows |

"Installed but not running" and "not installed" are separate states with different next steps. The launch-time
re-check in the `waiting` state is the same probe: local calls only, with the existing short timeout on
`localhost:11434`.

### 3. The setup wizard

A modal with a step rail on the left (Welcome · AI · Settings · Tour). Every step has Back, Skip and Close; Close
saves where they were.

**Welcome.** One line: "netstead works now. Adding a model lets it understand looser requests." Below it, what each
option unlocks, as three short rows:

| | Unlocks |
|---|---|
| No model | Typed commands ("set lanes to 2 on Pine St from Central to Price"), clicking, validation, cards |
| Local model (Ollama) | Looser single-change requests; nothing leaves this machine |
| Cloud model (API key) | Multi-step requests and code; requests go to the provider and cost money |

(Before the chat panel ships, the "unlocks" rows describe the current NL selection and assistant features.)

**AI.** Runs the probe, then shows one recommendation and the alternatives:

1. **Recommendation from RAM and GPU** (starting table; the builder confirms it with the NL eval harness):

   | Machine | Local recommendation |
   |---|---|
   | under 12 GB | no local model; cloud or typed commands |
   | 12–24 GB, no GPU | `qwen3:4b` for single changes |
   | 24–48 GB, or a GPU with 12 GB+ | `qwen3:14b` |
   | 48 GB+, or a GPU with 24 GB+ | `qwen3:14b` for single changes, `qwen3:32b` for multi-step |

   Model ids and sizes come from `models.toml`, never hard-coded in the wizard. The catalog has `qwen3:4b` and
   `qwen3:8b` today; Phase 1 adds `qwen3:14b` and `qwen3:32b` (sizes and tool/thinking flags checked against the
   Ollama library, as the existing entries were). The table ships as written; the eval run that tunes it should
   happen before the release but doesn't block building. *(My call.)*

2. **Ollama paths:**
   - *Running:* list installed models; offer to pull the recommended one (size shown, consent, existing pull job
     with progress).
   - *Installed, not running:* "Start Ollama" instruction for this OS, and a Check again button.
   - *Not installed:* the download link for this OS, **"I can install it"** (Check again) or **"IT installs software
     here"** (the IT note, below; state becomes `waiting_on: ollama`).
   - *Container:* no install path; set `llm.ollama.base_url` to `http://host.containers.internal:11434` (Podman) or
     `http://host.docker.internal:11434` (Docker), then Check again. If that name doesn't resolve (older Podman,
     some networks), the step shows the `base_url` field to edit and the `--add-host` / `--network` flags to use.

3. **API key paths:** pick a provider from the catalog; then
   - **"I have a key"**: the existing write-only key entry and Test connection. With no keyring, show the env var
     to set instead. With an exposed bind, show the CLI command instead.
   - **"I need to ask for one"**: the budget note (below); state becomes `waiting_on: key`.
   - **"My agency provides one"**: an OpenAI-compatible gateway, registered as the `openai` provider with
     `llm.openai.base_url` set to the gateway. The key slot is bound to that origin (NL providers design), so a key
     entered for the gateway is never sent to api.openai.com and vice versa.

4. **"Not now":** fine; setup records no model and the user keeps working with typed commands.

5. **What setup writes:** `select.provider` / `select.model` today; once the chat panel ships, the
   `assistant.routing` lists (chat-first scope §2), ordered local first where the user chose a local model.

**The IT note and the budget note.** Generated from templates (no model), shown in a read-only box with Copy and
Save as `.txt`. Filled with this machine's details. Contents:

- *IT note (Ollama):* what Ollama is and its license; download link for this OS; disk needed for the recommended
  model; it listens on `localhost:11434` only; no data leaves the machine; how to uninstall.
- *Budget note (API key):* which provider and model; a monthly estimate from catalog prices × a stated typical use
  (requests per working day × typical tokens, both shown so the reader can adjust); the per-request cost guard
  and the monthly cap from the Settings step; what is sent (the request text, street names, schema; never the full
  network unless the user turns on project notes) and what is not.

The budget estimate needs prices as data in `models.toml` (today they are comments). The chat-first cost guard
needs the same fields, so Phase 1 defines them for both: `price_in_per_mtok` and `price_out_per_mtok` (USD per
million tokens) on each remote model, plus a `prices_checked` date on the provider. A model without prices gets
"no estimate" in the note (and, later, always asks in the cost guard).

**Settings.** Four questions, each mapped to a setting and saved at user scope:

| Question | Setting |
|---|---|
| What may leave this machine? *Nothing* / *Requests to my chosen cloud provider* / *…and project notes* | new `llm.allow_remote` (bool); existing `llm.quality.project_context` |
| Spending limit per request, and per month | the chat-first cost guard amount (default $1); a new monthly cap in dollars |
| Where your networks are, and the format to save in | `io.allowed_roots` (the Workbench shows them; `netstead setup` changes them, since the action API refuses that key); `io.default_format` (CSV for other tools, Parquet for size) |
| GMNS spec version | `io.spec_version` |

**`llm.allow_remote` is enforced, not only a filter** *(my call)*: the registry refuses to build a remote provider
when it is false (an `ActionError` that names the setting), so no request can leave the machine through any path;
the picker and routing lists also hide remote providers. A test asserts no HTTP call to a non-local origin with it
off. Defaults: setup writes `false` when the user picked "Not now" or a local model. The code default is `true`, so
an existing user whose config already selects a remote provider keeps working unchanged.

**Spending questions in Phase 1** *(my call)*: asked only when the user set up a cloud provider. Phase 1 adds
`assistant.cost_guard_usd` (default 1.0) and `assistant.monthly_cap_usd` (default unset) and uses them in the
budget note; the monthly cap is advisory (a running total in the model's tooltip). The chat-first cost guard
enforces `cost_guard_usd` when it lands.

Engine `threads` and `memory_limit` are not asked: left unset, DuckDB picks from the machine.

**Tour.** "Take a tour: Explore by clicking (about 3 min) · Try chat (about 3 min) · Later". Before the chat panel
ships, only the click tour is offered.

### 4. The click tour (A)

Runs on Leavenworth and never touches the user's network, history, staged changes or cards. The server holds one
`Session` today, so *(my call)*:

- **Nothing open** (the usual case on first launch): the tour loads a copy of Leavenworth into the session, with a
  temporary cards folder. Ending the tour closes it and returns to the start screen.
- **A network is open** (tour started from Help): the tour opens in a new browser tab served by a second, tour-only
  Workbench process on a free port (`netstead app --tour`), with its own temporary working folder. The user's tab is
  untouched; closing the tour tab stops that process.

Both paths use a copy of the fixture in a temp folder, so the packaged files are never written.

**Pieces:**

- `static/js/tourmodel.js`: DOM-free, node-tested (as `tipmodel.js` is). Holds the step list and the state machine:
  current step, what finishes it, resume and skip.
- `static/js/tour.js`: the spotlight. A dimmed overlay with a cut-out around the target, a bubble in the tooltip
  layer's style, focus moved to the bubble, Escape to leave, `prefers-reduced-motion` respected. C reuses it.
- **Targets by `data-tour` attributes**, never by CSS class or layout position. A test asserts every step's target
  exists in `index.html` (or in the named plugin slot), so a layout change that drops one fails CI.

**Steps are data:** `{id, target, text, finish: "next" | <hub event>}`. Orientation steps finish on Next; doing
steps finish on the real hub event and also offer a Show me button that performs the action.

Proposed steps (the builder adjusts names to what the Workbench's events are):

1. The map and the left rail. *(Next)*
2. Layers & legend card: color links by lanes. *(finishes on the color-by change)*
3. Click a link on Front Street. Details opens on the right. *(selection event)*
4. Double-click `lanes` in Details and set it to 2. It turns **Staged**. *(staged-edit event)*
5. The Changes pane lists it. *(Next)*
6. Run validation. *(validation finished)*
7. Make a card from the change, or discard it. *(card made or change discarded)*
8. Where to go next: Help, Settings, and "Set up a model" if none is set up. *(Done)*

### 5. The chat tour (C), with the chat panel

Same `tour.js`, same Leavenworth session. The chat panel shows scripted messages (no model call); each says what
to type, has a **Do it for me** button that sends it, and spotlights the control when one matters. Steps finish on
the real event.

1. Select by name: "select Front St from 8th to 9th". The grammar level reads it; the map zooms to it.
2. Change it: "set lanes to 2". It appears staged.
3. Ask what changed; the answer is a template from the Changes pane, not a model.
4. Make it a card.
5. If a model is ready: try a looser request ("make Front St a bit wider near the park") and see the route chip
   show which level and model read it. If not: a link back to the AI step of setup.

Exact phrases are checked against the grammar and lexicon at build time: a test runs each scripted command through
the grammar on Leavenworth and asserts it resolves.

### 6. CLI

- **`netstead setup`:** the same probe and recommendation in the terminal; prompts for the four settings; key entry
  through the existing `netstead llm set-key`; `--it-note` and `--budget-note` print the notes. Writes the same
  `onboarding.json`, so the Workbench doesn't ask again.
- **`netstead doctor`:** adds an "AI readiness" section (Ollama installed / running / model present; key
  configured; keyring usable). These checks report, never fail the command: no model is a valid setup.

## Phasing

| Phase | Ships | Depends on |
|---|---|---|
| 1 (with or just after the alpha) | probe, setup wizard (AI, settings), IT and budget notes, `onboarding.json`, Help menu, click tour (both paths), `netstead setup`, doctor section, prices and Qwen 14b/32b in `models.toml`, `llm.allow_remote`, spending settings | nothing new |
| 2 (with the chat panel) | chat tour; setup writes `assistant.routing`; cost guard reads the Settings answers | chat-first scope |

## Testing

- Probe: each field from fakes (no Ollama, installed-not-running, running; keyring present/absent; container;
  exposed bind).
- Recommendation: table-driven on RAM/GPU inputs.
- Notes: snapshot tests of the rendered text for a fixed probe.
- `tourmodel.js`: node tests for advance, skip, resume, and finish-on-event.
- Target existence: every `data-tour` target present.
- Chat-tour phrases resolve through the grammar on Leavenworth.
- Setup state: first launch opens the wizard; `done` doesn't; `waiting` resumes at the AI step.

## Left to the builder

- Exact copy for each step (one line each, American English, state words from the style guide).
- The wizard's visual layout within the style guide.
- The RAM thresholds, after a run of the NL eval harness on the candidate models.
- How the monthly cap is enforced (it may start as advisory: a running total shown in the model chip).
