// Workbench boot: wire modules to the store and the server's SSE stream.
import { wireActionForm } from "./actform.js";
import { loadAssistant, registerAssistantPanel, registerAssistantSettings, renderAssistant, wireAssistant } from "./assistant.js";
import { getBuffer, getJSON, netPath, subscribe } from "./api.js";
import { wirePalette } from "./cmdpalette.js";
import { registerCoreCommands } from "./corecmds.js";
import { openContextMenu, wireContextMenus } from "./ctxmenu.js";
import { $, mountIcons, toast } from "./dom.js";
import { registerEditCommands } from "./editcmds.js";
import { onEditJob, onEditsState, registerEditPanels, renderEdits, wireEdits } from "./edits.js";
import { wireHandles } from "./handles.js";
import { rememberRecent, renderHeader, wireHeader } from "./header.js";
import { showEntry, wireHistory } from "./history.js";
import { hub } from "./hub.js";
import { markFocusedIssue, onIssuesState, registerIssueLayer, reloadIssues, renderEditWarnings, wireIssues } from "./issues.js";
import { loadJobs, onJob, wireJobs } from "./jobs.js";
import { netChange } from "./linking.js";
import { onHistoryEntry, onLLMEvent, onLLMJob, onLLMSelected, refreshLLM, renderLLMPanel, wireLLM } from "./llm.js";
import { layerRegistry } from "./layers.js";
import { fitBbox, fitLinks, fitNetwork, flyToNode, initMap, render, setBasemap } from "./map.js";
import { decodeNetwork } from "./netbuf.js";
import { populateColorby, populateNodeColorby, renderFilter, renderLegend, renderPluginLayers, syncControls, wireFilter, wirePanels } from "./panels.js";
import { commandReporters } from "./pluginload.js";
import { loadPlugins, reportPluginError } from "./plugins.js";
import { renderPluginsPanel, wirePluginsPanel } from "./pluginspanel.js";
import { registerSelectionPanel, renderSelectionPanel, wireSelectionPanel } from "./selection.js";
import { clearDetails, markStagedDetails, renderHighlights, showDetails, syncDetailsUndo, wireSide } from "./side.js";
import { cancelRelated, renderRelatedBadges, scheduleRelated } from "./related.js";
import { wireSaveDialog } from "./savedialog.js";
import { onSettingsHistory, registerSection, wireSettings } from "./settings.js";
import { initSetup, wireSetup } from "./setup.js";
import { activeSelection, store } from "./store.js";
import { onFocusChanged, onNetworkChanged, onNetworkEdited, refreshRows, restoreViewMode, syncScopeControls, tableVisible, wireTable } from "./table.js";
import { tourEvent } from "./tour.js";
import { startTourFromUrl, wireTourStart } from "./tourstart.js";
import { wireDetailsPanel } from "./detailspanel.js";
import { wireTooltip } from "./tooltip.js";
import { onWizardJob, wireWizard } from "./wizard.js";
import { registerCoreSlots, showPanel, wireWorkspaces } from "./workspaces.js";

const netKeyFor = server => {
  const h = server.networks.find(n => n.id === server.active);
  return h ? { h, key: `${h.id}@${h.version}` } : { h: null, key: null };
};
const inFlight = new Set();

