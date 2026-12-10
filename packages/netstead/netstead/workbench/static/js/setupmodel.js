// The first-run setup wizard's decisions: which steps, which Ollama path, what the Settings step writes, and when the
// wizard opens. Import-free and DOM-free: unit-tested under node (tests/test_workbench_js.py). setup.js draws it.

export const STEPS = ["welcome", "ai", "settings", "tour"];

// Which AI-step path fits this machine (a /api/setup/probe `probe`). Ollama that already answers wins, even from a
// container (its base_url already points at the host); otherwise a container has no install path.
export function aiPath(probe) {
  const ollama = probe.ollama || {};
  if (ollama.running) return "ollama-running";
  if (probe.container) return "container";
  return ollama.installed ? "ollama-stopped" : "ollama-missing";
}

// The Ollama address on the host, seen from inside a Podman or Docker container.
export function containerBaseUrl(kind) {
  return kind === "podman" ? "http://host.containers.internal:11434" : "http://host.docker.internal:11434";
}

// The Settings step's answers and the setting each one is saved to (user scope). The allowed folders
// (io.allowed_roots) are shown, not asked: the action API refuses that key at every scope, so `netstead setup` sets it.
const ANSWER_KEYS = {
  allowRemote: "llm.allow_remote",
  projectContext: "llm.quality.project_context",
  costGuardUsd: "assistant.cost_guard_usd",
  monthlyCapUsd: "assistant.monthly_cap_usd",
  format: "io.default_format",
  spec: "io.spec_version",
};

// The answers as the settings stand now: `values` is /api/settings' `values`.
export function initialAnswers(values) {
  return {
    allowRemote: values.llm.allow_remote,
    projectContext: values.llm.quality.project_context,
    costGuardUsd: values.assistant.cost_guard_usd,
    monthlyCapUsd: values.assistant.monthly_cap_usd ?? null,
    format: values.io.default_format,
    spec: values.io.spec_version,
  };
}

// One set_setting per answer that differs from where it started; an untouched answer writes nothing.
export function settingWrites(initial, answers) {
  return Object.entries(ANSWER_KEYS)
    .filter(([name]) => JSON.stringify(initial[name]) !== JSON.stringify(answers[name]))
    .map(([name, key]) => ({ key, value: answers[name] }));
}

// Whether the AI step's answer counts as a change, so that its model and its default for what may leave this computer
// are written. A fresh install (no setup state and no model chosen: `savedChoice` null) takes the wizard's
// recommendation. Otherwise, an upgrader included, only an answer that differs from the saved one counts: another
// choice, or another provider than `savedProvider` (the saved [select] provider). No choice is the same as "none".
export function aiStepChanged({ fresh, savedChoice, choice, savedProvider = null, provider = null }) {
  if (fresh) return true;
  if ((choice ?? "none") !== (savedChoice ?? "none")) return true;
  return provider !== null && provider !== savedProvider;
}

// Whether this is a fresh install: no onboarding state yet and no model chosen (savedChoice null: unset or the stub).
export function isFreshInstall(state, savedChoice) {
  return !(state && state.setup) && savedChoice === null;
}

// The [select] pair to write after the AI step, or null. Only when the AI step changed (aiStepChanged) and the pair
// differs from `current`: clicking through keeps the model already chosen.
export function selectionWrite(current, pair, aiChanged) {
  if (!aiChanged || !pair) return null;
  if (current && current.provider === pair.provider && current.model === pair.model) return null;
  return pair;
}

// "What may leave this machine?": nothing, requests to the chosen cloud provider, or those and project notes.
export function leaveChoice(answers) {
  if (!answers.allowRemote) return "nothing";
  return answers.projectContext === "on" ? "notes" : "requests";
}

// The two settings behind a "What may leave" choice. Without notes, "on" goes back to "auto" (local models only).
export function withLeaveChoice(answers, choice) {
  if (choice === "nothing") return { ...answers, allowRemote: false };
  if (choice === "notes") return { ...answers, allowRemote: true, projectContext: "on" };
  return { ...answers, allowRemote: true, projectContext: answers.projectContext === "on" ? "auto" : answers.projectContext };
}

// The spending questions are asked only when the AI step set up a remote provider that may be used.
export function showSpending(answers, providerKind) {
  return providerKind === "remote" && answers.allowRemote !== false;
}

// Whether `url` points at this machine (mirrors netstead.config.is_local_url).
function isLocalUrl(url) {
  let host;
  try { host = new URL(url).hostname.toLowerCase(); } catch (e) { return false; }
  return host === "localhost" || host === "[::1]" || /^127(\.\d{1,3}){3}$/.test(host);
}

// The Settings step's default for llm.allow_remote from the AI step's choice: false for "Not now" and a local model,
// true for a cloud provider or a gateway off this machine, null (leave it as it is) otherwise.
export function allowRemoteFor(aiChoice, baseUrl = "") {
  if (aiChoice === "none" || aiChoice === "local") return false;
  if (aiChoice === "cloud") return true;
  if (aiChoice === "gateway") return isLocalUrl(baseUrl) ? null : true;
  return null;
}

// The Settings step's answers with the AI step's default for llm.allow_remote applied, only when the AI step changed
// (aiStepChanged): clicking through it keeps allow_remote as it is.
export function withAIDefault(answers, { aiChanged, aiChoice, baseUrl = "" }) {
  if (!aiChanged) return answers;
  const allow = allowRemoteFor(aiChoice, baseUrl);
  if (allow === false) return withLeaveChoice(answers, "nothing");
  if (allow === true && !answers.allowRemote) return withLeaveChoice(answers, "requests");
  return answers;
}

// The AI step's Test connection result line when cloud providers are off and `row` (an /api/llm/providers row) is off
// this machine: the test would only be refused, so say where to turn them on. Null when the test can run.
export function remoteOffText(allowRemote, row) {
  if (allowRemote || !row || row.local) return null;
  return "Cloud providers are off on this computer: turn them on in the next step (What may leave this computer), " +
    "then test from Language models.";
}

// Whether to open the wizard at launch from GET /api/setup/state: never once setup was finished, skipped or is
// waiting; a one-line notice instead when the server is exposed; the wizard otherwise (it says so when it can't save).
export function shouldOpen({ state, exposed }) {
  if (state && state.setup) return null;
  return exposed ? "notice" : "wizard";
}

const WAITING = { ollama: "Waiting on IT to install Ollama", key: "Waiting on an API key" };

// What the header robot's tooltip adds while setup waits on someone else; null otherwise.
export function waitingText(state) {
  return state && state.setup === "waiting" ? WAITING[state.waiting_on] || null : null;
}
