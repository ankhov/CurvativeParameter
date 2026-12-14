// The browser mirrors the current option into selectedcontent. This gives long
// labels a real overflow box without replacing native form or keyboard behavior.
export function prepareSelects(root) {
  if (!window.HTMLSelectedContentElement || !CSS.supports("appearance", "base-select")) return;
  if (!matchMedia("(hover: hover) and (pointer: fine) and (forced-colors: none)").matches) return;
  for (const select of root.querySelectorAll("select.select:not(:has(> button))")) {
    const face = document.createElement("button");
    face.type = "button";
    face.append(document.createElement("selectedcontent"));
    select.prepend(face);
  }
}
