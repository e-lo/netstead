// The first-run setup wizard (#setup, a native <dialog>): Welcome · AI · Settings · Tour. It opens over the start screen
// on first launch (no onboarding state yet) and from Help → Run setup again. The AI step reuses the Language models
// panel's key form, pull and connection test (llm.js); the Settings step writes changed answers with set_setting at
// user scope. Only what the user changes is written: the AI step's model and its default for what may leave this
// computer apply only when the AI answer differs from the saved one, or on a fresh install (aiStepChanged). Close
// saves where the user was (the step stays in this browser's localStorage; the state file has no step); Skip records
// "skipped". Decisions live in setupmodel.js.
import { dispatch, getJSON, sendJSON } from "./api.js";
import { $, esc, toast } from "./dom.js";
import { hub } from "./hub.js";
import { icon } from "./icons.js";
import { refreshLLM, renderKeyForm, setLLMWaiting, startPull, testConnection } from "./llm.js";
import { trapTab } from "./modal.js";
import {
  STEPS, aiPath, aiStepChanged, containerBaseUrl, initialAnswers, isFreshInstall, leaveChoice, remoteOffText, selectionWrite, settingWrites,
  shouldOpen, showSpending, waitingText, withAIDefault, withLeaveChoice,
} from "./setupmodel.js";

const STEP_KEY = "netstead.setup.step";       // localStorage: the step Close left the wizard on
const SKIPPED_KEY = "netstead.setup.skipped"; // sessionStorage: state can't be saved, so this browser session skips it
const EXPOSED_NOTICE = "This Workbench is shared on the network: run `netstead setup` on the server to set it up.";
const OLLAMA_DOWNLOAD = { macos: "https://ollama.com/download/mac", windows: "https://ollama.com/download/windows",
  linux: "https://ollama.com/download/linux" };
const NOTE_FILE = { it: "netstead-it-note.txt", budget: "netstead-budget-note.txt" };

let saved = null;     // the last GET/PUT /api/setup/state reply: {state, writable, exposed}
let found = null;     // the last /api/setup/probe reply: {probe, recommendation, select}
let llm = null;       // the last /api/llm/providers snapshot (status only, never a key)
let step = STEPS[0];
let aiChoice = null;  // "local" | "cloud" | "gateway" | "none" | null (nothing picked: same as Not now)
let savedChoice = null; // the AI choice the saved [select] stands for (choiceFromSelection), read at open
let savedProvider = null; // the saved [select] provider, read at open (a write in this run doesn't change it)
let freshInstall = false; // no setup state and no model chosen yet: the wizard's recommendations apply
let waitingOn = null; // "ollama" | "key" | null
let noteKind = null;  // "it" | "budget": the note shown in #setup-note
let gatewayUrl = "";  // the gateway address saved in this run
let initial = null, answers = null, leaveTouched = false;
let allowedRoots = []; // io.allowed_roots, shown read-only (only `netstead setup` or config files change it)
let opener = null;

const dialog = () => $("setup");
const report = e => toast(e.message);
const providerRow = name => (llm ? llm.providers.find(p => p.provider === name) : null);
const show = (id, on) => { $(id).hidden = !on; };
const checked = name => { const r = dialog().querySelector(`input[name="${name}"]:checked`); return r ? r.value : null; };
const pick = (name, value) => { for (const r of dialog().querySelectorAll(`input[name="${name}"]`)) r.checked = r.value === value; };

function storage(kind) {
  try { return kind === "local" ? window.localStorage : window.sessionStorage; } catch (e) { return null; }
}

// ------------------------------------------------------------------ onboarding state

async function loadState() {
  saved = await getJSON("/api/setup/state");
  syncWaiting();
}

// Write the state with `setup` ("done" | "skipped" | "waiting" | null). When it can't be written, this browser
// session counts as skipped instead.
async function saveState(setup) {
  if (!saved.writable) { storage("session")?.setItem(SKIPPED_KEY, "1"); return; }
  // Tours as saved now, not as loaded: a tour may have saved its progress since.
  const fresh = await getJSON("/api/setup/state");
  const tours = (fresh.state && fresh.state.tours) || { click: null, chat: null };
  const reply = await sendJSON("PUT", "/api/setup/state", { version: 1, setup, waiting_on: waitingOn, tours });
  saved = { ...saved, state: reply.state };
  syncWaiting();
}

// The header robot says what setup waits on, and a click on it resumes setup at the AI step.
function syncWaiting() {
  const text = waitingText(saved && saved.state);
  setLLMWaiting(text, text ? () => openSetup("ai").catch(report) : null);
}

