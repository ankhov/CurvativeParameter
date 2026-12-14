import { renderSingle } from "./result-view.js?v=6";
renderSingle(document.getElementById("result-view"), JSON.parse(document.getElementById("result-data").textContent));