async function loadActiveNetwork() {
  const { server, netKey } = store.get();
  const { h, key } = netKeyFor(server);
  if (key === netKey || inFlight.has(key)) return;
  if (!h) { store.set({ netKey: null, net: null, attrs: null, properties: [], nodeProperties: [], prop: null, nodeProp: null, marker: null }); return; }
  inFlight.add(key);
  try {
    const [buf, attrs, props, nodeProps] = await Promise.all([
      getBuffer(netPath(h.id, "network.bin")), getJSON(netPath(h.id, "network.attrs.json")), getJSON(netPath(h.id, "properties")),
      getJSON(netPath(h.id, "properties?table=node")),
    ]);
    if (netKeyFor(store.get().server).key !== key) return; // superseded while fetching
    const switched = !netKey || !netKey.startsWith(`${h.id}@`);
    const before = store.get(); // a plugin's kept highlights asked to be framed (wb.highlight's zoom): fit to them
    const zoomTo = switched && before.highlightsKeep && before.highlightsZoom ? [...before.highlights] : [];
    // Where the network opening lacks them (a card that deletes links), the network shown so far still has them.
    const framedBefore = zoomTo.length > 0 && fitLinks(zoomTo);
    store.set({ netKey: key, net: decodeNetwork(buf), attrs, properties: props.properties, nodeProperties: nodeProps.properties,
      prop: null, nodeProp: null, marker: null });
    const framed = (zoomTo.length > 0 && fitLinks(zoomTo)) || framedBefore;
    if (switched && !framed) fitNetwork({ animate: false });
  } finally {
    inFlight.delete(key);
  }
}

// A styled column the loaded table lacks (the state can name one for a moment around a switch) draws as "none":
// no fetch, no 404.
const has = (props, name) => props.some(p => p.name === name);

async function loadColorProperty() {
  const { server, net, netKey, prop, properties } = store.get();
  const name = server.style.color_by;
  if (!net || name === "none" || !has(properties, name)) { if (prop) store.set({ prop: null }); return; }
  if (prop && prop.name === name && prop.netKey === netKey) return;
  const p = await getJSON(netPath(server.active, `property/${encodeURIComponent(name)}`));
  const now = store.get();
  if (now.server.style.color_by === name && now.netKey === netKey) store.set({ prop: { ...p, netKey } });
}

// `style.node_color_by`'s column of the node table, fetched like the links' color property.
async function loadNodeColorProperty() {
  const { server, net, netKey, nodeProp, nodeProperties } = store.get();
  const name = server.style.node_color_by || "none";
  if (!net || name === "none" || !has(nodeProperties, name)) { if (nodeProp) store.set({ nodeProp: null }); return; }
  if (nodeProp && nodeProp.name === name && nodeProp.netKey === netKey) return;
  const p = await getJSON(netPath(server.active, `property/${encodeURIComponent(name)}?table=node`));
  const now = store.get();
  if (now.server.style.node_color_by === name && now.netKey === netKey) store.set({ nodeProp: { ...p, netKey } });
}

// `style.width_by`'s column, fetched like the color property (kept per decoded network version).
async function loadWidthProperty() {
  const { server, net, netKey, widthProp } = store.get();
  const name = server.style.width_by || "none";
  if (!net || name === "none") { if (widthProp) store.set({ widthProp: null }); return; }
  if (widthProp && widthProp.name === name && widthProp.netKey === netKey) return;
  const p = await getJSON(netPath(server.active, `property/${encodeURIComponent(name)}`));
  const now = store.get();
  if (now.server.style.width_by === name && now.netKey === netKey) store.set({ widthProp: { ...p, netKey } });
}

// The active network's recorded Filter as a set of matching link ids (for the map's dimming), refetched when the
// filter or the network version changes; null without a filter. A failed fetch drops the dimming (never stale ids)
// and is tried again on the next state.
let filterKey = null;
async function loadFilterIds() {
  const { server, net, netKey } = store.get();
  const f = net && server.filters ? server.filters[server.active] : null;
  const key = f ? `${netKey}|${JSON.stringify(f.where)}` : null;
  if (key === filterKey) return;
  filterKey = key;
  if (!key) { store.set({ filterIds: null }); return; }
  let j;
  try {
    j = await getJSON(netPath(server.active, "filter"));
  } catch (e) {
    if (filterKey === key) { filterKey = null; store.set({ filterIds: null }); }
    toast(`Couldn't load the filter's links: ${e.message}`);
    return;
  }
  if (filterKey === key) store.set({ filterIds: j.where ? new Set(j.link_ids) : null });
}

