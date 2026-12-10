// The header robot's status: ready (green), offline pattern parser only (yellow), or not available (red).
// Import-free and DOM-free: unit-tested under node (tests/test_workbench_js.py). The color says whether the chosen
// provider and model can answer; whether data leaves this machine is the tooltip's job (privacy), never the color.

export const LLM_STATES = ["ready", "offline", "unavailable"];

// Why a provider cannot answer, in a short clause: the server's own reason when it gave one, else the likely cause.
function whyUnavailable(row, provider) {
  if (!row) return `${provider} is not set up`;
  if (row.error) return String(row.error).replace(/\.+$/, "");
  if (row.kind === "local") return `${row.label} is not running`;
  return row.configured ? `${row.label} is not available` : `no ${row.label} API key is set`;
}

// {state, name, phrase, text}: `row` is the provider's /api/llm/providers row (null for the stub or an unknown
// provider), `model` the model id shown in the picker, `modelMissing` true when a local provider does not have
// that model installed, `privacy` the sentence on what leaves this machine, and `waiting` what setup is waiting on
// (setupmodel.js waitingText), both appended to the tooltip.
export function llmStatus({ provider, row = null, model = "", modelMissing = false, privacy = "", waiting = null }) {
  const notes = [privacy, waiting && `${waiting}.`].filter(Boolean).join(" ");
  if (provider === "stub") {
    const name = "Offline (pattern)";
    return finish("offline", name, "offline pattern parser only", notes);
  }
  const name = `${row ? row.label : provider}${model ? ` · ${model}` : ""}`;
  if (!row || !row.usable) return finish("unavailable", name, `not available: ${whyUnavailable(row, provider)}`, notes);
  if (modelMissing) {
    const pull = row.kind === "local" && model ? `; run: ollama pull ${model}` : "";
    return finish("unavailable", name, `not available: ${model || "the model"} is not installed${pull}`, notes);
  }
  return finish("ready", name, "ready", notes);
}

// Whether the chosen pair differs from the one last shown (`shownKey`, "" or null before any): what the panes that
// describe the chosen model (the Assistant's note and usage) must be told to re-read. Returns {key, changed}; the
// first pair seen is not a change, since the page loaded it already.
export function selectionChange(shownKey, selected) {
  const key = selected ? `${selected.provider}|${selected.model ?? ""}` : "";
  return { key, changed: shownKey != null && key !== shownKey };
}

function finish(state, name, phrase, notes) {
  const text = `Language model: ${name} — ${phrase}.${notes ? ` ${notes}` : ""}`;
  return { state, name, phrase, text };
}
