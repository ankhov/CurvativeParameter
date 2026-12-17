import { translate } from "./locale.js";
import { figureLabel, openFigure, styleScreen } from "./figure.js";
// Графики на Plotly (window.Plotly подключается на странице). Цвета берутся из CSS-токенов,
// поэтому при смене темы все графики перерисовываются.

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
export const methodColor = (key) => css(`--m-${key}`) || css("--accent");

const X2 = "x<sub>2</sub>";
const GE = `G<sup>E</sup>${translate(", Дж/моль")}`;

const config = {
  responsive: true,
  displaylogo: false,
  modeBarButtonsToAdd: [{
    name: figureLabel, click: openFigure,
    icon: { width: 24, height: 24, path: "M2 5h5V3h4v6H7V7H2zM13 5h9v2h-9zM2 11h11v2H2zM15 9h4v2h3v2h-3v2h-4zM2 17h3v-2h4v6H5v-2H2zM11 17h11v2H11z" },
  }],
  modeBarButtonsToRemove: ["toImage", "select2d", "lasso2d", "autoScale2d", "toggleSpikelines",
    "hoverClosestCartesian", "hoverCompareCartesian"],
  toImageButtonOptions: { format: "png", scale: 2, filename: "curvativeparameter" },
};

function axis(title, extra = {}) {
  return {
    title: { text: title, standoff: 10, font: { size: 15 } },
    gridcolor: css("--border"),
    zerolinecolor: css("--border-strong"),
    linecolor: css("--border-strong"),
    tickfont: { family: css("--font-mono"), size: 13 },
    automargin: true,
    ...extra,
  };
}

function baseLayout(layout) {
  return {
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    font: { family: css("--font-sans"), color: css("--text-2"), size: 12.5 },
    margin: { l: 64, r: 16, t: 36, b: 52 },
    hovermode: "closest",
    modebar: { bgcolor: css("--surface"), color: css("--text-3"), activecolor: css("--text") },
    hoverlabel: { font: { family: css("--font-mono"), size: 12 }, bgcolor: css("--surface"), bordercolor: css("--border-strong") },
    legend: { orientation: "h", x: 0, y: 1.02, yanchor: "bottom", bgcolor: "rgba(0,0,0,0)", font: { size: 13 } },
    separators: ", ",
    ...layout,
  };
}

const charts = new Map();
const compositionViews = new WeakMap();

// The result container survives unit changes, but a new run gets its own container.
export function compositionView(root) {
  if (!compositionViews.has(root)) compositionViews.set(root, { range: null });
  return compositionViews.get(root);
}

function pointSizes(trace, index) {
  return trace.customdata.map(i => i === index ? 15 : 8);
}

export function selectMeasurement(root, index) {
  compositionView(root).point = index;
  for (const el of root.querySelectorAll("[data-chart]")) {
    const i = el.data?.findIndex(trace => trace.customdata);
    if (i >= 0) window.Plotly.restyle(el, { "marker.size": [pointSizes(el.data[i], index)] }, [i]);
  }
}

/** Рисует график; build() возвращает {data, layout} и вызывается заново при смене темы. */
function chartFailed(el) {
  charts.delete(el);
  el.classList.add("chart-failed");
  el.setAttribute("role", "status");
  el.textContent = translate("График недоступен. Проверьте соединение и обновите страницу, сохранив введённые данные.");
}

export function draw(el, build, keepView = false) {
  if (!window.Plotly?.react) return chartFailed(el);
  for (const node of charts.keys()) {
    if (!node.isConnected) {
      charts.delete(node);
      window.Plotly.purge(node);
    }
  }
  charts.set(el, build);
  el.classList.remove("chart-failed");
  const fail = () => {
    if (charts.get(el) === build) chartFailed(el);
  };
  try {
    const { data, layout } = build();
    const view = compositionViews.get(el.closest(".result-content"));
    if (view) {
      for (const trace of data) {
        if (view.solid && trace.line) trace.line.dash = "solid";
        if (view.point != null && trace.customdata) trace.marker.size = pointSizes(trace, view.point);
      }
    }
    if (view?.range && layout.xaxis?.title?.text === X2) {
      layout.xaxis.range = [...view.range];
    }
    if (keepView && el.layout) {
      for (const key of ["xaxis", "yaxis"]) {
        const axis = el.layout[key];
        if (axis?.range && !axis.autorange) Object.assign(layout[key], {range: [...axis.range], autorange: false});
      }
      data.forEach((trace, i) => {
        if (el.data[i]?.visible === "legendonly") trace.visible = "legendonly";
      });
    }
    const options = el.id === "fit-plot" ? { ...config, displayModeBar: false } : config;
    const styled = baseLayout(layout);
    styleScreen(data, styled);
    window.Plotly.react(el, data, styled, options).catch(fail);
  } catch {
    fail();
  }
}