async function onState(server) {
  store.set({ server });
  try {
    await loadActiveNetwork();
    await Promise.all([loadColorProperty(), loadNodeColorProperty(), loadWidthProperty(), loadFilterIds()]);
  } catch (e) { toast(e.message); }
}

function onNavigate(ev) {
  if (ev.bbox) fitBbox(ev.bbox);
  else if (ev.to_network) fitNetwork();
  else if (ev.to_selection) { const sel = activeSelection(store.get()); if (sel) fitLinks(sel.link_ids); }
  else if (ev.record) { if (ev.record.table === "link") fitLinks([ev.record.id]); else flyToNode(ev.record.id); }
}

function onLinkClick(linkId) {
  const s = store.get();
  if (!s.highlightMode) { store.set({ focus: { table: "link", id: linkId, from: "map" } }); return; }
  const highlights = new Set(s.highlights);
  if (highlights.has(linkId)) highlights.delete(linkId); else highlights.add(linkId);
  store.set({ highlights });
}

function onNodeClick(nodeId) {
  if (!store.get().highlightMode) store.set({ focus: { table: "node", id: nodeId, from: "map" } });
}

// A box-select fills the highlights; with the table visible, it also becomes the table's filter.
function onBoxSelect() { if (tableVisible()) store.set({ tableScope: "highlighted" }); }

// The focused record: details (the right-hand panel opens with any focus: detailspanel.js), its map feature (fly only
// when the click came from the table), its row. `focus.from` says where the click came from: "map" (the feature is in
// view: no fly), "table", or "panel" (a finding or warning picked in Validate or Changes) which only flies there.
function onFocus(s) {
  const f = s.focus;
  store.set({ marker: null });
  if (f) {
    showDetails(f.table, f.id);
    if (f.table === "link" && f.from !== "map") fitLinks([f.id]);
    if (f.table === "node") flyToNode(f.id, { fly: f.from !== "map" });
  } else {
    clearDetails();
  }
  onFocusChanged();
}

// A newly decoded network. Another network resets the view. The same network at a new version (an edit, an undo)
// keeps focus, highlights, the table and its scope, and refreshes what depends on the data.
let shownKey = null;
function onNetKey(key) {
  const kind = netChange(shownKey, key);
  shownKey = key;
  if (kind === "same") return;
  if (kind === "edited") {
    onNetworkEdited();
    scheduleRelated();
    const s = store.get(), f = s.focus;
    if (f && focusGone(f, s.net)) store.set({ focus: null }); // the edit deleted it
    else if (f) showDetails(f.table, f.id);
    return;
  }
  cancelRelated(); onNetworkChanged();
  const keep = store.get().highlightsKeep; // a plugin set them for the network now opening (a card preview)
  store.set({ highlights: keep ? store.get().highlights : new Set(), highlightsKeep: false, highlightsZoom: false,
    focus: null, related: null, fixTarget: null, issueFocus: null });
  clearDetails(); $("iss-fixer").innerHTML = "";
}

// Whether a focused link or node is missing from the decoded network (other tables are not decoded: their
// Details say so when the record has gone).
const focusGone = (f, net) => Boolean(net) && ((f.table === "link" && !net.id2idx.has(f.id)) ||
  (f.table === "node" && !net.nodeId2idx.has(f.id)));

// A viz.* setting (from the Settings dialog, Python, or the assistant) may change the basemap: swap it in place.
async function onSettingChanged(entry) {
  const a = entry.action;
  if (!entry.ok || a.type !== "set_setting" || !/^viz(\.|$)/.test(a.key)) return;
  const cfg = await getJSON("/api/config");
  if (JSON.stringify(cfg.style) === JSON.stringify(store.get().basemap)) return;
  store.set({ basemap: cfg.style });
  setBasemap(cfg.style);
}

