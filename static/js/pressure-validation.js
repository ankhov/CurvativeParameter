import { draw } from "./charts.js";

const d = JSON.parse(document.querySelector("#pressure-validation-data").textContent);
const chart = document.querySelector("#pressure-validation-chart");
if (window.Plotly) {
  chart.hidden = false;
  draw(chart, () => ({
    data: [
      { x: d.grid, y: d.curve, mode: "lines", name: "Прогноз по Gᴱ" },
      { x: d.x, y: d.p, mode: "markers", name: "Измеренное P",
        error_y: { type: "constant", value: d.u ?? 0, visible: d.u !== null } },
    ],
    layout: {
      xaxis: { title: "x₂", range: [0, 1] }, yaxis: { title: "P, кПа", automargin: true },
      shapes: [{ type: "rect", x0: d.xmin, x1: d.xmax, yref: "paper", y0: 0, y1: 1,
        fillcolor: "rgba(90,145,130,0.14)", line: { width: 0 }, layer: "below" }],
    },
  }));
}
