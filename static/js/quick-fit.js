import { translate } from "./locale.js";
import { pending } from "./pending.js";
import { openFigure } from "./figure.js";
import { draw, pointsChart } from "./charts.js?v=13";
import { installGuide } from "./fit-guide.js";

const { rows, curve, rt, a12, a21 } = JSON.parse(document.getElementById("quick-plot-data").textContent);
const chart = document.getElementById("fit-plot");
const controls = document.getElementById("fit-switch");
const lab = document.getElementById("fit-lab");
const sliders = [...lab.querySelectorAll("input")];
const initial = [a12, a21];
const trial = {x: curve.x, y: []};
const decimal = new Intl.NumberFormat(document.documentElement.lang, {maximumSignificantDigits: 6});
let frame;

function updateTrial() {
  const [a, b] = sliders.map((s, i) => {
    const value = initial[i] + s.valueAsNumber * Math.max(1, Math.abs(initial[i])) / 500;
    s.previousElementSibling.value = decimal.format(value);
    s.setAttribute("aria-valuetext", decimal.format(value));
    return value;
  });
  const model = x => rt * (1 - x) * x * ((1 - x) * a + x * b);
  trial.y = trial.x.map(model);
  const rmse = Math.hypot(...rows.map(r => model(r.x2) - r.gexp)) / Math.sqrt(rows.length);
  document.getElementById("lab-error").textContent = decimal.format(rmse);
}

function refreshTrial() {
  updateTrial();
  cancelAnimationFrame(frame);
  frame = requestAnimationFrame(() => {
    if (!lab.hidden && chart.data) Plotly.restyle(chart, {y: [trial.y]}, [2]);
  });
}
for (const slider of sliders) {
  slider.min = -1000;
  slider.max = 1000;
  slider.value = 0;
  slider.oninput = refreshTrial;
}
document.getElementById("lab-reset").onclick = () => {
  for (const slider of sliders) slider.value = 0;
  refreshTrial();
};

function show(mode) {
  cancelAnimationFrame(frame);
  lab.hidden = mode !== "explore";
  document.querySelector(".fit-worst").hidden = !lab.hidden;
  for (const button of controls.querySelectorAll("[data-plot]")) {
    button.setAttribute("aria-pressed", String(button.dataset.plot === mode));
  }
  if (mode === "curve") return pointsChart(chart, rows, { curve, pointName: translate("Исходные точки") });
  if (mode === "explore") {
    updateTrial();
    return pointsChart(chart, rows, {curve, trial, trialName: document.documentElement.lang === "en" ? "Trial model" : "Пробная модель"});
  }
  draw(chart, () => ({
    data: [{ type: "scatter", mode: "markers", x: rows.map(r => r.x2), y: rows.map(r => r.gmod - r.gexp),
      marker: { size: 9, color: getComputedStyle(chart).getPropertyValue("--accent").trim() },
      hovertemplate: `x₂ = %{x:.4f}<br>${translate("ΔGᴱ = %{y:+.2f} Дж/моль")}<extra></extra>` }],
    layout: { showlegend: false, xaxis: { title: "x₂", range: [0, 1] },
      yaxis: { title: translate("Gᴱ мод. − Gᴱ исх., Дж/моль"), rangemode: "tozero", automargin: true } },
  }));
}

function enableChart() {
  chart.hidden = controls.hidden = false;
  controls.addEventListener("click", e => {
    if (e.target.dataset.plot) show(e.target.dataset.plot);
  });
  show("curve");
  installGuide(show);
  const resize = new ResizeObserver(() => {
    if (!chart.isConnected) return resize.disconnect();
    if (chart.offsetWidth) Plotly.Plots.resize(chart);
  });
  resize.observe(chart);
}
const observer = new IntersectionObserver(entries => {
  if (!entries.some(entry => entry.isIntersecting)) return;
  observer.disconnect();
  if (window.Plotly?.react) return enableChart();
  const script = document.createElement("script");
  script.src = chart.dataset.src;
  const done = pending(chart, translate("Загружаем график…"), "plot");
  script.onload = () => {
    done();
    if (window.Plotly?.react) enableChart();
    else chartError();
  };
  function chartError() {
    controls.remove();
    chart.classList.add("chart-failed");
    chart.hidden = false;
    chart.textContent = translate("График не загрузился. Результаты доступны в таблице ниже.");
  }
  script.onerror = () => { done(); chartError(); };
  document.head.append(script);
});
observer.observe(document.querySelector(".fit-body"));
document.getElementById("fit-figure").onclick = () => openFigure(chart);
document.getElementById("fit-reset").onclick = () => Plotly.relayout(chart, {"xaxis.range": [0, 1], "yaxis.autorange": true});
const transfer = document.getElementById("transfer-fit");
const note = document.getElementById("transfer-note");
transfer.hidden = note.hidden = false;
transfer.addEventListener("click", () => {
  const fields = transfer.form.elements;
  try {
    sessionStorage.setItem("quick-fit-dataset", JSON.stringify({
      solution: fields.solution.value, temperature: fields.temperature.value, points: fields.points.value,
    }));
  } catch {
    note.textContent = translate("Браузер запретил временное хранение. Исходные точки можно скопировать из формы на этой странице.");
    return;
  }
  location.assign(transfer.dataset.url);
});
document.querySelector("#quick-form, #calc-form").addEventListener("input", event => {
  if (!chart.isConnected || ["method", "title"].includes(event.target.name)) return;
  document.getElementById("fit-source").hidden = true;
  document.getElementById("fit-edited").hidden = false;
  transfer.form.elements.output.querySelector("span").textContent = translate("Предыдущий CSV");
  transfer.disabled = true;
  document.querySelector("#check-pressure").disabled = true;
  note.textContent = translate("Чтобы перенести изменённые данные, сначала обновите подбор.");
});
