import { translate } from "./locale.js";
import { pending } from "./pending.js";
import { pointsChart } from "./charts.js?v=13";
import { esc, fmt, postForm, rmseComparison } from "./result-view.js?v=14";

const ds = JSON.parse(document.getElementById("dataset-data").textContent);
const chartEl = document.getElementById("dataset-chart");
const form = document.getElementById("eval-form");
const output = document.getElementById("eval-output");
const submit = document.getElementById("eval-submit");
const caption = document.getElementById("eval-caption");

const initialCaption = caption.textContent;
const submitLabel = submit.textContent;
let activeRequest;

const expRows = ds.x.map((x2, i) => ({ x2, gexp: ds.g[i], boundary: false }));

function draw() {
  pointsChart(chartEl, expRows, { pressure: ds.saturation });
}

function finishRequest() {
  activeRequest();
  activeRequest = null;
  submit.disabled = false;
  submit.textContent = submitLabel;
}

function resetModel() {
  if (activeRequest) finishRequest();
  output.replaceChildren();
  if (caption.textContent !== initialCaption) {
    caption.textContent = initialCaption;
    draw();
  }
}

form.addEventListener("input", ({ target }) => {
  resetModel();
  if (target.getAttribute("aria-invalid") === "true") {
    target.setAttribute("aria-invalid", "false");
    target.setAttribute("aria-describedby", "parameter-hint");
    document.getElementById(target.id + "-error").hidden = true;
  }
});

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  resetModel();
  const body = new FormData(form);
  let firstInvalid;
  for (const field of form.querySelectorAll("input[inputmode=decimal]")) {
    const value = field.value.trim().replace(",", ".");
    const number = Number(value);
    const message = !value ? translate("Введите значение параметра.")
      : !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(value) ? translate("Введите число, например 1,25.")
      : Math.abs(number) > 50 ? translate("Допустимый диапазон — от −50 до 50.") : "";
    const error = document.getElementById(field.id + "-error");
    error.textContent = message;
    error.hidden = !message;
    field.setAttribute("aria-describedby", message ? error.id : "parameter-hint");
    field.setAttribute("aria-invalid", String(Boolean(message)));
    if (message) firstInvalid ??= field;
    body.set(field.name, value);
  }
  if (firstInvalid) {
    firstInvalid.focus();
    return;
  }
  submit.disabled = true;
  submit.textContent = translate("Расчёт…");
  const done = pending(output, translate("Проверяем параметры…"), "stats");
  // An edited pair can be submitted while the previous request is still in flight.
  activeRequest = done;
  try {
    const data = await postForm(form.action, body);
    if (activeRequest !== done) return;
    const name = `A₁₂ = ${fmt(data.params.a12, 3)}, A₂₁ = ${fmt(data.params.a21, 3)}`;
    pointsChart(chartEl, data.rows, { curve: data.curve, curveName: name, pressure: ds.saturation });
    caption.textContent = name;
    const m = data.metrics;
    output.innerHTML = `
      <div class="stats">
        <div class="stat"><div class="stat__label">${translate("Средняя отн. погрешность")}</div><div class="stat__value">${fmt(m.mean_rel, 2)}<span class="stat__unit">%</span></div></div>
        <div class="stat"><div class="stat__label">${translate("Средняя абс. погрешность")}</div><div class="stat__value">${fmt(m.mean_abs, ds.saturation ? 4 : 1)}<span class="stat__unit">${ds.saturation ? translate("кПа") : translate("Дж/моль")}</span></div></div>
        ${rmseComparison(m)}
      </div>`;
  } catch (err) {
    if (activeRequest !== done) return;
    output.innerHTML = `<div class="alert alert--error" role="alert"><div class="alert__body">${esc(err.message)}</div></div>`;
  } finally {
    if (activeRequest === done) finishRequest();
  }
});

window.addEventListener("load", () => {
  draw();
  if (form.a12.value && form.a21.value) form.requestSubmit();
});
