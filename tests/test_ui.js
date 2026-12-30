/* Smoke test for the @decky/api Rollup bundle; no Steam Deck hardware required. */
import fs from "fs";
import path from "path";
import assert from "assert";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(__dirname, "..");
const bundle = fs.readFileSync(path.join(root, "dist/index.js"), "utf8");
const pluginJson = JSON.parse(fs.readFileSync(path.join(root, "plugin.json"), "utf8"));

assert.strictEqual(pluginJson.api_version, 1, "plugin.json must use api_version 1");
assert(bundle.includes("deckyLoaderAPIInit"), "bundle must initialize @decky/api");
assert(bundle.includes("Nexus Deck"));
assert(bundle.includes("Parlante del mando"));
assert(bundle.includes("Atajo en mando: Touchpad + Arriba/Abajo"));
assert(bundle.includes("Azul PS"));
assert(bundle.includes("configure_audio"));
assert(bundle.includes("set_audio_volume"));
console.log("Interfaz (@decky/api): smoke test superado.");
