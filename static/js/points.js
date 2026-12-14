import { translate } from "./locale.js";
export function parse(text, pressure) {
  const points = [], issues = [];
  const firstLine = new Map();
  let first = true;
  text.replace(/^\uFEFF/, "").split(/\r\n|[\r\n]/).forEach((raw, i) => {
    const line = raw.replace(/^ +| +$/g, "");
    if (!line.trim() || line.trimStart().startsWith("#")) return;
    if (first) {
      first = false;
      if (pressure && /^x[2₂](?: *[;,\t] *| +)p(?: *,? *(?:кпа|kpa))?$/iu.test(line)) return;
      if (!pressure && /^x[2₂](?: *[;,\t] *| +)g(?:\^?e|ᴱ)(?: *,? *(?:дж\/моль|j\/mol))?$/iu.test(line)) return;
    }
    const sep = /[;\t]/.test(line) ? /[;\t]/ : line.includes(",") ? /,/ : /\s+/;
    const parts = line.split(sep).map((p) => p.trim())
      .map((p) => (sep.source === "," ? p : p.replace(",", ".")));
    if (parts.length !== 2 || parts.includes("")) {
      issues.push(`${translate("строка")} ${i + 1}${translate(": нужны ровно два заполненных столбца.")}`);
      return;
    }
    const nums = parts.map(Number);
    if (nums.some((n) => !Number.isFinite(n)) || parts.some(p => /^[-+]?0[xbo]/i.test(p))) {
      issues.push(`${translate("строка")} ${i + 1}${translate(": ожидаются два числа «x2;")} ${pressure ? "P" : "GE"}».`);
      return;
    }
    if (pressure) {
      if (nums[0] < 0 || nums[0] > 1 || nums[1] <= 0) {
        issues.push(`${translate("строка")} ${i + 1}${translate(": нужен состав от 0 до 1 и положительное давление в кПа.")}`);
      } else points.push(nums);
      return;
    }
    if (nums[0] <= 0 || nums[0] >= 1) issues.push(`${translate("строка")} ${i + 1}: x₂ = ${nums[0]} ${translate("вне (0; 1)")}`);
    else {
      if (firstLine.has(nums[0])) {
        issues.push(`${translate("строка")} ${i + 1}: x₂ = ${nums[0]} ${translate("уже указан в строке")} ${firstLine.get(nums[0])}`);
      } else {
        firstLine.set(nums[0], i + 1);
      }
      points.push(nums);
    }
  });
  return { points, issues };
}


export function validate(text, pressure, min = 2, max = 500) {
  const result = parse(text, pressure);
  const { points, issues } = result;
  if (text.trim() && !issues.length) {
    if (points.length > max) issues.push(`${translate("Допустимо до")} ` + max + ` ${translate("точек.")}`);
    else if (new Set(points.map(([x]) => x).filter(x => x > 0 && x < 1)).size < min)
      issues.push(`${translate("Нужно минимум")} ` + min + ` ${translate("разных составов внутри интервала (0, 1).")}`);
  }
  return result;
}
