// The spotlight tour (onboarding design §4): a dimmed page with a cut-out around the step's target (a `data-tour`
// element), and a bubble in the tooltip's style with the step's one line, its ⓘ help, and icon buttons: Next (steps
// the user reads), Show me (steps the user does: it does the step for them), Skip. Escape skips. The page stays
// usable under the dim, so a doing step is done on the real controls and finishes on the real event: a hub event
// (listened to here) or an Action type in a `history` event (main.js feeds those to tourEvent). The state machine is
// tourmodel.js; the click tour's steps are tourclick.js. One tour runs at a time.
import { dispatch } from "./api.js";
import { $, esc, mountIcons, toast, topLayerHost } from "./dom.js";
import { hub } from "./hub.js";
import { placeTip } from "./tipmodel.js";
import { advance, onEvent, persisted, skip, start } from "./tourmodel.js";
import { store } from "./store.js";
import { showPanel } from "./workspaces.js";

const PAD = 6;          // px of page shown around the target
const FOLLOW_MS = 250;  // how often the cut-out follows a target that moved (a drawer opened, the window resized)

const reducedMotion = () => window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// What Show me does on the click tour's doing steps (by step id): the same Actions the controls dispatch.
const frontStreetLink = () => {
  const { attrs } = store.get();
  const i = attrs && attrs.name ? attrs.name.findIndex(n => n === "Front Street") : -1;
  return i < 0 ? null : attrs.link_id[i];
};
const focusedLink = () => { const f = store.get().focus; return f && f.table === "link" ? f.id : null; };

export const CLICK_SHOW_ME = {
  layers: () => dispatch({ type: "style", color_by: "lanes" }),
  details: () => {
    const id = frontStreetLink();
    if (id == null) throw new Error("This network has no Front Street: click any link.");
    store.set({ focus: { table: "link", id, from: "panel" } });
  },
  edit: () => {
    const id = focusedLink();
    if (id == null) throw new Error("Click a link first: its Details open on the right.");
    return dispatch({ type: "edit_cells", table: "link", ids: [id], values: { lanes: 2 } });
  },
  validate: () => $("iss-run").click(),
  card: () => dispatch({ type: "undo_edit" }),
};

let active = null;

// An event for the running tour: {history: <Action type>} (main.js, from the SSE stream) or {hub: <name>}.
export function tourEvent(event) { if (active) active.feed(event); }

const targetOf = step => document.querySelector(`[data-tour="${CSS.escape(step.target)}"]`);

// A target inside a closed drawer pane: open its panel first (as a click on its rail tab does), then bring it into view.
function reveal(el) {
  const pane = el.closest(".dock-pane[data-panel]");
  if (pane && pane.hidden) showPanel(pane.dataset.panel);
  requestAnimationFrame(() => el.scrollIntoView({ block: "nearest", inline: "nearest", behavior: reducedMotion() ? "auto" : "smooth" }));
}

function buildUI() {
  const root = document.createElement("div");
  root.id = "tour";
  root.innerHTML = '<div class="tour-hole" aria-hidden="true"></div>' +
    '<div class="tour-bubble" role="dialog" aria-modal="false" aria-labelledby="tour-text" tabindex="-1">' +
    '<p id="tour-text"></p><div class="tour-foot"><span class="tour-count diag"></span><span class="tour-btns"></span></div></div>';
  if (reducedMotion()) root.classList.add("still");
  return root;
}

const button = (act, iconName, tip) =>
  `<button class="iconbtn" data-act="${act}" data-icon="${iconName}" data-tip="${esc(tip)}" aria-label="${esc(tip)}"></button>`;

