import { translate } from "./locale.js";
import { parse, validate } from "./points.js?v=2";

const area = document.querySelector("#calc-form textarea[name=points], #id_points, #fit-points");
if (area) install(area);

function install(area) {
  const form = area.form;
  const pressure = Boolean(form.elements.p1);
  const file = form.querySelector('input[type=file]');
  const tools = form.querySelector("[data-point-tools]");
  tools.hidden = false;
  const edit = tools.querySelector("[data-edit]");
  const restore = tools.querySelector("[data-restore]");
  const forget = tools.querySelector("[data-forget]");
  const status = tools.querySelector("[role=status]");
  const fields = ["points","temperature","p1","p2","title","solution"].map(k => form.elements[k]).filter(Boolean);
  const key = ["points-v1",document.body.dataset.owner,location.pathname,pressure].join(":");
  const changed = () => area.dispatchEvent(new Event("input", {bubbles:true}));
  let canRestore = false;
  try { canRestore = Boolean(sessionStorage.getItem(key)); } catch {}
  forget.disabled = !canRestore;
  restore.onclick = () => {
    const values = JSON.parse(sessionStorage.getItem(key) || "{}");
    for (const field of fields) if (field.name in values) field.value = values[field.name];
    changed();
  };
  forget.onclick = () => {
    sessionStorage.removeItem(key);
    forget.disabled = restore.disabled = true;
    canRestore = false;
    status.textContent = translate("Черновик удалён из этой вкладки.");
  };
  form.addEventListener("input", e => {
    if (!fields.includes(e.target)) return;
    try {
      sessionStorage.setItem(key, JSON.stringify(Object.fromEntries(fields.map(f => [f.name, f.value]))));
      canRestore = false;
      restore.disabled = true;
      forget.disabled = false;
    } catch {}
    if (!file?.files.length) status.textContent = form.id === "quick-form" ? validate(area.value, pressure).issues[0] || "" : "";
  });
  function checkFile() {
    edit.disabled = Boolean(file?.files.length);
    restore.disabled = edit.disabled || !canRestore;
    status.textContent = edit.disabled ? translate("Используется файл. Для редактирования снимите выбор файла.") : "";
  }
  file?.addEventListener("change", checkFile);
  checkFile();
  area.addEventListener("dragover", e => e.preventDefault());
  area.addEventListener("drop", async e => {
    if (!e.dataTransfer.files.length) return;
    e.preventDefault();
    const input = e.dataTransfer.files[0];
    if (file?.files.length || input.size > 1024 * 1024) {
      status.textContent = translate("Снимите выбор файла и используйте CSV до 1 МБ.");
      return;
    }
    const before = area.value;
    try {
      const text = await input.text();
      if (area.value !== before || (before.trim() && !confirm(translate("Заменить введённые точки данными файла?")))) return;
      area.value = text;
      changed();
    } catch { status.textContent = translate("Не удалось прочитать файл."); }
  });
  edit.onclick = () => {
    const {points, issues} = parse(area.value, pressure);
    if (points.length > 500) {
      status.textContent = translate("Оставьте до 500 точек перед редактированием.");
      return;
    }
    if (issues.length) {
      status.textContent = issues[0];
      const n = Number(issues[0].match(/\d+/)[0]);
      const lines = area.value.split("\n");
      const start = lines.slice(0,n-1).reduce((a,b) => a+b.length+1,0);
      area.focus();
      area.setSelectionRange(start,start+lines[n-1].length);
      return;
    }
    const modal = document.createElement("dialog");
    modal.className = "point-modal";
    modal.setAttribute("aria-label",translate("Точки эксперимента"));
    modal.innerHTML = `<h2>${translate("Точки эксперимента")}</h2><p class="hint">${translate("Вставьте два столбца в первую ячейку. При применении останутся только числа.")}</p><div class="point-tools"><button>${translate("+ Строка")}</button><button>${translate("По x₂ ↑")}</button><button>${translate("Отменить")}</button></div><div class="point-grid"></div><p class="hint" role="status"></p><div class="point-tools"><button>${translate("Закрыть")}</button><button>${translate("Применить")}</button></div>`;
    document.body.append(modal);
    modal.querySelectorAll("button").forEach(b => b.className = "btn btn--sm");
    const [add, sort, undo, cancel, apply] = modal.querySelectorAll("button");
    apply.classList.add("btn--primary");
    const grid = modal.querySelector(".point-grid");
    const note = modal.querySelector("[role=status]");
    const stack = [];
    let rows = points.length ? points : [["",""],["",""]];
    const serialize = () => rows.map(r => r.join(";")).join("\n");
    function remember() {
      stack.push(rows.map(r => [...r]));
      if (stack.length > 40) stack.shift();
      undo.disabled = false;
    }
    function check() {
      const errors = validate(serialize(),pressure).issues;
      apply.disabled = !rows.length || !!errors.length;
      note.textContent = errors[0] || `${translate("Строк в таблице ·")} ` + rows.length;
      const invalid = new Set(errors.flatMap(s => [...s.matchAll(/(?:строк[ае]|row) (\d+)/gi)].map(m => Number(m[1]))));
      [...grid.children].forEach((row,i) => row.classList.toggle("bad",invalid.has(i)));
      undo.disabled = !stack.length;
      sort.disabled = apply.disabled;
    }
    function render() {
      grid.innerHTML = "<div><span>№</span><strong>x₂</strong><strong>" + (pressure ? translate("P, кПа"):translate("Gᴱ, Дж/моль")) + "</strong></div>";
      rows.forEach((pair,i) => {
        const row = document.createElement("div");
        row.innerHTML = "<span>"+(i+1)+"</span><input class=input inputmode=decimal><input class=input inputmode=decimal><button class=btn>×</button>";
        row.querySelectorAll("input").forEach((el,j) => {
          el.value = pair[j];
          el.setAttribute("aria-label",(j ? (pressure ? "P":"Gᴱ") : "x₂") + `${translate(", строка")} ` + (i+1));
          el.oninput = () => { remember(); pair[j] = el.value; check(); };
          el.onkeydown = e => {
            if (e.key !== "Enter") return;
            e.preventDefault();
            if (i === rows.length-1) add.click();
            grid.children[i+2]?.children[j+1].focus();
          };
          el.onpaste = e => {
            const text = e.clipboardData.getData("text");
            if (!/[\n\t;]/.test(text)) return;
            e.preventDefault();
            const incoming = parse(text,pressure);
            if (incoming.issues.length || !incoming.points.length || i+incoming.points.length>500) {
              note.textContent = incoming.issues[0] || translate("Вставьте до 500 строк.");
              return;
            }
            remember();
            rows.splice(i,incoming.points.length,...incoming.points);
            render();
          };
        });
        const remove = row.querySelector("button");
        remove.setAttribute("aria-label",`${translate("Удалить строку")} `+(i+1));
        remove.onclick = () => { remember(); rows.splice(i,1); render(); };
        grid.append(row);
      });
      add.disabled = rows.length >= 500;
      check();
    }
    add.onclick = () => { remember(); rows.push(["",""]); render(); grid.lastChild.children[1].focus(); };
    sort.onclick = () => { remember(); rows = parse(serialize(),pressure).points.sort((a,b)=>a[0]-b[0]); render(); };
    undo.onclick = () => { rows = stack.pop(); render(); };
    cancel.onclick = () => modal.close();
    modal.onclose = () => modal.remove();
    apply.onclick = () => { area.value = serialize(); status.textContent = ""; changed(); modal.close(); };
    render();
    modal.showModal();
  };
}