function refreshCharts() {
  for (const [el, build] of charts) {
    if (el.isConnected) draw(el, build, true);
    else charts.delete(el);
  }
}
document.addEventListener("themechange", refreshCharts);
document.addEventListener("chartstylechange", refreshCharts);

export function resize(el) {
  if (charts.has(el)) window.Plotly.Plots.resize(el);
}

// ---- трассы ----

function experimentTrace(rows, name = translate("Эксперимент")) {
  const pts = rows.filter((r) => !r.boundary);
  return {
    name,
    customdata: pts.map((_, i) => i),
    type: "scatter", mode: "markers",
    x: pts.map((r) => r.x2), y: pts.map((r) => r.gexp),
    marker: { size: 8, color: css("--text"), line: { width: 1.5, color: css("--surface") } },
    hovertemplate: `x₂ = %{x:.4f}<br>${translate("Gᴱ = %{y:.1f} Дж/моль")}<extra></extra>`,
  };
}

function boundaryTrace() {
  return {
    name: translate("Граничные условия"),
    type: "scatter", mode: "markers",
    x: [0, 1], y: [0, 0],
    marker: { size: 9, symbol: "circle-open", color: css("--text-3"), line: { width: 2 } },
    hovertemplate: `x₂ = %{x}<br>${translate("Gᴱ = 0 (чистый компонент)")}<extra></extra>`,
  };
}

const methodSymbol = key => ({ gauss: "circle", gauss_step: "diamond", gradient: "square", gradient_step: "cross", annealing: "triangle-up" })[key];
const methodDash = key => ({
  gauss: "solid", gauss_step: "dash", gradient: "dot", gradient_step: "dashdot", annealing: "longdash"
})[key] || "solid";

function curveTrace(curve, name, color, width = 2.4, dash = "solid") {
  return {
    name, type: "scatter", mode: "lines",
    x: curve.x, y: curve.y,
    line: { color, width, dash, shape: "spline", smoothing: 0.3 },
    hovertemplate: `${name}<br>x₂ = %{x:.3f}<br>${translate("Gᴱ = %{y:.1f} Дж/моль")}<extra></extra>`,
  };
}

// ---- графики ----

function pressureTraces(traces) {
  for (const trace of traces) {
    trace.hovertemplate = `x₂ = %{x:.4f}<br>${translate("P = %{y:.4f} кПа")}<extra>%{fullData.name}</extra>`;
  }
  return traces;
}

export function pointsChart(el, rows, options = {}) {
  const { curve, curveName = translate("Модель Маргулеса"), pointName, pressure } = options;
  draw(el, () => {
    const traces = [];
    if (curve) traces.push(curveTrace(curve, curveName, css("--accent")));
    if (options.trial) traces.push(curveTrace(options.trial, options.trialName, methodColor("gauss"), 2.6, "dash"));
    if (rows.length) traces.push(experimentTrace(rows, pointName));
    return {
      data: pressure ? pressureTraces(traces) : [boundaryTrace(), ...traces],
      layout: { xaxis: axis(X2, { range: [-0.02, 1.02] }), yaxis: axis(pressure ? translate("P, кПа") : GE) },
    };
  });
}

export function referenceChart(el, series) {
  draw(el, () => {
    const data = [boundaryTrace()];
    series.forEach(({ temperature, curve, rows }, index) => {
      const label = temperature.toLocaleString(document.documentElement.lang) + " K";
      const color = methodColor(index ? "gauss_step" : "gauss");
      const line = curveTrace(curve, `${translate("Модель ·")} ` + label, color);
      line.line.dash = index ? "dash" : "solid";
      data.push(line);
      if (rows.length) {
        const points = experimentTrace(rows, `${translate("Точки ·")} ` + label);
        points.marker.color = color;
        points.marker.symbol = index ? "diamond" : "circle";
        points.hovertemplate = `x₂ = %{x:.4f}<br>${translate("Gᴱ = %{y:.1f} Дж/моль")}<extra>` + label + "</extra>";
        data.push(points);
      }
    });
    return { data, layout: { xaxis: axis(X2, { range: [-0.02, 1.02] }), yaxis: axis(GE) } };
  });
}

