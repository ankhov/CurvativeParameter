import { translate } from "./locale.js";
// Предпросмотр точек при вводе. Только для наглядности: окончательная проверка — на сервере.
import { pointsChart } from "./charts.js?v=13";
import { esc, fmt } from "./result-view.js?v=14";

const textarea = document.getElementById("id_points");
const pressure = Boolean(textarea.form.elements.p1);
const fileInput = document.getElementById("id_file");
const chartEl = document.getElementById("preview-chart");
const emptyEl = document.getElementById("preview-empty");
const summary = document.getElementById("preview-summary");
const issuesEl = document.getElementById("preview-issues");

import { validate } from "./points.js?v=5";

function update(text) {
  const { points, issues } = validate(text, pressure, {
    min: Number(issuesEl.dataset.min), max: Number(issuesEl.dataset.max), basis: textarea.form.elements.basis.value,
  });
  points.sort((a, b) => a[0] - b[0]);
  const has = points.length > 0;
  chartEl.hidden = !has;
  emptyEl.hidden = has;
  summary.textContent = has
    ? `${translate("Точек:")} ${points.length} · x₂ ${fmt(points[0][0], 3)}…${fmt(points.at(-1)[0], 3)}`
    : translate("нет данных");
  issuesEl.hidden = !issues.length;
  issuesEl.innerHTML = issues.length
    ? `<div class="alert__body"><div class="alert__title">${translate("Проверьте набор перед сохранением")}</div><ul>${issues.slice(0, 6).map((s) => `<li>${esc(s)}</li>`).join("")}</ul></div>`
    : "";
  if (has) {
    pointsChart(chartEl, points.map(([x2, gexp]) => ({ x2, gexp, boundary: false })), { pressure });
  }
}

let timer;
textarea.addEventListener("input", () => {
  clearTimeout(timer);
  if (!fileInput.files.length) timer = setTimeout(() => update(textarea.value), 200);
});
async function updateSource() {
  clearTimeout(timer);
  const f = fileInput.files[0];
  if (!f) return update(textarea.value);
  const text = await f.text();
  if (fileInput.files[0] === f) update(text);
}
fileInput.addEventListener("change", updateSource);
textarea.form.elements.basis.addEventListener("input", updateSource);
if (textarea.form.hasAttribute("data-from-quick-fit")) {
  const status = document.getElementById("transfer-status");
  status.textContent = translate("Точек для переноса в этой вкладке нет. Вставьте измерения или вернитесь к быстрому подбору.");
  try {
    const draft = JSON.parse(sessionStorage.getItem("quick-fit-dataset"));
    if (draft && typeof draft.points === "string" && typeof draft.solution === "string" && typeof draft.temperature === "string") {
      const fields = textarea.form.elements;
      fields.solution.value = draft.solution;
      fields.temperature.value = draft.temperature;
      fields.title.value = (draft.solution || translate("Изотерма")) + " · " + draft.temperature + " K";
      fields.title.value = fields.title.value.slice(0, fields.title.maxLength);
      textarea.value = draft.points;
      status.textContent = translate("Изотерма перенесена из быстрого подбора. Проверьте название и точки перед сохранением.");
    }
    sessionStorage.removeItem("quick-fit-dataset");
  } catch {
    status.textContent = translate("Не удалось прочитать точки из вкладки. Их можно вставить в форму вручную.");
  }
}
window.addEventListener("load", updateSource);
