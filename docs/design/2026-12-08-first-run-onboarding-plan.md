# First-run setup and click tour (Phase 1) Implementation Plan

Status: **implemented (PR pending)** · Date: 2026-12-08 · Owner: Elizabeth Sall

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** On first launch the Workbench checks the machine, walks the user through getting a model working (or
not), asks four settings, and offers a click tour on Leavenworth that never touches their data.

**Architecture:** A new provider-neutral package `netstead/setup/` (probe, recommendation, notes, state) under a
new `/api/setup` router; a setup wizard and a spotlight tour in the Workbench front end, each split into a pure
`*model.js` (node-tested) and a DOM module; `netstead setup` and a doctor section reuse the same Python pieces.

**Tech Stack:** Python 3.11+, FastAPI, pydantic settings, vanilla ES modules, pytest (+ node for pure JS).

**Spec:** [2026-12-08-first-run-onboarding-design.md](2026-12-08-first-run-onboarding-design.md). Phase 2 (chat
tour, `assistant.routing`) is out of scope here.

**Deviation from the design:** the monthly cap's running total in the model tooltip moves to Phase 2. It needs
per-call cost accounting, which the chat-first cost guard builds; Phase 1 saves `monthly_cap_usd` and uses it in the
budget note only.

## Deviations

- The monthly cap's running total moved to Phase 2 (above).
- The wizard's current step stays in `localStorage`, not in `onboarding.json`.
- Allowed roots for the tour copy are a server-only `Session.allow_root` / `forget_root`, not a session-scope
  `set_setting`.
- The tour-only Workbench is spawned with `python -c` because the package has no `__main__`.
- `budget_note` takes `sends: list[str]` (what the user lets leave the machine), not a single value.
- `prices_checked` is set only on providers whose models have prices.
- Recommendation thresholds follow the design's table (fixed in `5b58d8ca`).
- When `llm.allow_remote` is off, remote providers are shown as unavailable with the reason, not hidden: the
  Language models panel's rows say "Cloud providers are turned off (llm.allow_remote)…", and the wizard's cloud
  list still offers them (its Test connection says to turn them on in the Settings step). The header's model picker
  lists usable providers only, as before.
- The wizard shows the allowed folders (`io.allowed_roots`) read-only, with an ⓘ pointing to `netstead setup`: the
  action API refuses that key at every scope, so the Workbench can't save it.
- The wizard writes only what the user changes: `[select]` and the AI step's default for "What may leave this
  computer" apply only when the AI answer differs from the saved `[select]`, or on a fresh install (no onboarding
  state and no model chosen). An upgrader with a model already configured is not a fresh install.

## Global Constraints

- No new runtime dependencies. RAM via `os.sysconf` / `sysctl hw.memsize` / `ctypes` `GlobalMemoryStatusEx`.
- Never run an installer. Never send a key or any request to a non-local host from setup or the probe.
- API keys never appear in any response, log, note or state file (NL providers design).
- Writes from the browser (`PUT /api/setup/state`, tour start) use the loopback rule of `llm_router`: refused when
  `is_loopback_host(settings.app.host)` is false.
- UI follows [workbench-ui-style.md](workbench-ui-style.md): icon buttons with `data-tip`, one line of text per step
  plus ⓘ, state words Typing / Staged / Saved / In a card, American English.
- Model ids and sizes come from `models.toml`; nothing in the wizard hard-codes a model id.
- Tour targets are `data-tour="<id>"` attributes only.
- Each task updates docs and the CHANGELOG (append-only) for what it adds; the documented CLI and API contract
  tests (`test_documented_cli_contract.py`, `test_documented_api_contract.py`) must stay green.
- Test command: `uv run --all-extras pytest <paths> -q` from the repo root.

## Review Focus

1. **Ollama hangs** (port open, no answer): the probe returns within the existing Ollama timeout with
   `running: false, error: "timed out"`; the wizard still renders. *Test in Task 3.*
