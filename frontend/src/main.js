import "./style.css";
import "./genelab.css";
import "./ui.css";
import { App } from "./app.js";

const app = new App();
window.lifesynth = app; // handy for debugging in the browser console
app.start().catch((err) => {
  console.error(err);
  document.querySelector("#connect-msg").textContent = `Failed to start: ${err.message}`;
});
