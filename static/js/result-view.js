import { prepareSelects } from "./select.js";
import { figureLabel, openFigure } from "./figure.js";
import { translate } from "./locale.js?v=4";
import { displayRun, unitSelector } from "./units.js?v=2";
// Отрисовка результата расчёта (одиночного и сравнения методов) из JSON API.
import { compositionView, differenceChart, convergenceChart, fitChart, resize, residualChart, selectMeasurement } from "./charts.js?v=13";

let precision = 4;
try {
  const saved = Number(localStorage.getItem("precision-" + document.body.dataset.owner));
  if ([4,6,8].includes(saved)) precision = saved;
} catch {}

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));

export function fmt(v, digits = 2) {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return Number(v).toLocaleString(document.documentElement.lang, { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function fmtTime(sec) {
  if (sec === null || sec === undefined) return "—";
  return sec < 1 ? `${fmt(sec * 1000, sec < 0.01 ? 2 : 1)} ${translate("мс")}` : `${fmt(sec, 2)} ${translate("с")}`;
}

export function rmseComparison(metrics, unit = translate("Дж/моль"), digits = 2) {
  if (metrics.minimum_rmse == null || metrics.rmse == null) return "";
  return stat(translate("RMSE модели / минимум МНК на этих точках"),
    `<span>${fmt(metrics.rmse, digits)}</span><span class="rmse-baseline"> / ${fmt(metrics.minimum_rmse, digits)}</span>`, unit, "stat--rmse");
}

const stat = (label, value, unit = "", cls = "") =>
  `<div class="stat ${cls}"><div class="stat__label">${label}</div><div class="stat__value">${value}${unit ? `<span class="stat__unit">${unit}</span>` : ""}</div></div>`;

const desktop = matchMedia("(min-width: 961px) and (pointer: fine)");

export function rowsTable(rows, pressure, unit, digits) {
  const quantity = pressure ? "P" : "Gᴱ";

  return `
    <div class="table-wrap table-scroll" role="region" aria-label="${translate("Сравнение модели с экспериментом по точкам")}" tabindex="0">
      <table class="table table--compact">
        <thead><tr>
          <th class="num">${translate("Мольная доля")}<span class="column-unit">x₂</span></th>
          <th class="num">${translate("Эксперимент")}<span class="column-unit">${quantity}, ${unit}</span></th>
          <th class="num">${translate("Модель")}<span class="column-unit">${quantity}, ${unit}</span></th>
          <th class="num">${translate("Отклонение")}<span class="column-unit">|Δ${quantity}|, ${unit}</span></th>
          <th class="num">${translate("Погрешность")}<span class="column-unit">δ, %</span></th>
        </tr></thead>
        <tbody>${rows.map((r) => `
          <tr class="${r.boundary ? "is-boundary" : ""}" ${r.boundary ? `title="${translate("Граничное условие: чистый компонент, Gᴱ = 0. Не входит в средние погрешности.")}"` : ""}>
            <td class="num">${r.boundary || !desktop.matches || !window.Plotly?.react ? fmt(r.x2, 4) :
              `<button type="button" data-pick-point aria-pressed="false" title="${translate("Выделить на графике")}">${fmt(r.x2, 4)}</button>`}</td>
            <td class="num">${fmt(r.gexp, digits)}</td>
            <td class="num">${fmt(r.gmod, digits)}</td>
            <td class="num">${r.boundary ? translate("граница") : fmt(r.abs, digits)}</td>
            <td class="num">${r.boundary ? "—" : fmt(r.rel, 2)}</td>
          </tr>`).join("")}
        </tbody>
      </table>
    </div>
    ${pressure ? "" : `<p class="chart-note" style="padding:10px 16px">${translate("Строки x")}<sub>2</sub> ${translate("= 0 и 1 — граничные условия модели (G")}<sup>E</sup> ${translate("= 0 для чистых компонентов); в средние погрешности они не входят.")}</p>`}`;
}

/** Вкладки с ленивой отрисовкой графиков: скрытый график Plotly имеет нулевую ширину. */
function setupTabs(root, renderers) {
  const tabs = [...root.querySelectorAll("[role=tab]")];
  const drawn = new Set();
  const card = tabs[0].closest(".card");
  const view = compositionView(root);
  const rangeLabel = card.querySelector("[data-x-range]");
  const format = new Intl.NumberFormat(document.documentElement.lang, { maximumSignificantDigits: 6 });
  function showRange(key) {
    rangeLabel.textContent = key !== "convergence" && view.range
      ? "x₂ · " + view.range.map(x => format.format(x)).join(" – ") : "";
  }
  function trackZoom(el) {
    const key = el.dataset.chart;
    if (key === "convergence" || !el.on) return;
    el.on("plotly_relayout", change => {
      if (el.closest("[hidden]")) return;
      if (change["xaxis.autorange"]) {
        view.range = null;
        for (const other of drawn) {
          if (other !== key && other !== "convergence") drawn.delete(other);
        }
      }
      else if ("xaxis.range" in change || "xaxis.range[0]" in change) {
        const range = el.layout.xaxis.range;
        if (!range?.every(Number.isFinite)) return;
        view.range = [...range];
      } else return;
      showRange(key);
    });
  }
  const show = (tab) => {
    tabs.forEach((t) => {
      const on = t === tab;
      t.setAttribute("aria-selected", on);
      t.tabIndex = on ? 0 : -1;
      root.querySelector(`#${t.getAttribute("aria-controls")}`).hidden = !on;
    });
    const key = tab.dataset.panel;
    const el = root.querySelector(`[data-chart="${key}"]`);
    if (!drawn.has(key)) {
      const firstDraw = !el.data;
      renderers[key](el);
      drawn.add(key);
      if (firstDraw) trackZoom(el);
    } else {
      resize(el);
      if (key !== "convergence" && el.data && view.range &&
          view.range.some((value, i) => value !== el.layout.xaxis.range?.[i])) {
        window.Plotly.relayout(el, { "xaxis.range": [...view.range] });
      }
    }
    showRange(key);
  };
  tabs.forEach((t, i) => {
    t.addEventListener("click", () => show(t));
    t.addEventListener("keydown", (e) => {
      const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (d) { const n = tabs[(i + d + tabs.length) % tabs.length]; n.focus(); show(n); }
    });
  });
  show(tabs[0]);
  const active = () => card.querySelector("[role=tabpanel]:not([hidden]) .chart");
  card.querySelector("[data-reset-zoom]").onclick = () => {
    const el = active();
    if (!el?.data) return;
    if (el.dataset.chart === "convergence") {
      window.Plotly.relayout(el, { "xaxis.autorange": true, "yaxis.autorange": true });
      return;
    }
    view.range = null;
    for (const key of ["fit", "residuals", "difference"]) drawn.delete(key);
    show(tabs.find(t => t.dataset.panel === el.dataset.chart));
  };
  card.querySelector("[data-figure]").onclick = () => openFigure(active());
  card.querySelectorAll("[data-download]").forEach(button => {
    button.onclick = () => {
      if (active()?.data) window.Plotly.downloadImage(active(), {
        format: button.dataset.download, filename: "curvative-" + active().dataset.chart, width: 1400, height: 860,
      });
    };
  });
  const expand = card.querySelector("[data-expand]");
  expand.hidden = !document.fullscreenEnabled;
  expand.onclick = () => document.fullscreenElement ? document.exitFullscreen() : card.requestFullscreen();
  card.onfullscreenchange = () => {
    expand.textContent = document.fullscreenElement ? translate("Свернуть") : translate("На весь экран");
    resize(active());
  };
  card.querySelector("[data-print]").onclick = () => window.print();
  return () => {
    drawn.clear();
    show(tabs.find(t => t.getAttribute("aria-selected") === "true"));
  };
}

function chartCard(id, tabs) {
  return `
    <section class="card chart-panel">
      <div class="card__head">
        <div class="tabs" role="tablist" aria-label="${translate("Графики")}">
          ${tabs.map(([key, label]) => `<button class="tab" type="button" role="tab" id="${id}-tab-${key}" aria-controls="${id}-panel-${key}" data-panel="${key}">${label}</button>`).join("")}
        </div>
        <span class="hint" data-x-range title="${translate("Общий диапазон состава для модели, отклонений и разности")}"></span>
      </div>
      <div class="card__body">
        <div class="point-tools chart-tools">
          <button type="button" class="btn btn--sm" data-expand>${translate("На весь экран")}</button>
          <button type="button" class="btn btn--sm" data-reset-zoom>${translate("Сбросить масштаб")}</button>
          <button type="button" class="btn btn--sm" data-figure>${figureLabel}</button>
          <button type="button" class="btn btn--sm" data-download="png">PNG</button>
          <button type="button" class="btn btn--sm" data-download="svg">SVG</button>
          <button type="button" class="btn btn--sm" data-print>${translate("Печать / PDF")}</button>
        </div>
        ${tabs.map(([key, , note]) => `
          <div id="${id}-panel-${key}" role="tabpanel" aria-labelledby="${id}-tab-${key}" hidden>
            <div class="chart" data-chart="${key}"></div>
            ${note ? `<p class="chart-note">${note}</p>` : ""}
          </div>`).join("")}
      </div>
    </section>`;
}

function chartTabs(rows) {
  const x = rows.filter(row => !row.boundary).map(row => row.x2);
  const format = value => value.toLocaleString(document.documentElement.lang, {maximumSignificantDigits: 12});
  let note = "";
  if (x.length) {
    const low = Math.min(...x), high = Math.max(...x);
    note = `${translate("Диапазон измерений")} · ${format(low)} ≤ x₂ ≤ ${format(high)}.`;
    if (low > 0 || high < 1) note += " " + translate("Затемнение показывает область за пределами измеренных составов.");
  }
  return [
    ["fit", translate("Модель и эксперимент"), note],
    ["residuals", translate("Отклонения"), translate("Ноль соответствует совпадению модели с экспериментом.")],
    ["convergence", translate("Сходимость"), translate("Значение целевой функции F (средний квадрат отклонений) по итерациям; обе оси логарифмические.")],
  ];
}

const stopLabels = {
  "cooling_complete": "Охлаждение завершено. Глобальный минимум не гарантирован.",
  "no_improvement": "Шаг по обеим координатам не уменьшает ошибку.",
  "gradient_tolerance": "Норма градиента достигла заданного допуска.",
  "step_tolerance": "Оба шага меньше заданного порога.",
  "iteration_limit": "Достигнут лимит итераций",
  "stagnation": "Шаг перестал изменять параметры. Критерий остановки не выполнен.",
  "unknown": "Причина остановки не сохранена."
};

function stopDetails({metrics}) {
  const label = stopLabels[metrics.stop_reason] || stopLabels.unknown;
  const seed = metrics.seed == null ? "" : ` · seed=${esc(String(metrics.seed))} · ${esc(metrics.rng)} · NumPy ${esc(metrics.numpy_version)}`;
  return `<p class="muted small">${translate(label)}${seed}</p>`;
}

function conversionLink(dataset, {params, converged, metrics}) {
  const query = new URLSearchParams({ temperature: dataset.temperature, a12: params.a12, a21: params.a21 });
  if (converged === false) query.set("fit_status", metrics.stop_reason === "stagnation" ? "stagnation" : "limit");
  if (dataset.saturation) {
    query.set("p1", dataset.saturation[0]);
    query.set("p2", dataset.saturation[1]);
  }
  return `<a class="btn btn--sm btn--analysis" href="/crosscheck/?${esc(query.toString())}">${translate("Построить")} ${dataset.saturation ? "Gᴱ" : "P"}(x₂)</a>`;
}

function withUnits(container, kind, render) {
  container.innerHTML = `<div class="point-tools result-units">
    <label for="result-units">${translate("Единицы результата")}</label>
    <select class="select" id="result-units"></select>
    <span class="hint">${translate("Ввод и файлы данных ·")} ${kind === "pressure" ? translate("кПа") : translate("Дж/моль")}</span>
  </div><div class="result-content"></div>`;
  const target = container.lastElementChild;
  function update(units) {
    const tab = target.querySelector('[aria-selected="true"]')?.dataset.panel;
    const metric = target.querySelector("[data-metric]")?.value;
    const base = target.querySelector("#compare-panel-difference select")?.value;
    const hidden = [...target.querySelectorAll(".method-bars button")].map(b => b.ariaPressed === "false");
    const expanded = target.querySelector("details")?.open;
    render(target, units);
    prepareSelects(container);
    if (metric) {
      const choice = target.querySelector("[data-metric]");
      choice.value = metric;
      choice.dispatchEvent(new Event("change"));
      target.querySelector("#compare-panel-difference select").value = base;
      target.querySelectorAll(".method-bars button").forEach((b,i) => { if (hidden[i]) b.click(); });
      target.querySelector("details").open = expanded;
    }
    if (tab) target.querySelector(`[data-panel="${tab}"]`).click();
  }
  update(unitSelector(kind, container.querySelector("#result-units"), update));
}

export function renderSingle(container, data) {
  withUnits(container, data.metrics?.pressure ? "pressure" : "energy",
    (target, units) => singleView(target, displayRun(data, units), units));
}

function singleView(container, data, {unit, digits, factor}) {
  const m = data.metrics || {};
  const p = data.params;
  const ds = data.dataset;
  const pressure = m.pressure;
  const measured = data.rows.filter(r => !r.boundary);
  const worst = measured.reduce((a,b) => b.abs != null && (!a || b.abs > a.abs) ? b : a, null);
  const nonConverged = data.metrics.stop_reason === "stagnation" ? `<p class="error-text">${translate(stopLabels.stagnation)}</p>` : data.converged === false
    ? `<div class="alert alert--error"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5m0 3.2v.1"/></svg><div class="alert__body">${translate("Достигнут лимит итераций. Параметры получены до выполнения критерия остановки.")}</div></div>`
    : `<p class="result-status">${data.converged === true ? translate("Критерий остановки выполнен") : translate("Статус не сохранён")}</p>`;
  container.innerHTML = `
    <div class="stack" style="--gap:20px">
      <div class="result-heading">
        <div>
          <span class="eyebrow">${translate("Результат")}</span>
          <h2 class="row" style="gap:10px;flex-wrap:nowrap"><span class="swatch" style="--swatch:${methodSwatch(data.method)}"></span>${esc(data.method_label)}</h2>
          ${pressure ? `<p class="muted small">${ds.id ? esc(ds.title) + " · " : ""}P₁⁰ = ${(pressure.saturation[0] * factor).toLocaleString(document.documentElement.lang, { maximumSignificantDigits: 12 })} ${unit} · P₂⁰ = ${(pressure.saturation[1] * factor).toLocaleString(document.documentElement.lang, { maximumSignificantDigits: 12 })} ${unit} · T = ${ds.temperature.toLocaleString(document.documentElement.lang, { maximumSignificantDigits: 12 })} K</p>` : ds ? `<p class="muted small" style="margin-top:4px">${esc(ds.title)} · T = ${fmt(ds.temperature, 2)} K</p>` : ""}
        </div>
        <div class="result-actions">
          ${data.result_id ? `<a class="btn btn--sm" href="/results/${data.result_id}/export.csv">${translate("Экспорт CSV")}</a>` : ""}
          ${ds ? conversionLink(ds, data) : ""}
          ${ds && !ds.id && data.result_id ? `<a class="btn btn--sm" href="/datasets/new/?mode=${pressure ? "pressure" : "energy"}&amp;result=${data.result_id}">${translate("Сохранить как набор")}</a>` : ""}
          ${ds?.id ? `<a class="btn btn--sm" href="/datasets/${ds.id}/?a12=${p.a12}&a21=${p.a21}">${translate("Открыть набор")}</a>` : ""}
          ${data.result_id && data.mode === "single" ? `<a class="btn btn--sm btn--ghost" href="/results/${data.result_id}/">${translate("Сохранено в истории →")}</a>` : ""}
        </div>
        ${nonConverged}
        ${["iteration_limit", "stagnation"].includes(data.metrics.stop_reason) ? "" : stopDetails(data)}
      </div>
      <div class="stats stats--result">
        ${stat("A<sub>12</sub>", fmt(p.a12, precision), "", "stat--key")}
        ${stat("A<sub>21</sub>", fmt(p.a21, precision), "", "stat--key")}
        ${stat(translate("Средняя отн. погрешность"), fmt(m.mean_rel, 2), "%")}
        ${stat(translate("Средняя абс. погрешность"), fmt(m.mean_abs, digits), unit)}
        ${pressure ? stat("RMSE", fmt(m.rmse, digits), unit) : rmseComparison(m, unit, digits)}
        ${stat(translate("Макс. отн. погрешность"), fmt(m.max_rel, 2), "%")}
        ${stat(translate("Итерации"), (data.iterations ?? 0).toLocaleString(document.documentElement.lang))}
        ${stat(translate("Время"), fmtTime(data.exec_time))}
      </div>
      ${worst ? `<button class="btn worst-point" type="button">${translate("Максимальное |Δ| ·")} ${fmt(worst.abs,digits+1)} ${unit} ${translate("при x₂ =")} ${fmt(worst.x2,4)}</button>` : ""}
      ${chartCard("single", chartTabs(data.rows))}
      <section class="card card--flush">
        <div class="card__head"><h2>${translate("Сравнение с экспериментом")}</h2><span class="faint small">${m.n ?? "—"} ${translate("точек")}</span></div>
        <div class="card__body">${rowsTable(data.rows, pressure, unit, digits)}</div>
      </section>
    </div>`;
  const rows = [...container.querySelectorAll("tbody tr:not(.is-boundary)")];
  const card = container.querySelector(".chart-panel");
  card.querySelector(".chart-tools").insertAdjacentHTML("afterend", `
    <div class="point-tools measurement" data-point-info hidden>
      <span role="status"></span>
      <button class="btn btn--sm" type="button" data-show-row>${translate("К строке")}</button>
      <button class="btn btn--sm btn--ghost" type="button" data-clear-point>${translate("Снять выделение")}</button>
    </div>`);
  const info = card.querySelector("[data-point-info]");
  const view = compositionView(container);
  function highlight(index) {
    rows.forEach((row,i) => {
      row.classList.toggle("active-point", i === index);
      row.querySelector("[data-pick-point]")?.setAttribute("aria-pressed", i === index);
    });
    selectMeasurement(container, index);
    const r = measured[index];
    info.hidden = !r;
    info.querySelector("span").textContent = r ?
      `x₂ = ${fmt(r.x2, 4)} · ${translate("Эксперимент")} ${fmt(r.gexp, digits)} · ${translate("Модель")} ${fmt(r.gmod, digits)} · |Δ| ${fmt(r.abs, digits + 1)} ${unit}` : "";
  }
  info.querySelector("[data-clear-point]").onclick = () => highlight(null);
  info.querySelector("[data-show-row]").onclick = async () => {
    if (document.fullscreenElement === card) await document.exitFullscreen();
    rows[view.point]?.scrollIntoView({block:"center"});
    rows[view.point]?.querySelector("button")?.focus({preventScroll:true});
  };
  function locate(index) {
    if (card.querySelector("#single-panel-fit").hidden) card.querySelector("#single-tab-fit").click();
    highlight(index);
    const plot = card.querySelector('[data-chart="fit"]');
    const changes = {};
    for (const [axis, value] of [["xaxis", measured[index].x2], ["yaxis", measured[index].gexp]]) {
      const range = plot.layout?.[axis]?.range;
      if (!range || !Number.isFinite(value)) continue;
      const [left, right] = range;
      if (value < Math.min(left, right) || value > Math.max(left, right)) {
        const half = (right - left) / 2;
        changes[axis + ".range"] = [value - half, value + half];
      }
    }
    if (Object.keys(changes).length) window.Plotly.relayout(plot, changes);
    card.scrollIntoView({block:"center"});
    info.querySelector("[data-show-row]").focus({preventScroll:true});
  }
  rows.forEach((row, i) => {
    row.querySelector("[data-pick-point]")?.addEventListener("click", () => locate(i));
  });
  if (worst) container.querySelector(".worst-point").onclick = () => {
    const index = measured.indexOf(worst);
    if (desktop.matches && window.Plotly?.react && !card.querySelector(".chart-failed")) locate(index);
    else { highlight(index); rows[index]?.scrollIntoView({block:"center"}); }
  };
  if (view.point != null) highlight(view.point);
  const runs = [data];
  function interactive(render) {
    return el => {
      const firstDraw = !el.data;
      render(el);
      if (firstDraw) el.on?.("plotly_click", ({points}) => {
        const index = points[0]?.customdata;
        if (Number.isInteger(index)) {
          highlight(index);
          if (!desktop.matches) {
            rows[index]?.scrollIntoView({block:"center"});
          }
        }
      });
    };
  }
  setupTabs(container, {
    fit: interactive(el => fitChart(el, runs, data.rows)),
    residuals: interactive(el => residualChart(el, runs)),
    convergence: (el) => convergenceChart(el, runs),
  });
}

export function renderCompare(container, data) {
  withUnits(container, data.dataset.saturation ? "pressure" : "energy",
    (target, units) => comparisonView(target, data, units));
}

function comparisonView(container, data, units) {
  const runs = data.runs.map(run => displayRun(run, units));
  const pressure = data.dataset.saturation;
  const {unit, digits} = units;
  const ds = data.dataset;
  const id = data.result_id;
  container.innerHTML = `
    <div class="stack" style="--gap:16px">
      <div class="comparison-heading">
        <span class="eyebrow">${translate("Сравнение методов")}</span>
        <h2>${esc(ds.title)}</h2>
        <p class="muted small">${fmt(ds.temperature)} K · ${ds.x.length} ${translate("точек · Критерий остановки выполнен у")} ${runs.filter(r=>r.converged).length} ${translate("из")} ${runs.length}</p>
        ${id ? `<div class="result-actions">
          <a class="btn btn--sm" href="/results/${id}/export.csv">${translate("Экспорт CSV")}</a>
          <a class="btn btn--sm" href="/datasets/new/?mode=${pressure ? "pressure":"energy"}&amp;result=${id}">${translate("Сохранить как набор")}</a>
          ${container.closest("#calc-output") ? `<a class="btn btn--sm btn--ghost" href="/results/${id}/">${translate("Сохранено в истории →")}</a>` : ""}
        </div>` : ""}
      </div>
      <section class="card"><div class="card__body">
        <div class="point-tools metric-tools">
          <select class="select" aria-label="${translate("Показатель сравнения")}" data-metric>
            <option value="rmse">RMSE, ${unit}</option><option value="iterations">${translate("Итерации")}</option>
            <option value="exec_time">${translate("Время")}</option><option value="mean_rel">${translate("Средняя ошибка, %")}</option>
            <option value="mean_abs">${translate("Средняя абсолютная ошибка,")} ${unit}</option>
          </select>
          <button type="button" class="btn" data-reset>${translate("Показать все")}</button>
          <label class="line-style"><input type="checkbox" data-solid-lines> ${translate("Сплошные линии")}</label>
        </div>
        <div class="method-bars">${runs.map((r,i)=>`
          <button type="button" aria-pressed="true" style="--run:${methodSwatch(r.method)}">
            <span>${esc(r.method_label)}${r.converged ? "" : ` · ${translate("Критерий не выполнен")}`}</span>
            <span class="bar"><i></i></span><b></b>
          </button>`).join("")}</div>
        <p class="hint" data-summary></p>
      </div></section>
      ${chartCard("compare", [...chartTabs(runs[0].rows), ["difference", translate("Разность"), translate("Из каждой модели вычтена базовая кривая.")]])}
      <details class="card"><summary class="card__head">${translate("Параметры и погрешности всех методов")}</summary>
        <div class="card__body">${runs.map(r=>`<article class="run-info">
          <strong>${esc(r.method_label)}</strong>
          <p>A₁₂ = ${fmt(r.params.a12,precision)} · A₂₁ = ${fmt(r.params.a21,precision)} · RMSE = ${fmt(r.metrics.rmse,digits+2)} ${unit}</p>
          <p>δ̄ = ${fmt(r.metrics.mean_rel,3)} ${translate("% · |Δ| ср. =")} ${fmt(r.metrics.mean_abs,digits)} ${unit} · ${r.iterations} ${translate("ит. ·")} ${fmtTime(r.exec_time)}</p>
          ${r.converged === false && r.metrics.stop_reason !== "stagnation" ? `<p class="error-text">${translate("Достигнут лимит итераций. Параметры получены до выполнения критерия остановки.")}</p>` : ""}
          ${r.metrics.stop_reason === "iteration_limit" ? "" : stopDetails(r)}
          ${conversionLink(ds,r)}
        </article>`).join("")}</div>
      </details>
    </div>`;
  const buttons = [...container.querySelectorAll(".method-bars button")];
  const metric = container.querySelector("[data-metric]");
  const summary = container.querySelector("[data-summary]");
  const delta = container.querySelector("#compare-panel-difference");
  delta.insertAdjacentHTML("afterbegin", `<label class="field">${translate("Базовая модель")}<select class="select">${runs.map((r,i)=>`<option value="${i}">${esc(r.method_label)}</option>`).join("")}</select></label>`);
  const base = delta.querySelector("select");
  function update() {
    const key = metric.value;
    const values = runs.map(r => r[key] ?? r.metrics[key]);
    const max = Math.max(...values.filter(Number.isFinite));
    const labels = values.map(v => key === "exec_time" ? fmtTime(v) : fmt(v, key === "iterations" ? 0 : key === "mean_rel" ? 3 : digits));
    buttons.forEach((b,i) => {
      b.querySelector("b").textContent = labels[i];
      b.querySelector("i").style.width = (max > 0 && Number.isFinite(values[i]) ? 100*values[i]/max : 0)+"%";
    });
    summary.textContent = new Set(labels).size === 1 && values.every(v=>v!=null)
      ? translate("При выбранной точности значения совпадают. Откройте «Разность», чтобы увидеть расхождения кривых.") : translate("Нажмите на метод, чтобы скрыть или вернуть его на график.");
  }
  metric.onchange = update;
  update();
  const selected = () => runs.filter((r,i)=>buttons[i].getAttribute("aria-pressed")==="true");
  const refresh = setupTabs(container, {
    fit: el => fitChart(el, selected(), runs[0].rows),
    residuals: el => residualChart(el, selected()),
    convergence: el => convergenceChart(el, selected()),
    difference: el => differenceChart(el, selected(), runs[base.value], unit),
  });
  base.onchange = refresh;
  const lines = container.querySelector("[data-solid-lines]");
  const view = compositionView(container);
  lines.checked = Boolean(view.solid);
  lines.onchange = () => {
    view.solid = lines.checked;
    refresh();
  };
  buttons.forEach(b => b.onclick = () => {
    const visible = b.getAttribute("aria-pressed") === "true";
    if (visible && selected().length === 1) return;
    b.setAttribute("aria-pressed", !visible);
    refresh();
  });
  container.querySelector("[data-reset]").onclick = () => {
    buttons.forEach(b=>b.setAttribute("aria-pressed",true));
    refresh();
  };
}

/** POST с CSRF и разбором ошибок: всегда возвращает JSON или бросает Error с понятным текстом. */
export async function postForm(url, body) {
  if (!navigator.onLine) throw new Error(translate("Нет подключения к сети. Повторите запрос после восстановления связи."));
  // После входа в соседней вкладке Django меняет CSRF-токен.
  const token = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] || body.get("csrfmiddlewaretoken");
  if (token) body.set("csrfmiddlewaretoken", token);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 60000);
  let response, data;
  try {
    response = await fetch(url, {
      method: "POST", body, signal: controller.signal,
      headers: { "X-CSRFToken": token, Accept: "application/json" },
      credentials: "same-origin",
    });
    if (response.headers.get("content-type")?.includes("application/json")) {
      data = await response.json();
    }
  } catch (err) {
    if (body.has("request_id")) {
      throw new Error(translate("Ответ не получен. Нажмите «Повторить». Если расчёт уже сохранён, он откроется без дубля в истории."));
    }
    if (err instanceof SyntaxError) throw new Error(translate("Сервер вернул неполный ответ. Проверьте историю расчётов."));
    const reason = controller.signal.aborted ? translate("Истекло время ожидания.") : translate("Связь с сервером прервалась.");
    throw new Error(reason + ` ${translate("Перед повторной отправкой проверьте историю расчётов.")}`);
  } finally {
    clearTimeout(timer);
  }
  if (response.status === 401 || (response.redirected && new URL(response.url).pathname === "/login/")) {
    document.dispatchEvent(new Event("sessionexpired"));
    throw new Error(translate("Сеанс завершён. Войдите в аккаунт и повторите действие."));
  }
  if (!response.ok || !data) {
    const messages = {
      403: translate("Форма устарела. Скопируйте данные и обновите страницу."),
      408: translate("Истекло время ожидания запроса. Проверьте соединение."),
      413: translate("Слишком большой запрос. Уменьшите объём данных."),
      429: translate("Слишком много запросов. Повторите через минуту."),
      502: translate("Приложение не отвечает. Повторите попытку позже."),
      503: translate("Сервис временно недоступен. Повторите попытку позже."),
      504: translate("Сервер не успел ответить. Перед повторной отправкой проверьте историю."),
    };
    const error = new Error(data?.error || messages[response.status] || translate("Не удалось получить результат. Повторите попытку позже."));
    error.status = response.status;
    throw error;
  }
  document.dispatchEvent(new Event("sessionactive"));
  return data;
}

function methodSwatch(key) {
  return /^\w+$/.test(key) ? `var(--m-${key}, var(--accent))` : "var(--accent)";
}
