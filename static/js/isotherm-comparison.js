import { translate } from "./locale.js";
import { draw, methodColor } from "./charts.js?v=13";

const form = document.querySelector("#compare-form");
const result = document.querySelector("#comparison-result");
form.addEventListener("change", event => {
  if (event.target.name === "second") {
    form.elements.ordered.checked = false;
    document.querySelector("#second-system").textContent = event.target.selectedOptions[0]?.dataset.system || "";
  }
  if (result) result.hidden = true;
});
const chart = document.querySelector("#isotherm-comparison");
if (chart) {
  const series = JSON.parse(document.querySelector("#compare-data").textContent);
  chart.hidden = false;
  draw(chart, () => {
    const traces = series.flatMap((s, i) => {
      const color = methodColor(i ? "gauss_step" : "gauss");
      const temp = s.temperature.toLocaleString(document.documentElement.lang) + " K";
      return [
        { x: s.grid, y: s.curve, mode: "lines", name: temp + ` ${translate("· модель")}`, line: {color, dash: i ? "dash" : "solid"} },
        { x: s.x, y: s.ge, mode: "markers", name: temp + ` ${translate("· опыт")}`, marker: {color, symbol: i ? "diamond" : "circle", size: 8} },
      ];
    });
    const lower = Math.max(...series.map(s => s.xmin));
    const upper = Math.min(...series.map(s => s.xmax));
    return { data: traces, layout: {
      xaxis: { title: "x₂", range: [0, 1] }, yaxis: { title: translate("Gᴱ, Дж/моль"), automargin: true },
      shapes: lower < upper ? [{ type: "rect", x0: lower, x1: upper, yref: "paper", y0: 0, y1: 1,
        fillcolor: "rgba(128,128,128,0.14)", line: {width: 0}, layer: "below" }] : [],
    }};
  });
}
