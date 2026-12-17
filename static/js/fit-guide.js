const en = document.documentElement.lang === "en";
const steps = [
  ["#fit-points", "curve", "Измерения", "Measurements",
    "Первый столбец — мольная доля, второй — Gᴱ. Вставьте таблицу с заголовком x1;GE kJ/mol или используйте текущий пример.",
    "The columns contain mole fraction and Gᴱ. Paste a table headed x1;GE kJ/mol or explore the current example."],
  [".fit-metrics", "curve", "Подбор", "Fit",
    "После подбора здесь появятся A₁₂ и A₂₁. RMSE показывает величину ошибки в Дж/моль. Сравнивайте её на одних и тех же точках.",
    "The fit gives A₁₂ and A₂₁. RMSE measures the error in J/mol. Compare it on the same set of points."],
  ["#fit-lab", "explore", "Пробная модель", "Trial model",
    "Сдвиньте A₁₂ и посмотрите на левую часть кривой. Затем попробуйте A₂₁ справа. Кнопка «Вернуть параметры» восстановит подбор.",
    "Move A₁₂ and watch the left side of the curve. Try A₂₁ for the right side. Reset the parameters to recover the fit."],
  [".fit-chart-frame", "residuals", "Остатки", "Residuals",
    "На графике показана разность модели и измерения. Точки выше нуля означают, что модель завышает Gᴱ.",
    "Each point shows model minus measurement. Points above zero indicate that the model overestimates Gᴱ."],
  ["#fit-figure", "curve", "Экспорт", "Export",
    "Нажмите «Экспорт», настройте оформление и выберите PDF, SVG или PNG. Под графиком можно скачать CSV и перенести точки в личный набор.",
    "Choose Export to style the figure and select PDF, SVG or PNG. Below the chart you can download CSV or transfer the points to a dataset."],
];

export function installGuide(show) {
  const start = document.getElementById("start-guide");
  const guide = document.getElementById("fit-guide");
  const next = guide.querySelector("[data-next]");
  const back = guide.querySelector("[data-back]");
  let index, target, previous;
  function close() {
    target?.classList.remove("guide-target");
    guide.hidden = true;
    show(previous);
    start.focus();
  }
  function step(i) {
    if (i === steps.length) return close();
    index = i;
    const [selector, mode, ruTitle, enTitle, ruText, enText] = steps[i];
    target?.classList.remove("guide-target");
    show(mode);
    target = document.querySelector(selector);
    target.classList.add("guide-target");
    guide.hidden = false;
    guide.querySelector("strong").textContent = (i + 1) + " / " + steps.length + " · " + (en ? enTitle : ruTitle);
    guide.querySelector("p").textContent = en ? enText : ruText;
    back.disabled = !i;
    next.textContent = i === steps.length - 1 ? (en ? "Finish" : "Готово") : (en ? "Next" : "Далее");
    target.scrollIntoView({block: "center"});
    next.focus({preventScroll: true});
  }
  start.disabled = false;
  start.onclick = () => {
    if (guide.hidden) previous = document.querySelector("[data-plot][aria-pressed=true]").dataset.plot;
    step(0);
  };
  next.onclick = () => step(index + 1);
  back.onclick = () => step(index - 1);
  guide.querySelector("[data-exit]").onclick = close;
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && !guide.hidden && !document.querySelector("dialog[open]")) close();
  });
  document.getElementById("fit-switch").addEventListener("click", event => {
    if (guide.hidden || !event.target.closest("[data-plot]")) return;
    guide.hidden = true;
    target.classList.remove("guide-target");
  });
}
