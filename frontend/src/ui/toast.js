// Small, non-blocking notifications (top-centre), used for milestones and feedback.
import { icon } from "./icons.js";

const ICON = {
  info: "info", success: "check", error: "info", tip: "bulb", speciation: "dna", extinction: "skull",
  multicellularity: "trophy", predation: "hunt", abiogenesis: "sparkle", intervention: "flask",
};
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

export function toast(text, { kind = "info", title = "", action = null, timeout = 5200 } = {}) {
  const host = document.getElementById("toasts");
  if (!host) return;
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.innerHTML = `<span class="t-ico">${icon(ICON[kind] || "info")}</span>
    <div class="t-body">${title ? `<b>${esc(title)}</b>` : ""}<span>${esc(text)}</span></div>
    ${action ? `<button class="t-act">${esc(action.label)}</button>` : ""}
    <button class="t-x" aria-label="Dismiss">${icon("close")}</button>`;
  host.prepend(el);
  while (host.children.length > 4) host.lastElementChild.remove();
  requestAnimationFrame(() => el.classList.add("in"));
  let timer;
  const close = () => {
    el.classList.remove("in");
    setTimeout(() => el.remove(), 250);
  };
  const arm = () => {
    clearTimeout(timer);
    timer = setTimeout(close, timeout);
  };
  el.addEventListener("mouseenter", () => clearTimeout(timer));
  el.addEventListener("mouseleave", arm);
  el.querySelector(".t-x").onclick = close;
  if (action) {
    el.querySelector(".t-act").onclick = () => {
      action.run();
      close();
    };
  }
  arm();
  return close;
}
