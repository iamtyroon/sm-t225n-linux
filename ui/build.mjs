// Packs the mockup into one file that opens with a double-click: node build.mjs  (fetches esbuild through npx)
import { execFileSync } from "node:child_process";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
const b64 = (f, type) => `data:${type};base64,${readFileSync(f).toString("base64")}`;
const js = execFileSync("npx --yes esbuild@0.25.5 js/main.js --bundle --minify --format=iife --charset=utf8", { shell: true, maxBuffer: 1e8 }).toString();
const css = ["css/app.css", "css/tablet.css"].map((f) => readFileSync(f, "utf8")).join("\n").replace(/url\("\.\.\/(fonts\/[^"]+)"\)/g, (_, f) => `url("${b64(f, "font/woff2")}")`);
const files = Object.fromEntries(["", "thumbs/"].flatMap((d) => readdirSync("wallpapers/" + d).filter((f) => f.endsWith(".webp")).map((f) => [d + f, b64("wallpapers/" + d + f, "image/webp")])));
const html = readFileSync("index.html", "utf8")
  .replace(/\s*<link rel="(preload|apple-touch-icon|stylesheet)"[^>]*>/g, "").replace("icons/icon.svg", () => b64("icons/icon.svg", "image/svg+xml"))
  .replace("</head>", () => `<style>${css}</style>\n</head>`)
  .replace(/<script type="module"[^>]*><\/script>/, () => `<script>globalThis.OMA_FILES=${JSON.stringify(files)}</script>\n<script>${js.replace(/<\/script/g, "<\\/script")}</script>`);
writeFileSync("tablet-ui.html", html);
console.log(`tablet-ui.html ${(html.length / 1e6).toFixed(1)} MB`);
