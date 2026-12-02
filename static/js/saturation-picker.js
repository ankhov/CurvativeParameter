const form = document.getElementById("source-system").form;
const fields = form.elements;
const source = JSON.parse(document.getElementById("saturation-data").textContent);
const notice = document.getElementById("source-status");
let fromSource = false;
document.querySelector("#source-system").addEventListener("change", () => {
  if (fromSource) fields.p1.value = fields.p2.value = "";
  fromSource = false;
  notice.textContent = "";
  form.dispatchEvent(new Event("input", { bubbles: true }));
});
fields.temperature?.addEventListener("input", () => {
  if (fromSource) {
    fields.p1.value = fields.p2.value = "";
    fromSource = false;
  }
  notice.textContent = "";
});
for (const field of [fields.p1, fields.p2]) field.addEventListener("input", () => {
  fromSource = false;
  notice.textContent = "";
});
document.querySelector("#use-source").addEventListener("click", () => {
  const temperature = Number((fields.temperature?.value ?? form.dataset.temperature).replace(",", "."));
  const pair = source[temperature];
  const index = document.querySelector("#source-system").value;
  if (!index) {
    notice.textContent = "Выберите систему в порядке компонентов вашей изотермы.";
    return;
  }
  if (!pair) {
    notice.textContent = "В таблице есть температуры от 278,15 до 323,15 K с шагом 5 K. Для другой температуры введите давления вручную.";
    return;
  }
  form.dispatchEvent(new Event("input", { bubbles: true }));
  fields.p1.value = pair[0];
  fields.p2.value = pair[index];
  fromSource = true;
  notice.textContent = `Подставлены давления при ${temperature.toLocaleString("ru-RU")} K.`;
});
