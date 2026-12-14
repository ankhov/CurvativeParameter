// Предпросмотр точек при вводе. Только для наглядности: окончательная проверка — на сервере.
import { pointsChart } from "./charts.js?v=6";
import { esc, fmt } from "./result-view.js?v=6";

const textarea = document.getElementById("id_points");
const fileInput = document.getElementById("id_file");
const chartEl = document.getElementById("preview-chart");
const emptyEl = document.getElementById("preview-empty");
const summary = document.getElementById("preview-summary");
const issuesEl = document.getElementById("preview-issues");

function parse(text) {
  const points = [], issues = [];
  const firstLine = new Map();
  let first = true;
  text.replace(/^\uFEFF/, "").split(/\r\n|[\r\n]/).forEach((raw, i) => {
    const line = raw.replace(/^ +| +$/g, "");
    if (!line.trim() || line.trimStart().startsWith("#")) return;
    if (first) {
      first = false;
      if (/^x[2₂](?: *[;,\t] *| +)g(?:\^?e|ᴱ)(?: *,? *(?:дж\/моль|j\/mol))?$/iu.test(line)) return;
    }
    const sep = /[;\t]/.test(line) ? /[;\t]/ : line.includes(",") ? /,/ : /\s+/;
    const parts = line.split(sep).map((p) => p.trim())
      .map((p) => (sep.source === "," ? p : p.replace(",", ".")));
    if (parts.length !== 2 || parts.includes("")) {
      issues.push(`строка ${i + 1}: нужны ровно два заполненных столбца.`);
      return;
    }
    const nums = parts.map(Number);
    if (nums.some((n) => !Number.isFinite(n)) || parts.some(p => /^[-+]?0[xbo]/i.test(p))) {
      issues.push(`строка ${i + 1}: ожидаются два числа «x2; GE».`);
      return;
    }
    if (nums[0] <= 0 || nums[0] >= 1) issues.push(`строка ${i + 1}: x₂ = ${nums[0]} вне (0; 1)`);
    else {
      if (firstLine.has(nums[0])) {
        issues.push(`строка ${i + 1}: x₂ = ${nums[0]} уже указан в строке ${firstLine.get(nums[0])}`);
      } else {
        firstLine.set(nums[0], i + 1);
      }
      points.push(nums);
    }
  });
  return { points: points.sort((a, b) => a[0] - b[0]), issues };
}

function update(text) {
  const { points, issues } = parse(text);
  const has = points.length > 0;
  const min = Number(issuesEl.dataset.min);
  const max = Number(issuesEl.dataset.max);
  if (text.trim() && !issues.length && points.length < min) {
    issues.push(`Для сохранения нужно минимум ${min} точки. Введено: ${points.length}.`);
  } else if (points.length > max) {
    issues.unshift(`Допустимо до ${max} точек. Введено: ${points.length}.`);
  }
  chartEl.hidden = !has;
  emptyEl.hidden = has;
  summary.textContent = has
    ? `Точек: ${points.length} · x₂ ${fmt(points[0][0], 3)}…${fmt(points.at(-1)[0], 3)}`
    : "нет данных";
  issuesEl.hidden = !issues.length;
  issuesEl.innerHTML = issues.length
    ? `<div class="alert__body"><div class="alert__title">Проверьте набор перед сохранением</div><ul>${issues.slice(0, 6).map((s) => `<li>${esc(s)}</li>`).join("")}</ul></div>`
    : "";
  if (has) {
    pointsChart(chartEl, points.map(([x2, gexp]) => ({ x2, gexp, boundary: false })));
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
if (textarea.form.hasAttribute("data-from-quick-fit")) {
  const status = document.getElementById("transfer-status");
  status.textContent = "Точек для переноса в этой вкладке нет. Вставьте измерения или вернитесь к быстрому подбору.";
  try {
    const draft = JSON.parse(sessionStorage.getItem("quick-fit-dataset"));
    if (draft && typeof draft.points === "string" && typeof draft.solution === "string" && typeof draft.temperature === "string") {
      const fields = textarea.form.elements;
      fields.solution.value = draft.solution;
      fields.temperature.value = draft.temperature;
      fields.title.value = (draft.solution || "Изотерма") + " · " + draft.temperature + " K";
      fields.title.value = fields.title.value.slice(0, fields.title.maxLength);
      textarea.value = draft.points;
      status.textContent = "Изотерма перенесена из быстрого подбора. Проверьте название и точки перед сохранением.";
    }
    sessionStorage.removeItem("quick-fit-dataset");
  } catch {
    status.textContent = "Не удалось прочитать точки из вкладки. Их можно вставить в форму вручную.";
  }
}
window.addEventListener("load", updateSource);
