import { draw, methodColor } from "./charts.js?v=13";

const chart = document.querySelector("#saved-comparison");
const measurements = document.querySelector("#show-measurements");
const series = JSON.parse(document.querySelector("#saved-series").textContent);
const colors = ["gauss", "gauss_step", "gradient", "gradient_step", "annealing"];
const rows = document.querySelectorAll(".saved-runs tbody tr");
const { quantity, unit } = chart.dataset;
const hovertemplate = "x₂ = %{x:.4f}<br>" + quantity + " = %{y:.7g} " + unit + "<extra>%{fullData.name}</extra>";

function render() {
  const data = series.flatMap((s, i) => {
    const color = methodColor(colors[i]);
    rows[i].querySelector(".swatch").style.setProperty("--swatch", color);
    const name = "№" + s.id + " · " + s.temperature.toLocaleString(document.documentElement.lang) + " K";
    const common = {name, legendgroup: String(i), hovertemplate, type: "scatter"};
    const line = {color, width: 2, dash: ["solid","dash","dot","dashdot","longdash"][i]};
    const curve = {...common, ...s.curve, line, mode: "lines"};
    const marker = {color, size: 8, symbol: ["circle","diamond","square","cross","triangle-up"][i]};
    return [curve, {...common, x: measurements.checked ? s.x : [], y: measurements.checked ? s.y : [], mode: "markers", marker, showlegend: false}];
  });
  return {data, layout: {
    uirevision: "saved-runs", showlegend: true,
    xaxis: {title: "x₂", range: [-0.02, 1.02]},
    yaxis: {title: quantity + ", " + unit, automargin: true},
  }};
}
draw(chart, render);
measurements.disabled = !chart.data;
measurements.onchange = () => draw(chart, render);
