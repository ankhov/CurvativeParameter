import { renderSingle } from "./result-view.js";
renderSingle(document.getElementById("result-view"), JSON.parse(document.getElementById("result-data").textContent));
