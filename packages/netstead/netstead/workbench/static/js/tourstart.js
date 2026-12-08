// Starting the click tour (onboarding design §4). It runs on a copy of the sample network, never the user's: in this
// tab when nothing is open, else in a new tab served by a tour-only Workbench (POST /api/setup/tour/start says
// which). Progress goes to onboarding.json (tours.click); finishing or skipping ends the tour (POST
// /api/setup/tour/end), which closes the copy here, or stops the tour-only Workbench and closes its tab.
import { getJSON, sendJSON } from "./api.js";
import { toast } from "./dom.js";
import { hub } from "./hub.js";
import { store } from "./store.js";
import { runTour } from "./tour.js";
import { clickTour } from "./tourclick.js";
import { resumeIndex } from "./tourmodel.js";

// The tour-only Workbench's tab opens at /?tour=click.
const inTourTab = () => new URLSearchParams(window.location.search).get("tour") === "click";

export function wireTourStart() {
  hub.on("core.tour_requested", e => { if (e && e.tour === "click") requestClickTour(); });
}

// main.js calls this after the first state load: the tour-only Workbench's tab starts the tour by itself.
export function startTourFromUrl() {
  if (!inTourTab()) return false;
  runClickTour().catch(e => toast(e.message));
  return true;
}

function requestClickTour() {
  // A tab opened after a fetch may be refused as a pop-up, so open it now, in the click, when a network is open
  // (the server then starts a tour-only Workbench), and point it at that Workbench once it is listening.
  const server = store.get().server;
  const tab = !inTourTab() && server && server.networks.length ? window.open("", "_blank") : null;
  if (tab) {
    tab.document.title = "Netstead tour";
    tab.document.body.textContent = "Starting the tour…";
  }
  startOnServer(tab).catch(e => { if (tab) tab.close(); toast(e.message); });
}

async function startOnServer(tab) {
  const reply = await sendJSON("POST", "/api/setup/tour/start");
  if (reply.mode === "process") {
    if (tab) { tab.opener = null; tab.location.href = reply.url; }
    else {
      const opened = window.open(reply.url, "_blank");
      if (opened) opened.opener = null; else toast(`The tour is at ${reply.url}`, "info");
    }
    return;
  }
  if (tab) tab.close();
  await runClickTour();
}

async function runClickTour() {
  const saved = await getJSON("/api/setup/state");
  const resumeAt = resumeIndex(saved.state && saved.state.tours ? saved.state.tours.click : null);
  const server = store.get().server;
  const cards = !!(server && server.plugins && "project_cards" in server.plugins);
  let writes = Promise.resolve();
  runTour(clickTour({ cards }), {
    resumeAt,
    onPersist: value => {
      writes = writes.then(() => saved.writable && persist(value)).catch(e => toast(e.message));
      if (value === "done" || value === "skipped") writes = writes.then(endTour).catch(e => toast(e.message));
    },
  });
}

// Read-modify-write of onboarding.json: only tours.click changes.
async function persist(value) {
  const { state } = await getJSON("/api/setup/state");
  const current = state || { version: 1, setup: null, waiting_on: null, tours: { click: null, chat: null } };
  await sendJSON("PUT", "/api/setup/state", { ...current, tours: { ...current.tours, click: value } });
}

async function endTour() {
  await sendJSON("POST", "/api/setup/tour/end");
  if (!inTourTab()) return;
  window.close(); // a tab the Workbench opened closes; one opened by hand stays, so say the tour is over
  toast("The tour is over. You can close this tab.", "info");
}