2. **Re-running setup after it was done:** the wizard shows current values (provider, model, settings) and writes
   nothing until the user changes something. *Test in Task 9 (`initialAnswers`).*
3. **`allow_remote = false` while `select.provider` is remote** (edited config, or setup answered "Nothing"):
   launch succeeds; the robot shows "not available: cloud providers are turned off (llm.allow_remote)". *Test in
   Task 2.*
4. **RAM unknown** (probe can't read it): recommendation is the smallest tier ("no local model"), with reason
   "couldn't read this machine's memory". *Test in Task 4.*
5. **Tour process left running** (tab closed, browser crashed): it exits after 60 s with no event-stream client.
   *Test in Task 11.*

---

### Task 1: Prices and larger Qwen models in the catalog

**Files:**
- Modify: `packages/netstead/netstead/llm/catalog.py` (`ModelInfo`, `ProviderInfo`, loader)
- Modify: `packages/netstead/netstead/llm/models.toml`
- Test: `packages/netstead/tests/test_llm_catalog.py`

**Interfaces:**
- Produces: `ModelInfo.price_in_per_mtok: float | None = None`, `ModelInfo.price_out_per_mtok: float | None = None`
  (USD per million tokens); `ProviderInfo.prices_checked: str | None = None` (ISO date). Catalog entries
  `qwen3:14b` and `qwen3:32b` under `[ollama]` with `size_gb`, `tools = true`, `thinking = true`.

- [ ] **Step 1: Write failing tests**
  - `test_remote_models_carry_prices`: every `anthropic` model has both prices set; Haiku 5.5 is `0.10` / `0.50`,
    Sonnet 5.5 `2` / `10`, Opus 5.5 `4` / `20` (values from the existing comments); `prices_checked` is set for
    anthropic, openai, gemini.
  - `test_ollama_catalog_has_the_recommended_sizes`: ids `qwen3:4b`, `qwen3:14b`, `qwen3:32b` exist with
    `size_gb > 0` and `tools is True`.
  - `test_overlay_may_set_prices`: an overlay model with `price_in_per_mtok = 1.5` loads it.
- [ ] **Step 2: Run** `uv run --all-extras pytest packages/netstead/tests/test_llm_catalog.py -q` — expect the three
  to fail.
- [ ] **Step 3: Implement** the fields and loader parsing; move the prices in the comments into data for every
  remote model that has a documented price (OpenAI and Gemini included; leave `None` where the comments give
  none). Add the two Qwen entries with sizes from the Ollama library page, with a `# Verified <date>` comment in the
  existing style.
- [ ] **Step 4: Run** the catalog tests — PASS.
- [ ] **Step 5: Commit** `feat(llm): prices as catalog data; qwen3 14b and 32b`

### Task 2: `llm.allow_remote` (enforced) and spending settings

**Files:**
- Modify: `packages/netstead/netstead/config.py` (`LLMSettings`, `AssistantSettings`)
- Modify: `packages/netstead/netstead/llm/errors.py`, `packages/netstead/netstead/llm/registry.py`
- Test: `packages/netstead/tests/test_llm_registry.py`, `packages/netstead/tests/test_config.py`

**Interfaces:**
- Produces: `LLMSettings.allow_remote: bool = True`; `AssistantSettings.cost_guard_usd: float = Field(1.0, ge=0)`;
  `AssistantSettings.monthly_cap_usd: float | None = Field(None, ge=0)`;
  `class RemoteNotAllowed(LLMError)` with message
  `"Cloud providers are turned off (llm.allow_remote). Turn it on in Settings or pick a local model."`.
  `ProviderRegistry.provider(name)` raises it for a provider whose endpoint is not local when
  `allow_remote` is false; `_status` rows for those providers have `usable: False`, `error:` the same message.

- [ ] **Step 1: Write failing tests**
  - `test_remote_provider_refused_when_remote_off`: registry with `llm.allow_remote=False`;
    `provider("anthropic")` raises `RemoteNotAllowed`; `provider("ollama")` does not.
  - `test_no_request_leaves_the_machine_when_remote_off`: with a recording `httpx.MockTransport`, run `status()`
    and a parse via `make_parser` for `anthropic`; the transport saw no request to a non-local host.
  - `test_status_marks_remote_unusable_with_reason` (Review Focus 3).
  - `test_openai_gateway_on_localhost_is_allowed`: `llm.openai.base_url="http://127.0.0.1:4000/v1"` with remote off
    still builds the provider.
  - `test_spending_defaults`: `cost_guard_usd == 1.0`, `monthly_cap_usd is None`, negative values rejected.
- [ ] **Step 2: Run** the two test files — the new tests fail.
- [ ] **Step 3: Implement.** The check lives in `provider()` and `_status()` using the existing
  `is_local_url(self.base_url(name))`. Map `RemoteNotAllowed` to an `ActionError` wherever other `LLMError`s are
  mapped today (no new mapping code if the base class is already caught).
- [ ] **Step 4: Run** — PASS; also run `packages/netstead/tests/test_workbench_llm_routes.py` to confirm no
  regressions.
- [ ] **Step 5: Commit** `feat(llm): llm.allow_remote blocks cloud providers; spending settings`

### Task 3: Machine probe

**Files:**
- Create: `packages/netstead/netstead/setup/__init__.py`, `packages/netstead/netstead/setup/probe.py`
- Test: `packages/netstead/tests/test_setup_probe.py`

**Interfaces:**
- Produces (frozen dataclasses, `to_dict()` JSON-safe):
  - `OllamaState(installed: bool, running: bool, models: tuple[str, ...], base_url: str, error: str | None)`
  - `Probe(os: str, arch: str, ram_gb: float | None, gpu: str | None, gpu_vram_gb: float | None,
    disk_free_gb: float | None, ollama: OllamaState, keyring: bool, container: Literal["podman", "docker"] | None,
    exposed: bool)`
  - `probe(settings: Settings, registry: ProviderRegistry) -> Probe`
  - helpers, each monkeypatchable: `ram_gb() -> float | None`, `gpu() -> tuple[str | None, float | None]`,
    `ollama_installed() -> bool`, `container_kind() -> Literal["podman", "docker"] | None`,
    `ollama_models_dir() -> Path`.

- [ ] **Step 1: Write failing tests** (monkeypatch the helpers; no real network):
  - `test_ollama_not_installed`, `test_ollama_installed_not_running`, `test_ollama_running_lists_models`
    (registry `list_models` faked).
  - `test_ollama_hang_times_out` (Review Focus 1): fake `list_models` raising `ProviderTimeout`;
    `running is False` and `error == "timed out"`.
  - `test_container_detected_from_marker_files` (`/run/.containerenv` → podman, `/.dockerenv` → docker) using a
    `root: Path` parameter on `container_kind(root=Path("/"))`.
  - `test_ram_unknown_is_none` when every platform reader fails.
  - `test_exposed_follows_bind_host`.
  - `test_probe_dict_has_no_secret_fields`: `to_dict()` keys contain no `key`/`token`.
- [ ] **Step 2: Run** `uv run --all-extras pytest packages/netstead/tests/test_setup_probe.py -q` — fails (module
  missing).
- [ ] **Step 3: Implement.** `ollama_installed()`: `shutil.which("ollama")`, else the platform's standard path
  (`/Applications/Ollama.app`, `%LOCALAPPDATA%\Programs\Ollama\ollama.exe`, `/usr/local/bin/ollama`,
  `/usr/bin/ollama`). `disk_free_gb` is `shutil.disk_usage` of `OLLAMA_MODELS` or `~/.ollama/models` (nearest
  existing parent). `gpu()`: Apple Silicon → `("apple", ram_gb)`; else `nvidia-smi --query-gpu=name,memory.total
  --format=csv,noheader` with a 2 s timeout; else `(None, None)`.
- [ ] **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `feat(setup): machine probe`

### Task 4: Model recommendation

**Files:**
- Create: `packages/netstead/netstead/setup/recommend.py`
- Test: `packages/netstead/tests/test_setup_recommend.py`

**Interfaces:**
- Consumes: `Probe` (Task 3), `Catalog` (Task 1).
- Produces: `Recommendation(intent: ModelInfo | None, plan: ModelInfo | None, reason: str)`;
  `recommend(probe: Probe, catalog: Catalog) -> Recommendation`. Thresholds as module constants
  `TIERS: tuple[tuple[float, float, str | None, str | None], ...]` = (min RAM GB, min VRAM GB, intent id, plan id).

- [ ] **Step 1: Write failing test** `test_recommendation_table`, parametrized from the design's table:
  | ram_gb | gpu_vram_gb | intent | plan |
  |---|---|---|---|
  | 8 | None | None | None |
  | 16 | None | `qwen3:4b` | None |
  | 32 | None | `qwen3:14b` | None |
  | 16 | 12 | `qwen3:14b` | None |
  | 64 | None | `qwen3:14b` | `qwen3:32b` |
  | 16 | 24 | `qwen3:14b` | `qwen3:32b` |
  | None | None | None | None (reason mentions "memory"; Review Focus 4) |
  Plus `test_missing_catalog_model_is_skipped`: a catalog without `qwen3:14b` yields the next smaller entry that
  exists, never an id outside the catalog.
- [ ] **Step 2: Run** — fails.
- [ ] **Step 3: Implement** `recommend`; `reason` is one short sentence naming the RAM/GPU that decided it.
- [ ] **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `feat(setup): model recommendation from RAM and GPU`

### Task 5: IT and budget notes

**Files:**
- Create: `packages/netstead/netstead/setup/notes.py`, `packages/netstead/netstead/setup/templates/it_note.txt`,
  `packages/netstead/netstead/setup/templates/budget_note.txt`
- Test: `packages/netstead/tests/test_setup_notes.py`

**Interfaces:**
- Consumes: `Probe`, `ModelInfo`, `ProviderInfo`, `AssistantSettings`.
- Produces: `Usage(requests_per_day: int = 40, input_tokens: int = 3000, output_tokens: int = 300,
  workdays_per_month: int = 21)`; `monthly_estimate(model: ModelInfo, usage: Usage) -> float | None` (None when a
  price is missing); `it_note(probe: Probe, model: ModelInfo | None) -> str`;
  `budget_note(provider: ProviderInfo, model: ModelInfo, usage: Usage, assistant: AssistantSettings,
  sends: str) -> str` (`sends` is `registry.disclosure(provider)`).

- [ ] **Step 1: Write failing tests**
  - `test_monthly_estimate`: Haiku 5.5, default `Usage` → `40*21*(3000*0.10 + 300*0.50)/1e6` = `0.378`.
  - `test_estimate_none_without_prices`.
  - `test_it_note_snapshot` for a fixed macOS probe and `qwen3:4b`: contains the OS download link, `2.5 GB`,
    `localhost:11434`, "no data leaves this computer", and an uninstall line; contains no `{`.
  - `test_budget_note_snapshot`: names provider and model, shows the usage assumptions, the estimate, the
    `cost_guard_usd` and `monthly_cap_usd` (or "no monthly cap set"), and the `sends` sentence.
  - `test_notes_never_contain_a_key`: with `ANTHROPIC_API_KEY=sk-ant-test123` in env, neither note contains it.
- [ ] **Step 2: Run** — fails.
- [ ] **Step 3: Implement** with `string.Template` over the two template files (package data: add the folder to
  the package's included files if `pyproject.toml` needs it).
- [ ] **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `feat(setup): IT and budget notes`

### Task 6: Onboarding state file

**Files:**
- Create: `packages/netstead/netstead/setup/state.py`
- Test: `packages/netstead/tests/test_setup_state.py`

**Interfaces:**
- Produces: `OnboardingState(version: int = 1, setup: Literal["done", "skipped", "waiting"] | None = None,
  waiting_on: Literal["ollama", "key"] | None = None, tours: dict[str, str | None])` with
  `tours = {"click": None, "chat": None}`; values `"done" | "skipped" | "step:<n>"`.
  `state_path(environ=None) -> Path` = `user_config_path(environ).parent / "onboarding.json"`;
  `load_state(environ=None) -> OnboardingState | None` (None = first launch; a corrupt file loads as `None` with a
  logged warning); `save_state(state, environ=None) -> bool` (False when the directory isn't writable; atomic
  write via temp file + `os.replace`).

- [ ] **Step 1: Write failing tests:** round trip under `NETSTEAD_CONFIG_DIR=tmp_path`; missing → None; corrupt
  JSON → None; read-only dir → `save_state` returns False; unknown keys ignored; a `tours.click` value not matching
  the allowed forms is dropped to None.
- [ ] **Step 2: Run** — fails.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `feat(setup): onboarding state file`

### Task 7: `/api/setup` routes

**Files:**
- Create: `packages/netstead/netstead/workbench/routes/setup.py`
- Modify: `packages/netstead/netstead/workbench/server.py` (mount after `llm_router`)
- Test: `packages/netstead/tests/test_workbench_setup_routes.py`

**Interfaces:**
- Consumes: Tasks 3–6; `session.llm` (registry), `session.settings`.
- Produces: `setup_router(session: Session, *, allow_writes: bool) -> APIRouter`, prefix `/api/setup`:
  - `GET /probe` → `{probe, recommendation: {intent, plan, reason}, select: {provider, model}}`
  - `GET /state` → `{state: OnboardingState | null, writable: bool, exposed: bool}`
  - `PUT /state` (body: `OnboardingState` JSON) → `{state, saved: bool}`; 403 when `allow_writes` is false
  - `GET /notes/it?model=<id>` and `GET /notes/budget?provider=<p>&model=<id>` → `{text: str}`

- [ ] **Step 1: Write failing tests** with the FastAPI `TestClient` and `NETSTEAD_CONFIG_DIR=tmp_path`:
  first launch `GET /state` → `state: null`; `PUT` then `GET` round-trips; `PUT` on an exposed bind → 403 with a
  message naming `netstead setup`; `GET /probe` with a faked probe returns the recommendation ids;
  `GET /notes/budget` for an unknown provider → 404; responses never contain a configured key value.
- [ ] **Step 2: Run** — fails.
- [ ] **Step 3: Implement** and mount: `app.include_router(setup_router(session,
  allow_writes=is_loopback_host(session.settings.app.host)))`. Settings writes stay on the existing `set_setting`
  Action; this router does not write settings.
- [ ] **Step 4: Run** this file and `test_documented_api_contract.py -m ""` — document the routes where the API
  reference lists `/api/llm` until the contract test passes.
- [ ] **Step 5: Commit** `feat(workbench): /api/setup routes`

### Task 8: `netstead setup` and doctor's AI readiness

**Files:**
- Create: `packages/netstead/netstead/cli/commands/setup.py`
- Modify: `packages/netstead/netstead/cli/__init__.py` (register), `packages/netstead/netstead/cli/commands/doctor.py`
- Test: `packages/netstead/tests/test_cli_setup.py`, `packages/netstead/tests/test_cli_doctor.py` (existing or new)

**Interfaces:**
- Consumes: Tasks 3–6; existing `netstead llm set-key` for keys (setup prints the command, doesn't duplicate it).
- Produces: `netstead setup [--it-note] [--budget-note --provider P --model M] [--json]`. Without flags: prints the
  probe and recommendation, asks the four settings with `typer.prompt` (defaults = current values), writes them
  with `save_setting(..., scope="user")` as the settings CLI does, and saves `OnboardingState(setup="done")`.
  Doctor adds checks `ai_ollama_installed`, `ai_ollama_running`, `ai_model_present`, `ai_key_configured`,
  `ai_keyring` with `ok: True` always and the finding in `detail` (they report, never fail).

- [ ] **Step 1: Write failing tests:** `--it-note` prints the note; `--json` prints probe + recommendation;
  interactive run with `input="\n\n\n\n"` keeps all current values and writes `setup: done`; doctor exit code
  stays 0 with Ollama absent and its JSON includes the five `ai_*` names.
- [ ] **Step 2: Run** — fails.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** these and `test_documented_cli_contract.py -m ""`; add the command to the CLI reference.
- [ ] **Step 5: Commit** `feat(cli): netstead setup; doctor reports AI readiness`

### Task 9: Setup wizard (front end)

**Files:**
- Create: `packages/netstead/netstead/workbench/static/js/setupmodel.js` (pure), `.../static/js/setup.js` (DOM)
- Modify: `.../static/index.html` (wizard `<dialog id="setup">`, Help menu), `.../static/js/main.js` (open on first
  launch), `.../static/js/header.js` (Help menu), `.../static/js/llmstatus.js` (waiting text), CSS file the header
  uses
- Test: `packages/netstead/tests/test_workbench_js.py` (pure), `packages/netstead/tests/test_workbench_static.py`

**Interfaces:**
- Consumes: `/api/setup/*` (Task 7), `/api/llm/*`, the `set_setting` Action via `api.js`.
- Produces (setupmodel.js):
  - `STEPS = ["welcome", "ai", "settings", "tour"]`
  - `aiPath(probe) -> "container" | "ollama-running" | "ollama-stopped" | "ollama-missing"`
  - `initialAnswers(settings) -> {allowRemote, projectContext, costGuardUsd, monthlyCapUsd, roots, format, spec}`
  - `settingWrites(initial, answers) -> [{key, value}]` — only changed keys (Review Focus 2)
  - `showSpending(answers, providerKind) -> bool` — true only when a remote provider was set up
  - `allowRemoteFor(aiChoice) -> boolean | null` — `false` for `"none"` and `"local"`, `true` for `"cloud"` and
    `"gateway"` when the gateway is not local, `null` (leave as is) otherwise; feeds the Settings step's default
  - `shouldOpen(stateResponse) -> "wizard" | "notice" | null` — `"notice"` when `exposed`; when `writable` is false
    it returns `"wizard"` and the wizard shows one line "Setup can't be saved on this computer", and `setup.js`
    keeps an in-memory "skipped" so it doesn't reopen in this browser session
  - `waitingText(state) -> string | null` — `"Waiting on IT to install Ollama"` / `"Waiting on an API key"`
  - `containerBaseUrl(kind) -> string` — podman `http://host.containers.internal:11434`, docker
    `http://host.docker.internal:11434`
- Help menu: `#help-link` becomes `<button class="iconbtn" data-icon="life-buoy" data-tip="Help">` opening a menu:
  Documentation (the current URL), Run setup again, Take the click tour.

- [ ] **Step 1: Write failing node tests** for each export: the four `aiPath` cases; `settingWrites` with no
  changes → `[]`, one change → one write; `showSpending` false for local/none; `shouldOpen` null when state is
  `done`, `"wizard"` when `null`, `"notice"` when exposed, `"wizard"` when not writable; `waitingText` for both
  values; `containerBaseUrl` both; `allowRemoteFor` for none / local / cloud / local gateway / remote gateway.
- [ ] **Step 2: Run** `uv run --all-extras pytest packages/netstead/tests/test_workbench_js.py -q -k setup` — fails.
- [ ] **Step 3: Implement setupmodel.js.**
- [ ] **Step 4: Run** — PASS.
- [ ] **Step 5: Implement setup.js + markup.** The wizard is a `<dialog>` with the step rail; uses `trapTab` from
  `modal.js`; each step one line + ⓘ; Ollama pull reuses the existing pull job UI from `llm.js`; key entry reuses the
  "Language models" panel's key form (import, don't copy); "My agency provides one" sets `llm.openai.base_url` with
  `set_setting` then shows the same key form for `openai` (the key slot binds to that origin); with no keyring the
  key form is replaced by the env var name and the CLI command; IT/budget notes in a read-only `<textarea>` with Copy
  (`clipboard`) and Save (`Blob` download `netstead-it-note.txt` / `netstead-budget-note.txt`); Close saves
  progress via `PUT /api/setup/state`. The robot's tooltip appends `waitingText(state)`; clicking the robot while
  waiting opens the wizard at `ai`. When the probe later finds the awaited thing, show a toast "Ollama is running.
  Finish setup?" with an icon button.
- [ ] **Step 6: Static tests:** in `test_workbench_static.py`, assert `index.html` has `dialog#setup`, the Help menu
  entries, and no text buttons in the wizard footer (icon buttons only, each with `data-tip` and `aria-label`).
- [ ] **Step 7: Check in the browser** with `preview_start`: fresh `NETSTEAD_CONFIG_DIR`, wizard opens; Close and
  reload → reopens at the same step; Skip all → doesn't reopen; Help → Run setup again opens it. Screenshot each.
- [ ] **Step 8: Commit** `feat(workbench): first-run setup wizard and Help menu`

### Task 10: Spotlight tour engine and click-tour steps

**Files:**
- Create: `.../static/js/tourmodel.js` (pure), `.../static/js/tourclick.js` (pure step data), `.../static/js/tour.js`
  (DOM spotlight)
- Modify: `.../static/index.html` and the modules that render the targets (add `data-tour`), `.../static/js/side.js`
  (emit `core.details_shown`)
- Test: `packages/netstead/tests/test_workbench_js.py`, `packages/netstead/tests/test_workbench_static.py`

**Interfaces:**
- Produces:
  - Step shape: `{id: string, target: string, text: string, tip?: string, finish: "next" | Finish}` where
    `Finish = {hub: string} | {history: string | string[]}` (`hub`: a client hub event name; `history`: an Action
    `type` arriving in an SSE `history` event).
  - `tourmodel.js`: `start(steps, resumeAt = 0) -> TourState`, `advance(state) -> TourState`,
    `skip(state) -> TourState` (ends, `status: "skipped"`), `onEvent(state, event) -> TourState` (advances when the
    current step's `finish` matches; `event` is `{hub: name}` or `{history: type}`), `persisted(state) -> "done" |
    "skipped" | "step:<n>"`, `resumeIndex(persisted) -> number`.
  - `tourclick.js`: `CLICK_TOUR` = the design's 8 steps, ids `map`, `layers`, `details`, `edit`, `changes`,
    `validate`, `card`, `next`. Finishes: `layers` `{history: "style"}`; `details` `{hub: "core.details_shown"}`;
    `edit` `{history: "edit_cells"}`; `validate` `{history: "run_validation"}`; `card`
    `{history: ["project_cards.card_from_changes", "undo_edit"]}`; the rest `"next"`. If the cards plugin is not
    loaded, the `card` step's text names only discarding.
  - `tour.js`: `runTour(steps, {resumeAt, onPersist}) -> {stop()}`; renders overlay + cut-out + bubble (Next,
    Show me, Skip as icon buttons), Escape skips, honors `prefers-reduced-motion`, scrolls/opens the target's
    panel first (rail tab click) when the target is inside a closed drawer.

- [ ] **Step 1: Write failing node tests:** `onEvent` advances only on the matching event; array `history`
  matches either; `"next"` steps ignore events; `persisted` for mid-tour is `step:3`; `resumeIndex("step:3") ==
  3`, `resumeIndex("done") == 0`; `CLICK_TOUR` has 8 steps with unique ids and every `text` is one line (no `\n`,
  ≤ 120 chars).
- [ ] **Step 2: Write failing static test** `test_every_click_tour_target_exists`: parse `tourclick.js` targets
  (via `node_module`) and assert each `data-tour="<target>"` appears in `index.html` or in a JS module that renders
  it.
- [ ] **Step 3: Run** both — fail.
- [ ] **Step 4: Implement** tourmodel.js, tourclick.js, the `data-tour` attributes, and the `core.details_shown`
  hub emit in `showDetails`.
- [ ] **Step 5: Run** — PASS.
- [ ] **Step 6: Implement tour.js** and wire SSE `history` events and hub events into `onEvent` in `main.js`.
- [ ] **Step 7: Commit** `feat(workbench): spotlight tour engine and click-tour steps`

### Task 11: Tour backend — Leavenworth copy in place, or a tour-only process

**Files:**
- Modify: `packages/netstead/netstead/workbench/routes/setup.py`, `packages/netstead/netstead/cli/commands/workbench.py`
  (`--tour`), `packages/netstead/netstead/workbench/server.py` (idle shutdown in tour mode)
- Create: `packages/netstead/netstead/setup/tour.py`
- Modify: `.../static/js/setup.js` / `header.js` (start the tour from the wizard and the Help menu)
- Test: `packages/netstead/tests/test_setup_tour.py`

**Interfaces:**
- Produces:
  - `copy_sample(dest: Path) -> Path` — copies `leavenworth.csv_dir()` into `dest/leavenworth`, makes
    `dest/cards`, returns the network folder.
  - `POST /api/setup/tour/start` → `{mode: "in_place"}` when `session.registry.ids()` is empty (copies to a
    `tempfile.mkdtemp(prefix="netstead-tour-")`, adds that folder to `io.allowed_roots` with a session-scope
    `set_setting`, opens it with `OpenNetwork`, opens `dest/cards` as the cards catalog if the plugin is loaded), or
    `{mode: "process", url}` when a network is open (spawns `sys.executable -m netstead app --tour --port <free>`
    and returns `http://127.0.0.1:<port>/?tour=click`). Refused (403) on an exposed bind.
  - `POST /api/setup/tour/end` → in place: closes the tour network and removes the temp folder; in a tour process:
    shuts the process down.
  - `netstead app --tour`: builds the session with the copy as above, binds 127.0.0.1, and exits after
    `TOUR_IDLE_S = 60` seconds with no event-stream client (Review Focus 5).

- [ ] **Step 1: Write failing tests:** `copy_sample` copies every CSV and never writes under the package dir;
  `tour/start` with nothing open → `in_place` and the network is open from a temp path; with a network open →
  `process` (patch `subprocess.Popen`, assert args include `--tour` and a port) and the user's network is still
  the active one; `tour/end` in place removes the temp folder; idle shutdown fires after the configured idle time
  with no clients (inject a short idle value).
- [ ] **Step 2: Run** — fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — PASS.
- [ ] **Step 5: Check in the browser:** fresh config → wizard → Take the click tour → complete all 8 steps by doing
  them; then open a network, Help → Take the click tour → a new tab opens on port ≠ 8850, the original tab's network
  and Changes pane are unchanged; close the tour tab → the process exits within ~60 s. Screenshot the spotlight on
  two steps.
- [ ] **Step 6: Commit** `feat(workbench): click tour on a Leavenworth copy, in place or in a tour process`

### Task 12: Docs and records

**Files:**
- Modify: the Workbench cookbook page (getting started), install guide (`netstead setup` after install),
  `BETA.md` ("After install" adds `netstead setup`), `packages/netstead/CHANGELOG.md`,
  `docs/design/README.md` (plan row; design status `accepted; Phase 1 implemented` with PR), the design doc status
  line.

- [ ] **Step 1:** Write the docs: one short section "First launch" (what the wizard asks, how to rerun it, the notes,
  `llm.allow_remote`), CLI reference for `netstead setup`, settings reference for the three new settings.
- [ ] **Step 2: Run** `uv run --all-extras pytest packages/netstead/tests/test_documented_python_contract.py
  packages/netstead/tests/test_documented_cli_contract.py packages/netstead/tests/test_documented_api_contract.py
  -m "" -q` and the docs build from CONTRIBUTING — PASS.
- [ ] **Step 3: Run the full suite** `uv run --all-extras pytest packages -n auto` — PASS.
- [ ] **Step 4: Commit** `docs: first-run setup and click tour`