// Run `steps` (tourmodel.js steps) from `resumeAt`. `onPersist(value)` gets "step:<n>", "done" or "skipped" whenever
// that changes; `showMe` maps a step id to the function its Show me button runs (steps without one show none).
// Returns {stop()}, which removes the tour without persisting anything.
export function runTour(steps, { resumeAt = 0, onPersist = () => {}, showMe = CLICK_SHOW_ME } = {}) {
  if (active) active.stop();
  let state = start(steps, resumeAt), offHub = null, timer = null, shownIndex = -1;
  const root = buildUI(), hole = root.querySelector(".tour-hole"), bubble = root.querySelector(".tour-bubble");
  topLayerHost(root);

  const place = () => {
    if (state.status !== "running") return;
    const el = targetOf(state.steps[state.index]);
    const r = el && el.getClientRects().length ? el.getBoundingClientRect() : null;
    const vw = document.documentElement.clientWidth, vh = document.documentElement.clientHeight;
    root.classList.toggle("no-target", !r);
    const box = r ? { left: r.left - PAD, top: r.top - PAD, right: r.right + PAD, bottom: r.bottom + PAD }
      : { left: vw / 2, top: vh / 2, right: vw / 2, bottom: vh / 2 };
    Object.assign(hole.style, { left: `${box.left}px`, top: `${box.top}px`,
      width: `${box.right - box.left}px`, height: `${box.bottom - box.top}px` });
    const b = bubble.getBoundingClientRect();
    const at = placeTip(box, { width: b.width, height: b.height }, { width: vw, height: vh }, { prefer: "right", gap: 10 });
    bubble.style.left = `${at.left}px`;
    bubble.style.top = `${at.top}px`;
  };

  const draw = () => {
    const step = state.steps[state.index], last = state.index === state.steps.length - 1;
    bubble.querySelector("p").innerHTML = esc(step.text) + (step.tip
      ? ` <button class="iconbtn tour-info" data-icon="info" data-tip="${esc(step.tip)}" aria-label="${esc(step.tip)}"></button>` : "");
    bubble.querySelector(".tour-count").textContent = `${state.index + 1} / ${state.steps.length}`;
    const doing = step.finish !== "next";
    bubble.querySelector(".tour-btns").innerHTML =
      (doing && showMe[step.id] ? button("show", "mouse-pointer-click", "Show me") : "") +
      (doing ? "" : last ? button("next", "check-circle", "Done") : button("next", "arrow-right", "Next")) +
      (last ? "" : button("skip", "skip-forward", "Skip the tour"));
    mountIcons(bubble);
    if (offHub) offHub();
    offHub = doing && step.finish.hub ? hub.on(step.finish.hub, () => feed({ hub: step.finish.hub })) : null;
    const el = targetOf(step);
    if (el) reveal(el);
    place();
    bubble.focus({ preventScroll: true });
  };

  const close = () => {
    clearInterval(timer);
    if (offHub) offHub();
    document.removeEventListener("keydown", onKey);
    window.removeEventListener("resize", place);
    root.remove();
    if (active === handle) active = null;
  };

  const set = next => {
    if (next === state) return;
    state = next;
    onPersist(persisted(state));
    if (state.status !== "running") { close(); return; }
    if (state.index !== shownIndex) { shownIndex = state.index; draw(); }
  };

  const feed = event => set(onEvent(state, event));

  async function runShowMe(step) {
    try { await showMe[step.id](); } catch (e) { toast(e.message); }
  }

  bubble.onclick = e => {
    const b = e.target.closest("button[data-act]");
    if (!b) return;
    const act = b.dataset.act;
    if (act === "next") set(advance(state));
    else if (act === "skip") set(skip(state));
    else if (act === "show") runShowMe(state.steps[state.index]);
  };
  // Escape skips, unless something on the page used it first (a field being edited cancels and stops it there).
  function onKey(e) { if (e.key === "Escape" && !e.defaultPrevented) set(skip(state)); }
  document.addEventListener("keydown", onKey);
  window.addEventListener("resize", place);
  timer = setInterval(place, FOLLOW_MS);

  const handle = { feed, stop: close };
  active = handle;
  onPersist(persisted(state));
  if (state.status === "running") { shownIndex = state.index; draw(); } else close();
  return { stop: close };
}
