// Tooltips for any element with a data-tip attribute. They show on hover and on keyboard focus.
export function initTips() {
  const tip = document.getElementById("tip");
  let current = null;
  let timer = null;

  const hide = () => {
    clearTimeout(timer);
    tip.classList.add("hidden");
  };

  const show = (el) => {
    const text = el.dataset.tip;
    if (!text || el.closest(".tour-layer")) return;
    tip.textContent = text;
    tip.classList.remove("hidden");
    const r = el.getBoundingClientRect();
    const t = tip.getBoundingClientRect();
    let top = r.bottom + 10;
    if (top + t.height > window.innerHeight - 8) top = r.top - t.height - 10;
    let left = r.left + r.width / 2 - t.width / 2;
    left = Math.max(8, Math.min(left, window.innerWidth - t.width - 8));
    tip.style.top = `${Math.max(8, top)}px`;
    tip.style.left = `${left}px`;
  };

  document.addEventListener("pointerover", (e) => {
    const el = e.target.closest?.("[data-tip]");
    if (el === current) return;
    // Live panels re-render often; keep an open tooltip if the new element says the same thing.
    if (el && current && !tip.classList.contains("hidden") && el.dataset.tip === tip.textContent) {
      current = el;
      return;
    }
    current = el;
    hide();
    if (el) timer = setTimeout(() => show(el), 380);
  });
  document.addEventListener("pointerdown", hide);
  document.addEventListener("keydown", (e) => e.key === "Escape" && hide());
  document.addEventListener("focusin", (e) => {
    const el = e.target.closest?.("[data-tip]");
    if (el && e.target.matches(":focus-visible")) show(el);
  });
  document.addEventListener("focusout", hide);
  window.addEventListener("scroll", hide, true);
  window.addEventListener("resize", hide);
}