// ------------------------------------------------------------------ opening and closing

export async function openSetup(at = null) {
  if (!saved) await loadState();
  if (saved.exposed) { toast(EXPOSED_NOTICE, "info"); return; }
  if (!dialog().open) { opener = document.activeElement; dialog().showModal(); }
  show("setup-unsaved", !saved.writable);
  waitingOn = (saved.state && saved.state.waiting_on) || null;
  const [probeReply, llmReply, settings] = await Promise.all([
    getJSON("/api/setup/probe"), getJSON("/api/llm/providers"), getJSON("/api/settings"),
  ]);
  found = probeReply;
  llm = llmReply;
  initial = initialAnswers(settings.values);
  answers = { ...initial };
  allowedRoots = [...settings.values.io.allowed_roots];
  leaveTouched = false;
  savedChoice = choiceFromSelection();
  savedProvider = found.select.provider;
  freshInstall = isFreshInstall(saved.state, savedChoice);
  aiChoice ??= savedChoice;
  const kept = storage("local")?.getItem(STEP_KEY);
  go(at || (STEPS.includes(kept) ? kept : STEPS[0]));
}

// After a reload the AI step's answer is gone: read it back from the saved [select] pair, so later steps follow it.
function choiceFromSelection() {
  const row = providerRow(found.select.provider);
  if (!row || row.provider === "stub") return null;
  if (row.kind === "local") return "local";
  return row.provider === "openai" && row.base_url ? "gateway" : "cloud";
}

function closeDialog() {
  if (dialog().open) dialog().close();
  if (opener && opener.isConnected) opener.focus();
  opener = null;
}

// Close keeps the user's place: the step for this browser, and any wait in the state file.
async function closeKeepingPlace() {
  storage("local")?.setItem(STEP_KEY, step);
  closeDialog();
  const before = (saved.state && saved.state.setup) || null; // a re-run keeps "done" or "skipped"
  await saveState(waitingOn ? "waiting" : before === "waiting" ? null : before);
}

// Setup ended: the next Run setup again starts from the saved settings, not this run's AI answer.
function forgetRun() {
  aiChoice = null;
}

async function skipAll() {
  waitingOn = null;
  forgetRun();
  storage("local")?.removeItem(STEP_KEY);
  closeDialog();
  await saveState("skipped");
}

async function finish() {
  const tour = checked("setup-tour");
  forgetRun();
  storage("local")?.removeItem(STEP_KEY);
  closeDialog();
  await saveState(waitingOn ? "waiting" : "done");
  if (tour === "click") hub.emit("core.tour_requested", { tour: "click" });
}

// ------------------------------------------------------------------ steps

function go(next) {
  step = next;
  for (const s of dialog().querySelectorAll(".setup-step")) s.hidden = s.dataset.step !== step;
  for (const li of $("setup-rail").children) {
    if (li.dataset.step === step) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
  }
  const last = step === STEPS[STEPS.length - 1];
  $("setup-back").hidden = step === STEPS[0];
  const tip = last ? "Finish setup" : "Next";
  $("setup-next").innerHTML = icon(last ? "check-circle" : "chevron-right");
  $("setup-next").dataset.tip = tip;
  $("setup-next").setAttribute("aria-label", tip);
  if (step === "ai") renderAI();
  if (step === "settings") renderSettings();
}

async function onNext() {
  if (step === "ai") { aiChoice ??= "none"; await writeSelection(); }
  if (step === "settings") await writeSettings();
  const i = STEPS.indexOf(step);
  if (i === STEPS.length - 1) await finish();
  else go(STEPS[i + 1]);
}

// ------------------------------------------------------------------ AI step

const gbText = n => (n ? `about ${n} GB` : "size unknown");

function renderAI() {
  const { probe, recommendation: rec } = found;
  const parts = [probe.ram_gb ? `${probe.ram_gb} GB memory` : null, probe.gpu && probe.gpu !== "apple" ? probe.gpu : null];
  $("setup-machine").textContent = `This computer: ${parts.filter(Boolean).join(", ") || "memory unknown"}. ${rec.reason}`;
  $("setup-local-label").textContent = rec.intent ? "Local model (Ollama), recommended" : "Local model (Ollama)";
  if (aiChoice === null && rec.intent && freshInstall) aiChoice = "local";
  pick("setup-ai", aiChoice);
  renderAIPane();
}

