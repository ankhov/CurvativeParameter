// Не выводим в интерфейс текст исключений или данные отправленной формы.
(() => {
  const offline = document.getElementById("offline-notice");
  const script = document.getElementById("script-notice");
  const session = document.getElementById("session-notice");
  const syncConnection = () => { offline.hidden = navigator.onLine; };
  syncConnection();
  window.addEventListener("offline", syncConnection);
  window.addEventListener("online", syncConnection);
  window.addEventListener("pageshow", syncConnection);
  window.addEventListener("error", event => {
    if (event.target instanceof HTMLScriptElement && !event.target.src.includes("plotly-basic")) {
      script.hidden = false;
    } else if (event instanceof ErrorEvent) {
      script.hidden = false;
    }
  }, true);
  window.addEventListener("unhandledrejection", () => { script.hidden = false; });
  document.addEventListener("sessionexpired", () => { session.hidden = false; });
  document.addEventListener("sessionactive", () => { session.hidden = true; });
  document.addEventListener("submit", event => {
    if (navigator.onLine || event.defaultPrevented ||
        ["calc-form", "eval-form", "cross-form"].includes(event.target.id)) return;
    event.preventDefault();
    syncConnection();
  }, true);
})();
