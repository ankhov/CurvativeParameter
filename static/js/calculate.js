import { esc, postForm, renderCompare, renderSingle } from "./result-view.js?v=6";

const form = document.getElementById("calc-form");
const output = document.getElementById("calc-output");
const submit = document.getElementById("calc-submit");
const dataset = form?.elements.dataset;
if (dataset) {
  const link = document.getElementById("cross-link");
  function updateCrossLink() {
    const url = new URL(link.href);
    if (dataset.value && !dataset.selectedOptions[0].disabled) url.searchParams.set("dataset", dataset.value);
    else url.searchParams.delete("dataset");
    link.href = url.href;
  }
  updateCrossLink();
  dataset.addEventListener("change", updateCrossLink);
  window.addEventListener("pageshow", updateCrossLink);
}

function setBusy(busy) {
  output.setAttribute("aria-busy", busy);
  submit.disabled = busy;
  submit.querySelector("span").textContent = busy ? "Выполняется…" : "Рассчитать";
}

function showLoading(method) {
  const slow = method === "annealing" || method === "all";
  output.innerHTML = `
    <div class="card"><div class="loading">
      <div class="spinner" role="progressbar" aria-label="Расчёт выполняется"></div>
      <div><strong>Выполняется расчёт…</strong>
      <p class="small faint" style="margin-top:4px">${slow ? "Имитация отжига перебирает ~15 000 состояний — это может занять несколько секунд." : "Обычно это занимает доли секунды."}</p></div>
    </div></div>`;
}

function showError(message) {
  output.innerHTML = `
    <div class="alert alert--error" role="alert">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5m0 3.2v.1"/></svg>
      <div class="alert__body"><div class="alert__title">Расчёт не выполнен</div>${esc(message)}
        <div style="margin-top:10px"><button class="btn btn--sm" type="button" data-retry>Повторить</button></div>
      </div>
    </div>`;
  output.querySelector("[data-retry]").addEventListener("click", () => form.requestSubmit());
}

form?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = new FormData(form);
  if (!body.get("dataset")) return showError("Выберите набор данных.");
  setBusy(true);
  showLoading(body.get("method"));
  try {
    const data = await postForm(form.action, body);
    (data.mode === "compare" ? renderCompare : renderSingle)(output, data);
  } catch (err) {
    showError(err.message);
  } finally {
    setBusy(false);
  }
});

if (submit) submit.disabled = false;
