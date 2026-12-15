import { translate } from "./locale.js";
import { draw } from "./charts.js?v=13";

const d = JSON.parse(document.querySelector("#pressure-validation-data").textContent);
const chart = document.querySelector("#pressure-validation-chart");
if (chart) {
  chart.hidden = false;
  const view = document.querySelector("#pressure-view");
  document.querySelector("#pressure-view-field").hidden = !window.Plotly;
  function render() {
    const residual = view.value === "residual";
    draw(chart, () => ({
      data: residual ? [
        { x: d.x, y: d.residual, mode: "markers", name: translate("Прогноз − измерение"),
          error_y: { type: "constant", value: d.u ?? 0, visible: d.u !== null } },
      ] : [
        { x: d.grid, y: d.curve, mode: "lines", name: translate("Прогноз по Gᴱ") },
        { x: d.x, y: d.p, mode: "markers", name: translate("Измеренное P"),
          error_y: { type: "constant", value: d.u ?? 0, visible: d.u !== null } },
      ],
      layout: {
        xaxis: { title: "x₂", range: [0, 1] }, yaxis: { title: residual ? translate("Прогноз − измерение, кПа") : translate("P, кПа"), automargin: true, rangemode: residual ? "tozero" : "normal" },
        shapes: [{ type: "rect", x0: d.xmin, x1: d.xmax, yref: "paper", y0: 0, y1: 1,
          fillcolor: "rgba(128,128,128,0.14)", line: { width: 0 }, layer: "below" }],
      },
    }));
  }
  view.addEventListener("change", render);
  render();
}
