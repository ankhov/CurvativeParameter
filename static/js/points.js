import { translate } from "./locale.js?v=6";
const mismatch = () => translate("Заголовок не совпадает с выбранной долей. Проверьте x₁ и x₂.");
function readRows(text, pressure, visit, strict = false) {
  let first = true;
  let header, factor = 1;
  text.replace(/^\uFEFF/, "").split(/\r\n|[\r\n]/).forEach((raw, i) => {
    const line = raw.replace(/^ +| +$/g, "");
    if (!strict && (!line.trim() || line.trimStart().startsWith("#"))) return;
    if (!strict && first) {
      first = false;
      const pattern = pressure ? /^x[12₁₂](?: *[;,\t] *| +)p(?: *,? *([км]?па|[km]?pa|bar|бар))?$/iu
        : /^x[12₁₂](?: *[;,\t] *| +)g(?:\^?e|ᴱ)(?: *,? *(к?дж\/моль|k?j\/mol))?$/iu;
      const match = line.replace(/\(([^()]+)\)$|\[([^\[\]]+)\]$/, " $1$2").match(pattern);
      if (match) {
        header = "1₁".includes(line[1]) ? "x1" : "x2";
        factor = /^[mм]/.test(match[1]) ? 1e-6 : ({pa:.001, "па":.001, mpa:1000, "мпа":1000, bar:100, "бар":100,
          "kj/mol":1000, "кдж/моль":1000})[match[1]?.toLowerCase()] ?? 1;
        return;
      }
    }
    const sep = /[;\t]/.test(line) ? /[;\t]/ : line.includes(",") ? /,/ : /\s+/;
    const parts = line.split(sep).map((p) => p.trim())
      .map((p) => (sep.source === "," ? p : p.replace(",", ".")));
    visit(parts, i, factor);
  });
  return {header, factor};
}

export function importInfo(text, pressure) {
  const first = text.split(/\r\n?|\n/).find(line => line.trim() && !line.trimStart().startsWith("#"));
  return readRows(first || "", pressure, () => {});
}

// Retain incomplete and non-numeric cells for correction. Never truncate extra columns.
export function editableRows(text, pressure, basis) {
  const rows = [];
  let invalidLine;
  const {header} = readRows(text, pressure, (parts, i, factor) => {
    if (factor !== 1 && parts[1] && Number.isFinite(Number(parts[1])) && !/^[-+]?0[xbo]/i.test(parts[1])) {
      parts[1] = String(Number(parts[1]) * factor);
    }
    if (parts.length !== 2) invalidLine ??= i + 1;
    else rows.push(parts);
  });
  return { rows, invalidLine, error: header && basis !== "auto" && header !== basis ? mismatch() : "" };
}

export function parse(text, pressure, {strict = false, basis = "x2"} = {}) {
  if (basis === "auto") basis = importInfo(text, pressure).header || "x2";
  const label = basis === "x1" ? "x₁" : "x₂";
  const points = [], issues = [], invalidRows = new Set();
  const firstLine = new Map();
  const {header} = readRows(text, pressure, (parts, i, factor) => {
    if (parts.length !== 2 || parts.includes("")) {
      invalidRows.add(i + 1);
      issues.push(`${translate("строка")} ${i + 1}${translate(": нужны ровно два заполненных столбца.")}`);
      return;
    }
    const nums = parts.map(Number);
    nums[1] *= factor;
    if (nums.some((n) => !Number.isFinite(n)) || parts.some(p => /^[-+]?0[xbo]/i.test(p))) {
      invalidRows.add(i + 1);
      issues.push(`${translate("строка")} ${i + 1}${translate(": ожидаются два числа «x2;").replace("x2", basis)} ${pressure ? "P" : "GE"}».`);
      return;
    }
    if (pressure) {
      if (nums[0] < 0 || nums[0] > 1 || nums[1] <= 0) {
        invalidRows.add(i + 1);
        issues.push(`${translate("строка")} ${i + 1}${translate(": нужен состав от 0 до 1 и положительное давление в кПа.")}`);
      } else points.push(nums);
      return;
    }
    if (nums[0] <= 0 || nums[0] >= 1) {
      invalidRows.add(i + 1);
      issues.push(`${translate("строка")} ${i + 1}: ${label} = ${nums[0]} ${translate("вне (0; 1)")}`);
    }
    else {
      if (firstLine.has(nums[0])) {
        invalidRows.add(i + 1);
        invalidRows.add(firstLine.get(nums[0]));
        issues.push(`${translate("строка")} ${i + 1}: ${label} = ${nums[0]} ${translate("уже указан в строке")} ${firstLine.get(nums[0])}`);
      } else {
        firstLine.set(nums[0], i + 1);
      }
      points.push(nums);
    }
  }, strict);
  if (header && header !== basis) return { points: [], issues: [mismatch()], invalidRows };
  if (basis === "x1") for (const point of points) point[0] = 1 - point[0];
  return { points, issues, invalidRows };
}


export function validate(text, pressure, {min = 2, max = 500, ...options} = {}) {
  const result = parse(text, pressure, options);
  const { points, issues } = result;
  if (text.trim() && !issues.length) {
    if (points.length > max) issues.push(`${translate("Допустимо до")} ` + max + ` ${translate("точек.")}`);
    else if (new Set(points.map(([x]) => x).filter(x => x > 0 && x < 1)).size < min)
      issues.push(`${translate("Нужно минимум")} ` + min + ` ${translate("разных составов внутри интервала (0, 1).")}`);
  }
  return result;
}
