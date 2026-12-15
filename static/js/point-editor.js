import { translate } from "./locale.js?v=6";
import { editableRows, importInfo, validate } from "./points.js?v=5";

const area = document.querySelector("#calc-form textarea[name=points], #id_points, #fit-points");
if (area) install(area);

function install(area) {
  const form = area.form;
  const basis = form.elements.basis;
  const pressure = Boolean(form.elements.p1);
  const file = form.querySelector('input[type=file]');
  const notice = form.querySelector("#import-notice");
  let fileText;
  function syncBasis() {
    const {header, factor} = importInfo(fileText ?? area.value, pressure);
    const selected = basis.value === "auto" ? header || "x2" : basis.value;
    area.placeholder = area.placeholder.replace(/x[12]/, selected);
    const example = form.querySelector("[data-example-header]");
    if (example) example.textContent = example.textContent.replace(/x[12]/, selected);
    notice.hidden = !header;
    if (!header) return;
    const en = document.documentElement.lang === "en";
    const unit = pressure ? (en ? "kPa" : "кПа") : (en ? "J/mol" : "Дж/моль");
    const source = pressure ? ({100:"bar",1000:"MPa",0.001:"Pa",1e-6:"mPa"})[factor] : "kJ/mol";
    notice.textContent = header !== selected ? translate("Заголовок не совпадает с выбранной долей. Проверьте x₁ и x₂.")
      : [en ? "Detected" : "Распознано", header === "x1" ? "x₁" : "x₂", "·", factor === 1 ? unit : source + " → " + unit].join(" ");
  }
  area.addEventListener("input", syncBasis);
  file?.addEventListener("change", async () => {
    const selected = file.files[0];
    fileText = undefined;
    if (selected && selected.size <= 1024 * 1024) {
      const text = await selected.text().catch(() => "");
      if (selected !== file.files[0]) return;
      fileText = text;
    }
    syncBasis();
  });
  basis.addEventListener("input", syncBasis);
  window.addEventListener("pageshow", syncBasis);
  syncBasis();
  const tools = form.querySelector("[data-point-tools]");
  if (!tools) return;
  tools.hidden = false;
  const edit = tools.querySelector("[data-edit]");
  const restore = tools.querySelector("[data-restore]");
  const forget = tools.querySelector("[data-forget]");
  const status = tools.querySelector("[role=status]");
  const fields = ["points","basis","temperature","p1","p2","title","solution"].map(k => form.elements[k]).filter(Boolean);
  const key = ["points-v1",document.body.dataset.owner,location.pathname,pressure].join(":");
  const changed = () => area.dispatchEvent(new Event("input", {bubbles:true}));
  let canRestore = false;
  try { canRestore = Boolean(sessionStorage.getItem(key)); } catch {}
  forget.disabled = !canRestore;
  restore.onclick = () => {
    const values = JSON.parse(sessionStorage.getItem(key) || "{}");
    values.basis ??= "x2";
    for (const field of fields) if (field.name in values) field.value = values[field.name];
    syncBasis();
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
    if (!file?.files.length) status.textContent = form.id === "quick-form" ? validate(area.value, pressure, {basis: basis.value}).issues[0] || "" : "";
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
    const effective = basis.value === "auto" ? importInfo(area.value, pressure).header || "x2" : basis.value;
    const symbol = effective === "x1" ? "x₁" : "x₂";
    const {rows: points, invalidLine, error} = editableRows(area.value, pressure, basis.value);
    if (error) {
      status.textContent = error;
      basis.focus();
      return;
    }
    if (points.length > 500) {
      status.textContent = translate("Оставьте до 500 точек перед редактированием.");
      return;
    }
    if (invalidLine) {
      const n = invalidLine;
      status.textContent = translate("строка") + " " + n + translate(": нужны ровно два заполненных столбца.");
      const lines = area.value.split("\n");
      const start = lines.slice(0,n-1).reduce((a,b) => a+b.length+1,0);
      area.focus();
      area.setSelectionRange(start,start+lines[n-1].length);
      return;
    }
    const modal = document.createElement("dialog");
    modal.className = "point-modal";
    modal.setAttribute("aria-label",translate("Точки эксперимента"));
    modal.innerHTML = `
      <h2>${translate("Точки эксперимента")}</h2>
      <p class="hint">${translate("Вставьте столбец в выбранную ячейку или два столбца начиная с x₂.").replace("x₂", symbol)} ${translate("Заголовки и комментарии не сохраняются.")}</p>
      <div class="point-tools">
        <button>${translate("+ Строка")}</button><button>${translate("По x₂ ↑").replace("x₂", symbol)}</button>
        <button title="Ctrl+Z">${translate("Отменить")}</button>
        <button data-redo title="Ctrl+Shift+Z">${translate("Повторить действие")}</button>
      </div>
      <div class="point-grid"></div>
      <p class="hint" role="status"></p>
      <div class="point-tools">
        <button>${translate("Закрыть")}</button><button data-apply-points>${translate("Применить")}</button>
      </div>`;
    document.body.append(modal);
    modal.querySelectorAll("button").forEach(b => b.className = "btn btn--sm");
    const [add, sort, undo, redo, cancel, apply] = modal.querySelectorAll("button");
    apply.classList.add("btn--primary");
    const grid = modal.querySelector(".point-grid");
    const note = modal.querySelector("[role=status]");
    const past = [], future = [];
    let cursor = [0, 0];
    let rows = points.length ? points : [["",""],["",""]];
    const serialize = () => rows.map(r => r.join(";")).join("\n");
    function snapshot() {
      return { rows: rows.map(r => [...r]), cursor };
    }
    function remember() {
      past.push(snapshot());
      if (past.length > 40) past.shift();
      future.length = 0;
    }
    function move(i, j) {
      const cell = grid.children[i+1]?.children[j+1];
      if (!cell) return;
      cell.focus();
      cell.select();
    }
    function replay(from, to) {
      if (!from.length) return;
      to.push(snapshot());
      ({ rows, cursor } = from.pop());
      render();
      move(...cursor);
    }
    modal.onkeydown = e => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey || e.isComposing) return;
      const key = e.code;
      if (key !== "KeyZ" && key !== "KeyY") return;
      e.preventDefault();
      if (key === "KeyY" || e.shiftKey) redo.click();
      else undo.click();
    };
    function check() {
      const {issues: errors, invalidRows} = validate(serialize(), pressure, {strict: true, basis: effective});
      apply.disabled = !rows.length || !!errors.length;
      note.textContent = errors[0] || `${translate("Строк в таблице ·")} ` + rows.length;
      note.classList.toggle("error-text", errors.length > 0);
      [...grid.children].forEach((row,i) => row.classList.toggle("bad", invalidRows.has(i)));
      undo.disabled = !past.length;
      redo.disabled = !future.length;
      sort.disabled = apply.disabled;
    }
    function render() {
      grid.innerHTML = "<div><span>№</span><strong>" + symbol + "</strong><strong>" + (pressure ? translate("P, кПа"):translate("Gᴱ, Дж/моль")) + "</strong></div>";
      rows.forEach((pair,i) => {
        const row = document.createElement("div");
        row.innerHTML = "<span>"+(i+1)+"</span><input class=input inputmode=decimal><input class=input inputmode=decimal><button class=btn>×</button>";
        row.querySelectorAll("input").forEach((el,j) => {
          el.value = pair[j];
          el.onfocus = () => { cursor = [i, j]; };
          el.setAttribute("aria-label",(j ? (pressure ? "P":"Gᴱ") : symbol) + `${translate(", строка")} ` + (i+1));
          el.oninput = () => { remember(); pair[j] = el.value; check(); };
          el.onkeydown = e => {
            if (e.isComposing || e.ctrlKey || e.metaKey || e.altKey) return;
            let next = i, col = j;
            if (e.key === "Tab") {
              const target = i * 2 + j + (e.shiftKey ? -1 : 1);
              if (target < 0 || target >= rows.length * 2) return;
              next = Math.floor(target / 2);
              col = target % 2;
            } else if (e.key === "Enter") next += e.shiftKey ? -1 : 1;
            else if (e.key === "ArrowDown") next++;
            else if (e.key === "ArrowUp") next--;
            else if (e.key === "ArrowLeft" && !e.shiftKey && el.selectionEnd === 0 && j === 1) col--;
            else if (e.key === "ArrowRight" && !e.shiftKey && el.selectionStart === el.value.length && j === 0) col++;
            else return;
            e.preventDefault();
            if (next === rows.length && e.key === "Enter" && !add.disabled) add.click();
            move(next, col);
          };
          el.onpaste = e => {
            const text = e.clipboardData.getData("text");
            if (!/[\r\n\t;]/.test(text)) return;
            e.preventDefault();
            if (text.length > 1024 * 1024) {
              note.textContent = translate("Вставьте до 500 строк.");
              return;
            }
            const lines = text.replace(/^\uFEFF/, "").split(/\r\n?|\n/);
            while (lines.length && !lines.at(-1).trim()) lines.pop();
            const single = lines.every(s => !/[;\t]|\S\s+\S/.test(s) && Number.isFinite(Number(s.trim().replace(",", "."))));
            if (!single && j !== 0) {
              note.textContent = translate("Вставляйте два столбца начиная с x₂.").replace("x₂", symbol);
              return;
            }
            const incoming = single ? null : editableRows(text, pressure, effective);
            if (incoming?.error) {
              note.textContent = incoming.error;
              return;
            }
            const count = single ? lines.length : incoming.rows.length;
            if (incoming?.invalidLine) {
              note.textContent = translate("строка") + " " + incoming.invalidLine + translate(": нужны ровно два заполненных столбца.");
              return;
            }
            if (!count || i + count > 500) {
              note.textContent = translate("Вставьте до 500 строк.");
              return;
            }
            remember();
            if (single) lines.forEach((value, offset) => {
              const row = rows[i + offset] ??= ["", ""];
              row[j] = value.trim();
            });
            else rows.splice(i, count, ...incoming.rows);
            render();
            move(i, j);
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
    sort.onclick = () => {
      remember();
      const x = row => Number(row[0].replace(",", "."));
      rows.sort((a,b) => x(a) - x(b));
      render();
    };
    undo.onclick = () => replay(past, future);
    redo.onclick = () => replay(future, past);
    cancel.onclick = () => modal.close();
    modal.onclose = () => modal.remove();
    apply.onclick = () => {
      if (basis.value === "auto" && effective === "x1") basis.value = effective;
      area.value = serialize();
      status.textContent = "";
      changed();
      modal.close();
    };
    render();
    modal.showModal();
    const firstError = grid.querySelector(".bad");
    move(firstError ? [...grid.children].indexOf(firstError) - 1 : 0, 0);
  };
}
