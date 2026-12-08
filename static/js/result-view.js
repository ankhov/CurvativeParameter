// Отрисовка результата расчёта (одиночного и сравнения методов) из JSON API.
import { convergenceChart, fitChart, methodColor, resize, residualChart } from "./charts.js";

export const QUALITY_LIMIT = 7; // %, критерий научного руководителя

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));

export function fmt(v, digits = 2) {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return Number(v).toLocaleString("ru-RU", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function fmtTime(sec) {
  if (sec === null || sec === undefined) return "—";
  return sec < 1 ? `${fmt(sec * 1000, sec < 0.01 ? 2 : 1)} мс` : `${fmt(sec, 2)} с`;
}

export function qualityBadge(meanRel) {
  if (meanRel === null || meanRel === undefined) return "";
  return meanRel <= QUALITY_LIMIT
    ? `<span class="badge badge--success" title="Средняя относительная погрешность не превышает ${QUALITY_LIMIT} %">≤ ${QUALITY_LIMIT} %</span>`
    : `<span class="badge badge--warning" title="Средняя относительная погрешность больше ${QUALITY_LIMIT} %">&gt; ${QUALITY_LIMIT} %</span>`;
}

const stat = (label, value, unit = "", cls = "") =>
  `<div class="stat ${cls}"><div class="stat__label">${label}</div><div class="stat__value">${value}${unit ? `<span class="stat__unit">${unit}</span>` : ""}</div></div>`;

export function rowsTable(rows) {
  return `
    <div class="table-wrap table-scroll" role="region" aria-label="Сравнение модели с экспериментом по точкам" tabindex="0">
      <table class="table table--compact">
        <thead><tr>
          <th class="num">Мольная доля<span class="column-unit">x₂</span></th>
          <th class="num">Эксперимент<span class="column-unit">Gᴱ, Дж/моль</span></th>
          <th class="num">Модель<span class="column-unit">Gᴱ, Дж/моль</span></th>
          <th class="num">Отклонение<span class="column-unit">|ΔGᴱ|, Дж/моль</span></th>
          <th class="num">Погрешность<span class="column-unit">δ, %</span></th>
        </tr></thead>
        <tbody>${rows.map((r) => `
          <tr class="${r.boundary ? "is-boundary" : ""}" ${r.boundary ? 'title="Граничное условие: чистый компонент, Gᴱ = 0. Не входит в средние погрешности."' : ""}>
            <td class="num">${fmt(r.x2, 4)}</td>
            <td class="num">${fmt(r.gexp, 1)}</td>
            <td class="num">${fmt(r.gmod, 1)}</td>
            <td class="num">${r.boundary ? "граница" : fmt(r.abs, 1)}</td>
            <td class="num">${r.boundary ? "—" : fmt(r.rel, 2)}</td>
          </tr>`).join("")}
        </tbody>
      </table>
    </div>
    <p class="chart-note" style="padding:10px 16px">Строки x<sub>2</sub> = 0 и 1 — граничные условия модели (G<sup>E</sup> = 0 для чистых компонентов); в средние погрешности они не входят.</p>`;
}

/** Вкладки с ленивой отрисовкой графиков: скрытый график Plotly имеет нулевую ширину. */
function setupTabs(root, renderers) {
  const tabs = [...root.querySelectorAll("[role=tab]")];
  const drawn = new Set();
  const show = (tab) => {
    tabs.forEach((t) => {
      const on = t === tab;
      t.setAttribute("aria-selected", on);
      t.tabIndex = on ? 0 : -1;
      root.querySelector(`#${t.getAttribute("aria-controls")}`).hidden = !on;
    });
    const key = tab.dataset.panel;
    const el = root.querySelector(`[data-chart="${key}"]`);
    if (!drawn.has(key)) { renderers[key](el); drawn.add(key); } else resize(el);
  };
  tabs.forEach((t, i) => {
    t.addEventListener("click", () => show(t));
    t.addEventListener("keydown", (e) => {
      const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (d) { const n = tabs[(i + d + tabs.length) % tabs.length]; n.focus(); show(n); }
    });
  });
  show(tabs[0]);
}

function chartCard(id, tabs) {
  return `
    <section class="card">
      <div class="card__head">
        <div class="tabs" role="tablist" aria-label="Графики">
          ${tabs.map(([key, label]) => `<button class="tab" type="button" role="tab" id="${id}-tab-${key}" aria-controls="${id}-panel-${key}" data-panel="${key}">${label}</button>`).join("")}
        </div>
      </div>
      <div class="card__body">
        ${tabs.map(([key, , note]) => `
          <div id="${id}-panel-${key}" role="tabpanel" aria-labelledby="${id}-tab-${key}" hidden>
            <div class="chart" data-chart="${key}"></div>
            ${note ? `<p class="chart-note">${note}</p>` : ""}
          </div>`).join("")}
      </div>
    </section>`;
}

const CHART_TABS = [
  ["fit", "Модель и эксперимент", ""],
  ["residuals", "Отклонения", `Пунктир — граница ±${QUALITY_LIMIT} %.`],
  ["convergence", "Сходимость", "Значение целевой функции F (среднеквадратичное отклонение Gᴱ) по итерациям; обе оси логарифмические."],
];

export function renderSingle(container, data) {
  const m = data.metrics || {};
  const p = data.params;
  const ds = data.dataset;
  const nonConverged = data.converged === false
    ? `<div class="alert alert--error"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5m0 3.2v.1"/></svg><div class="alert__body">Достигнут лимит итераций. Параметры получены до выполнения критерия остановки.</div></div>`
    : `<p>${data.converged === true ? "Критерий остановки выполнен" : "Статус не сохранён"}</p>`;
  container.innerHTML = `
    <div class="stack" style="--gap:20px">
      <div class="row row--between">
        <div>
          <span class="eyebrow">Результат</span>
          <h2 class="row" style="gap:10px"><span class="swatch" style="--swatch:${methodColor(data.method)}"></span>${esc(data.method_label)}</h2>
          ${ds ? `<p class="muted small" style="margin-top:4px">${esc(ds.title)} · T = ${fmt(ds.temperature, 2)} K</p>` : ""}
        </div>
        <div class="row">
          ${data.result_id ? `<a class="btn btn--sm" href="/results/${data.result_id}/export.csv">Экспорт CSV</a>` : ""}
          ${ds ? `<a class="btn btn--sm" href="/datasets/${ds.id}/?a12=${p.a12}&a21=${p.a21}">Открыть набор</a>` : ""}
          ${data.result_id && data.mode === "single" ? `<a class="btn btn--sm btn--ghost" href="/results/${data.result_id}/">Сохранено в истории →</a>` : ""}
        </div>
      </div>
      ${nonConverged}
      <div class="stats">
        ${stat("A<sub>12</sub>", fmt(p.a12, 4), "", "stat--key")}
        ${stat("A<sub>21</sub>", fmt(p.a21, 4), "", "stat--key")}
        ${stat(`Средняя отн. погрешность ${qualityBadge(m.mean_rel)}`, fmt(m.mean_rel, 2), "%")}
        ${stat("Средняя абс. погрешность", fmt(m.mean_abs, 1), "Дж/моль")}
        ${stat("Макс. отн. погрешность", fmt(m.max_rel, 2), "%")}
        ${stat("Итерации", (data.iterations ?? 0).toLocaleString("ru-RU"))}
        ${stat("Время", fmtTime(data.exec_time))}
      </div>
      ${chartCard("single", CHART_TABS)}
      <section class="card card--flush">
        <div class="card__head"><h2>Сравнение с экспериментом</h2><span class="faint small">${m.n ?? "—"} точек</span></div>
        <div class="card__body">${rowsTable(data.rows)}</div>
      </section>
    </div>`;
  const runs = [data];
  setupTabs(container, {
    fit: (el) => fitChart(el, runs, data.rows),
    residuals: (el) => residualChart(el, runs),
    convergence: (el) => convergenceChart(el, runs),
  });
}

export function renderCompare(container, data) {
  const runs = data.runs;
  const best = (key) => Math.min(...runs.map((r) => r.metrics[key] ?? Infinity));
  const bestRel = best("mean_rel");
  const bestIt = Math.min(...runs.map((r) => r.iterations));
  const bestTime = Math.min(...runs.map((r) => r.exec_time));
  const mark = (v, b) => (v === b ? " cell-strong" : "");
  container.innerHTML = `
    <div class="stack" style="--gap:20px">
      <div>
        <span class="eyebrow">Сравнение методов</span>
        <h2>${esc(data.dataset.title)}</h2>
        <p class="muted small" style="margin-top:4px">T = ${fmt(data.dataset.temperature, 2)} K · ${data.dataset.x.length} точек · сравнение не сохраняется в историю</p>
      </div>
      <section class="card card--flush">
        <div class="card__body table-wrap">
          <table class="table">
            <thead><tr>
              <th>Метод</th><th class="num">A<sub>12</sub></th><th class="num">A<sub>21</sub></th>
              <th class="num">δ̄, %</th><th class="num">|ΔG<sup>E</sup>|, Дж/моль</th>
              <th class="num">RMSE, Дж/моль</th><th class="num">Итерации</th><th class="num">Время</th>
            </tr></thead>
            <tbody>${runs.map((r) => `
              <tr>
                <td class="nowrap"><span class="row" style="gap:8px"><span class="swatch" style="--swatch:${methodColor(r.method)}"></span>${esc(r.method_label)}${r.converged === false ? ' <span class="badge badge--warning">не сошёлся</span>' : ""}</span></td>
                <td class="num">${fmt(r.params.a12, 4)}</td>
                <td class="num">${fmt(r.params.a21, 4)}</td>
                <td class="num${mark(r.metrics.mean_rel, bestRel)}">${fmt(r.metrics.mean_rel, 3)}</td>
                <td class="num">${fmt(r.metrics.mean_abs, 2)}</td>
                <td class="num">${fmt(r.metrics.rmse, 2)}</td>
                <td class="num${mark(r.iterations, bestIt)}">${r.iterations.toLocaleString("ru-RU")}</td>
                <td class="num${mark(r.exec_time, bestTime)}">${fmtTime(r.exec_time)}</td>
              </tr>`).join("")}
            </tbody>
          </table>
        </div>
        <div class="card__foot chart-note">Жирным выделены лучшие значения. Все методы минимизируют одну целевую функцию, поэтому близкие A<sub>12</sub>, A<sub>21</sub> — признак корректной сходимости.</div>
      </section>
      ${chartCard("compare", CHART_TABS)}
    </div>`;
  setupTabs(container, {
    fit: (el) => fitChart(el, runs, runs[0].rows),
    residuals: (el) => residualChart(el, runs),
    convergence: (el) => convergenceChart(el, runs),
  });
}

/** POST с CSRF и разбором ошибок: всегда возвращает JSON или бросает Error с понятным текстом. */
export async function postForm(url, body) {
  let response;
  try {
    response = await fetch(url, {
      method: "POST", body,
      headers: { "X-CSRFToken": body.get("csrfmiddlewaretoken"), Accept: "application/json" },
      credentials: "same-origin",
    });
  } catch (e) {
    throw new Error("Нет соединения с сервером. Проверьте, что он запущен, и повторите.");
  }
  let data = null;
  try { data = await response.json(); } catch (e) { /* не JSON — ниже */ }
  if (!response.ok || !data) {
    throw new Error(data?.error || `Сервер вернул ошибку ${response.status}. Подробности — в журнале сервера.`);
  }
  return data;
}
