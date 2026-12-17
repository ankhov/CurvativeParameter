import { prepareSelects } from "./select.js";

const en = document.documentElement.lang === "en";
const t = (ru, english) => en ? english : ru;
export const figureLabel = t("Экспорт", "Export");
const palette = ["#005f9e", "#b34100", "#007657", "#863c85", "#886000", "#304662"];
const dashes = ["solid", "dash", "dot", "dashdot", "longdash", "longdashdot"];
const screenKey = "curvative-chart-style-v1";
const seriesColors = new WeakMap();
let screenStyle;
try { screenStyle = JSON.parse(localStorage.getItem(screenKey)); } catch {}

function setScreenStyle(style) {
  screenStyle = style;
  try { localStorage.setItem(screenKey, JSON.stringify(style)); } catch {}
  document.dispatchEvent(new Event("chartstylechange"));
}

export function styleScreen(data, layout) {
  if (!screenStyle) return;
  const {font, weight, legend, grid, styleMode} = screenStyle;
  const size = Math.round(font * .65);
  layout.showlegend = legend;
  layout.legend.font = { size };
  for (const axis of [layout.xaxis, layout.yaxis]) {
    if (typeof axis.title === "string") axis.title = {text: axis.title};
    if (axis.title) axis.title.font = {size: size + 2};
    axis.tickfont = {...axis.tickfont, size};
    axis.showgrid = grid;
    axis.automargin = true;
  }
  const ink = getComputedStyle(document.documentElement).getPropertyValue("--text").trim();
  let index = 0;
  for (const trace of data) {
    seriesColors.set(trace, trace.line?.color || trace.marker?.color);
    if (trace.mode?.includes("lines")) {
      trace.line = {...trace.line, width: weight};
      if (styleMode === "mono") Object.assign(trace.line, {color: ink, dash: dashes[index++ % dashes.length]});
    }
    if (styleMode === "mono" && trace.mode?.includes("markers")) trace.marker = {...trace.marker, color: ink};
  }
}

function figure(chart, settings) {
  const { styleMode, font, weight, grid, legend, ratio } = settings;
  const mono = styleMode === "mono";
  const layout = structuredClone(chart.layout);
  const visible = chart.data.filter(trace => trace.visible !== "legendonly" && trace.visible !== false);
  const data = structuredClone(visible);
  const colors = new Map();
  let lineIndex = 0;
  for (const [i, trace] of data.entries()) {
    const key = seriesColors.get(visible[i]) || trace.line?.color || trace.marker?.color;
    if (!colors.has(key)) colors.set(key, palette[colors.size % palette.length]);
    const neutral = trace.mode === "markers" && (trace.marker?.symbol === "circle-open" || (trace.customdata && !trace.marker?.symbol));
    const color = mono || neutral ? "#161616" : colors.get(key);
    if (trace.mode?.includes("lines")) {
      trace.line = { ...trace.line, color, width: weight };
      if (mono) trace.line.dash = dashes[lineIndex++ % dashes.length];
    }
    if (trace.mode?.includes("markers")) {
      const open = trace.marker?.symbol?.includes("open");
      trace.marker = { ...trace.marker, color, size: font * .55,
        line: { color: open ? color : "#ffffff", width: open ? 2 : 1 } };
    }
  }
  const width = 1400, height = ratio === "square" ? 1400 : 860;
  Object.assign(layout, {
    autosize: false, width, height, paper_bgcolor: "#ffffff", plot_bgcolor: "#ffffff",
    font: { family: "Arial, sans-serif", color: "#161616", size: font },
    margin: { l: 100, r: 40, b: 84, t: 48 },
    showlegend: legend, legend: { orientation: "h", x: 0, y: 1.04, yanchor: "bottom", font: { size: font } },
  });
  for (const key of ["xaxis", "yaxis"]) {
    const axis = layout[key];
    const title = typeof axis.title === "string" ? axis.title : axis.title?.text;
    Object.assign(axis, {
      title: { text: title, font: { size: font + 2 }, standoff: 14 },
      tickfont: { size: font }, automargin: true, showgrid: grid,
      gridcolor: "#dedede", zerolinecolor: "#999999", linecolor: "#444444", showline: true,
    });
  }
  for (const shape of layout.shapes || []) {
    if (shape.fillcolor) shape.fillcolor = "rgba(0,0,0,0.09)";
    if (shape.opacity) shape.opacity = 1;
  }
  return { data, layout };
}

