import { translate } from "./locale.js?v=2";
import { pending } from "./pending.js";
import { esc, postForm, renderCompare, renderSingle } from "./result-view.js?v=14";

import { validate } from "./points.js?v=5";
import { pointsChart } from "./charts.js?v=13";

const form = document.getElementById("calc-form");
const direct = () => form.elements.method.value === "least_squares";
function syncMethod() {
  document.getElementById("direct-note").hidden = !direct();
  document.getElementById("history-note").hidden = direct();
  form.action = form.getAttribute(direct() ? "data-direct" : "data-api");
}
form.elements.method.addEventListener("change", syncMethod);
const languageNext = document.querySelector(".language-switch [name=next]");
const originalNext = languageNext?.value;
const output = document.getElementById("calc-output");
const submit = document.getElementById("calc-submit");
const recovered = document.getElementById("recovered-run");
const recoveryKey = "pending-fit:" + document.body.dataset.owner + ":" + form.elements.mode.value;

function rememberRun(id) {
  try {
    if (id) sessionStorage.setItem(recoveryKey, id);
    else sessionStorage.removeItem(recoveryKey);
  } catch { /* The form also works with browser storage disabled. */ }
}

async function recoverRun() {
  try {
    const id = sessionStorage.getItem(recoveryKey);
    if (!id) return;
    const body = new FormData();
    body.set("recovery_id", id);
    body.set("csrfmiddlewaretoken", form.elements.csrfmiddlewaretoken.value);
    const data = await postForm(recovered.dataset.url, body);
    if (!data.result_id || sessionStorage.getItem(recoveryKey) !== id) return;
    const link = recovered.querySelector("a");
    link.href = new URL(data.result_id + "/", link.href);
    link.addEventListener("click", () => rememberRun(null), { once: true });
    recovered.hidden = false;
  } catch { /* Keep the key for another check when the connection returns. */ }
}

const manual = document.getElementById("manual-data");
const save = document.getElementById("save-dataset");
save.addEventListener("click", () => form.requestSubmit(document.getElementById("save-submit")));
const select = form.elements.dataset;
const info = document.getElementById("dataset-info");
const detail = document.getElementById("dataset-detail");
function selectSource() {
  const option = select.selectedOptions[0];
  manual.disabled = manual.hidden = Boolean(select.value);
  info.textContent = option?.dataset.info || "";
  detail.hidden = !select.value;
  if (select.value) detail.href = option.dataset.url;
  return preview();
}
select.addEventListener("change", selectSource);
let generation = 0;
let timer;
const pressure = form.elements.mode.value === "pressure";

function closeExample() {
  document.querySelector("#fit-guide:not([hidden]) [data-exit]")?.click();
  document.getElementById("fit-guide")?.remove();
  document.getElementById("start-guide")?.remove();
}

async function preview() {
  closeExample();
  const token = ++generation;
  const url = select.selectedOptions[0]?.dataset.preview;
  let points, issues = [];
  if (url) {
    output.innerHTML = `<p class="hint">${translate("Загрузка точек…")}</p>`;
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout?.(15000) });
      if (!response.ok) throw Error();
      const data = await response.json();
      points = data.x.map((x,i) => [x, data.g[i]]);
    } catch {
      if (token === generation) output.innerHTML = `<p class="hint">${translate("Не удалось загрузить точки. Попробуйте выбрать набор заново.")}</p>`;
      return;
    }
  } else {
    const file = form.elements.file?.files[0];
    const text = file && file.size <= 1048576 ? await file.text().catch(() => "") : form.elements.points.value;
    ({points, issues} = validate(text, pressure, {basis: form.elements.basis.value}));
  }
  if (token !== generation) return;
  points.sort((a,b) => a[0] - b[0]);
  output.innerHTML = `<section class="card"><div class="card__body">
    <span class="eyebrow">${translate("Исходные данные")}</span>
    <h2>${url ? esc(select.selectedOptions[0].textContent.trim()) : `${translate("Эксперимент ·")} ` + points.length + ` ${translate("точек")}`}</h2>
    ${issues.length ? '<p class="error-text">'+esc(issues.slice(0,3).join(" "))+'</p>' : ""}
    ${points.length ? '<div class="chart"></div>' : `<p class="hint">${translate("Вставьте два столбца из Excel или перетащите CSV в поле точек.")}</p><button class="btn" type="button">${translate("Заполнить пример")}</button>`}
    </div></section>`;
  if (points.length) pointsChart(output.querySelector(".chart"), points.map(([x2,gexp]) => ({x2,gexp})), {pressure});
  else if (!url && !form.elements.points.value.trim()) output.querySelector("button").onclick = () => {
    const fields = form.elements;
    fields.temperature.value ||= "298.15";
    if (pressure) { fields.p1.value ||= "5"; fields.p2.value ||= "2"; }
    const x = fields.basis.value === "x1" ? ["0.8", "0.5", "0.2"] : ["0.2", "0.5", "0.8"];
    const values = pressure ? [4.4322, 3.712, 2.7858] : [320, 500, 320];
    fields.points.value = x.map((value, i) => value + ";" + values[i]).join("\n");
    fields.points.dispatchEvent(new Event("input", {bubbles:true}));
  };
  else output.querySelector("button")?.remove();
}
const replay = document.getElementById("replay");
if (replay) {
  select.value = "";
  for (const [key,value] of Object.entries(JSON.parse(replay.textContent))) {
    if (value !== "") form.elements[key].value = value;
  }
}
// Wait for the browser to restore form values before fetching the initial series.
window.addEventListener("pageshow", async () => {
  if (generation) return;
  try {
    syncMethod();
    if (!document.getElementById("fit-result") && !document.getElementById("fit-errors")) await selectSource();
  } finally {
    if (!requestId) await recoverRun();
  }
}, { once: true });

