import { draw, pointsChart } from "./charts.js?v=3";
const pressure = document.getElementById("saturation-chart");
if (pressure && window.Plotly) {
  const rows = JSON.parse(document.getElementById("pressure-data").textContent);
  draw(pressure, () => ({
    data: [{ type: "scatter", mode: "lines+markers", x: rows.map(r => r[0]), y: rows.map(r => r[1]),
      line: { color: getComputedStyle(pressure).getPropertyValue("--accent").trim() },
      hovertemplate: "%{x:.2f} K · %{y:.3f} кПа<extra></extra>" }],
    layout: { xaxis: { title: "Температура, K" }, yaxis: { title: "Давление насыщения, кПа", automargin: true } },
  }));
}
const model = document.getElementById("energy-model");
if (model) {
  const temperatures = document.getElementById("model-temperature");
  const isotherms = JSON.parse(document.getElementById("isotherms").textContent);
  function showIsotherm() {
    const {rows, curve} = isotherms[temperatures.value];
    const fit = document.getElementById("reference-fit");
    const fitUrl = temperatures.selectedOptions[0].dataset.fitUrl;
    fit.hidden = !fitUrl;
    if (fitUrl) fit.href = fitUrl;
    else fit.removeAttribute("href");
    pointsChart(model, rows, curve);
  }
  temperatures.addEventListener("change", showIsotherm);
  showIsotherm();
}