function wireMapButtons() {
  $("btn-fitnet").onclick = () => fitNetwork();
  $("btn-fitsel").onclick = () => { const sel = activeSelection(store.get()); if (sel) fitLinks(sel.link_ids); };
  $("btn-highlight").onclick = () => store.set({ highlightMode: !store.get().highlightMode });
}

// Server state arrives for any change (style too); the grid reloads only when the selection did.
let lastSelKey = null;
function onSelectionMaybeChanged(sel) {
  const key = JSON.stringify(sel ? [sel.net_id, sel.link_ids] : null);
  if (key === lastSelKey) return;
  lastSelKey = key;
  refreshRows({ restart: true });
}

// The table's Filtered scope lists what the recorded filter matches: reload when that filter changes.
let lastFilterKey = null;
function onFilterMaybeChanged(s) {
  const f = s.server.filters && s.server.filters[s.server.active];
  const key = JSON.stringify(f ? [s.server.active, f.where] : null);
  if (key === lastFilterKey) return;
  lastFilterKey = key;
  if (s.tableScope === "filtered") refreshRows({ restart: true });
}

function wireStore() {
  store.subscribe(["server", "net", "prop", "nodeProp", "widthProp", "filterIds", "highlights", "marker", "focus", "related", "hiddenLayers", "layerSeq"], () => render());
  store.subscribe(["layerSeq", "hiddenLayers"], s => renderPluginLayers(layerRegistry.toggleable(), s.hiddenLayers));
  store.subscribe(["server"], s => {
    renderHeader(s.server); syncControls(s.server.style); renderSelectionPanel(s);
    onSelectionMaybeChanged(activeSelection(s)); renderFilter(s.server); onFilterMaybeChanged(s);
  });
  store.subscribe(["server", "prop", "nodeProp"], s => renderLegend(s.server.style, s.prop, s.nodeProp));
  store.subscribe(["properties", "nodeProperties"], s => { populateColorby(s.properties); populateNodeColorby(s.nodeProperties); syncControls(s.server.style); });
  store.subscribe(["netKey"], s => onNetKey(s.netKey));
  store.subscribe(["focus"], s => onFocus(s));
  // New highlights change the rows of every scope but All (back to the first page); a focus only re-tints.
  store.subscribe(["highlights"], s => refreshRows({ restart: s.tableScope !== "all" }));
  store.subscribe(["focus"], () => refreshRows());
  store.subscribe(["tableScope", "relHops"], s => { syncScopeControls(s); refreshRows({ restart: true }); });
  store.subscribe(["highlights"], s => renderHighlights(s.highlights));
  store.subscribe(["focus", "highlights", "relHops"], () => scheduleRelated());
  store.subscribe(["related"], s => renderRelatedBadges(s.related));
  store.subscribe(["server"], s => onEditsState(s.server));
  store.subscribe(["server"], s => onIssuesState(s));
  store.subscribe(["issueFilter"], s => { $("iss-this").checked = s.issueFilter.thisRecord; reloadIssues({ restart: true }); });
  store.subscribe(["focus"], s => { if (s.issueFilter.thisRecord) reloadIssues({ restart: true }); });
  store.subscribe(["issueFocus"], () => markFocusedIssue());
  store.subscribe(["issues", "issueFocus"], () => render());
  store.subscribe(["issues"], () => refreshRows());
  store.subscribe(["edits"], s => renderEditWarnings(s.edits));
  store.subscribe(["edits"], () => refreshRows()); // the cell and row warning marks follow the live check
  store.subscribe(["edits"], s => renderEdits(s.edits));
  store.subscribe(["edits"], () => markStagedDetails()); // staged outlines in Details follow the change list
  store.subscribe(["assistant"], s => renderAssistant(s.assistant));
  store.subscribe(["server"], s => syncDetailsUndo(s.server));
  store.subscribe(["highlightMode"], s => { $("btn-highlight").classList.toggle("on", s.highlightMode); $("map").classList.toggle("highlighting", s.highlightMode); });
}