let revision = 0;
let requestId;
form.addEventListener("input", event => {
  if (event.target.name === "title") return;
  requestId = null;
  revision++;
  if (languageNext) languageNext.value = originalNext;
  clearTimeout(timer);
  generation++;
  if (!submit.disabled && event.target !== select && !document.getElementById("fit-result")) timer = setTimeout(preview, 180);
});

function setBusy(busy) {
  save.disabled = busy;
  submit.disabled = busy;
  submit.setAttribute("aria-busy", String(busy));
  submit.querySelector("span").textContent = busy ? translate("Выполняется…") : translate("Рассчитать");
}

function showError(message) {
  output.innerHTML = `
    <div class="alert alert--error" role="alert">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5m0 3.2v.1"/></svg>
      <div class="alert__body"><div class="alert__title">${translate("Не удалось получить результат")}</div>${esc(message)}
        <div style="margin-top:10px"><button class="btn btn--sm" type="button" data-retry>${translate("Повторить")}</button></div>
      </div>
    </div>`;
  output.querySelector("[data-retry]").addEventListener("click", () => form.requestSubmit());
}

form.addEventListener("submit", async (e) => {
  if (e.submitter?.id === "save-submit") return;
  syncMethod();
  if (direct()) return;
  closeExample();
  e.preventDefault();
  if (submit.disabled) return;
  const current = revision;
  const body = new FormData(form);
  // Keep the same key for retries in this form until success or an edit.
  requestId ??= crypto.randomUUID?.() ?? Array.from(crypto.getRandomValues(new Uint8Array(16)),
    byte => byte.toString(16).padStart(2, "0")).join("");
  body.set("request_id", requestId);
  recovered.hidden = true;
  rememberRun(requestId);
  body.set("owner_id", document.body.dataset.owner);
  clearTimeout(timer);
  generation++;
  setBusy(true);
  const slow = ["annealing", "all"].includes(body.get("method"));
  const done = pending(output, slow ? translate("Выполняется расчёт с имитацией отжига…") : translate("Выполняется расчёт…"));
  const reveal = () => {
    if (window.matchMedia("(max-width: 960px)").matches || output.getBoundingClientRect().top < 0) {
      output.scrollIntoView({ block: "start" });
    }
  };
  const revealTimer = setTimeout(reveal, 220);
  try {
    const data = await postForm(form.action, body);
    rememberRun(null);
    if (current !== revision) {
      output.innerHTML = `<div class="alert alert--info">${translate("Данные изменены. Запустите расчёт заново.")}
        ${data.result_id ? `<a href="/results/${data.result_id}/">${translate("Открыть предыдущий результат")}</a>` : ""}</div>`;
      return;
    }
    (data.mode === "compare" ? renderCompare : renderSingle)(output, data);
    requestId = null;
    if (languageNext && data.result_id) languageNext.value = "/results/" + data.result_id + "/";
    if (matchMedia("(max-width:960px)").matches) {
      form.hidden = true;
      const edit = document.createElement("button");
      edit.className = "btn";
      edit.textContent = translate("Изменить параметры");
      edit.onclick = () => { form.hidden = false; edit.remove(); form.scrollIntoView(); };
      output.prepend(edit);
    }
  } catch (err) {
    if (err.status === 400 || err.status === 409) rememberRun(null);
    if (err.status === 409) requestId = null;
    if (current === revision) showError(err.message);
    else output.replaceChildren();
  } finally {
    clearTimeout(revealTimer);
    done();
    if (current === revision) reveal();
    setBusy(false);
  }
});

submit.disabled = false;