function renderAIPane() {
  for (const id of ["setup-local", "setup-cloud", "setup-gateway", "setup-key", "setup-note", "setup-none"]) show(id, false);
  if (aiChoice === "local") renderLocal();
  else if (aiChoice === "cloud") renderCloud();
  else if (aiChoice === "gateway") renderGateway();
  else if (aiChoice === "none") show("setup-none", true);
}

function renderLocal() {
  const { probe, recommendation: rec } = found;
  const path = aiPath(probe);
  const intent = rec.intent;
  show("setup-local", true);
  show("setup-pull", false);
  show("setup-ollama-dl", false);
  show("setup-install", path === "ollama-missing");
  show("setup-container", path === "container");
  let line;
  if (path === "ollama-running") {
    const models = probe.ollama.models || [];
    const have = intent && models.includes(intent.id);
    const listed = models.length ? ` with ${models.join(", ")}` : " with no models yet";
    line = `Ollama is running${listed}.`;
    if (!intent) line += " No local model is suggested for this computer: pick a cloud model or Not now.";
    else if (!have) line += ` Suggested: ${intent.label} (${gbText(intent.size_gb)}).`;
    if (intent && !have) {
      const tip = `Download ${intent.id} (${gbText(intent.size_gb)})`;
      $("setup-pull").dataset.tip = tip;
      $("setup-pull").setAttribute("aria-label", tip);
      show("setup-pull", true);
    }
  } else if (path === "ollama-stopped") {
    line = probe.os === "linux"
      ? "Ollama is installed but not running: run `ollama serve` in a terminal."
      : "Ollama is installed but not running: open the Ollama app.";
  } else if (path === "ollama-missing") {
    line = "Ollama isn't installed on this computer.";
    $("setup-ollama-dl").href = OLLAMA_DOWNLOAD[probe.os] || "https://ollama.com/download";
    show("setup-ollama-dl", true);
    pick("setup-install", waitingOn === "ollama" ? "it" : checked("setup-install"));
  } else {
    const kind = probe.container === "podman" ? "Podman" : "Docker";
    line = `netstead runs in a ${kind} container: point it at Ollama on the host.`;
    if (!$("setup-ollama-url").value) $("setup-ollama-url").value = containerBaseUrl(probe.container);
    $("setup-container-hint").textContent = probe.container === "podman"
      ? "If that name doesn't resolve, start the container with --add-host=host.containers.internal:host-gateway or --network=host."
      : "If that name doesn't resolve, start the container with --add-host=host.docker.internal:host-gateway.";
  }
  $("setup-local-line").textContent = line;
  if (path === "ollama-missing" && checked("setup-install") === "it") showNote("it").catch(report);
}

function renderCloud() {
  show("setup-cloud", true);
  const select = $("setup-provider");
  const keep = select.value || found.select.provider; // first time: the provider already chosen, if it is a cloud one
  const remote = llm.providers.filter(p => p.kind === "remote");
  select.innerHTML = remote
    .map(p => `<option value="${esc(p.provider)}"${p.provider === keep ? " selected" : ""}>${esc(p.label)}</option>`).join("");
  if (waitingOn === "key") pick("setup-keyhow", "ask");
  const how = checked("setup-keyhow");
  if (how === "have") renderKeyBox(select.value);
  else if (how === "ask") showNote("budget").catch(report);
}

function renderGateway() {
  show("setup-gateway", true);
  const row = providerRow("openai");
  if (!$("setup-gateway-url").value && row && row.base_url) $("setup-gateway-url").value = row.base_url;
  if (gatewayUrl || (row && row.base_url)) renderKeyBox("openai");
}

// The key entry for `provider`: the Language models panel's form, or, where keys can't be set here, what to do instead.
function renderKeyBox(provider) {
  const row = providerRow(provider);
  if (!row) return;
  show("setup-key", true);
  $("setup-test-result").textContent = "";
  const box = $("setup-keyform");
  const status = row.configured ? `A ${row.label} key is set (${row.source}). Paste a new one to replace it.` : "";
  if (!llm.key_writes) {
    $("setup-key-status").textContent = status;
    box.innerHTML = `<p class="wz-note">Set the key in a terminal on the server: <code>netstead llm set-key ${esc(provider)}</code></p>`;
  } else if (!llm.keyring) {
    $("setup-key-status").textContent = status;
    box.innerHTML = `<p class="wz-note">This computer has no keychain: set <code>${esc(row.key_env.join(" or "))}</code> ` +
      "in the shell that starts <code>netstead app</code>, then restart it.</p>";
  } else {
    $("setup-key-status").textContent = status;
    renderKeyForm(box, provider, { onSaved: snapshot => { llm = snapshot; renderKeyBox(provider); } });
  }
}

