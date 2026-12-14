// Для скрытых графиков сохраняем узел и его обработчики.
export function pending(target, label, view = "result") {
  const placeholder = document.createElement("div");
  placeholder.className = "pending";
  placeholder.setAttribute("role", "status");
  placeholder.innerHTML = `
    <div class="pending-label"><span class="spinner" aria-hidden="true"></span><span></span></div>
    ${view === "plot" ? "" : '<div class="skeleton-stats" aria-hidden="true"><i></i><i></i><i></i><i></i></div>'}
    ${view === "stats" ? "" : '<div class="pending-plot" aria-hidden="true"></div>'}`;
  placeholder.querySelector(".pending-label span:last-child").textContent = label;
  if (target.hidden) target.before(placeholder);
  else target.replaceChildren(placeholder);
  target.setAttribute("aria-busy", "true");
  return () => {
    placeholder.remove();
    target.removeAttribute("aria-busy");
  };
}
