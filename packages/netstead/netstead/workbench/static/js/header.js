// Header: network switcher, the Open menu (recents, then Browse / import…), the validity light, and the Help menu
// (Documentation, Run setup again, Take the click tour). All via actions. (The utterance box is the Find panel's:
// selection.js.)
import { dispatch } from "./api.js";
import { $, esc, toast } from "./dom.js";
import { dirtyBadge, editSummary, saveIconState } from "./editmodel.js";
import { hub } from "./hub.js";
import { icon } from "./icons.js";
import { isTourCopy, recentEntries } from "./recents.js";
import { openSetup } from "./setup.js";
import { derivedTitle, networkBadge } from "./tabs.js";
import { validityState } from "./validity.js";
import { showPanel } from "./workspaces.js";
import { openWizard } from "./wizard.js";

// Recents live in this browser's localStorage: a per-user convenience that needs no server code.
// They are only shortcuts: re-opening one is a normal open_network action, checked against io.allowed_roots.
const RECENT_KEY = "netstead.workbench.recent";
const RECENT_MAX = 10;

async function run(action) {
  try { await dispatch(action); } catch (e) { toast(e.message); }
}

// A remote URL is kept without its query string or fragment (a presigned signature or SAS token must
// not sit in localStorage); re-opening a signed URL from Recent therefore needs a fresh link.
function withoutSecrets(source) {
  return /^[a-z][a-z0-9+.-]*:\/\//i.test(source) && !/^(duckdb|file):/i.test(source)
    ? source.replace(/[?#].*$/, "")
    : source;
}

function loadRecent() {
  let list;
  try { list = JSON.parse(localStorage.getItem(RECENT_KEY)) || []; } catch (e) { return []; }
  return list.map(r => {  // also scrubs entries saved before sources were cleaned (label included)
    const source = withoutSecrets(String(r.source));
    return source === r.source ? r : { source, label: String(r.label).replace(/[?#].*$/, "") };
  });
}

function saveRecent(list) {
  try { localStorage.setItem(RECENT_KEY, JSON.stringify(list)); } catch (e) { /* storage unavailable: recents aren't kept */ }
}

// The Open menu's recent entries (up to three), each a menu item that re-opens the network; its title is the path.
function renderRecents() {
  const list = recentEntries(loadRecent());
  $("open-recents").innerHTML = list.length
    ? list.map(r => `<button role="menuitem" data-path="${esc(r.path)}" title="${esc(r.path)}">${esc(r.label)}</button>`).join("")
    : '<span class="empty">No recent networks</span>';
}

// Called for every history entry (from the UI, Python, or the CLI): remember successful opens and builds, except the
// click tour's copy of the sample.
export function rememberRecent(entry) {
  if (!entry.ok) return;
  const a = entry.action;
  const raw = a.type === "open_network" ? a.source : a.type === "build_network" ? entry.result.output : null;
  if (!raw || isTourCopy(raw)) return;
  const source = withoutSecrets(raw);
  const label = a.label || (a.type === "build_network" ? a.name : source.replace(/[\\/]+$/, "").split(/[\\/]/).pop());
  saveRecent([{ source, label }, ...loadRecent().filter(r => r.source !== source)].slice(0, RECENT_MAX));
}

// A header menu: `button` toggles `menu` (role="menu"); opening focuses the first item (after onOpen redraws it).
// Arrow keys move between the items; Escape closes and returns focus to the button; a press outside closes it.
function headerMenu(button, menu, onOpen = () => {}) {
  const isOpen = () => !$(menu).hidden;
  const set = open => {
    $(menu).hidden = !open;
    $(button).setAttribute("aria-expanded", String(open));
    if (!open) return;
    onOpen();
    const first = $(menu).querySelector('[role="menuitem"]');
    if (first) first.focus();
  };
  $(button).onclick = () => set(!isOpen());
  $(menu).onkeydown = e => {
    const items = [...$(menu).querySelectorAll('[role="menuitem"]')];
    const i = items.indexOf(document.activeElement);
    if (e.key === "Escape") { e.preventDefault(); set(false); $(button).focus(); }
    else if (e.key === "ArrowDown") { e.preventDefault(); (items[i + 1] || items[0]).focus(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); (items[i - 1] || items[items.length - 1]).focus(); }
  };
  document.addEventListener("pointerdown", e => { if (isOpen() && !$(menu).parentElement.contains(e.target)) set(false); });
  return set;
}

// The validity light: the level's icon and color class, the tooltip and the accessible name, from the server state.
export function renderValidity(server) {
  const v = validityState(server), b = $("valid-light");
  b.className = `iconbtn vl-${v.level}`;
  b.innerHTML = icon(v.icon);
  b.dataset.tip = v.tip;
  b.setAttribute("aria-label", `Validation: ${v.tip}`);
}

// The Save icon shows the active network's staged count, like an unsaved-document dot (design 2a).
function renderSaveIcon(server) {
  const st = saveIconState(editSummary(server)), b = $("save-btn"), dot = $("save-count");
  dot.textContent = st.count;
  dot.hidden = !st.dirty;
  b.dataset.tip = st.tip;
  b.setAttribute("aria-label", st.tip.replace("…", ""));
}

export function renderHeader(server) {
  const sel = $("net-select");
  sel.innerHTML = server.networks.length
    ? server.networks.map(n => {
      const mark = networkBadge(n); // a clean base network's option is exactly as before
      const marks = [dirtyBadge((server.edits || {})[n.id]), mark].filter(Boolean).join(" • "); // staged changes first
      return `<option value="${esc(n.id)}"${n.id === server.active ? " selected" : ""}` +
        `${mark ? ` title="${esc(derivedTitle(n, server.networks))}"` : ""}>${esc(n.label)}${marks ? ` • ${esc(marks)}` : ""}</option>`;
    }).join("")
    : '<option value="">No network open</option>';
  sel.disabled = !server.networks.length;
  const h = server.networks.find(n => n.id === server.active);
  $("count").textContent = h ? `${h.links.toLocaleString()} links · ${h.nodes.toLocaleString()} nodes` : "";
  renderValidity(server);
  renderSaveIcon(server);
}

export function wireHeader() {
  $("net-select").onchange = e => run({ type: "set_active_network", net_id: e.target.value });
  const setOpenMenu = headerMenu("open-wizard", "open-menu", renderRecents);
  $("open-menu").onclick = e => {
    const item = e.target.closest('[role="menuitem"]');
    if (!item) return;
    setOpenMenu(false);
    if (item.id === "open-browse") { openWizard(); return; }
    const r = recentEntries(loadRecent(), RECENT_MAX).find(x => x.path === item.dataset.path);
    if (r) run({ type: "open_network", source: r.path, label: r.label });
  };
  const setHelpMenu = headerMenu("help-link", "help-menu");
  $("help-menu").onclick = e => {
    const item = e.target.closest('[role="menuitem"]');
    if (!item) return;
    setHelpMenu(false); // Documentation is a link: it opens the docs in a new tab
    if (item.id === "help-setup") openSetup().catch(err => toast(err.message));
    if (item.id === "help-tour") hub.emit("core.tour_requested", { tour: "click" });
  };
  $("valid-light").onclick = () => showPanel("validate");
}
