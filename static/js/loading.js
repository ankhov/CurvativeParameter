// Запускается независимо от модулей графиков и не задерживает разбор HTML.
(() => {
  const root = document.documentElement;
  let delay, recovery;

  function clear() {
    clearTimeout(delay);
    clearTimeout(recovery);
    delete root.dataset.loading;
    document.getElementById("content")?.removeAttribute("inert");
  }

  function begin(url) {
    clear();
    const path = new URL(url, location.href).pathname;
    const layout = /^\/(login|register|data-info)/.test(path) ? "form"
      : /^\/(datasets\/new|account\/)/.test(path) ? "pair"
      : /^\/(results|datasets|reference)\/$/.test(path) || path.startsWith("/projects/") ? "list"
      : /^\/(results|datasets)\//.test(path) ? "detail"
      : "workspace";
    root.dataset.loading = "start";
    delay = setTimeout(() => {
      const header = document.querySelector(".topbar");
      const top = Math.max(0, header?.getBoundingClientRect().bottom ?? 0);
      root.style.setProperty("--loading-top", top + "px");
      root.dataset.loading = layout;
      document.getElementById("content")?.setAttribute("inert", "");
    }, 180);
    // Браузер может отменить переход без события pageshow.
    recovery = setTimeout(clear, 15000);
  }

  if (document.readyState !== "complete") {
    begin(location.href);
    window.addEventListener("load", clear, { once: true });
  }
  window.addEventListener("pageshow", clear);
  window.addEventListener("pagehide", clear);

  function localPage(url) {
    return url.origin === location.origin && !url.pathname.endsWith(".csv");
  }

  if (window.navigation) {
    navigation.addEventListener("navigate", event => {
      const url = new URL(event.destination.url);
      if (event.destination.sameDocument || event.hashChange || event.downloadRequest != null ||
          event.formData?.get("output") === "csv" || !localPage(url)) return;
      begin(url);
      event.signal.addEventListener("abort", clear, { once: true });
    });
    navigation.addEventListener("navigateerror", clear);
    return;
  }

  window.addEventListener("click", event => {
    const link = event.target.closest("a[href]");
    if (!link || event.defaultPrevented || event.button !== 0 || event.ctrlKey ||
        event.altKey || event.metaKey || event.shiftKey || link.hasAttribute("download") ||
        (link.target && link.target !== "_self")) return;
    const url = new URL(link.href);
    if (url.pathname === location.pathname && url.search === location.search && link.href.includes("#")) return;
    if (localPage(url)) begin(url);
  });
  window.addEventListener("submit", event => {
    if (event.defaultPrevented || event.submitter?.value === "csv" || event.target.target === "_blank") return;
    const url = new URL(event.submitter?.getAttribute("formaction") || event.target.action);
    if (localPage(url)) begin(url);
  });
})();