export function crossChart(el, result, quantity) {
  const measured = result.mode === quantity;
  draw(el, () => ({
    data: [
      { type: "scatter", mode: "lines", name: translate("Модель Маргулеса"), x: result.x, y: result[quantity], line: { color: css("--accent") } },
      { type: "scatter", mode: "lines", name: translate("Идеальный раствор"), x: [0, 1],
        y: quantity === "pressure" ? [result.p1, result.p2] : [0, 0], line: { color: css("--text-2"), dash: "dot" } },
      ...(measured ? [{ type: "scatter", mode: "markers", name: translate("Исходные точки"),
        x: result.points.map(p => p[0]), y: result.points.map(p => p[1]), marker: { color: css("--text") } }] : []),
    ],
    layout: { xaxis: axis(X2), yaxis: axis(quantity === "pressure" ? translate("P, кПа") : GE) },
  }));
}

export function fitChart(el, runs, rows) {
  const pressure = runs[0].metrics?.pressure;
  draw(el, () => {
    const traces = [
      ...runs.filter(r => r.curve).map(r => curveTrace(r.curve, r.method_label, methodColor(r.method), runs.length > 1 ? 1.8 : 2.4, runs.length > 1 ? methodDash(r.method) : "solid")),
      experimentTrace(rows),
    ];
    if (pressure) {
      pressureTraces(traces);
    } else {
      traces.unshift(boundaryTrace());
    }
    const title = (pressure ? "P" : "Gᴱ") + ", " + runs[0].unit;
    for (const trace of traces) {
      trace.hovertemplate = `x₂ = %{x:.4f}<br>%{y:.7g} ${runs[0].unit}<extra>%{fullData.name}</extra>`;
    }
    const x = rows.filter(r=>!r.boundary).map(r=>r.x2);
    const shapes = x.length ? [[0,Math.min(...x)], [Math.max(...x),1]].map(([x0,x1]) => ({
      type:"rect", x0, x1, yref:"paper", y0:0, y1:1, layer:"below",
      fillcolor:css("--text"), opacity:0.045, line:{width:0},
    })) : [];
    return { data: traces, layout: { shapes, xaxis: axis(X2, { range: [-0.02, 1.02] }), yaxis: axis(title) } };
  });
}

export function residualChart(el, runs) {
  draw(el, () => ({
    data: runs.map((run) => {
      const measured = run.rows.filter(r => !r.boundary);
      const indices = measured.flatMap((r, i) => r.gexp !== 0 ? [i] : []);
      const pts = indices.map(i => measured[i]);
      return {
        customdata: indices,
        name: run.method_label,
        type: "scatter", mode: runs.length > 1 ? "lines+markers" : "markers",
        x: pts.map((r) => r.x2),
        y: pts.map((r) => ((r.gmod - r.gexp) / Math.abs(r.gexp)) * 100),
        marker: { size: 8, symbol: methodSymbol(run.method), color: methodColor(run.method) },
        line: { width: 1.2, dash: methodDash(run.method), color: methodColor(run.method) },
        hovertemplate: `x₂ = %{x:.4f}<br>${translate("отклонение = %{y:+.2f} %")}<extra>${run.method_label}</extra>`,
      };
    }),
    layout: {
      showlegend: runs.length > 1,
      xaxis: axis(X2, { range: [0, 1] }),
      yaxis: axis(runs[0].metrics?.pressure ? translate("(Pмод − Pэксп) / Pэксп, %") : `(G<sup>E</sup><sub>${translate("мод")}</sub> − G<sup>E</sup><sub>${translate("эксп")}</sub>) / |G<sup>E</sup><sub>${translate("эксп")}</sub>|, %`, { zerolinewidth: 1.5 }),
    },
  }));
}

export function convergenceChart(el, runs) {
  draw(el, () => ({
    data: runs.filter((r) => r.history && r.history.it).map((run) => ({
      name: run.method_label,
      type: "scatter", mode: "lines",
      x: run.history.it.map((i) => i + 1), y: run.history.f,
      line: { width: 2, dash: methodDash(run.method), color: methodColor(run.method) },
      hovertemplate: `${translate("итерация %{x}")}<br>F = %{y:.4g}<extra>${run.method_label}</extra>`,
    })),
    layout: {
      showlegend: runs.length > 1,
      xaxis: axis(translate("Итерация"), { type: "log" }),
      yaxis: axis(`F, (${runs[0].unit})²`, { type: "log" }),
    },
  }));
}

export function differenceChart(el, runs, base, unit) {
  draw(el, () => ({
    data: runs.map(run => ({ ...curveTrace({
      x: run.curve.x, y: run.curve.y.map((y,i) => y - base.curve.y[i]),
    }, run.method_label, methodColor(run.method), 2, methodDash(run.method)),
      hovertemplate: `x₂ = %{x:.4f}<br>Δ = %{y:.6g} ${unit}<extra>%{fullData.name}</extra>`,
    })),
    layout: { xaxis: axis(X2), yaxis: axis(`${translate("Разность моделей,")} ` + unit), hovermode: "x unified" },
  }));
}
