import { translate } from "./locale.js";
const form = document.getElementById("quick-form");
document.getElementById("fit-errors")?.focus();
const submit = form.querySelector("button[type=submit]");
form.addEventListener("submit", event => {
  if (event.defaultPrevented) return;
  if (submit.disabled) return event.preventDefault();
  submit.disabled = true;
  submit.textContent = translate("Выполняется подбор…");
});
window.addEventListener("pageshow", () => {
  submit.disabled = false;
  submit.textContent = translate("Подобрать параметры");
});