async function showNote(kind) {
  noteKind = kind;
  show("setup-note", true);
  const text = $("setup-note-text");
  text.value = "Writing the note…";
  let url;
  if (kind === "it") {
    const intent = found.recommendation.intent;
    url = `/api/setup/notes/it${intent ? `?model=${encodeURIComponent(intent.id)}` : ""}`;
  } else {
    const row = providerRow($("setup-provider").value);
    if (!row) return;
    url = `/api/setup/notes/budget?provider=${encodeURIComponent(row.provider)}&model=${encodeURIComponent(row.default_model)}`;
  }
  try {
    const reply = await getJSON(url);
    if (noteKind === kind) text.value = reply.text;
  } catch (e) {
    text.value = "";
    report(e);
  }
}

function copyNote() {
  navigator.clipboard.writeText($("setup-note-text").value)
    .then(() => toast("Note copied.", "info"), e => toast(`Couldn't copy: ${e.message}`));
}

function saveNote() {
  const blob = new Blob([$("setup-note-text").value], { type: "text/plain" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = NOTE_FILE[noteKind];
  a.click();
  URL.revokeObjectURL(a.href);
}

// Check again: a fresh connection test (it skips the cached probe), then the probe and status again.
async function recheck() {
  if (llm.key_writes) await testConnection("ollama");
  [found, llm] = await Promise.all([getJSON("/api/setup/probe"), getJSON("/api/llm/providers")]);
  renderAIPane();
  refreshLLM().catch(report);
}

async function setUserSetting(key, value) {
  await dispatch({ type: "set_setting", key, value, scope: "user" });
}

async function saveOllamaUrl() {
  await setUserSetting("llm.ollama.base_url", $("setup-ollama-url").value.trim() || null);
  await recheck();
}

async function saveGatewayUrl() {
  const url = $("setup-gateway-url").value.trim();
  if (!url) { $("setup-gateway-url").focus(); return; }
  await setUserSetting("llm.openai.base_url", url);
  gatewayUrl = url;
  llm = await getJSON("/api/llm/providers");
  renderGateway();
}

async function pullRecommended() {
  const intent = found.recommendation.intent;
  if (intent) await startPull(intent.id, intent.size_gb);
}

// What the AI step's choice means for the robot's model: one atomic write of [select], as "Make default" does.
function chosenPair() {
  if (aiChoice === "local") {
    const intent = found.recommendation.intent;
    return intent ? { provider: "ollama", model: intent.id } : null;
  }
  const provider = aiChoice === "cloud" ? $("setup-provider").value : aiChoice === "gateway" ? "openai" : null;
  const row = providerRow(provider);
  return row ? { provider, model: row.default_model } : null;
}

const aiChanged = () => {
  const provider = aiChoice === "cloud" ? $("setup-provider").value || null : aiChoice === "gateway" ? "openai" : null;
  return aiStepChanged({ fresh: freshInstall, savedChoice, choice: aiChoice, savedProvider, provider });
};

async function writeSelection() {
  const pair = selectionWrite(found.select, chosenPair(), aiChanged());
  if (!pair) return;
  await dispatch({ type: "set_setting", key: "select", value: pair, scope: "user" });
  found = { ...found, select: pair };
  await refreshLLM();
}

// "local" | "remote" | null: what kind of provider the AI step set up (the spending questions follow it).
function providerKind() {
  if (aiChoice === "local") return "local";
  if (aiChoice === "cloud") return "remote";
  if (aiChoice === "gateway") { const row = providerRow("openai"); return row && row.local ? "local" : "remote"; }
  return null;
}

// ------------------------------------------------------------------ Settings step

function renderSettings() {
  if (!leaveTouched) {
    const baseUrl = gatewayUrl || (providerRow("openai") || {}).base_url || "";
    answers = withAIDefault(answers, { aiChanged: aiChanged(), aiChoice, baseUrl });
  }
  $("setup-leave").value = leaveChoice(answers);
  const spend = showSpending(answers, providerKind());
  for (const el of dialog().querySelectorAll(".setup-spend")) el.hidden = !spend;
  $("setup-guard").value = answers.costGuardUsd ?? "";
  $("setup-cap").value = answers.monthlyCapUsd ?? "";
  const format = $("setup-format");
  if (![...format.options].some(o => o.value === answers.format)) format.add(new Option(answers.format, answers.format));
  format.value = answers.format;
  $("setup-spec").value = answers.spec ?? "";
  renderRoots();
}

function renderRoots() {
  $("setup-roots").innerHTML = allowedRoots.length
    ? allowedRoots.map(r => `<li><code>${esc(r)}</code></li>`).join("")
    : '<li class="muted">Your home folder</li>';
}

const numberOr = (el, blank) => (el.value === "" ? blank : Number(el.value));

function readSettings() {
  answers = {
    ...answers,
    costGuardUsd: numberOr($("setup-guard"), initial.costGuardUsd),
    monthlyCapUsd: numberOr($("setup-cap"), null),
    format: $("setup-format").value,
    spec: $("setup-spec").value.trim() || initial.spec,
  };
}

// Each changed answer is its own write: one that is refused is reported and the rest are still saved. A refused answer
// stays changed, so the next Next tries it again.
async function writeSettings() {
  readSettings();
  const failed = [];
  for (const { key, value } of settingWrites(initial, answers)) {
    try { await setUserSetting(key, value); } catch (e) { failed.push(`${key}: ${e.message}`); }
  }
  if (failed.length) toast(`Couldn't save ${failed.join("; ")}`);
  else initial = { ...answers };
}

// ------------------------------------------------------------------ launch

// At launch: open the wizard on first launch, say where setup runs when the server is exposed, and, while setup waits
// on someone, offer to finish it once the awaited thing turns up.
export async function initSetup() {
  await loadState();
  const skipped = storage("session")?.getItem(SKIPPED_KEY) === "1";
  const open = skipped ? null : shouldOpen(saved);
  if (open === "wizard") await openSetup();
  else if (open === "notice") toast(EXPOSED_NOTICE, "info");
  else if (waitingText(saved.state)) await offerToFinish();
}

async function offerToFinish() {
  const finishNow = { icon: "chevron-right", tip: "Finish setup", run: () => openSetup("ai").catch(report) };
  if (saved.state.waiting_on === "ollama") {
    const reply = await getJSON("/api/setup/probe");
    if (reply.probe.ollama.running) toast("Ollama is running. Finish setup?", "info", finishNow);
  } else {
    const reply = await getJSON("/api/llm/providers");
    if (reply.providers.some(p => p.kind === "remote" && p.configured)) toast("An API key is set. Finish setup?", "info", finishNow);
  }
}

function guard(fn) { return (...args) => Promise.resolve(fn(...args)).catch(report); }

export function wireSetup() {
  const d = dialog();
  d.addEventListener("keydown", e => trapTab(d, e));
  d.addEventListener("cancel", e => { e.preventDefault(); closeKeepingPlace().catch(report); }); // Escape
  $("setup-close").onclick = guard(closeKeepingPlace);
  $("setup-skip").onclick = guard(skipAll);
  $("setup-back").onclick = () => {
    if (step === "settings") readSettings(); // keep what was typed for when the user comes back
    go(STEPS[Math.max(0, STEPS.indexOf(step) - 1)]);
  };
  $("setup-next").onclick = guard(onNext);
  $("setup-ai-choice").onchange = e => {
    aiChoice = e.target.value;
    if (waitingOn && !(aiChoice === "local" && waitingOn === "ollama") && !(aiChoice === "cloud" && waitingOn === "key")) {
      waitingOn = null;
    }
    renderAIPane();
  };
  $("setup-install").onchange = e => {
    waitingOn = e.target.value === "it" ? "ollama" : null;
    show("setup-note", e.target.value === "it");
    if (e.target.value === "it") showNote("it").catch(report);
  };
  $("setup-keyhow").onchange = e => {
    waitingOn = e.target.value === "ask" ? "key" : null;
    renderAIPane();
  };
  $("setup-provider").onchange = () => renderAIPane();
  $("setup-recheck").onclick = guard(recheck);
  $("setup-pull").onclick = guard(pullRecommended);
  $("setup-ollama-save").onclick = guard(saveOllamaUrl);
  $("setup-gateway-save").onclick = guard(saveGatewayUrl);
  $("setup-test").onclick = guard(async () => {
    const provider = aiChoice === "gateway" ? "openai" : $("setup-provider").value;
    const off = remoteOffText(initial.allowRemote, providerRow(provider));
    if (off) { $("setup-test-result").textContent = off; return; }
    $("setup-test-result").textContent = "Testing…";
    const r = await testConnection(provider);
    $("setup-test-result").textContent = r.message;
  });
  $("setup-note-copy").onclick = copyNote;
  $("setup-note-save").onclick = saveNote;
  $("setup-leave").onchange = e => { leaveTouched = true; answers = withLeaveChoice(answers, e.target.value); };
}
