// The phone shell: boot, lock, status bar, home pages, folders and widgets, workspaces and tiling windows,
// app switcher, notification shade, the Omarchy menu, search, notifications and the screensaver.
import { DEFAULT_CONFIG, validateConfig } from "./config.js";
import { allThemes, getTheme, themeVars, themeIconRoles, resolveWallpaper, wallpaperUrl } from "./themes.js";
import { dwindle, fuzzyScore, MAX_WINDOWS, MAX_WORKSPACES } from "./layout.js";
import { APP_META, MAIN_APPS, ASSISTANTS, SYSTEM_MB, TOTAL_MB } from "./catalog.js";
import { MOUNTS } from "./apps.js";
import { TOGGLES, wx } from "./widgets.js";
import { h, btn, ico, omarchyMark, appIcon, siteIcon, setIconRoles, setWebIcons, fmtTime, onLongPress, onSwipe } from "./dom.js";
import { icon } from "./icons.js";
import { mountHome } from "./home.js";
import { store, files } from "./store.js";
import { detectDevice } from "./device.js";
import { OMARCHY_LOGO_SVG, LOGO_TXT } from "./omarchy-assets.js";

const $ = (s) => document.querySelector(s);
const phone = $("#phone"), bar = $("#bar"), home = $("#home"), desk = $("#desk"), layer = $("#layer");

// ---------------- config & quick settings ----------------
function load() {
  try { localStorage.removeItem("omatablet.config.v1"); } catch {} // the first version's settings, retired
  const saved = store.get("config.v2", null);
  return validateConfig(saved || DEFAULT_CONFIG).config;
}
let config = load();
const save = () => store.set("config.v2", config);
let quick = { dnd: false, torch: false, night: false, awake: false, sound: true, brightness: 1, ...store.get("quick", {}) };
quick.torch = false;

const state = { spaces: [], cur: -1, seq: 0, started: Date.now(), locked: false, saver: false, lastInput: Date.now() };
// Sideways: the window is wider than tall. The on-screen keyboard only takes height, so while typing the shape is
// judged again only when the width changes: opening the keyboard upright never flips the phone sideways.
const orient = { land: false, w: innerWidth, h: innerHeight };
const isLand = () => orient.land;
const typing = () => !!document.activeElement?.matches?.("input:not([type=checkbox]):not([type=range]):not([type=file]), textarea, [contenteditable]");
const themeFns = new Set(), quickFns = new Set();
let mounted = [];
let battery = null;

// ---------------- services ----------------
const units = () => { const u = config.weather.units; if (u !== "auto") return u; return /-(US|LR|MM)\b/i.test(navigator.language || "") ? "f" : "c"; };
const weather = {
  data: store.get("wx", null),
  fns: new Set(),
  pending: null,
  cached() {
    const w = config.weather, d = this.data;
    return d && d.lat === w.lat && d.lon === w.lon && d.units === units() ? d : null;
  },
  get(force = false) {
    const w = config.weather;
    if (w.lat === null || w.lon === null) return Promise.resolve(null);
    const c = this.cached();
    if (c && !force && Date.now() - c.fetchedAt < 30 * 60e3) return Promise.resolve(c);
    if (this.pending) return this.pending;
    const u = units();
    const url = `https://api.open-meteo.com/v1/forecast?latitude=${w.lat}&longitude=${w.lon}` +
      "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,relative_humidity_2m" +
      "&hourly=temperature_2m,weather_code,precipitation_probability&daily=weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset" +
      `&timezone=auto&forecast_days=7&temperature_unit=${u === "f" ? "fahrenheit" : "celsius"}&wind_speed_unit=${u === "f" ? "mph" : "kmh"}`;
    this.pending = fetch(url).then((r) => (r.ok ? r.json() : Promise.reject())).then((j) => {
      this.data = { current: j.current, hourly: j.hourly, daily: j.daily, lat: w.lat, lon: w.lon, units: u, fetchedAt: Date.now() };
      store.set("wx", this.data);
      for (const f of this.fns) try { f(this.data); } catch {}
      return this.data;
    }).catch(() => c || null).finally(() => { this.pending = null; });
    return this.pending;
  },
  listen(f) { this.fns.add(f); return () => this.fns.delete(f); },
  setPlace(city, lat, lon) { setConfig({ weather: { ...config.weather, city, lat, lon } }); return this.get(true); },
};

const timer = {
  end: 0, label: "",
  start(ms, label) { this.end = Date.now() + ms; this.label = label; toast(`${label} started`); },
  stop() { if (this.end) toast("Timer stopped"); this.end = 0; },
  left() { return this.end ? Math.max(0, this.end - Date.now()) : null; },
};

let ac = null;
function sfx(kind) {
  if (!quick.sound) return;
  try {
    ac ||= new (window.AudioContext || window.webkitAudioContext)();
    if (ac.state === "suspended") ac.resume();
    const notes = { eat: [[660, 0.05], [880, 0.06]], bonus: [[660, 0.05], [880, 0.05], [1320, 0.09]], die: [[300, 0.12], [190, 0.2]],
      win: [[523, 0.08], [659, 0.08], [784, 0.14]], pop: [[520, 0.03]], tick: [[940, 0.02]], alarm: [[880, 0.22], [0, 0.1], [880, 0.22], [0, 0.1], [880, 0.32]],
      note: [[740, 0.06], [988, 0.09]] }[kind] || [[600, 0.05]];
    let t = ac.currentTime;
    for (const [f, d] of notes) {
      if (f) {
        const o = ac.createOscillator(), g = ac.createGain();
        o.type = "square";
        o.frequency.value = f;
        g.gain.setValueAtTime(0.045, t);
        g.gain.exponentialRampToValueAtTime(0.0001, t + d);
        o.connect(g).connect(ac.destination);
        o.start(t);
        o.stop(t + d + 0.01);
      }
      t += d;
    }
  } catch {}
}
const vibrate = (ms) => { try { if (navigator.userActivation?.hasBeenActive !== false) navigator.vibrate?.(ms); } catch {} };

// The model: from the screen on an iPhone (the user can pick theirs when a size is shared), from the browser on Android
let uaModel = "";
const deviceInfo = () => detectDevice({ ua: navigator.userAgent, w: screen.width, h: screen.height, dpr: devicePixelRatio,
  touch: navigator.maxTouchPoints, model: uaModel, picked: store.get("deviceModel", "") });
const deviceName = () => deviceInfo().name;
function setDevice(name) {
  if (name) store.set("deviceModel", String(name).slice(0, 40)); else store.del("deviceModel");
  updateWidgets(true);
}
navigator.userAgentData?.getHighEntropyValues?.(["model"]).then((v) => {
  if (v?.model) { uaModel = String(v.model); updateWidgets(true); }
}).catch(() => {});
function uptime() { const m = Math.floor((Date.now() - state.started) / 60000); return m < 1 ? "just now" : m < 60 ? `${m} min` : `${Math.floor(m / 60)}h ${m % 60}m`; }
const batteryInfo = () => (battery ? { level: battery.level, charging: battery.charging } : null);
const batteryStr = () => (battery ? `${Math.round(battery.level * 100)}%${battery.charging ? " ⚡" : ""}` : "");

