// Графики на Plotly (window.Plotly подключается на странице). Цвета берутся из CSS-токенов,
// поэтому при смене темы все графики перерисовываются.

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
export const methodColor = (key) => css(`--m-${key}`) || css("--accent");

const X2 = "x<sub>2</sub>";
const GE = "G<sup>E</sup>, Дж/моль";

const config = {
  responsive: true,
  displaylogo: false,
  modeBarButtonsToRemove: ["select2d", "lasso2d", "autoScale2d", "toggleSpikelines",
    "hoverClosestCartesian", "hoverCompareCartesian"],
  toImageButtonOptions: { format: "png", scale: 2, filename: "curvativeparameter" },
};

function axis(title, extra = {}) {
  return {
    title: { text: title, standoff: 10, font: { size: 13 } },
    gridcolor: css("--border"),
    zerolinecolor: css("--border-strong"),
    linecolor: css("--border-strong"),
    tickfont: { family: css("--font-mono"), size: 11.5 },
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
    hoverlabel: { font: { family: css("--font-mono"), size: 12 }, bgcolor: css("--surface"), bordercolor: css("--border-strong") },
    legend: { orientation: "h", x: 0, y: 1.02, yanchor: "bottom", bgcolor: "rgba(0,0,0,0)", font: { size: 12 } },
    separators: ", ",
    ...layout,
  };
}

const charts = new Map();

/** Рисует график; build() возвращает {data, layout} и вызывается заново при смене темы. */
export function draw(el, build) {
  charts.set(el, build);
  const { data, layout } = build();
  window.Plotly.react(el, data, baseLayout(layout), el.id === "fit-plot" ? { ...config, displayModeBar: false } : config);
}

document.addEventListener("themechange", () => {
  for (const [el, build] of charts) {
    if (el.isConnected) draw(el, build);
    else charts.delete(el);
  }
});

export function resize(el) {
  if (charts.has(el)) window.Plotly.Plots.resize(el);
}

// ---- трассы ----

function experimentTrace(rows, name = "Эксперимент") {
  const pts = rows.filter((r) => !r.boundary);
  return {
    name,
    type: "scatter", mode: "markers",
    x: pts.map((r) => r.x2), y: pts.map((r) => r.gexp),
    marker: { size: 8, color: css("--text"), line: { width: 1.5, color: css("--surface") } },
    hovertemplate: `x₂ = %{x:.4f}<br>Gᴱ = %{y:.1f} Дж/моль<extra></extra>`,
  };
}

function boundaryTrace() {
  return {
    name: "Граничные условия",
    type: "scatter", mode: "markers",
    x: [0, 1], y: [0, 0],
    marker: { size: 9, symbol: "circle-open", color: css("--text-3"), line: { width: 2 } },
    hovertemplate: "x₂ = %{x}<br>Gᴱ = 0 (чистый компонент)<extra></extra>",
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
    hovertemplate: `${name}<br>x₂ = %{x:.3f}<br>Gᴱ = %{y:.1f} Дж/моль<extra></extra>`,
  };
}

// ---- графики ----

export function pointsChart(el, rows, curve = null, curveName = "Модель Маргулеса", pointName) {
  draw(el, () => ({
    data: [boundaryTrace(), ...(curve ? [curveTrace(curve, curveName, css("--accent"))] : []),
      ...(rows.length ? [experimentTrace(rows, pointName)] : [])],
    layout: { xaxis: axis(X2, { range: [-0.02, 1.02] }), yaxis: axis(GE) },
  }));
}

export function referenceChart(el, series) {
  draw(el, () => {
    const data = [boundaryTrace()];
    series.forEach(({ temperature, curve, rows }, index) => {
      const label = temperature.toLocaleString("ru-RU") + " K";
      const color = methodColor(index ? "gauss_step" : "gauss");
      const line = curveTrace(curve, "Модель · " + label, color);
      line.line.dash = index ? "dash" : "solid";
      data.push(line);
      if (rows.length) {
        const points = experimentTrace(rows, "Точки · " + label);
        points.marker.color = color;
        points.marker.symbol = index ? "diamond" : "circle";
        points.hovertemplate = "x₂ = %{x:.4f}<br>Gᴱ = %{y:.1f} Дж/моль<extra>" + label + "</extra>";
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
      { type: "scatter", mode: "lines", name: "Модель Маргулеса", x: result.x, y: result[quantity], line: { color: css("--accent") } },
      { type: "scatter", mode: "lines", name: "Идеальный раствор", x: [0, 1],
        y: quantity === "pressure" ? [result.p1, result.p2] : [0, 0], line: { color: css("--text-2"), dash: "dot" } },
      ...(measured ? [{ type: "scatter", mode: "markers", name: "Исходные точки",
        x: result.points.map(p => p[0]), y: result.points.map(p => p[1]), marker: { color: css("--text") } }] : []),
    ],
    layout: { xaxis: axis(X2), yaxis: axis(quantity === "pressure" ? "P, кПа" : GE) },
  }));
}

export function fitChart(el, runs, rows) {
  draw(el, () => ({
    data: [
      boundaryTrace(),
      ...runs.filter((r) => r.curve).map((r) => curveTrace(r.curve, r.method_label, methodColor(r.method), runs.length > 1 ? 1.8 : 2.4, runs.length > 1 ? methodDash(r.method) : "solid")),
      experimentTrace(rows),
    ],
    layout: { xaxis: axis(X2, { range: [-0.02, 1.02] }), yaxis: axis(GE) },
  }));
}

export function residualChart(el, runs) {
  draw(el, () => ({
    data: runs.map((run) => {
      const pts = run.rows.filter((r) => !r.boundary && r.gexp !== 0);
      return {
        name: run.method_label,
        type: "scatter", mode: runs.length > 1 ? "lines+markers" : "markers",
        x: pts.map((r) => r.x2),
        y: pts.map((r) => ((r.gmod - r.gexp) / Math.abs(r.gexp)) * 100),
        marker: { size: 8, symbol: methodSymbol(run.method), color: methodColor(run.method) },
        line: { width: 1.2, dash: methodDash(run.method), color: methodColor(run.method) },
        hovertemplate: `x₂ = %{x:.4f}<br>отклонение = %{y:+.2f} %<extra>${run.method_label}</extra>`,
      };
    }),
    layout: {
      showlegend: runs.length > 1,
      xaxis: axis(X2, { range: [0, 1] }),
      yaxis: axis("(G<sup>E</sup><sub>мод</sub> − G<sup>E</sup><sub>эксп</sub>) / |G<sup>E</sup><sub>эксп</sub>|, %", { zerolinewidth: 1.5 }),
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
      hovertemplate: `итерация %{x}<br>F = %{y:.4g}<extra>${run.method_label}</extra>`,
    })),
    layout: {
      showlegend: runs.length > 1,
      xaxis: axis("Итерация", { type: "log" }),
      yaxis: axis("F(A<sub>12</sub>, A<sub>21</sub>), (Дж/моль)<sup>2</sup>", { type: "log" }),
    },
  }));
}
