import { cp, readFile, rm, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const appDir = path.join(root, "app");
const dataDir = path.join(root, "data");
const distDir = path.join(root, "dist");
const staticMode = /^(1|true|yes|on)$/i.test(process.env.ECHOREAD_STATIC || "");
const apiBase = staticMode
  ? ""
  : (process.env.ECHOREAD_API_BASE || "").trim().replace(/\/+$/, "");

if (apiBase && !/^https?:\/\//i.test(apiBase)) {
  throw new Error("ECHOREAD_API_BASE must start with http:// or https://");
}
if (apiBase.includes('"')) {
  throw new Error("ECHOREAD_API_BASE must not contain double quotes");
}

await rm(distDir, { recursive: true, force: true });
await cp(appDir, distDir, { recursive: true });
if (staticMode) {
  await cp(dataDir, path.join(distDir, "data"), { recursive: true });
  await writeFile(path.join(distDir, ".nojekyll"), "", "utf8");
}

const indexPath = path.join(distDir, "index.html");
let html = await readFile(indexPath, "utf8");
const apiMetaPattern = /<meta name="echoread-api-base" content="[^"]*">/;
const modeMetaPattern = /<meta name="echoread-mode" content="[^"]*">/;
if (!apiMetaPattern.test(html) || !modeMetaPattern.test(html)) {
  throw new Error("EchoRead meta tags not found in app/index.html");
}
html = html.replace(
  apiMetaPattern,
  `<meta name="echoread-api-base" content="${apiBase}">`
);
html = html.replace(
  modeMetaPattern,
  `<meta name="echoread-mode" content="${staticMode ? "static" : "dynamic"}">`
);
await writeFile(indexPath, html, "utf8");

console.log(
  `[build] built frontend to dist/ (${staticMode ? "static / browser speech" : `dynamic / api: ${apiBase || "same-origin"}`})`
);
