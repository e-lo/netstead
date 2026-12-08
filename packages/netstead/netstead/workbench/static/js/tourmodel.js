// The spotlight tour's state machine (onboarding design §4). Pure and DOM-free (unit-tested under node:
// tests/test_workbench_js.py); tour.js draws it and feeds it events.
//
// A step is {id, target, text, tip?, finish}: `target` names a `data-tour` attribute; `finish` is "next" (the user
// presses Next) or what finishes it by itself: {hub: name} (a client hub event) or {history: type | [types]} (an
// Action type arriving in an SSE `history` event). A TourState is {steps, index, status}, status "running", "done"
// or "skipped"; every function returns a new state.

const clampIndex = (steps, i) => (Number.isInteger(i) && i >= 0 && i < steps.length ? i : 0);

export function start(steps, resumeAt = 0) {
  return { steps, index: clampIndex(steps, resumeAt), status: steps.length ? "running" : "done" };
}

export function advance(state) {
  if (state.status !== "running") return state;
  const index = state.index + 1;
  return index < state.steps.length ? { ...state, index } : { ...state, status: "done" };
}

export function skip(state) {
  return state.status === "running" ? { ...state, status: "skipped" } : state;
}

// Whether `event` ({hub: name} or {history: type}) is what finishes `step`.
function finishes(step, event) {
  const f = step.finish;
  if (!f || f === "next") return false;
  if (f.hub) return event.hub === f.hub;
  if (f.history) return event.history != null && [].concat(f.history).includes(event.history);
  return false;
}

export function onEvent(state, event) {
  if (state.status !== "running" || !event) return state;
  return finishes(state.steps[state.index], event) ? advance(state) : state;
}

// What onboarding.json keeps for this tour: "done", "skipped" or "step:<n>" (where to resume).
export function persisted(state) {
  return state.status === "running" ? `step:${state.index}` : state.status;
}

// The step to resume at from a persisted value; a finished, skipped or unknown value starts over.
export function resumeIndex(value) {
  const m = /^step:(\d+)$/.exec(value || "");
  return m ? Number(m[1]) : 0;
}
