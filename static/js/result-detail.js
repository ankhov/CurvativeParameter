import { renderSingle, renderCompare } from "./result-view.js?v=10";
const data = JSON.parse(document.getElementById("result-data").textContent);
(data.mode === "compare" ? renderCompare : renderSingle)(document.getElementById("result-view"), data);
