const form = document.querySelector("#compare-picks");
if (form) {
  const key = "compare-runs:" + document.body.dataset.owner + (form.dataset.project ? ":" + form.dataset.project : "");
  const boxes = [...document.querySelectorAll("[data-pick-run]")];
  const list = form.querySelector("[data-picked]");
  const clear = form.querySelector("[data-clear-picks]");
  const submit = form.querySelector(".btn--primary");
  let picks = new Map();

  function render() {
    const kind = picks.values().next().value;
    for (const box of boxes) {
      box.hidden = false;
      box.checked = picks.has(box.value);
      box.disabled = !box.checked && (picks.size >= 5 || (kind && kind !== box.dataset.pickRun));
    }
    clear.disabled = !picks.size;
    submit.disabled = picks.size < 2;
    list.replaceChildren();
    for (const [id, quantity] of picks) {
      const input = document.createElement("input");
      input.type = "hidden";
      input.name = "run";
      input.value = id;
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "btn btn--sm";
      remove.textContent = quantity + " №" + id + " ×";
      remove.setAttribute("aria-label", list.dataset.remove + " №" + id);
      remove.onclick = () => { picks.delete(id); save(); };
      list.append(input, remove);
    }
    form.hidden = !picks.size && !boxes.length;
  }

  function save() {
    try { sessionStorage.setItem(key, JSON.stringify([...picks])); } catch { /* Current page only. */ }
    render();
  }

  function restore() {
    try {
      const items = JSON.parse(sessionStorage.getItem(key) || "[]");
      picks = new Map(items.filter(([id, kind]) => /^[1-9]\d*$/.test(id) && ["Gᴱ", "P"].includes(kind)).slice(0, 5));
      if (form.dataset.project) {
        for (const id of picks.keys()) if (!boxes.some(box => box.value === id)) picks.delete(id);
      }
    } catch { /* Storage may be disabled. */ }
    render();
  }
  for (const box of boxes) box.onchange = () => {
    if (box.checked) picks.set(box.value, box.dataset.pickRun);
    else picks.delete(box.value);
    save();
  };
  clear.onclick = () => { picks.clear(); save(); };
  window.addEventListener("pageshow", restore);
  restore();
}
