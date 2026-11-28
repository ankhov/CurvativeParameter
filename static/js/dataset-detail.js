import { pointsChart } from "./charts.js";
import { esc, fmt, postForm, qualityBadge } from "./result-view.js";

const ds = JSON.parse(document.getElementById("dataset-data").textContent);
const chartEl = document.getElementById("dataset-chart");
const form = document.getElementById("eval-form");
const output = document.getElementById("eval-output");
const submit = document.getElementById("eval-submit");
const caption = document.getElementById("eval-caption");

const expRows = ds.x.map((x2, i) => ({ x2, gexp: ds.g[i], boundary: false }));

function draw() {
  pointsChart(chartEl, expRows);
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = new FormData(form);
  for (const k of ["a12", "a21"]) body.set(k, String(body.get(k)).trim().replace(",", "."));
  if (!body.get("a12") || !body.get("a21")) {
    output.innerHTML = `<p class="error-text">Укажите оба параметра.</p>`;
    return;
  }
  submit.disabled = true;
  submit.innerHTML = `<span class="spinner"></span> Расчёт…`;
  try {
    const data = await postForm(form.action, body);
    const name = `A₁₂ = ${fmt(data.params.a12, 3)}, A₂₁ = ${fmt(data.params.a21, 3)}`;
    pointsChart(chartEl, data.rows, data.curve, name);
    caption.textContent = name;
    const m = data.metrics;
    output.innerHTML = `
      <div class="stats" style="grid-template-columns:1fr 1fr">
        <div class="stat"><div class="stat__label">δ̄ ${qualityBadge(m.mean_rel)}</div><div class="stat__value">${fmt(m.mean_rel, 2)}<span class="stat__unit">%</span></div></div>
        <div class="stat"><div class="stat__label"><span class="nowrap">|ΔG<sup>E</sup>|</span></div><div class="stat__value">${fmt(m.mean_abs, 1)}<span class="stat__unit">Дж/моль</span></div></div>
      </div>`;
  } catch (err) {
    output.innerHTML = `<div class="alert alert--error" role="alert"><div class="alert__body">${esc(err.message)}</div></div>`;
  } finally {
    submit.disabled = false;
    submit.textContent = "Построить модель";
  }
});

window.addEventListener("load", () => {
  draw();
  if (form.a12.value && form.a21.value) form.requestSubmit();
});
