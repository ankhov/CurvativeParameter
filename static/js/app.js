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
  setTimeout(() => {
    toast.classList.add("is-leaving");
    toast.addEventListener("animationend", () => toast.remove(), { once: true });
  }, ttl);
});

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
