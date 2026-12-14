import { translate } from "./locale.js";
import { pending } from "./pending.js";
import { draw, pointsChart } from "./charts.js?v=9";

const { rows, curve } = JSON.parse(document.getElementById("quick-plot-data").textContent);
const chart = document.getElementById("fit-plot");
const controls = document.getElementById("fit-switch");

function show(mode) {
  for (const button of controls.querySelectorAll("[data-plot]")) {
    button.setAttribute("aria-pressed", String(button.dataset.plot === mode));
  }
  if (mode === "curve") return pointsChart(chart, rows, { curve, pointName: translate("Исходные точки") });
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
  new ResizeObserver(() => Plotly.Plots.resize(chart)).observe(chart);
}
const observer = new IntersectionObserver(entries => {
  if (!entries.some(entry => entry.isIntersecting)) return;
  observer.disconnect();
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
document.getElementById("fit-png").onclick = () => Plotly.downloadImage(chart, {format: "png", filename: "isotherm"});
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
document.getElementById("quick-form").addEventListener("input", () => {
  document.getElementById("fit-source").hidden = true;
  document.getElementById("fit-edited").hidden = false;
  transfer.form.elements.output.querySelector("span").textContent = translate("Предыдущий CSV");
  transfer.disabled = true;
  document.querySelector("#check-pressure").disabled = true;
  note.textContent = translate("Чтобы перенести изменённые данные, сначала обновите подбор.");
});
