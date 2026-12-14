import { translate } from "./locale.js";
const form = document.getElementById("source-system").form;
const fields = form.elements;
const source = JSON.parse(document.getElementById("saturation-data").textContent);
const notice = document.getElementById("source-status");
const sourcedFields = new Set();

function clearSource() {
  for (const field of sourcedFields) field.value = "";
  sourcedFields.clear();
  notice.textContent = "";
}

document.querySelector("#source-system").addEventListener("change", () => {
  clearSource();
  form.dispatchEvent(new Event("input", { bubbles: true }));
});
fields.temperature?.addEventListener("input", clearSource);
for (const field of [fields.p1, fields.p2]) field.addEventListener("input", () => {
  sourcedFields.delete(field);
  notice.textContent = "";
});
document.querySelector("#use-source").addEventListener("click", () => {
  const temperature = Number((fields.temperature?.value ?? form.dataset.temperature).replace(",", "."));
  const pair = source[temperature];
  const index = document.querySelector("#source-system").value;
  if (!index) {
    notice.textContent = translate("Выберите систему в порядке компонентов вашей изотермы.");
    return;
  }
  if (!pair) {
    notice.textContent = translate("В таблице есть температуры от 278,15 до 323,15 K с шагом 5 K. Для другой температуры введите давления вручную.");
    return;
  }
  form.dispatchEvent(new Event("input", { bubbles: true }));
  fields.p1.value = pair[0];
  fields.p2.value = pair[index];
  sourcedFields.add(fields.p1);
  sourcedFields.add(fields.p2);
  notice.textContent = `${translate("Подставлены давления при")} ${temperature.toLocaleString(document.documentElement.lang)} K.`;
});