export function openFigure(chart) {
  if (!chart?.data) return;
  const dialog = document.createElement("dialog");
  dialog.className = "figure-settings";
  dialog.setAttribute("aria-labelledby", "figure-title");
  dialog.innerHTML = `
    <form method="dialog">
      <header><h2 id="figure-title">${t("Оформление графика","Figure settings")}</h2>
        <button class="btn btn--sm">${t("Закрыть","Close")}</button></header>
      <div class="figure-body">
        <div class="figure-paper"><img alt="${t("Предпросмотр графика","Figure preview")}"></div>
        <div class="figure-options">
          <label>${t("Палитра","Palette")}<select name="styleMode" class="select">
            <option value="color">${t("Цветная","Color")}</option>
            <option value="mono">${t("Чёрно-белая","Black and white")}</option></select></label>
          <label>${t("Размер","Size")}<select name="ratio" class="select">
            <option value="wide">1400 × 860</option><option value="square">1400 × 1400</option></select></label>
          <label>${t("Подписи","Labels")}<select name="font" class="select">
            ${[16,20,24,28].map(n => `<option value="${n}">${n} px</option>`).join("")}</select></label>
          <label>${t("Толщина линий","Line width")}<select name="weight" class="select">
            ${[2,3,4,5].map(n => `<option value="${n}">${n} px</option>`).join("")}</select></label>
          <label><input type="checkbox" name="grid"> ${t("Сетка","Grid")}</label>
          <label><input type="checkbox" name="legend"> ${t("Легенда","Legend")}</label>
          <button class="btn btn--sm" type="button" data-apply>${t("Применить на сайте","Apply across site")}</button>
          <button class="btn btn--sm btn--ghost" type="button" data-default>${t("Вернуть стиль сайта","Restore site defaults")}</button>
        </div>
      </div>
      <footer><span role="status" class="hint"></span>
        <button type="button" class="btn" data-format="pdf">${t("Печать / PDF","Print / PDF")}</button>
        <button type="button" class="btn" data-format="png">PNG</button>
        <button type="button" class="btn btn--primary" data-format="svg">${t("Скачать SVG","Download SVG")}</button></footer>
    </form>`;
  (document.fullscreenElement || document.body).append(dialog);
  const form = dialog.querySelector("form"), fields = form.elements;
  const img = dialog.querySelector("img"), status = dialog.querySelector("[role=status]");
  const buttons = dialog.querySelectorAll("[data-format]");
  const apply = dialog.querySelector("[data-apply]");
  dialog.querySelector("[data-default]").onclick = () => {
    setScreenStyle(null);
    dialog.close();
  };
  const storage = "curvative-figure-v1";
  let saved;
  try { saved = JSON.parse(localStorage.getItem(storage)); } catch {}
  for (const [key, fallback] of Object.entries({styleMode:"color", ratio:"wide", font:"20", weight:"3"})) {
    fields[key].value = saved?.[key] ?? fallback;
    if (!fields[key].value) fields[key].value = fallback;
  }
  fields.grid.checked = saved?.grid ?? true;
  fields.legend.checked = saved?.legend ?? chart.layout.showlegend !== false;
  prepareSelects(form);
  dialog.onclose = () => dialog.remove();
  dialog.showModal();
  const failed = t("Не удалось создать файл. Измените настройки и повторите.","Export failed. Change a setting and try again.");
  const ready = t("Белый фон для печати. Масштаб графика сохранён.","White background for print. Current zoom preserved.");
  let revision = 0;
  async function preview() {
    const id = ++revision;
    apply.disabled = true;
    buttons.forEach(b => b.disabled = true);
    status.textContent = t("Подготовка графика…","Preparing figure…");
    const settings = {styleMode: fields.styleMode.value, ratio: fields.ratio.value,
      font: Number(fields.font.value), weight: Number(fields.weight.value),
      grid: fields.grid.checked, legend: fields.legend.checked};
    try {
      const plot = figure(chart, settings);
      const {width, height} = plot.layout;
      const src = await Plotly.toImage(plot, {format:"svg", width, height});
      if (revision !== id || !dialog.open) return;
      img.src = src;
      try { localStorage.setItem(storage, JSON.stringify(settings)); } catch {}
      status.textContent = ready;
      apply.disabled = false;
      apply.onclick = () => {
        setScreenStyle(settings);
        dialog.close();
      };
      for (const button of buttons) {
        button.disabled = false;
        button.onclick = async () => {
          const format = button.dataset.format;
          try {
            if (format === "pdf") {
              const frame = document.createElement("iframe");
              frame.style.cssText = "position:fixed;width:1px;height:1px;border:0";
              dialog.append(frame);
              try {
                const doc = frame.contentDocument;
                const style = doc.createElement("style");
                style.textContent = "@page {size: landscape} body {margin:0} img {width:100%;height:98vh;object-fit:contain}";
                doc.head.append(style);
                const image = doc.createElement("img");
                doc.body.append(image);
                image.src = src;
                await image.decode();
                frame.contentWindow.print();
              } finally {
                frame.remove();
              }
              return;
            }
            const link = document.createElement("a");
            link.download = "curvative-" + (chart.dataset.chart || chart.id || "figure") + "." + format;
            link.href = format === "svg" ? src : await Plotly.toImage(plot, {format, width, height});
            link.click();
          } catch { status.textContent = failed; }
        };
      }
    } catch {
      if (id === revision) status.textContent = failed;
    }
  }
  form.onchange = preview;
  preview();
}