// ---------------- the shell API apps and widgets get ----------------
const shell = {
  get config() { return config; },
  get quick() { return quick; },
  get theme() { return getTheme(config); },
  setConfig: (patch, opts) => setConfig(patch, opts),
  replaceConfig(c) { config = validateConfig(c).config; save(); applyAll(); toast("Config applied"); },
  setTheme, setWallpaper, setQuick,
  onTheme(f) { themeFns.add(f); return () => themeFns.delete(f); },
  onQuick(f) { quickFns.add(f); return () => quickFns.delete(f); },
  openApp: (id, opts) => openApp(id, opts),
  openWeb, openSite: (url) => window.open(url, "_blank", "noopener,noreferrer"), toast,
  openDrawer: (q) => openDrawer(q),
  memory: () => { const apps = running().map((r) => ({ ...r, mb: APP_META.find((a) => a.id === r.id)?.mb || 30 })); return { apps, used: SYSTEM_MB + apps.reduce((t, a) => t + a.mb, 0), system: SYSTEM_MB, total: TOTAL_MB }; },
  toggleFull: () => toggleFull(),
   notify, sfx, vibrate, weather, timer,
  lock: () => showLock(),
  reboot() { location.reload(); },
  reset() {
    confirmSheet("Reset to stock?", "Theme, home screens and web apps go back to the defaults. Your notes, scores and PIN stay.", "reset", () => {
      config = validateConfig(DEFAULT_CONFIG).config;
      save();
      applyAll();
      toast("Back to stock");
    });
  },
  close() {},
  visible: () => false,
  homeVisible: () => state.cur === -1 && !covered() && !document.hidden,
  menu: () => openMenu(),
  screensaver: () => screensaver(),
  hasPin: () => !!store.get("pin", null),
  clearPin: () => store.del("pin"),
  pinSetup: (done) => pinSetup(done),
  dial(n) { location.href = "tel:" + encodeURIComponent(n).replace(/%2B/g, "+"); },
  text(n, body) {
    const ios = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
    location.href = `sms:${n}${body ? (ios ? "&body=" : "?body=") + encodeURIComponent(body) : ""}`;
  },
  device: deviceName, deviceInfo, setDevice, uptime, battery: batteryStr, batteryInfo,
  running: () => running(),
  processes: () => running(),
  kill: (wid) => { if (state.spaces.some((s) => s.wins.some((w) => w.id === wid))) closeWin(wid); },
  goTo: (wid) => goTo(wid),
  uptimeMs: () => Date.now() - state.started,
  termContext: (cols, history) => ({ config, apps: APP_META, themes: allThemes(config), themeName: getTheme(config).name, device: deviceName(),
    screen: { w: screen.width, h: screen.height }, uptime: uptime(), now: new Date(), cols, battery: batteryStr(), weather: weatherLines(),
    notes: store.getText("notes"), history, running: running() }),
};

function weatherLines() {
  const w = weather.cached();
  if (!w) return null;
  const [desc, glyph] = wx(w.current.weather_code), d = w.daily;
  return [config.weather.city, `${glyph}  ${Math.round(w.current.temperature_2m)}° ${desc}, feels ${Math.round(w.current.apparent_temperature)}°`,
    ...d.time.slice(0, 4).map((t, i) => `${i ? new Date(t + "T12:00").toLocaleDateString([], { weekday: "short" }).padEnd(5) : "today"} ${wx(d.weather_code[i])[1]}  ${Math.round(d.temperature_2m_max[i])}° / ${Math.round(d.temperature_2m_min[i])}°`)];
}
// Open windows as processes (Activity's list, the terminal's top). pid follows the window's number.
const running = () => state.spaces.flatMap((s, i) => s.wins.map((w) => ({ id: w.app, name: APP_META.find((a) => a.id === w.app)?.name || w.app,
  wid: w.id, pid: 1000 + Number(w.id.slice(1)), ws: i + 1, opened: w.opened, focused: i === state.cur && s.focus === w.id,
  nodes: w.el.getElementsByTagName("*").length })));
function goTo(wid) {
  const i = state.spaces.findIndex((s) => s.wins.some((w) => w.id === wid));
  if (i < 0) return;
  closeOverlays();
  switchTo(i);
  focusWin(wid);
}

// ---------------- config & look ----------------
function setConfig(patch, opts = {}) {
  const before = config;
  config = validateConfig({ ...config, ...patch }).config;
  save();
  const changed = Object.keys(config).filter((k) => JSON.stringify(config[k]) !== JSON.stringify(before[k]));
  if (!changed.length) return;
  applyStyle();
  if (changed.some((k) => ["theme", "customThemes", "wallpaper", "iconStyle", "webIcons"].includes(k))) applyTheme();
  updateWidgets(true);
  renderBar();
  layout();
  if (!opts.quiet) dispatchEvent(new CustomEvent("omatablet:config"));
}
function applyStyle() {
  const r = document.documentElement.style;
  r.setProperty("--radius", config.radius + "px");
  r.setProperty("--border", config.border + "px");
  r.setProperty("--gap", config.gaps + "px");
  r.setProperty("--fs", 14 * config.fontScale + "px");
}
function applyTheme() {
  const t = getTheme(config);
  const r = document.documentElement.style;
  for (const [k, v] of Object.entries(themeVars(t))) r.setProperty(k, v);
  document.documentElement.dataset.mode = t.mode;
  $('meta[name="theme-color"]').content = t.colors.background;
  setWebIcons(config.webIcons);
  setIconRoles(themeIconRoles(t), config.iconStyle);
  applyWallpaper(t);
  for (const f of themeFns) try { f(t); } catch {}
}
function applyAll() { applyStyle(); applyTheme(); applyQuick(); renderBar(); renderHome(); layout(); }

let photoUrl = null;
async function applyWallpaper(t) {
  const w = resolveWallpaper(config, t), img = $("#wall-img"), logo = $("#wall-logo");
  logo.hidden = w.kind !== "logo";
  if (w.kind === "image") { img.src = wallpaperUrl(w.file); img.hidden = false; return; }
  if (w.kind === "photo") {
    const blob = await files.get("wallpaper");
    if (blob) {
      if (photoUrl) URL.revokeObjectURL(photoUrl);
      photoUrl = URL.createObjectURL(blob);
      img.src = photoUrl;
      img.hidden = false;
      return;
    }
    logo.hidden = false;
  }
  img.hidden = true;
  placeLogo();
}
function placeLogo() { $("#wall-logo").style.setProperty("--logo-y", "50%"); $("#wall-logo").style.setProperty("--logo-h", "160px"); }
function setTheme(id) {
  const t = allThemes(config)[id];
  if (!t) return;
  setConfig({ theme: id, wallpaper: config.wallpaper === "photo" ? "photo" : "auto" });
}
async function setWallpaper(v) {
  const t = getTheme(config);
  if (v === "photo" && !(await files.get("wallpaper"))) { toast("Pick a photo in Themes first"); openApp("themes"); return; }
  if (v === "next") {
    const list = [...t.wallpapers.map((w) => w.file), "logo"];
    const cur = resolveWallpaper(config, t);
    const at = cur.kind === "image" ? list.indexOf(cur.file) : cur.kind === "logo" ? list.length - 1 : -1;
    v = list[(at + 1) % list.length];
  }
  setConfig({ wallpaper: v });
}

