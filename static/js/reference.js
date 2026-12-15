import { translate } from "./locale.js";
import { draw, referenceChart } from "./charts.js?v=13";
const pressure = document.getElementById("saturation-chart");
if (pressure) {
  const rows = JSON.parse(document.getElementById("pressure-data").textContent);
  draw(pressure, () => ({
    data: [{ type: "scatter", mode: "lines+markers", x: rows.map(r => r[0]), y: rows.map(r => r[1]),
      line: { color: getComputedStyle(pressure).getPropertyValue("--accent").trim() },
      hovertemplate: `${translate("%{x:.2f} K · %{y:.3f} кПа")}<extra></extra>` }],
    layout: { xaxis: { title: translate("Температура, K") }, yaxis: { title: translate("Давление насыщения, кПа"), automargin: true } },
  }));
}
const model = document.getElementById("energy-model");
if (model) {
  const temperatures = document.getElementById("model-temperature");
  const compare = document.getElementById("compare-temperature");
  const summary = document.getElementById("isotherm-summary");
  const isotherms = JSON.parse(document.getElementById("isotherms").textContent);
  const number = new Intl.NumberFormat(document.documentElement.lang, {maximumFractionDigits: 4});
  function showIsotherm(updateAddress = false) {
    const primary = isotherms[temperatures.value];
    if (compare) {
      if (compare.value === temperatures.value) compare.value = "";
      for (const option of compare.options) option.disabled = option.value === temperatures.value;
    }
    const other = compare && isotherms[compare.value];
    const series = other ? [primary, other] : [primary];
    const body = summary.querySelector("tbody");
    body.replaceChildren();
    function addRow(values, difference = false) {
      const row = body.insertRow();
      if (difference) row.className = "difference";
      values.forEach((value, index) => {
        const cell = row.insertCell();
        if (index) cell.className = "num";
        cell.textContent = typeof value === "number" ? number.format(value) : value;
      });
    }
    series.forEach(s => addRow([s.temperature, s.a12, s.a21, s.rows.length]));
    if (other) addRow([translate("Вторая − основная"), other.a12 - primary.a12, other.a21 - primary.a21, "—"], true);
    summary.hidden = false;
    const fit = document.getElementById("reference-fit");
    const fitUrl = temperatures.selectedOptions[0].dataset.fitUrl;
    fit.hidden = !fitUrl;
    if (fitUrl) fit.href = fitUrl;
    else fit.removeAttribute("href");
    referenceChart(model, series);
    if (updateAddress) {
      const params = new URLSearchParams({ t: primary.temperature });
      if (other) params.set("compare", other.temperature);
      const url = new URL(location.href);
      url.hash = params.toString();
      history.replaceState(null, "", url);
    }
  }
  function restoreSelection() {
    const params = new URLSearchParams(location.hash.slice(1));
    const indexOf = key => isotherms.findIndex(s => String(s.temperature) === params.get(key));
    temperatures.selectedIndex = Math.max(0, indexOf("t"));
    if (compare) compare.selectedIndex = 1 + indexOf("compare");
    showIsotherm();
  }
  temperatures.addEventListener("change", () => showIsotherm(true));
  compare?.addEventListener("change", () => showIsotherm(true));
  window.addEventListener("hashchange", restoreSelection);
  restoreSelection();
}

