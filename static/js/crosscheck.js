import { crossChart } from "./charts.js?v=6";
import { fmt, postForm } from "./result-view.js?v=6";

const form = document.querySelector("#cross-form");
const fields = form.elements;
const status = document.querySelector("#cross-status");
const results = document.querySelector("#cross-results");
const drafts = { energy: fields.points.value, pressure: "" };
let mode = fields.mode.value;
let revision = 0;
let calculated;
const empty = document.querySelector("#cross-empty");

function invalidate() {
  revision++;
  results.hidden = true;
  empty.hidden = false;
  status.textContent = "";
}
form.addEventListener("input", invalidate);
fields.mode.addEventListener("change", () => {
  drafts[mode] = fields.points.value;
  mode = fields.mode.value;
  fields.points.value = drafts[mode];
  document.querySelector("#cross-label").textContent = mode === "energy" ? "Точки x₂ и Gᴱ, Дж/моль" : "Точки x₂ и P, кПа";
});
form.addEventListener("submit", async event => {
  event.preventDefault();
  invalidate();
  const current = revision;
  const button = form.querySelector("[type=submit]");
  button.disabled = true;
  status.textContent = "Выполняется подбор параметров…";
  try {
    const data = await postForm(form.action, new FormData(form));
    if (revision !== current) return;
    calculated = data;
    results.hidden = false;
    empty.hidden = true;
    for (const key of ["pressure", "energy"]) crossChart(document.querySelector(`#${key}-chart`), data, key);
    status.textContent = `A₁₂ = ${fmt(data.params[0], 5)} · A₂₁ = ${fmt(data.params[1], 5)}`;
    const unit = data.mode === "energy" ? "Дж/моль" : "кПа";
    const precision = data.mode === "energy" ? 2 : 4;
    document.querySelector("#cross-fit").textContent = `Точек: ${data.points.length}. Среднеквадратичная ошибка: ${fmt(data.rmse, precision)} ${unit}. Наибольшее отклонение: ${fmt(data.max_error, precision)} ${unit} при x₂ = ${fmt(data.worst_x, 4)}.`;
    document.querySelector("#cross-prediction").textContent = `Для проверки прогноза ${data.mode === "energy" ? "давления" : "энергии"} нужны отдельные измерения. Исходные точки охватывают x₂ от ${fmt(data.points[0][0], 4)} до ${fmt(data.points.at(-1)[0], 4)}. За этими пределами кривая продолжается по модели.`;
  } catch (err) {
    if (revision === current) status.textContent = err.message;
  } finally {
    button.disabled = false;
  }
});
document.querySelector("#cross-download").addEventListener("click", () => {
  const rows = calculated.x.map((x, i) => [x, calculated.energy[i], calculated.pressure[i]].join(","));
  const url = URL.createObjectURL(new Blob(["x2,GE_J_per_mol,P_kPa\r\n", rows.join("\r\n")], { type: "text/csv" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "margules-curves.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
