// Copies the mockup's themes, icons and wallpapers into a form the native shell reads: node build-assets.mjs (needs ffmpeg)
import { execFileSync } from "node:child_process";
import { existsSync, writeFileSync } from "node:fs";
import { allThemes, themeIconRoles } from "../ui/js/themes.js";
import { ICON_SETS } from "../ui/js/pixel-icons.js";
import { icon } from "../ui/js/icons.js";
import { OMARCHY_ICON_SVG } from "../ui/js/omarchy-assets.js";

const APP = ["omarchy-browser", "music", "manga", "sketch", "t3", "omawrite", "omacalc", "clock", "weather", "omarchy-terminal", "themes", "settings", "btop"];
const LINE = ["back", "home", "recents", "search", "apps", "close", "beside", "full", "chevron", "play", "pause", "prev", "next", "edit", "plus", "wifi", "offline", "battery", "charging", "moon", "gear", "palette", "power", "keypad", "check"];
const themes = Object.fromEntries(Object.values(allThemes({})).map((t) => [t.id, { name: t.name, mode: t.mode, colors: t.colors, roles: themeIconRoles(t), wallpapers: t.wallpapers.map((w) => w.file.replace(".webp", "")) }]));
const line = { ...Object.fromEntries(LINE.map((n) => [n, icon(n)])), omarchy: OMARCHY_ICON_SVG };
writeFileSync("assets/theme.json", JSON.stringify({ themes, app: Object.fromEntries(APP.map((n) => [n, ICON_SETS.papercraft[n]])), line }));
for (const w of Object.values(themes).flatMap((t) => t.wallpapers)) {
  const out = `assets/wallpapers/${w}.jpg`;
  if (!existsSync(out)) execFileSync("ffmpeg", ["-v", "error", "-i", `../ui/wallpapers/${w}.webp`, "-vf", "scale='min(1600,iw)':-2", "-q:v", "4", out]);
}
