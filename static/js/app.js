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
