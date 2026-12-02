const form = document.getElementById("quick-form");
document.getElementById("fit-errors")?.focus();
const submit = form.querySelector("button[type=submit]");
form.addEventListener("submit", event => {
  if (submit.disabled) return event.preventDefault();
  submit.disabled = true;
  submit.textContent = "Выполняется подбор…";
});
window.addEventListener("pageshow", () => {
  submit.disabled = false;
  submit.textContent = "Подобрать параметры";
});