// ---------------- quick settings ----------------
let wakeLock = null;
async function setWake(on) {
  try {
    if (on && !wakeLock && navigator.wakeLock) { wakeLock = await navigator.wakeLock.request("screen"); wakeLock.addEventListener("release", () => (wakeLock = null)); }
    if (!on && wakeLock) { await wakeLock.release(); wakeLock = null; }
  } catch {}
}
function setQuick(patch) {
  quick = { ...quick, ...patch };
  store.set("quick", { ...quick, torch: false });
  applyQuick();
  for (const f of quickFns) try { f(quick); } catch {}
}
function applyQuick() {
  $("#night").classList.toggle("on", quick.night);
  $("#dim").style.opacity = String(Math.max(0, Math.min(0.7, 1 - quick.brightness)));
  $("#torch").hidden = !quick.torch;
  setWake(quick.awake);
  renderBarRight();
}

// ---------------- status bar ----------------
// Like the phones people run Omarchy on: the Omarchy icon (the menu) and the time on the left; notifications,
// status and battery on the right. Open apps live in the switcher (and Alt+1-9).
function renderBar() {
  renderDock();
  renderBarRight();
  tickClock();
}
function renderBarRight() {
  const items = [];
  if (notifs.length) items.push(h("span", { class: "nb", title: `${notifs.length} notifications`, text: notifs.length > 9 ? "9+" : String(notifs.length) }));
  if (timer.end) items.push(ico("bell", "accent"));
  if (quick.dnd) items.push(ico("dnd"));
  if (quick.night) items.push(ico("moon"));
  if (quick.awake) items.push(ico("eye"));
  if (!quick.sound) items.push(ico("mute"));
  items.push(ico(navigator.onLine ? "wifi" : "offline", "net"));
  const b = batteryInfo();
  if (b) items.push(h("span", { class: "bat" }, h("span", { text: Math.round(b.level * 100) + "%" }), ico(b.charging ? "charging" : "battery")));
  $("#bar-r").replaceChildren(...items);
}
function tickClock(now = new Date()) {
  const time = fmtTime(now, config.clock24);
  $("#bar-clock").replaceChildren(h("span", { class: "bd", text: now.toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" }).replace(/,/g, "") }),
    h("span", { class: "bt", text: time }));
  if (state.locked) {
    $("#lock-time").textContent = time.replace(/\s?[AP]M$/i, "");
    $("#lock-date").textContent = now.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" });
  }
}

// ---------------- home screen ----------------
let homeApi = null;
function renderHome() {
  homeApi?.cleanup?.();
  homeApi = mountHome($("#home"), shell);
  renderDock();
}
function updateWidgets(force = false, now = new Date()) { if (force || shell.homeVisible()) homeApi?.update(now); }

// The dock: the four main apps always, then anything else that's open. A bar under an icon means it's open.
function renderDock() {
  const open = state.spaces.flatMap((x) => x.wins.map((w) => w.app)), here = state.spaces[state.cur]?.wins.map((w) => w.app) || [];
  const extra = open.filter((id) => !MAIN_APPS.includes(id)).slice(-3);
  $("#dock").replaceChildren(...[...MAIN_APPS, ...extra].map((id) => {
    const m = APP_META.find((a) => a.id === id);
    return h("button", { class: "dk" + (open.includes(id) ? " open" : "") + (here.includes(id) ? " here" : ""), type: "button", "data-app": id,
      "aria-label": m.name + (open.includes(id) ? ", open" : ""), onclick: () => openApp(id) }, appIcon(m.icon, "dk-ic"), h("span", { text: m.name }));
  }));
  const n = open.length, r = $("#nav-recent");
  r.querySelector(".nv-n").textContent = n ? String(n) : "";
  r.setAttribute("aria-label", `Open apps: ${n}`);
  $("#nav-back").disabled = state.cur < 0 && !layer.children.length;
}

// ---------------- workspaces & windows ----------------
const deskRect = () => ({ w: desk.clientWidth, h: desk.clientHeight });
const covered = () => !!layer.children.length || state.locked || state.saver || quick.torch;
function winVisible(w) {
  return state.cur >= 0 && state.spaces[state.cur]?.wins.includes(w) && !covered() && !document.hidden;
}
function openApp(id, opts = {}) {
  if (id.startsWith("web:")) {
    return;
  }
  const meta = APP_META.find((a) => a.id === id);
  if (!meta || !MOUNTS[id]) return toast(`No app called "${id}"`);
  closeOverlays();
  for (let i = 0; i < state.spaces.length; i++) {
    const w = state.spaces[i].wins.find((x) => x.app === id);
    if (!w) continue;
    if (opts.to) { closeWin(w.id, true); break; }
    switchTo(i);
    focusWin(w.id);
    return;
  }
  let space = opts.split && state.cur >= 0 ? state.spaces[state.cur] : null;
  if (space && space.wins.length >= MAX_WINDOWS) { toast(`${MAX_WINDOWS} windows is the most that fit side by side`); space = null; }
  if (!space) {
    if (state.spaces.length >= MAX_WORKSPACES) closeSpace(0);
    space = { wins: [], focus: null };
    state.spaces.push(space);
  }
  const wid = "w" + ++state.seq;
  const body = h("div", { class: "win-body" });
  const el = h("section", { class: "win opening", "data-id": wid, "data-app": id },
    h("header", { class: "win-h" },
      h("span", { class: "win-t" }, appIcon(meta.icon, "win-ic"), h("span", { class: "win-n", text: meta.name })),
      h("div", { class: "win-slot" }),
      h("button", { class: "win-b win-split", type: "button", "aria-label": "Open an app beside this one", onclick: (e) => { e.stopPropagation(); focusWin(wid); openDrawer("", { split: true }); } }, ico("beside"), h("span", { text: "Beside" })),
      h("button", { class: "win-b win-full", type: "button", "aria-label": "Full screen", onclick: (e) => { e.stopPropagation(); toggleFull(); } }, ico("full"), h("span", { text: "Full screen" })),
      h("button", { class: "win-b win-x", type: "button", "aria-label": "Close " + meta.name, onclick: (e) => { e.stopPropagation(); closeWin(wid); } }, ico("close"), h("span", { text: "Close" }))),
    body);
  el.addEventListener("pointerdown", () => focusWin(wid), true);
  desk.append(el);
  const w = { id: wid, app: id, el, cleanup: null, opened: Date.now() };
  space.wins.push(w);
  space.focus = wid;
  const api = Object.assign(Object.create(shell), { slot: el.querySelector(".win-slot"), close: () => closeWin(wid), visible: () => winVisible(w) });
  switchTo(state.spaces.indexOf(space));
  try { w.cleanup = MOUNTS[id](body, api, opts) || null; } catch (e) { console.error(e); body.append(h("div", { class: "red", text: "This app hit an error: " + e.message })); }
  requestAnimationFrame(() => requestAnimationFrame(() => el.classList.remove("opening")));
}
function focusWin(wid) {
  const s = state.spaces.find((x) => x.wins.some((w) => w.id === wid));
  if (s) s.focus = wid;
  for (const w of desk.querySelectorAll(".win")) w.classList.toggle("focus", w.dataset.id === wid);
}
function closeWin(wid, quiet = false) {
  const si = state.spaces.findIndex((s) => s.wins.some((w) => w.id === wid));
  if (si < 0) return;
  const s = state.spaces[si], w = s.wins.find((x) => x.id === wid);
  s.wins = s.wins.filter((x) => x !== w);
  try { w.cleanup?.(); } catch {}
  w.el.classList.add("closing");
  setTimeout(() => w.el.remove(), 160);
  if (!s.wins.length) {
    state.spaces.splice(si, 1);
    if (state.cur === si) state.cur = -1;
    else if (state.cur > si) state.cur--;
  } else if (s.focus === wid) s.focus = s.wins[s.wins.length - 1].id;
  if (!quiet) switchTo(state.cur);
}
function closeSpace(i) { for (const w of [...(state.spaces[i]?.wins || [])]) closeWin(w.id, true); switchTo(state.cur); }
/** The home button (and the swipe home): from anywhere, back to the first home page, like a phone's home button. */
function goHome() {
  closeOverlays();
  switchTo(-1);
}
function switchTo(i) {
  if (i >= state.spaces.length) return;
  state.cur = i;
  phone.classList.toggle("in-app", i >= 0);
  if (i < 0) phone.classList.remove("full");
  renderBar();
  layout();
  if (i === -1) updateWidgets(true);
}
function layout() {
  const { w: W, h: H } = deskRect(), g = config.gaps;
  state.spaces.forEach((s, i) => {
    const here = i === state.cur;
    const rects = dwindle(s.wins.length, { x: g, y: g, w: W - 2 * g, h: H - 2 * g }, Math.max(g, 4));
    s.wins.forEach((w, k) => {
      w.el.classList.toggle("away", !here);
      w.el.classList.toggle("focus", here && s.focus === w.id);
      w.el.classList.toggle("solo", s.wins.length === 1);
      const r = rects[k];
      Object.assign(w.el.style, { left: r.x + "px", top: r.y + "px", width: r.w + "px", height: r.h + "px" });
    });
  });
}
function openWeb(url) { openApp("browser", { url }); dispatchEvent(new CustomEvent("tablet:url", { detail: url })); }
function toggleFull(on = !phone.classList.contains("full")) {
  phone.classList.toggle("full", on);
  requestAnimationFrame(layout);
}

// ---------------- overlays ----------------
function overlay(kind, panel, { onClose } = {}) {
  closeOverlays();
  const ov = h("div", { class: "overlay " + kind, onclick: (e) => { if (e.target === ov) closeOverlays(); } }, panel);
  ov._onClose = onClose;
  layer.append(ov);
  requestAnimationFrame(() => ov.classList.add("show"));
  $("#nav-back").disabled = false;
  return ov;
}
function closeOverlays() {
  for (const o of [...layer.children]) { try { o._onClose?.(); } catch {} o.remove(); }
  $("#nav-back").disabled = state.cur < 0;
}
function back() {
  if (quick.torch) return setQuick({ torch: false });
  if (state.saver) return stopSaver();
  if (layer.children.length) return closeOverlays();
  if (state.cur >= 0) return switchTo(-1);
}
function confirmSheet(title, text, yesLabel, yes) {
  overlay("sheet", h("div", { class: "sheet-panel" }, h("div", { class: "sheet-h", text: title }), h("p", { class: "muted", text }),
    h("div", { class: "row end" }, btn("cancel", closeOverlays, "chip"), btn(yesLabel, () => { closeOverlays(); yes(); }, "btn warn"))));
}

// ---------------- search (drawer) ----------------
function searchItems(opts) {
  const run = (f) => () => { closeOverlays(); f(); };
  const apps = APP_META.map((a) => ({ name: a.name, kind: a.game ? "game" : "app", icon: () => appIcon(a.icon, "li-ic"), run: run(() => openApp(a.id, opts)) }));
  if (opts.split) return apps;
  return [
    ...apps,
    ...Object.values(allThemes(config)).map((t) => ({ name: "Theme: " + t.name, kind: "style", icon: () => ico("palette"), run: () => { setTheme(t.id); toast(t.name); } })),
    { name: "Next wallpaper", kind: "style", icon: () => ico("image"), run: () => setWallpaper("next") },
    { name: "Quick settings", kind: "system", icon: () => ico("gear"), run: openShade },
    { name: "Lock", kind: "system", icon: () => ico("lock"), run: run(showLock) },
    { name: "Screensaver", kind: "system", icon: () => ico("spark"), run: run(screensaver) },
    { name: "Restart", kind: "system", icon: () => ico("restart"), run: shell.reboot },
  ];
}
function openDrawer(q = "", opts = {}) {
  const a = ASSISTANTS[config.assistant];
  const input = h("input", { class: "drawer-in", placeholder: opts.split ? "Pick an app to open beside" : `Search apps or ask ${a.name}…`, value: q,
    autocapitalize: "off", autocomplete: "off", autocorrect: "off", spellcheck: "false", enterkeyhint: "go", "aria-label": "Search" });
  const content = h("div", { class: "drawer-body" });
  const items = searchItems(opts);
  let shown = [], sel = 0;
  const tile = (meta) => h("button", { class: "tile", type: "button", "aria-label": meta.name, onclick: () => { closeOverlays(); openApp(meta.id, opts); } }, appIcon(meta.icon), h("span", { class: "tile-l", text: meta.short || meta.name }));
  const section = (title, kids) => h("section", { class: "drawer-sec" }, h("div", { class: "drawer-sec-t", text: title }), h("div", { class: "drawer-grid" }, kids));
  function draw() {
    const qq = input.value.trim();
    if (!qq) {
      shown = [];
      content.replaceChildren(
        section("Apps", APP_META.filter((m) => !m.game).map(tile)),
        section("Games", APP_META.filter((m) => m.game).map(tile)),
        "");
      return;
    }
    shown = items.map((it) => [fuzzyScore(qq, it.name), it]).filter(([s]) => s < Infinity).sort((x, y) => x[0] - y[0]).map(([, it]) => it).slice(0, 30);
    if (!opts.split) {
      shown.push({ name: `Ask ${a.name}: ${qq}`, kind: "ai ↗", icon: () => ico("spark"), run: () => { closeOverlays(); shell.openSite(a.url + encodeURIComponent(qq)); } });
      shown.push({ name: `Search the web: ${qq}`, kind: "web ↗", icon: () => ico("globe"), run: () => { closeOverlays(); openWeb("https://duckduckgo.com/?q=" + encodeURIComponent(qq)); } });
    }
    sel = 0;
    content.replaceChildren(h("div", { class: "results" }, shown.map((it, n) => h("button", { class: "result" + (n === 0 ? " sel" : ""), type: "button", onclick: it.run },
      it.icon(), h("span", { class: "li-n", text: it.name }), h("span", { class: "li-k muted small", text: it.kind })))));
  }
  input.addEventListener("input", draw);
  input.addEventListener("keydown", (e) => {
    const rs = content.querySelectorAll(".result");
    if (e.key === "Enter" && shown[sel]) shown[sel].run();
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      sel = Math.max(0, Math.min(rs.length - 1, sel + (e.key === "ArrowDown" ? 1 : -1)));
      rs.forEach((r, i) => r.classList.toggle("sel", i === sel));
      rs[sel]?.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Escape") closeOverlays();
  });
  const panel = h("div", { class: "drawer-panel" }, h("div", { class: "drawer-head" }, h("span", { class: "drawer-title", text: opts.split ? "Open beside" : "Apps" }),
    btn(ico("close"), closeOverlays, "icon-btn", { "aria-label": "Close" })), h("div", { class: "drawer-top" }, ico("search"), input), content);
  overlay("drawer", panel);
  draw();
  if (opts.search || opts.split || q) setTimeout(() => input.focus({ preventScroll: true }), 80);
}

// ---------------- the Omarchy menu ----------------
const MENU = () => ({
  title: "Go",
  items: [
    { name: "Apps", icon: "apps", run: () => openDrawer() },
    { name: "Learn", icon: "learn", sub: { title: "Learn", items: [
      { name: "Getting around", icon: "info", run: () => openApp("about") },
      { name: "Terminal commands", icon: "terminal", run: () => openApp("terminal") },
      { name: "omarchy.org ↗", icon: "globe", run: () => shell.openSite("https://omarchy.org/") },
    ] } },
    { name: "Style", icon: "palette", sub: { title: "Style", items: [
      { name: "Theme", icon: "palette", run: () => openApp("themes") },
      { name: "Next theme", icon: "palette", stay: true, run: () => { const ids = Object.keys(allThemes(config)); setTheme(ids[(ids.indexOf(config.theme) + 1) % ids.length]); toast(getTheme(config).name); } },
      { name: "Next background", icon: "image", stay: true, run: () => setWallpaper("next") },
      { name: "Screensaver", icon: "spark", run: () => screensaver() },
    ] } },
    { name: "Setup", icon: "gear", sub: { title: "Setup", items: [
      { name: "Settings", icon: "gear", run: () => openApp("settings") },
      { name: "Weather place", icon: "sun", run: () => openApp("weather") },
    ] } },
    { name: "Games", icon: "game", sub: { title: "Games", items: APP_META.filter((a) => a.game).map((a) => ({ name: a.name, icon: "game", run: () => openApp(a.id) })) } },
    { name: "About", icon: "info", run: () => openApp("about") },
    { name: "System", icon: "power", sub: { title: "System", items: [
      { name: "Lock", icon: "lock", run: () => showLock() },
      { name: "Screensaver", icon: "spark", run: () => screensaver() },
      { name: "Restart", icon: "restart", run: () => shell.reboot() },
      { name: "Reset to stock", icon: "trash", run: () => shell.reset() },
    ] } },
  ],
});
function openMenu(level = MENU(), stack = []) {
  const input = h("input", { class: "menu-in", placeholder: "Search the menu…", autocapitalize: "off", autocomplete: "off", spellcheck: "false", "aria-label": "Search the menu" });
  const list = h("div", { class: "menu-list" });
  const flat = (lv) => lv.items.flatMap((it) => (it.sub ? flat(it.sub) : [it]));
  let rows = [], sel = 0;
  const choose = (it) => {
    if (it.sub) return openMenu(it.sub, [...stack, level]);
    if (!it.stay) closeOverlays();
    it.run();
  };
  const draw = () => {
    const q = input.value.trim();
    rows = q ? flat(MENU()).filter((it) => fuzzyScore(q, it.name) < Infinity) : level.items;
    sel = 0;
    list.replaceChildren(...rows.map((it, n) => h("button", { class: "menu-item" + (n === 0 ? " sel" : ""), type: "button", onclick: () => choose(it) },
      ico(it.icon), h("span", { class: "li-n", text: it.name }), it.sub ? ico("chevron", "muted") : null)));
  };
  input.addEventListener("input", draw);
  input.addEventListener("keydown", (e) => {
    const els = list.children;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      sel = Math.max(0, Math.min(rows.length - 1, sel + (e.key === "ArrowDown" ? 1 : -1)));
      [...els].forEach((el, i) => el.classList.toggle("sel", i === sel));
    } else if (e.key === "Enter" && rows[sel]) choose(rows[sel]);
    else if (e.key === "Escape" || (e.key === "Backspace" && !input.value && stack.length)) { e.preventDefault(); stack.length ? openMenu(stack[stack.length - 1], stack.slice(0, -1)) : closeOverlays(); }
  });
  const head = h("div", { class: "menu-head" },
    stack.length ? btn(ico("back"), () => openMenu(stack[stack.length - 1], stack.slice(0, -1)), "icon-btn", { "aria-label": "Back" }) : omarchyMark("menu-mark"),
    h("span", { text: level.title }), h("span", { class: "grow" }), h("span", { class: "muted small", text: "esc" }));
  overlay("menu", h("div", { class: "menu-panel" }, head, input, list));
  draw();
  if (matchMedia("(pointer: fine)").matches) setTimeout(() => input.focus({ preventScroll: true }), 60);
}

// ---------------- shade (quick settings + notifications) ----------------
let notifs = store.get("notifs", []);
function openShade() {
  $("#banner").classList.remove("show"); // its notification is in the shade's list
  const panel = h("div", { class: "shade-panel" });
  const draw = () => {
    const now = new Date(), b = batteryInfo(), online = navigator.onLine;
    const tile = (ic, name, on, fn, state = on ? "On" : "Off") => btn([h("span", { class: "qs-ic" }, ico(ic)), h("span", { class: "qs-txt" }, h("b", { text: name }), h("span", { text: state }))],
      fn, "qs" + (on ? " on" : ""), { "aria-pressed": on ? "true" : "false", "aria-label": `${name}: ${state}` });
    panel.replaceChildren(
      h("div", { class: "shade-top" },
        h("div", { class: "shade-tl" }, h("div", { class: "shade-time", text: fmtTime(now, config.clock24) }),
          h("div", { class: "shade-date", text: now.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" }) })),
        h("span", { class: "grow" }),
        b ? h("span", { class: "shade-bat" }, ico(b.charging ? "charging" : "battery"), h("span", { text: `${Math.round(b.level * 100)}%` })) : null,
        btn(ico("lock"), () => showLock(), "icon-btn", { "aria-label": "Lock", title: "Lock" }),
        btn(ico("gear"), () => { closeOverlays(); openApp("settings"); }, "icon-btn", { "aria-label": "Settings", title: "Settings" })),
      h("div", { class: "qs-grid" },
        tile(online ? "wifi" : "offline", "Wi-Fi", online, () => toast("Wi-Fi settings open here on the real tablet"), online ? "Online" : "Offline"),
        ...TOGGLES.map(([k, ic, name]) => tile(ic, name, quick[k], () => { setQuick({ [k]: !quick[k] }); if (k === "torch" && quick.torch) closeOverlays(); else draw(); }))),
      h("label", { class: "bright" }, ico("sun"), h("input", { type: "range", min: 0.3, max: 1, step: 0.01, value: quick.brightness, "aria-label": "Brightness",
        oninput: (e) => { setQuick({ brightness: Number(e.target.value) }); e.target.nextSibling.textContent = Math.round(quick.brightness * 100) + "%"; } }),
        h("span", { class: "bright-v", text: Math.round(quick.brightness * 100) + "%" })),
      h("section", { class: "notif-panel" },
        h("div", { class: "notif-h" }, h("b", { text: "Notifications" }), h("span", { class: "muted", text: ` · ${notifs.length}` }), h("span", { class: "grow" }),
          notifs.length ? btn("Clear all", () => { notifs = []; store.set("notifs", notifs); draw(); renderLockNotifs(); renderBarRight(); }, "chip") : null),
        h("div", { class: "notif-list" }, notifs.length ? notifs.map((n) => notifCard(n, true)) : h("div", { class: "muted small center notif-none", text: "No notifications" }))),
      h("div", { class: "shade-grip", "aria-hidden": "true" }));
  };
  draw();
  const ov = overlay("shade", panel);
  onSwipe(panel, (d) => d === "up" && closeOverlays(), { filter: (e) => !e.target.closest("input") });
  return ov;
}
function notifCard(n, closable = false) {
  const meta = APP_META.find((a) => a.id === n.app);
  const ago = Math.floor((Date.now() - n.t) / 60000);
  return h("div", { class: "notif", onclick: () => { if (meta) { closeOverlays(); openApp(meta.id); } } },
    appIcon(meta?.icon || "omarchy", "notif-ic"),
    h("div", { class: "notif-b" }, h("div", { class: "notif-t" }, h("b", { text: n.title }), h("span", { class: "muted small", text: ago < 1 ? "now" : ago < 60 ? `${ago}m` : `${Math.floor(ago / 60)}h` })),
      n.body ? h("div", { class: "small", text: n.body }) : null),
    closable ? btn(ico("close"), (e) => { e.stopPropagation(); notifs = notifs.filter((x) => x.id !== n.id); store.set("notifs", notifs); e.target.closest(".notif").remove(); renderLockNotifs(); renderBarRight(); }, "icon-btn", { "aria-label": "Dismiss" }) : null);
}
function notify(title, body = "", opts = {}) {
  const n = { id: Date.now() + Math.random(), title: String(title).slice(0, 80), body: String(body).slice(0, 200), app: opts.app || "about", t: Date.now() };
  notifs = [n, ...notifs].slice(0, 30);
  store.set("notifs", notifs);
  renderLockNotifs();
  renderBarRight();
  if (quick.dnd) return;
  sfx(opts.sound || "note");
  const b = $("#banner");
  b.replaceChildren(notifCard(n));
  b.classList.add("show");
  clearTimeout(b._t);
  b._t = setTimeout(() => b.classList.remove("show"), 4200);
}
let toastT;
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastT);
  toastT = setTimeout(() => t.classList.remove("show"), 2400);
}

// ---------------- app switcher ----------------
function snapshot(w, r) {
  const c = w.el.cloneNode(true);
  c.classList.remove("away", "opening", "closing");
  Object.assign(c.style, { left: r.x + "px", top: r.y + "px", width: r.w + "px", height: r.h + "px" });
  const src = w.el.querySelectorAll("canvas"), dst = c.querySelectorAll("canvas");
  src.forEach((cv, i) => { try { const img = h("img", { src: cv.toDataURL(), style: { width: cv.style.width, height: cv.style.height } }); dst[i].replaceWith(img); } catch {} });
  const sIn = w.el.querySelectorAll("input, textarea"), dIn = c.querySelectorAll("input, textarea");
  sIn.forEach((x, i) => { if (dIn[i]) dIn[i].value = x.value; });
  const sb = w.el.querySelector(".win-body"), db = c.querySelector(".win-body");
  if (sb && db) requestAnimationFrame(() => { db.scrollTop = sb.scrollTop; });
  return c;
}
function openSwitcher() {
  const { w: W, h: H } = deskRect(), g = config.gaps;
  const strip = h("div", { class: "sw-strip" });
  const panel = h("div", { class: "sw-panel" }, strip,
    h("div", { class: "sw-actions" }, state.spaces.length ? btn("Close all apps", () => { while (state.spaces.length) closeSpace(0); closeOverlays(); switchTo(-1); }, "chip warn") : null,
      btn([ico("home"), " Home"], () => { closeOverlays(); switchTo(-1); }, "chip")));
  const draw = () => {
    if (!state.spaces.length) { strip.replaceChildren(h("div", { class: "muted center sw-empty", text: "Nothing is open." })); return; }
    // Sideways the cards are bigger (wider windows), but never taller than the screen leaves room for
    const cardW = Math.max(120, Math.round(Math.min(isLand() ? 400 : 340, phone.clientWidth * (isLand() ? 0.44 : 0.62), ((phone.clientHeight - 300) * W) / Math.max(H, 1)))), scale = cardW / W;
    strip.replaceChildren(...state.spaces.map((s, i) => {
      const rects = dwindle(s.wins.length, { x: g, y: g, w: W - 2 * g, h: H - 2 * g }, Math.max(g, 4));
      const stage = h("div", { class: "sw-stage", style: { width: W + "px", height: H + "px", transform: `scale(${scale})` } }, s.wins.map((w, k) => snapshot(w, rects[k])));
      const card = h("div", { class: "sw-card" + (i === state.cur ? " cur" : ""), style: { width: cardW + "px" } },
        h("div", { class: "sw-h" }, h("b", { class: "sw-n", text: String(i + 1) }), ...s.wins.map((w) => appIcon(APP_META.find((a) => a.id === w.app)?.icon || "omarchy", "sw-ic")),
          h("span", { class: "sw-names", text: s.wins.map((w) => APP_META.find((a) => a.id === w.app)?.name).join(" + ") }),
          btn([ico("close"), "Close"], (e) => { e.stopPropagation(); closeSpace(i); draw(); }, "sw-x")),
        h("button", { class: "sw-prev", type: "button", "aria-label": "Open workspace " + (i + 1), style: { height: Math.round(H * scale) + "px" }, onclick: () => { closeOverlays(); switchTo(i); } }, stage));
      onSwipe(card, (d) => { if (d === "up") { card.classList.add("gone"); setTimeout(() => { closeSpace(i); draw(); }, 160); } });
      return card;
    }));
    requestAnimationFrame(() => strip.querySelector(".cur")?.scrollIntoView({ inline: "center", block: "nearest" }));
  };
  draw();
  overlay("switcher", panel);
}

// ---------------- PIN ----------------
function pinPad(title, onDone, len = 0) {
  let val = "";
  const dots = h("div", { class: "pin-dots", role: "status" });
  const label = h("div", { class: "pin-label", text: title });
  const show = () => {
    const slots = Math.min(8, len || Math.max(4, val.length + 1));
    dots.replaceChildren(...Array.from({ length: slots }, (_, i) => h("i", { class: i < val.length ? "on" : i === val.length ? "next" : "" })));
    dots.setAttribute("aria-label", `${val.length} of ${len || "4 to 8"} digits`);
  };
  const press = (k) => {
    if (k === "⌫") val = val.slice(0, -1);
    else if (k === "⏎") { if (val.length >= 4) onDone(val, pad); return; }
    else if (/^\d$/.test(k) && val.length < (len || 8)) {
      val += k;
      if (len && val.length === len) { show(); onDone(val, pad); return; }
    }
    show();
  };
  const keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", len ? "" : "⏎", "0", "⌫"];
  const pad = h("div", { class: "pin" }, label, dots,
    h("div", { class: "pin-keys" }, keys.map((k) => (k ? btn(k === "⌫" ? ico("backspace") : k === "⏎" ? ico("enter") : k, () => press(k), "pin-k" + (k === "⏎" ? " eq" : ""),
      { "aria-label": k === "⌫" ? "Delete" : k === "⏎" ? "Enter" : k }) : h("span")))));
  pad.reset = (msg) => { val = ""; show(); if (msg) { label.textContent = msg; pad.classList.remove("shake"); void pad.offsetWidth; pad.classList.add("shake"); } };
  pad.keydown = (e) => { if (/^\d$/.test(e.key)) press(e.key); else if (e.key === "Backspace") press("⌫"); else if (e.key === "Enter") press("⏎"); };
  show();
  return pad;
}
function pinSetup(done) {
  if (!crypto.subtle) return toast("A PIN needs the https:// version of the app");
  let first = null;
  const pad = pinPad("Choose a PIN (4 to 8 digits)", async (v, p) => {
    if (!first) { first = v; p.reset("Type it again"); return; }
    if (v !== first) { first = null; p.reset("They didn't match. Choose a PIN"); return; }
    const salt = [...crypto.getRandomValues(new Uint8Array(8))].map((b) => b.toString(16).padStart(2, "0")).join("");
    store.set("pin", { salt, hash: await hashPin(v, salt), len: v.length });
    closeOverlays();
    toast("PIN set");
    done?.();
  });
  const onKey = (e) => pad.keydown(e);
  addEventListener("keydown", onKey);
  overlay("sheet", h("div", { class: "sheet-panel pin-sheet" }, pad), { onClose: () => removeEventListener("keydown", onKey) });
}
function renderLockNotifs() {
  const box = $("#lock-notifs");
  if (!box) return;
  const shown = notifs.slice(0, 3), more = notifs.slice(3);
  const apps = [...new Set(more.map((n) => APP_META.find((a) => a.id === n.app)?.name || "Omarchy"))].slice(0, 2);
  box.replaceChildren(...shown.map((n) => notifCard(n)), more.length ? h("div", { class: "lock-more small", text: `${more.length} more from ${apps.join(" and ")}` }) : "");
}
// Only the PIN pad on screen listens for keys; an old one is dropped when the lock screen is redrawn
let pinKey = null;
const dropPinKey = () => { if (pinKey) removeEventListener("keydown", pinKey); pinKey = null; };
function showLock() {
  closeOverlays();
  dropPinKey();
  state.locked = true;
  $("#phone").classList.add("locked");
  const L = $("#lock");
  L.hidden = false;
  L.classList.remove("unlocking", "pinning");
  $("#lock-pin").replaceChildren();
  requestAnimationFrame(() => L.classList.add("show"));
  const w = weather.cached();
  $("#lock-wx").textContent = w ? `${wx(w.current.weather_code)[1]} ${Math.round(w.current.temperature_2m)}°, ${wx(w.current.weather_code)[0]}${config.weather.city ? " · " + config.weather.city.split(",")[0].toLowerCase() : ""}` : "";
  renderLockNotifs();
  tickClock();
}
let pinFails = 0, pinWait = 0;
function tryUnlock() {
  if (!state.locked) return;
  const pin = store.get("pin", null);
  const L = $("#lock");
  if (!pin) return unlock();
  if (L.classList.contains("pinning")) return;
  L.classList.add("pinning");
  const len = Number.isInteger(pin.len) && pin.len >= 4 && pin.len <= 8 ? pin.len : 0;
  const pad = pinPad("Enter PIN", async (v, p) => {
    if (Date.now() < pinWait) return p.reset(`Wait ${Math.ceil((pinWait - Date.now()) / 1000)}s`);
    if ((await hashPin(v, pin.salt)) === pin.hash) { pinFails = 0; dropPinKey(); unlock(); }
    else {
      pinFails++;
      if (pinFails >= 5) { pinWait = Date.now() + 30000; pinFails = 0; }
      vibrate(80);
      p.reset("Wrong PIN");
    }
  }, len);
  dropPinKey();
  pinKey = (e) => state.locked && pad.keydown(e);
  addEventListener("keydown", pinKey);
  $("#lock-pin").replaceChildren(pad, btn("Cancel", () => { L.classList.remove("pinning"); $("#lock-pin").replaceChildren(); dropPinKey(); }, "pin-cancel"));
}
function unlock() {
  const L = $("#lock");
  L.classList.add("unlocking");
  state.locked = false;
  $("#phone").classList.remove("locked");
  setTimeout(() => { L.hidden = true; L.classList.remove("show", "unlocking", "pinning"); $("#lock-pin").replaceChildren(); }, 300);
  updateWidgets(true);
}

// ---------------- screensaver ----------------
let saverRaf = 0;
function screensaver() {
  closeOverlays();
  state.saver = true;
  const el = $("#saver");
  el.hidden = false;
  const lines = LOGO_TXT.split("\n"), cols = Math.max(...lines.map((l) => l.length));
  const pre = h("pre", { class: "saver-art" });
  el.replaceChildren(pre, h("div", { class: "saver-hint", text: "tap to wake" }));
  const fit = () => { pre.style.fontSize = Math.min(22, (el.clientWidth * 0.92) / (cols * 0.6), (el.clientHeight * 0.62) / (lines.length * 1.2)) + "px"; };
  fit();
  const target = lines.map((l) => l.padEnd(cols));
  const glyphs = "▀▄█▌▐░▒▓■□▪▫◆◇○●";
  const colors = ["--accent", "--blue", "--magenta", "--cyan", "--green", "--yellow", "--red"];
  let start = performance.now(), cycle = 0;
  const done = target.map((l) => [...l].map(() => Math.random() * 1400));
  const loop = (t) => {
    saverRaf = requestAnimationFrame(loop);
    const e = t - start;
    if (e > 9000) { start = t; cycle++; done.forEach((row) => row.forEach((_, i) => (row[i] = Math.random() * 1400))); }
    pre.style.color = `var(${colors[cycle % colors.length]})`;
    pre.textContent = target.map((l, y) => [...l].map((ch, x) => (ch === " " ? " " : e > done[y][x] ? ch : glyphs[(Math.random() * glyphs.length) | 0])).join("")).join("\n");
  };
  saverRaf = requestAnimationFrame(loop);
  addEventListener("resize", fit);
  el._fit = fit;
}
function stopSaver() {
  cancelAnimationFrame(saverRaf);
  state.saver = false;
  state.lastInput = Date.now();
  const el = $("#saver");
  removeEventListener("resize", el._fit);
  el.hidden = true;
  el.replaceChildren();
}

// ---------------- the tablet frame ----------------
// On a computer the mockup sits in a frame at the tablet's real size, scaled to fit the window. On a touch screen,
// or with "Fill window" (or #full in the address), it uses the whole window.
const TABLET = [1340, 800];
const frame = { on: location.hash !== "#full" && !matchMedia("(pointer: coarse)").matches, tall: false };
const screenSize = () => (frame.on ? (frame.tall ? { w: TABLET[1], h: TABLET[0] } : { w: TABLET[0], h: TABLET[1] }) : { w: innerWidth, h: innerHeight });
function fitFrame() {
  const root = document.documentElement, { w, h: hh } = screenSize();
  root.classList.toggle("framed", frame.on);
  if (!frame.on) return;
  const scale = Math.min(1, (innerWidth - 44) / w, (innerHeight - 92) / hh);
  root.style.setProperty("--dw", w + "px"); root.style.setProperty("--dh", hh + "px"); root.style.setProperty("--ds", String(Math.max(0.1, scale)));
  $("#fr-size").textContent = `${w} \u00d7 ${hh}` + (scale < 0.995 ? `, shown at ${Math.round(scale * 100)}%` : "");
}
// ---------------- fitting the screen ----------------
// An iPhone home-screen app starts one status bar short of the screen (an empty band at the bottom, 68 points on an
// iPhone Air) and grows to the whole screen within a second only when the page's root is as tall as the screen
// (100vh, see app.css): iOS then fires resize and everything is laid out again. Nothing is drawn below the short
// height before that, so the phone just follows the window (fixed, inset 0) and never forces a height of its own.
// iOS 27 also blurs whatever sits right under its status bar, so the top keeps 20 px clear of it (as Samsung's
// TryGalaxy does: iOS 27, or a version the browser doesn't say). Phones with their own home bar (a bottom safe
// area) get a home button instead of a second pill.
const iosApp = navigator.standalone === true;
function iosVersion() {
  const ua = navigator.userAgent, v = /Version\/(\d+)/.exec(ua), os = /OS (\d+)_/.exec(ua);
  return v ? Number(v[1]) : os && Number(os[1]) < 18 ? Number(os[1]) : 0; // Safari 26+ freezes "OS 18_6" in the UA
}
function updateOrient() {
  fitFrame();
  const { w, h } = screenSize();
  if (!w || !h || (typing() && w === orient.w)) return;
  Object.assign(orient, { land: w > h, w, h });
  document.documentElement.classList.toggle("wide", orient.land);
}
function fitScreen() {
  const root = document.documentElement;
  updateOrient();
  if (iosApp) {
    root.classList.add("ios-app");
    const v = iosVersion();
    root.classList.toggle("ios-blur", !v || v >= 27);
  }
  const probe = h("div", { style: { position: "fixed", visibility: "hidden", height: "env(safe-area-inset-bottom, 0px)" } });
  document.body.append(probe);
  phone.classList.toggle("sys-home", probe.offsetHeight > 0);
  probe.remove();
}

// ---------------- input, gestures, ticks ----------------
function wire() {
  $("#bar-menu").replaceChildren(omarchyMark());
  $("#nav-back").append(ico("back"), h("span", { text: "Back" }));
  $("#nav-home").append(ico("home"), h("span", { text: "Home" }));
  $("#nav-recent").append(ico("recents"), h("span", {}, "Open apps", h("b", { class: "nv-n" })));
  $("#nav-search").append(ico("search"), h("span", { text: "Search" }));
  $("#nav-all").append(ico("apps"), h("span", { text: "All apps" }));
  $("#unfull").append(ico("close"), h("span", { text: "Exit full screen" }));
  $(".lock-ic").replaceChildren(ico("lock"));
  $("#wall-logo").replaceChildren(h("div", { class: "wl", html: OMARCHY_LOGO_SVG }));
  $("#bar-menu").addEventListener("click", () => (layer.querySelector(".menu") ? closeOverlays() : openMenu()));
  $("#bar-clock").addEventListener("click", () => (layer.querySelector(".shade") ? closeOverlays() : openShade()));
  $("#bar-r").addEventListener("click", () => (layer.querySelector(".shade") ? closeOverlays() : openShade()));
  onSwipe(bar, (d) => d === "down" && openShade(), { min: 24 });
  $("#nav-search").addEventListener("click", () => openDrawer("", { search: true }));
  $("#nav-all").addEventListener("click", () => (layer.querySelector(".drawer") ? closeOverlays() : openDrawer()));
  $("#nav-back").addEventListener("click", back);
  $("#nav-home").addEventListener("click", goHome);
  $("#nav-recent").addEventListener("click", () => (layer.querySelector(".switcher") ? closeOverlays() : openSwitcher()));
  $("#unfull").addEventListener("click", () => toggleFull(false));
  $("#fr-turn").addEventListener("click", () => { frame.tall = !frame.tall; dispatchEvent(new Event("resize")); });
  for (const id of ["#fr-fill", "#fr-back"]) $(id).addEventListener("click", () => { frame.on = !frame.on; dispatchEvent(new Event("resize")); });
  onSwipe($("#nav"), (d) => {
    if (d === "up") return goHome();
    const step = { left: 1, right: -1 }[d], n = state.spaces.length;
    if (!step || !n) return;
    const next = state.cur + step;
    switchTo(next < -1 ? n - 1 : next >= n ? -1 : next);
  });
  $("#lock").addEventListener("click", (e) => { if (!e.target.closest(".pin, .pin-cancel, .notif")) tryUnlock(); });
  onSwipe($("#lock"), (d) => d === "up" && tryUnlock(), { filter: (e) => !e.target.closest(".pin") });
  $("#saver").addEventListener("pointerdown", stopSaver);
  $("#torch").addEventListener("click", () => setQuick({ torch: false }));
  $("#banner").addEventListener("click", () => $("#banner").classList.remove("show"));
  // Turning the phone: lay home out again for the new shape (on the same page) and retile the windows. The apps
  // follow by themselves: each window is a CSS size container, and the games watch their own size.
  let rotT = 0;
  const onResize = () => {
    fitScreen();
    layout();
    placeLogo();
    if (layer.querySelector(".switcher")) openSwitcher();
  };
  addEventListener("resize", () => { onResize(); clearTimeout(rotT); rotT = setTimeout(onResize, 250); }); // iOS reports the final size a beat late
  screen.orientation?.addEventListener?.("change", () => setTimeout(onResize, 60));
  addEventListener("online", renderBarRight);
  addEventListener("offline", renderBarRight);
  for (const ev of ["pointerdown", "keydown"]) addEventListener(ev, () => (state.lastInput = Date.now()), { capture: true, passive: true });
  addEventListener("keydown", (e) => {
    if (state.saver) { stopSaver(); e.preventDefault(); return; }
    if (state.locked) { if (e.key === "Enter" || e.key === " ") tryUnlock(); return; }
    if ((e.ctrlKey || e.metaKey) && e.key === " ") { e.preventDefault(); openDrawer(); }
    else if (e.altKey && e.key === " ") { e.preventDefault(); openMenu(); }
    else if (e.altKey && /^[0-9]$/.test(e.key)) { e.preventDefault(); const i = Number(e.key) - 1; closeOverlays(); switchTo(i < 0 ? -1 : Math.min(i, state.spaces.length - 1)); }
    else if (e.key === "Escape") back();
  });
  document.addEventListener("visibilitychange", () => { if (!document.hidden && quick.awake) setWake(true); });
  if (window.visualViewport) {
    const vv = window.visualViewport;
    const onVV = () => {
      const kb = innerHeight - vv.height > 140;
      phone.classList.toggle("kb", kb);
      document.documentElement.style.setProperty("--vvh", vv.height + "px");
      if (kb) window.scrollTo(0, 0);
      layout();
    };
    vv.addEventListener("resize", onVV);
  }
  navigator.getBattery?.().then((b) => {
    battery = b;
    for (const ev of ["levelchange", "chargingchange"]) b.addEventListener(ev, () => { renderBarRight(); updateWidgets(true); });
    renderBarRight();
  }).catch(() => {});
}
function tick() {
  const now = new Date();
  tickClock(now);
  updateWidgets(false, now);
  if (timer.end && Date.now() >= timer.end) {
    const label = timer.label;
    timer.end = 0;
    notify("Time's up", label, { app: "clock", sound: "alarm" });
    if (quick.dnd) sfx("alarm");
    vibrate([300, 120, 300]);
    renderBarRight();
  }
  if (config.screensaver && !state.saver && !state.locked && !document.hidden && Date.now() - state.lastInput > config.screensaver * 60000) screensaver();
  if (now.getSeconds() === 0) weather.get();
}

// ---------------- start ----------------
fitScreen();
wire();
applyAll();
if (config.lockOnStart || store.get("pin", null)) showLock();
setInterval(tick, 1000);
weather.get();
// handy for debugging and the end-to-end check (tools/e2e.mjs)
window.tablet = { state, shell, openApp, switchTo, openDrawer, openMenu, openShade, openSwitcher, showLock, tryUnlock, screensaver, stopSaver,
  goHome, toggleFull, notify, closeOverlays, setTheme, get config() { return config; } };
