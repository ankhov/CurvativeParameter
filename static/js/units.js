import { translate } from "./locale.js";
const choices = {
  energy: [["Дж/моль", 1, 2], ["кДж/моль", 0.001, 5]],
  pressure: [["кПа", 1, 4], ["Па", 1000, 1], ["МПа", 0.001, 7], ["бар", 0.01, 6]],
};

export function unitSelector(kind, select, change) {
  const key = "units-" + kind + "-" + document.body.dataset.owner;
  const options = choices[kind];
  for (const [name] of options) select.add(new Option(translate(name), name));
  try {
    const saved = localStorage.getItem(key);
    if (options.some(([name]) => name === saved)) select.value = saved;
  } catch {}
  const current = () => {
    const [unit, factor, digits] = options[select.selectedIndex];
    return {unit: translate(unit), factor, digits};
  };
  select.onchange = () => {
    let saved = false;
    try { localStorage.setItem(key, select.value); saved = true; } catch {}
    change(current(), saved);
  };
  return current();
}

// Keep API values and saturation pressures intact for replay and cross-calculation.
export function displayRun(run, {factor, unit}) {
  const scale = value => value == null ? value : value * factor;
  const metrics = {...run.metrics};
  for (const key of ["mean_abs", "rmse", "minimum_rmse"]) metrics[key] = scale(metrics[key]);
  return {
    ...run, method_label: translate(run.method_label), metrics, unit,
    rows: run.rows.map(r => ({...r, gmod:scale(r.gmod), gexp:scale(r.gexp), abs:scale(r.abs)})),
    curve: run.curve && {...run.curve, y:run.curve.y.map(scale)},
    history: run.history?.f ? {...run.history, f:run.history.f.map(v => v * factor ** 2)} : run.history,
  };
}
