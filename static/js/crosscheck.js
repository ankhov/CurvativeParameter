import { translate } from "./locale.js";
import { pending } from "./pending.js";
import { crossChart } from "./charts.js?v=13";
import { fmt, postForm } from "./result-view.js?v=14";

const form = document.querySelector("#cross-form");
const fields = form.elements;
const status = document.querySelector("#cross-status");
const results = document.querySelector("#cross-results");
let revision = 0;
let calculated;
const empty = document.querySelector("#cross-empty");
const warning = document.querySelector("#fit-warning");
if (warning) {
  form.addEventListener("input", () => {
    warning.hidden = fields.a12.value !== fields.a12.defaultValue || fields.a21.value !== fields.a21.defaultValue;
  });
}

function invalidate() {
  revision++;
  results.hidden = true;
  empty.hidden = results.hasAttribute("aria-busy");
  status.textContent = "";
}
form.addEventListener("input", invalidate);
form.addEventListener("submit", async event => {
  event.preventDefault();
  invalidate();
  const current = revision;
  const button = form.querySelector("[type=submit]");
  button.disabled = true;
  empty.hidden = true;
  const done = pending(results, translate("Строим кривые…"), "plot");
  try {
    const data = await postForm(form.action, new FormData(form));
    if (revision !== current) return;
    calculated = data;
    results.hidden = false;
    empty.hidden = true;
    status.textContent = "";
    document.querySelector("#cross-params").textContent = `A₁₂ = ${fmt(data.params[0], 5)} · A₂₁ = ${fmt(data.params[1], 5)}`;
    crossChart(document.querySelector("#pressure-chart"), data, "pressure");
    crossChart(document.querySelector("#energy-chart"), data, "energy");
  } catch (err) {
    if (revision === current) status.textContent = err.message;
  } finally {
    done();
    empty.hidden = !results.hidden;
    button.disabled = false;
  }
});
document.querySelector("#cross-download").addEventListener("click", () => {
  const rows = calculated.x.map((x, i) => [x, calculated.energy[i], calculated.pressure[i]].join(","));
  const url = URL.createObjectURL(new Blob(["x2,GE_J_per_mol,P_kPa\r\n", rows.join("\r\n")], { type: "text/csv" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "margules-curves.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
