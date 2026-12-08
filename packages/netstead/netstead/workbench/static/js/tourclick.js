// The click tour's steps (onboarding design §4), as data for tourmodel.js and tour.js. Pure and DOM-free (tested
// under node: tests/test_workbench_js.py; every `target` is a data-tour attribute: tests/test_workbench_static.py).
// Each text is one line; `tip` is the ⓘ help beside it.

const CARD_TEXT = "Tick your change in Changes, then make a card from it, or undo it to discard it.";
const DISCARD_TEXT = "Undo your change to discard it. The network is back as it was.";

// `cards`: the project-cards plugin is loaded (without it the last doing step names only discarding).
export function clickTour({ cards = true } = {}) {
  return [
    { id: "map", target: "map", finish: "next",
      text: "This is the map. The rail on the left opens Find, Changes, Validate and more." },
    { id: "layers", target: "layers", finish: { history: "style" },
      text: "In Layers, set “by” to lanes to color the links by their lane count." },
    { id: "details", target: "map", finish: { hub: "core.details_shown" },
      text: "Click a link on Front Street. Its Details open on the right." },
    { id: "edit", target: "details", finish: { history: "edit_cells" },
      text: "Double-click lanes in Details and set it to 2. The field turns Staged.",
      tip: "Enter applies, Escape cancels. A staged change stays in this session until you save a copy." },
    { id: "changes", target: "changes", finish: "next",
      text: "Changes lists every edit to this network, newest first." },
    { id: "validate", target: "validate", finish: { history: "run_validation" },
      text: "Run validation to check the network with your change." },
    { id: "card", target: "card", finish: { history: ["project_cards.card_from_changes", "undo_edit"] },
      text: cards ? CARD_TEXT : DISCARD_TEXT },
    { id: "next", target: "next", finish: "next",
      text: "That's the tour. Help has the docs and this tour; Settings and the robot set up a model." },
  ];
}

export const CLICK_TOUR = clickTour();
