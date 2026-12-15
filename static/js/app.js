import { prepareSelects } from "./select.js";
import { translate } from "./locale.js";
import { unitSelector } from "./units.js?v=2";
// Общее поведение всех страниц: тема, уведомления, подтверждения.

const root = document.documentElement;

function syncThemeIcons() {
  const dark = root.dataset.theme === "dark";
  document.querySelectorAll("[data-icon-light]").forEach((el) => (el.hidden = dark));
  document.querySelectorAll("[data-icon-dark]").forEach((el) => (el.hidden = !dark));
}

document.querySelector("[data-theme-toggle]")?.addEventListener("click", () => {
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  try { localStorage.setItem("theme", root.dataset.theme); } catch (e) { /* приватный режим */ }
  syncThemeIcons();
  document.dispatchEvent(new CustomEvent("themechange"));
});
syncThemeIcons();

// Уведомления Django исчезают сами, ошибки — остаются дольше
document.querySelectorAll(".toast").forEach((toast) => {
  const ttl = toast.classList.contains("alert--error") ? 9000 : 4500;
  let timer;
  function dismiss() {
    clearTimeout(timer);
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return toast.remove();
    toast.classList.add("is-leaving");
    setTimeout(() => toast.remove(), 220);
  }
  function resume() {
    clearTimeout(timer);
    if (!toast.matches(":hover, :focus-within")) timer = setTimeout(dismiss, ttl);
  }
  toast.querySelector(".toast-close").onclick = dismiss;
  toast.onmouseenter = () => clearTimeout(timer);
  toast.onmouseleave = resume;
  toast.addEventListener("focusout", () => requestAnimationFrame(resume));
  toast.addEventListener("focusin", () => clearTimeout(timer));
  resume();
});

// Keep one hint outside scrollable panels, including native modal dialogs.
const hint = document.createElement("div");
hint.id = "control-hint";
hint.setAttribute("role", "tooltip");
let trigger, hintTimer;
function hideHint() {
  clearTimeout(hintTimer);
  hint.remove();
  if (trigger?.getAttribute("aria-describedby") === hint.id) trigger.removeAttribute("aria-describedby");
  trigger = null;
}
function showHint(event) {
  const button = event.target.closest?.("button[title], button[data-hint]");
  if (!button || button.disabled || button === trigger) return;
  hideHint();
  trigger = button;
  if (button.title) {
    button.dataset.hint = button.title;
    button.removeAttribute("title");
  }
  hintTimer = setTimeout(() => {
    if (!button.isConnected) return;
    hint.textContent = button.dataset.hint;
    (button.closest("dialog, [popover]") || document.fullscreenElement || document.body).append(hint);
    if (!button.hasAttribute("aria-describedby")) button.setAttribute("aria-describedby", hint.id);
    const rect = button.getBoundingClientRect();
    const x = rect.left + (rect.width - hint.offsetWidth) / 2;
    hint.style.left = Math.max(8, Math.min(x, document.documentElement.clientWidth - hint.offsetWidth - 8)) + "px";
    hint.style.top = (rect.bottom + hint.offsetHeight + 12 < innerHeight ?
      rect.bottom + 8 : rect.top - hint.offsetHeight - 8) + "px";
  }, event.type === "focusin" ? 0 : 400);
}
for (const name of ["pointerover", "focusin"]) document.addEventListener(name, showHint);
for (const name of ["pointerout", "focusout"]) document.addEventListener(name, e => {
  if (trigger?.contains(e.target) && !trigger.contains(e.relatedTarget)) hideHint();
});
document.addEventListener("keydown", e => { if (e.key === "Escape") hideHint(); });
document.addEventListener("pointerdown", hideHint);
document.addEventListener("scroll", () => { if (hint.isConnected) hideHint(); }, true);
window.addEventListener("resize", hideHint);

// <form data-confirm="Текст"> — подтверждение необратимых действий
document.addEventListener("submit", (e) => {
  const msg = e.target.dataset?.confirm;
  if (msg && !window.confirm(msg)) e.preventDefault();
});

const precision = document.getElementById("precision");
if (precision) {
  const key = "precision-" + document.body.dataset.owner;
  const note = document.getElementById("precision-note");
  try { precision.value = localStorage.getItem(key) || "4"; } catch {}
  document.querySelectorAll("[data-unit]").forEach(select => {
    unitSelector(select.dataset.unit, select, (_, saved) => {
      note.textContent = saved ? translate("Единицы результата сохранены. Ввод и файлы данных остаются в Дж/моль и кПа.") : translate("Браузер не разрешил сохранить настройку.");
    });
  });
  precision.onchange = () => {
    try {
      localStorage.setItem(key, precision.value);
      note.textContent = translate("Сохранено в этом браузере. Значения CSV и JSON не меняются.");
    } catch { note.textContent = translate("Браузер не разрешил сохранить настройку."); }
  };
}

// A language change navigates away from POST-only results.
if (document.body.dataset.post === "POST") {
  document.querySelector(".language-switch")?.addEventListener("submit", event => {
    const prompt = root.lang === "en"
      ? "Changing language will reopen the form without the current result. Continue?"
      : "При смене языка форма откроется без текущего результата. Продолжить?";
    if (!confirm(prompt)) event.preventDefault();
  });
}

prepareSelects(document);
