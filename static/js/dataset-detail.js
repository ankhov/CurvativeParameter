import { pointsChart } from "./charts.js";
import { esc, fmt, postForm, rmseComparison } from "./result-view.js";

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
  let firstInvalid;
  for (const field of form.querySelectorAll("input[inputmode=decimal]")) {
    const value = field.value.trim().replace(",", ".");
    const number = Number(value);
    const message = !value ? "Введите значение параметра."
      : !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(value) ? "Введите число, например 1,25."
      : Math.abs(number) > 50 ? "Допустимый диапазон — от −50 до 50." : "";
    const error = document.getElementById(field.id + "-error");
    error.textContent = message;
    error.hidden = !message;
    field.setAttribute("aria-describedby", message ? error.id + " parameter-hint" : "parameter-hint");
    field.setAttribute("aria-invalid", String(Boolean(message)));
    if (message) firstInvalid ??= field;
    body.set(field.name, value);
  }
  if (firstInvalid) {
    output.replaceChildren();
    firstInvalid.focus();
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
      <div class="stats">
        <div class="stat"><div class="stat__label">Средняя отн. погрешность</div><div class="stat__value">${fmt(m.mean_rel, 2)}<span class="stat__unit">%</span></div></div>
        <div class="stat"><div class="stat__label">Средняя абс. погрешность</div><div class="stat__value">${fmt(m.mean_abs, 1)}<span class="stat__unit">Дж/моль</span></div></div>
        ${rmseComparison(m)}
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
