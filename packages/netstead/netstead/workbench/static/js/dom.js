// Small DOM helpers shared by the workbench modules.
import { icon } from "./icons.js";

export const $ = id => document.getElementById(id);

// Draw the icon each `[data-icon]` element names (an icon button, or a span before a button's text) into it.
export function mountIcons(root = document) {
  for (const el of root.querySelectorAll("[data-icon]")) el.innerHTML = icon(el.dataset.icon);
}

const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = v => String(v).replace(/[&<>"']/g, c => ESC[c]);

// A modal <dialog> sits in the browser's top layer, above everything else: a floating layer (the toast, the tooltip)
// moves into the open one to stay visible, and back to <body> after.
export function topLayerHost(el) {
  const host = document.querySelector("dialog[open]") || document.body;
  if (el.parentElement !== host) host.appendChild(el);
}

let toastTimer = null;
// `action` ({icon, tip, run}) adds one icon button after the message (a toast that offers a next step) and keeps the
// toast up longer.
export function toast(message, kind = "error", action = null) {
  const el = $("toast");
  el.textContent = message;
  if (action) {
    const b = document.createElement("button");
    b.className = "iconbtn";
    b.dataset.tip = action.tip;
    b.setAttribute("aria-label", action.tip);
    b.innerHTML = icon(action.icon);
    b.onclick = () => { el.classList.remove("show"); action.run(); };
    el.append(" ", b);
  }
  el.classList.toggle("info", kind === "info");
  topLayerHost(el);
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), action ? 15000 : 5000);
}