async function boot() {
  // Every plugin-code failure (and core's own, which only toasts) goes to the Plugins section: a passive one (a badge,
  // a layer, a `when`) once per message, a command the user ran every time.
  const { whenError, runError } = commandReporters(reportPluginError);
  mountIcons();
  registerCoreSlots();
  registerSelectionPanel();
  registerEditPanels();
  registerAssistantPanel();
  wireWorkspaces({ onError: reportPluginError });
  wireContextMenus({ onError: whenError, onRunError: runError });
  registerCoreCommands();
  registerEditCommands();
  wirePalette({ onError: whenError, onRunError: runError });
  wireActionForm();
  wireStore(); wirePanels(); wireFilter(); wireSide(); wireTable(); wireHandles(); wireTooltip(); wireDetailsPanel(); wireHeader(); wireHistory(); wireMapButtons(); wireJobs(); wireWizard(); wireLLM(); wireSettings(); wireIssues(); wireEdits(); wireSaveDialog(); wireSelectionPanel(); wireAssistant(); wireSetup(); wireTourStart();
  registerIssueLayer(); // after wireStore: the layerSeq subscription that renders Overlays is in place
  registerSection("llm", "Language models", "llm-panel", () => renderLLMPanel());
  registerAssistantSettings();
  registerSection("plugins", "Plugins", "plugins-panel", () => renderPluginsPanel());
  wirePluginsPanel();
  const [cfg, server, history] = await Promise.all([getJSON("/api/config"), getJSON("/api/state"), getJSON("/api/history")]);
  store.set({ server, basemap: cfg.style });
  await loadJobs();
  restoreViewMode();
  loadPlugins().catch(e => toast(`Plugins: ${e.message}`)); // not awaited: a slow plugin never delays the map
  onLLMSelected(() => loadAssistant()); // the Assistant's note and usage name the chosen model: re-read them now
  refreshLLM().catch(e => toast(e.message));
  // A tour-only Workbench's tab (/?tour=click) starts the click tour; otherwise, on first launch, the setup wizard
  // opens over the start screen.
  if (!startTourFromUrl()) initSetup().catch(e => toast(`Setup: ${e.message}`));
  loadAssistant();
  if (history.entries.length) showEntry(history.entries[history.entries.length - 1]);
  // Subscribe now, not on map load, so job/history events are never missed. Until the map is ready a
  // `state` event is only stored (header, panels and table render from it; the map draws nothing, as no
  // network is decoded yet); onReady then loads the network for whatever state is latest.
  // `navigate` needs the map and is dropped until then.
  let mapReady = false;
  subscribe({
    state: e => { if (mapReady) onState(e.state); else store.set({ server: e.state }); },
    history: e => { showEntry(e.entry); rememberRecent(e.entry); onHistoryEntry(e.entry); onSettingsHistory(e.entry);
      onSettingChanged(e.entry).catch(err => toast(err.message)); hub.emit("core.history", e.entry);
      if (e.entry.ok) tourEvent({ history: e.entry.action.type }); // a running tour's doing step may finish on it
    },
    navigate: e => { if (mapReady) onNavigate(e); },
    job: e => { onJob(e.job); onEditJob(e.job); onWizardJob(e.job); onLLMJob(e.job); hub.emit("core.job", e.job); },
    plugin: e => hub.emit(`${e.plugin}.${e.name}`, e.payload),
    llm: onLLMEvent,
    assistant: e => store.set({ assistant: e.assistant }),
  });
  initMap(cfg.style, {
    onLinkClick, onNodeClick, onBoxSelect,
    onLayerError: e => reportPluginError(e.owner, "layer", e.error),
    onContextMenu: (target, at) => openContextMenu("feature", target, at),
    onReady: () => { mapReady = true; return onState(store.get().server); },
  });
}

boot().catch(e => toast(e.message));
