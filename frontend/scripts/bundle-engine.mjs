// Copies the pure-Python simulation engine into public/engine/ so the browser can run it with
// Pyodide (WebAssembly). The server-only modules (FastAPI, CLI) are left out.
// Runs automatically before `npm run dev` and `npm run build`.
import { mkdirSync, readdirSync, copyFileSync, writeFileSync, rmSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const src = join(here, "..", "..", "backend", "lifesynth");
const out = join(here, "..", "public", "engine");
const SERVER_ONLY = new Set(["server.py", "cli.py", "__main__.py"]);

if (!existsSync(src)) {
  console.warn(`[bundle-engine] ${src} not found; the in-browser engine will be unavailable`);
  process.exit(0);
}
rmSync(out, { recursive: true, force: true });
mkdirSync(join(out, "lifesynth"), { recursive: true });
const files = [];
for (const f of readdirSync(src).sort()) {
  if (!f.endsWith(".py") || SERVER_ONLY.has(f)) continue;
  copyFileSync(join(src, f), join(out, "lifesynth", f));
  files.push(`lifesynth/${f}`);
}
writeFileSync(join(out, "manifest.json"), JSON.stringify({ files, generated: new Date().toISOString() }, null, 1));
console.log(`[bundle-engine] copied ${files.length} engine modules to public/engine/`);
