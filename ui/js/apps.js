// Built-in apps. Each app gets a body element and the shell API; user/AI text is always set with
// textContent (never innerHTML), so imported configs can't inject markup.
import { h, btn, ico, box, siteIcon, fmtTime, onLongPress, iconSrcFor } from "./dom.js";
import { OMARCHY_LOGO_SVG, OMARCHY_ICON_SVG } from "./omarchy-assets.js";
import { run, complete } from "./terminal.js";
import { evaluate } from "./calc.js";
import { allThemes, wallpaperUrl, themeIconRoles } from "./themes.js";
import { aiPrompt, widgetPrompt, extractJSON, validateConfig, validateWidget, safeUrl, slug, DEFAULT_PAGES, DEFAULT_DOCK, DEFAULT_FOLDERS } from "./config.js";
import { APP_META, ASSISTANTS } from "./catalog.js";
import { store, files, photos, shrinkPhoto } from "./store.js";
import { wx } from "./widgets.js";
import { snake, mines, bricks } from "./games.js";
import { activity } from "./activity.js";
import { browser } from "./browser.js";
import { music } from "./music.js";
import { manga } from "./manga.js";
import { sketch } from "./sketch.js";
import { t3 } from "./t3.js";

export const APP_VERSION = "3.3.1";
const field = (attrs) => h("input", { class: "field", autocomplete: "off", ...attrs });
const isIOS = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const toggle = (label, on, onchange) => h("label", { class: "switch-row" }, h("span", { text: label }),
  h("input", { type: "checkbox", class: "switch", checked: on, onchange: (e) => onchange(e.target.checked) }));
const slider = (label, value, min, max, step, oninput, fmt = (v) => v) => {
  const val = h("span", { class: "muted", text: String(fmt(value)) });
  const inp = h("input", { type: "range", min, max, step, value, oninput: (e) => { val.textContent = fmt(Number(e.target.value)); oninput(Number(e.target.value)); } });
  return h("label", { class: "slider" }, h("span", { text: label }), inp, val);
};
const select = (label, value, options, onchange) => h("label", { class: "select-row" }, h("span", { text: label }),
  h("select", { class: "field", onchange: (e) => onchange(e.target.value) }, options.map(([v, t]) => h("option", { value: v, text: t, selected: String(v) === String(value) }))));

// ---------------- Terminal ----------------
function terminal(body, shell) {
  const out = h("div", { class: "term-out", role: "log" });
  const input = h("input", { class: "term-input", autocapitalize: "off", autocomplete: "off", autocorrect: "off", spellcheck: "false", enterkeyhint: "send", "aria-label": "command" });
  const prompt = h("span", { class: "prompt" });
  const form = h("form", { class: "term-in" }, prompt, input);
  const hist = store.get("termHistory", []);
  let hi = hist.length;
  const measure = h("span", { class: "term-measure", text: "0000000000" });
  const cols = () => Math.max(20, Math.floor(out.clientWidth / Math.max(4, measure.getBoundingClientRect().width / 10)) - 1);
  const line = (l) => {
    const el = h("div", { class: "tl " + (l.cls || "") });
    if (l.segs) for (const s of l.segs) el.append(h("span", { class: s.cls || "", text: s.text }));
    else el.textContent = l.text;
    return el;
  };
  const print = (l) => {
    if (l.art === "logo") out.append(h("div", { class: "tl-fetch" + (l.side ? " side" : "") }, h("span", { class: "tl-logo", html: OMARCHY_ICON_SVG }), h("div", { class: "tl-info" }, l.lines.map(line))));
    else out.append(line(l));
  };
  const setPrompt = () => prompt.replaceChildren(h("span", { class: "green", text: `${shell.config.user}@${shell.config.host}` }), h("span", { class: "accent", text: " ~ " }), "› ");
  const ctx = () => shell.termContext(cols(), hist);
  const keyRow = h("div", { class: "term-keys" }, ...[["Tab", "Tab"], ["Esc", "Esc"], ["↑", "Up"], ["↓", "Down"], ["←", "Left"], ["→", "Right"], ["|", "|"], ["~", "~"], ["/", "/"], ["-", "-"]].map(([label, k]) => {
    const b = btn(label, () => key(k), "tk", { "aria-label": k });
    b.addEventListener("pointerdown", (e) => e.preventDefault()); // keep the keyboard up
    return b;
  }));
  function key(k) {
    if (k === "Tab") {
      const r = complete(input.value, ctx());
      input.value = r.line;
      if (r.options.length) print({ text: r.options.join("  "), cls: "muted" });
    } else if (k === "Esc") input.value = "";
    else if (k === "Up") { if (hi > 0) input.value = hist[--hi]; }
    else if (k === "Down") { hi = Math.min(hist.length, hi + 1); input.value = hist[hi] || ""; }
    else if (k === "Left" || k === "Right") { const p = (input.selectionStart ?? input.value.length) + (k === "Left" ? -1 : 1); input.setSelectionRange(Math.max(0, p), Math.max(0, p)); }
    else { const p = input.selectionStart ?? input.value.length; input.value = input.value.slice(0, p) + k + input.value.slice(p); input.setSelectionRange(p + 1, p + 1); }
    input.focus();
    out.scrollTop = out.scrollHeight;
  }
  body.append(h("div", { class: "term", onclick: (e) => { if (!e.target.closest(".term-keys") && !getSelection().toString()) input.focus(); } }, measure, out, form, keyRow));
  setPrompt();
  requestAnimationFrame(() => {
    print({ text: shell.config.motd, cls: "muted" });
    for (const l of run("fastfetch", ctx()).lines) print(l);
  });
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const line = input.value;
    input.value = "";
    out.append(h("div", { class: "tl cmd" }, ...prompt.cloneNode(true).childNodes, line));
    if (line.trim()) { hist.push(line); hi = hist.length; store.set("termHistory", hist.slice(-50)); }
    const res = run(line, ctx());
    for (const l of res.lines) print(l);
    const a = res.action;
    if (a?.type === "clear") out.replaceChildren();
    else if (a?.type === "open") shell.openApp(a.id);
    else if (a?.type === "set") { shell.setConfig({ [a.key]: a.value }); setPrompt(); }
    else if (a?.type === "theme") shell.setTheme(a.id);
    else if (a?.type === "bg") shell.setWallpaper(a.value);
    else if (a?.type === "web") shell.openWeb(a.url);
    else if (a?.type === "lock") shell.lock();
    else if (a?.type === "menu") shell.menu();
    else if (a?.type === "screensaver") shell.screensaver();
    else if (a?.type === "reboot") setTimeout(shell.reboot, 400);
    else if (a?.type === "reset") shell.reset();
    else if (a?.type === "close") shell.close();
    out.scrollTop = out.scrollHeight;
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowUp") { e.preventDefault(); key("Up"); }
    if (e.key === "ArrowDown") { e.preventDefault(); key("Down"); }
    if (e.key === "Tab") { e.preventDefault(); key("Tab"); }
    if (e.key === "l" && e.ctrlKey) { e.preventDefault(); out.replaceChildren(); }
  });
}

// ---------------- Notes ----------------
function notes(body, shell) {
  const status = h("span", { class: "muted small" });
  const count = h("span", { class: "muted small" });
  const ta = h("textarea", { class: "notes", placeholder: "Write anything. It saves on this device as you type.", spellcheck: "true" });
  ta.value = store.getText("notes");
  const counts = () => { const t = ta.value.trim(); count.textContent = `${t ? t.split(/\s+/).length : 0} words`; };
  let t;
  ta.addEventListener("input", () => {
    clearTimeout(t);
    status.textContent = "…";
    counts();
    t = setTimeout(() => { store.setText("notes", ta.value); status.textContent = "saved"; }, 300);
  });
  const share = async () => {
    try { if (navigator.share) await navigator.share({ text: ta.value }); else { await navigator.clipboard.writeText(ta.value); shell.toast("Copied"); } } catch {}
  };
  counts();
  body.append(h("div", { class: "notes-wrap" }, ta, h("div", { class: "row" }, count, h("span", { class: "grow" }), status, btn([ico("share"), " share"], share, "chip"))));
  return () => { clearTimeout(t); store.setText("notes", ta.value); };
}

// ---------------- Calculator ----------------
// Upright it's the plain keypad. A wide window (the phone turned sideways, or a wide screen) adds the scientific keys,
// like a phone's own calculator. Degrees or radians: the chip on the display.
const SCI = [["sin", "sin("], ["cos", "cos("], ["tan", "tan("], ["sin⁻¹", "asin("], ["cos⁻¹", "acos("], ["tan⁻¹", "atan("],
  ["ln", "ln("], ["log", "log("], ["√", "√("], ["x²", "^2"], ["xʸ", "^"], ["x!", "!"], ["π", "π"], ["e", "e"], ["ans", "ans"]];
function calculator(body, shell) {
  const expr = h("div", { class: "calc-expr" });
  const res = h("div", { class: "calc-res", text: "0" });
  const tape = h("div", { class: "calc-tape muted small" });
  let s = "", ans = 0, deg = store.get("calcDeg", true);
  const opts = () => ({ deg, ans });
  const modeBtn = btn("", () => { deg = !deg; store.set("calcDeg", deg); drawMode(); show(); }, "chip calc-mode", { "aria-label": "Angle unit" });
  const drawMode = () => { modeBtn.textContent = deg ? "DEG" : "RAD"; modeBtn.title = deg ? "Angles in degrees (tap for radians)" : "Angles in radians (tap for degrees)"; };
  const show = () => {
    expr.textContent = s || " ";
    expr.scrollLeft = expr.scrollWidth; // on one line (sideways) a long sum shows its end, where you're typing
    try { res.textContent = s ? fmt(evaluate(s, opts())) : "0"; res.classList.remove("muted"); } catch { res.classList.add("muted"); }
  };
  // A result too big or small for plain digits ("1e+21") goes back in as "ans", which the keypad can't mistype
  const fmt = (v) => String(v);
  const press = (k) => {
    if (k === "C") s = "";
    else if (k === "⌫") s = s.replace(/(?:asin|acos|atan|sin|cos|tan|ln|log|√)\($|ans$|.$/u, "");
    else if (k === "=") {
      if (!s) return;
      try {
        const v = evaluate(s, opts());
        tape.textContent = `${s} = ${fmt(v)}`;
        ans = v;
        s = /e/.test(fmt(v)) ? "ans" : fmt(v);
      } catch { res.textContent = "error"; return; }
    } else s = (s + k).slice(0, 200);
    show();
  };
  const keys = ["C", "(", ")", "÷", "7", "8", "9", "×", "4", "5", "6", "−", "1", "2", "3", "+", "0", ".", "⌫", "="];
  const key = (label, k, cls) => btn(label, () => press(k), "key" + cls);
  drawMode();
  body.append(h("div", { class: "calc" }, h("div", { class: "calc-screen" }, modeBtn, tape, expr, res),
    h("div", { class: "calc-sci", "aria-label": "Scientific keys" }, SCI.map(([label, k]) => key(label, k, " sci"))),
    h("div", { class: "calc-pad" }, keys.map((k) => key(k, k, ("÷×−+".includes(k) ? " op" : "") + (k === "=" ? " eq" : "") + (k === "C" ? " warn" : ""))))));
  const onKey = (e) => {
    if (!shell.visible() || e.target.closest?.("input, textarea") || e.ctrlKey || e.metaKey || e.altKey) return;
    const map = { "*": "×", "/": "÷", "-": "−", Enter: "=", "=": "=", Backspace: "⌫", Escape: "C", Delete: "C" };
    const k = map[e.key] || e.key;
    if (keys.includes(k) || (k.length === 1 && "^!".includes(k))) { e.preventDefault(); press(k); }
  };
  addEventListener("keydown", onKey);
  return () => removeEventListener("keydown", onKey);
}

// ---------------- Clock ----------------
const ZONES = [["UTC", "UTC"], ["America/Los_Angeles", "Los Angeles"], ["America/New_York", "New York"], ["Europe/London", "London"],
  ["Europe/Moscow", "Moscow"], ["Asia/Dubai", "Dubai"], ["Asia/Riyadh", "Riyadh"], ["Asia/Kolkata", "Delhi"], ["Asia/Shanghai", "Shanghai"],
  ["Asia/Tokyo", "Tokyo"], ["Australia/Sydney", "Sydney"], ["Europe/Berlin", "Berlin"], ["Europe/Madrid", "Madrid"], ["America/Mexico_City", "Mexico City"]];
function clock(body, shell) {
  const big = h("div", { class: "clock-big" }), date = h("div", { class: "muted" });
  const zones = h("div", { class: "zones" });
  const sw = h("div", { class: "clock-mid", text: "00:00.0" }), laps = h("div", { class: "laps small" });
  const tm = h("div", { class: "clock-mid", text: "--:--" });
  let swStart = 0, swAcc = 0, swOn = false, lapList = [];
  const fmt = (ms) => { const s = Math.max(0, ms) / 1000; return `${String(Math.floor(s / 60)).padStart(2, "0")}:${(s % 60).toFixed(1).padStart(4, "0")}`; };
  const myZones = () => store.get("zones", ["UTC", "America/New_York", "Asia/Tokyo"]);
  const drawZones = () => {
    const now = new Date();
    zones.replaceChildren(...myZones().map((z) => {
      const name = ZONES.find(([id]) => id === z)?.[1] || z;
      let t = "";
      try { t = now.toLocaleTimeString([], { timeZone: z, hour: "numeric", minute: "2-digit", hour12: !shell.config.clock24 }); } catch { t = "?"; }
      return h("div", { class: "zone" }, h("span", { text: name }), h("b", { text: t }),
        btn(ico("close"), () => { store.set("zones", myZones().filter((x) => x !== z)); drawZones(); }, "icon-btn", { "aria-label": "Remove " + name }));
    }), select("add a city", "", [["", "…"], ...ZONES.filter(([id]) => !myZones().includes(id))], (v) => { if (v) { store.set("zones", [...myZones(), v].slice(0, 6)); drawZones(); } }));
  };
  const swBtn = btn("start", () => {
    if (swOn) { swAcc += Date.now() - swStart; swOn = false; swBtn.textContent = "start"; }
    else { swStart = Date.now(); swOn = true; swBtn.textContent = "stop"; }
  });
  const lapBtn = btn("lap", () => {
    const now = swAcc + (swOn ? Date.now() - swStart : 0);
    if (!now) return;
    lapList.unshift(now);
    laps.replaceChildren(...lapList.slice(0, 8).map((l, i) => h("div", { class: "row" }, h("span", { class: "muted", text: `lap ${lapList.length - i}` }), h("span", { class: "grow" }), h("span", { text: fmt(l) }))));
  }, "chip");
  const custom = field({ type: "number", min: 1, max: 600, placeholder: "min", inputmode: "numeric", class: "field small-field" });
  const tick = setInterval(() => {
    const now = new Date();
    big.textContent = fmtTime(now, shell.config.clock24, true);
    date.textContent = now.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" });
    sw.textContent = fmt(swAcc + (swOn ? Date.now() - swStart : 0));
    const left = shell.timer.left();
    tm.textContent = left === null ? "--:--" : fmt(left).slice(0, 5);
    if (now.getSeconds() === 0 && now.getMilliseconds() < 100) drawZones();
  }, 100);
  drawZones();
  body.append(h("div", { class: "clock" },
    h("div", { class: "clock-head" }, big, date),
    box("world", "", zones),
    box("stopwatch", "", sw, h("div", { class: "row" }, swBtn, lapBtn, btn("reset", () => { swAcc = 0; swOn = false; lapList = []; laps.replaceChildren(); swBtn.textContent = "start"; }, "chip")), laps),
    box("timer", "", tm, h("div", { class: "row wrap" }, [1, 3, 5, 10, 25].map((m) => btn(`${m}m`, () => shell.timer.start(m * 60000, `${m} minute timer`), "chip")),
      custom, btn("go", () => { const m = Number(custom.value); if (m > 0 && m <= 600) shell.timer.start(m * 60000, `${m} minute timer`); }, "chip"),
      btn("stop", () => shell.timer.stop(), "chip warn")), h("div", { class: "muted small", text: "Keeps running when you close this app (while the phone app is open)." }))));
  return () => clearInterval(tick);
}

// ---------------- Weather ----------------
function weather(body, shell) {
  const wrap = h("div", { class: "weather" });
  body.append(wrap);
  function picker(msg) {
    const inp = field({ placeholder: "City, e.g. Lisbon", enterkeyhint: "search" });
    const note = h("div", { class: "muted small", text: msg || "" });
    const results = h("div", { class: "list" });
    const go = async () => {
      if (!inp.value.trim()) return;
      note.textContent = "Searching…";
      try {
        const r = await fetch(`https://geocoding-api.open-meteo.com/v1/search?count=5&name=${encodeURIComponent(inp.value.trim())}`);
        const j = await r.json();
        if (!j.results?.length) { note.textContent = "No place found."; return; }
        note.textContent = "";
        results.replaceChildren(...j.results.map((p) => btn([h("span", { text: p.name }), h("span", { class: "muted small", text: " " + [p.admin1, p.country_code].filter(Boolean).join(", ") })],
          () => shell.weather.setPlace([p.name, p.admin1, p.country_code].filter(Boolean).join(", "), p.latitude, p.longitude).then(show), "list-item")));
      } catch { note.textContent = "Couldn't reach the weather service."; }
    };
    inp.addEventListener("keydown", (e) => e.key === "Enter" && go());
    wrap.replaceChildren(box("where are you?", "", inp, h("div", { class: "row" }, btn("search", go), btn("use my location", () => {
      note.textContent = "Asking for your location…";
      navigator.geolocation?.getCurrentPosition(
        (pos) => shell.weather.setPlace("My location", +pos.coords.latitude.toFixed(3), +pos.coords.longitude.toFixed(3)).then(show),
        () => (note.textContent = "Location not allowed. Search a city instead."));
    }, "chip")), note, results, h("div", { class: "muted small", text: "Forecasts by Open-Meteo. Only the place you pick is sent." })));
  }
  async function show() {
    const c = shell.config.weather;
    if (c.lat === null || c.lon === null) return picker();
    if (!shell.weather.cached()) wrap.replaceChildren(h("div", { class: "muted", text: "Loading weather…" }));
    const w = await shell.weather.get();
    if (!w) return picker("Couldn't load the forecast. Check your connection.");
    const [desc, glyph] = wx(w.current.weather_code), deg = w.units === "f" ? "°F" : "°C", c24 = shell.config.clock24;
    const hourStart = Math.max(0, w.hourly.time.findIndex((t) => new Date(t) >= new Date(Date.now() - 3600e3)));
    const lo = Math.min(...w.daily.temperature_2m_min), hi = Math.max(...w.daily.temperature_2m_max);
    wrap.replaceChildren(
      h("div", { class: "wx-now" }, h("div", { class: "wx-glyph", text: glyph }),
        h("div", {}, h("div", { class: "wx-temp", text: `${Math.round(w.current.temperature_2m)}${deg}` }), h("div", { text: desc }),
          h("div", { class: "muted small", text: `feels ${Math.round(w.current.apparent_temperature)}° · wind ${Math.round(w.current.wind_speed_10m)} ${w.units === "f" ? "mph" : "km/h"} · humidity ${Math.round(w.current.relative_humidity_2m)}%` }),
          h("div", { class: "accent small", text: c.city }))),
      box("next hours", "", h("div", { class: "wx-hours" }, w.hourly.time.slice(hourStart, hourStart + 24).map((t, i) => {
        const k = hourStart + i;
        return h("div", { class: "wx-h" }, h("span", { class: "muted small", text: i === 0 ? "now" : fmtTime(new Date(t), c24).replace(":00", "") }),
          h("span", { text: wx(w.hourly.weather_code[k])[1] }), h("b", { text: `${Math.round(w.hourly.temperature_2m[k])}°` }),
          h("span", { class: "small cyan", text: w.hourly.precipitation_probability[k] ? `${w.hourly.precipitation_probability[k]}%` : "" }));
      }))),
      box("7 days", "", ...w.daily.time.map((d, i) => {
        const mn = w.daily.temperature_2m_min[i], mx = w.daily.temperature_2m_max[i], span = Math.max(1, hi - lo);
        return h("div", { class: "wx-day" }, h("span", { class: "wx-dn", text: i === 0 ? "today" : new Date(d + "T12:00").toLocaleDateString([], { weekday: "short" }).toLowerCase() }),
          h("span", { text: wx(w.daily.weather_code[i])[1] }), h("span", { class: "muted", text: `${Math.round(mn)}°` }),
          h("span", { class: "wx-bar" }, h("i", { style: { left: `${((mn - lo) / span) * 100}%`, width: `${Math.max(4, ((mx - mn) / span) * 100)}%` } })),
          h("span", { text: `${Math.round(mx)}°` }));
      })),
      box("sun", "", h("div", { class: "row" }, h("span", { text: `rise ${fmtTime(new Date(w.daily.sunrise[0]), c24)}` }), h("span", { class: "grow" }), h("span", { text: `set ${fmtTime(new Date(w.daily.sunset[0]), c24)}` }))),
      h("div", { class: "row wrap" }, btn("change place", () => picker(), "chip"),
        btn(w.units === "f" ? "use °C" : "use °F", () => { shell.setConfig({ weather: { ...shell.config.weather, units: w.units === "f" ? "c" : "f" } }); shell.weather.get(true).then(show); }, "chip"),
        btn([ico("restart"), " refresh"], () => shell.weather.get(true).then(show), "chip")),
      h("div", { class: "muted small", text: `Updated ${fmtTime(new Date(w.fetchedAt), c24)} · Open-Meteo` }));
  }
  show();
}

// ---------------- Contacts (kept on this device only; never in the config or an AI prompt) ----------------
const cleanNum = (s) => String(s || "").replace(/[^0-9+*#]/g, "");
const people = {
  all: () => store.get("contacts", []).filter((c) => c && typeof c.name === "string" && typeof c.number === "string"),
  save: (list) => store.set("contacts", list.slice(0, 500)),
  byNumber: (n) => { const k = cleanNum(n); return k ? people.all().find((c) => cleanNum(c.number) === k) : null; },
  put(c) { const list = people.all().filter((x) => x.id !== c.id); people.save([...list, c].sort((a, b) => a.name.localeCompare(b.name))); },
  del(id) { people.save(people.all().filter((x) => x.id !== id)); },
};
const initials = (name) => name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => [...w][0]).join("").toUpperCase() || "#";
const AV_COLORS = ["--accent", "--green", "--magenta", "--cyan", "--yellow", "--orange", "--red", "--blue"];
const avatar = (name, cls = "avatar") => {
  let n = 0;
  for (const ch of name) n = (n * 31 + ch.codePointAt(0)) >>> 0;
  return h("span", { class: cls, style: { background: `var(${AV_COLORS[n % AV_COLORS.length]})` }, text: initials(name) });
};
const ago = (t) => {
  const m = Math.floor((Date.now() - t) / 60000);
  if (m < 1) return "now";
  if (m < 60) return m + "m";
  if (m < 1440) return Math.floor(m / 60) + "h";
  return new Date(t).toLocaleDateString([], { month: "short", day: "numeric" });
};

// ---------------- Themes ----------------
function themes(body, shell) {
  const wrap = h("div", { class: "themes" });
  body.append(wrap);
  const photoInput = h("input", { type: "file", accept: "image/*", hidden: true, onchange: async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    try { await files.set("wallpaper", await shrinkPhoto(f)); shell.setWallpaper("photo"); draw(); shell.toast("Wallpaper set"); }
    catch { shell.toast("Couldn't use that picture"); }
  } });
  function draw() {
    const c = shell.config, all = allThemes(c), cur = all[c.theme];
    const card = (t) => {
      const sw = ["red", "yellow", "green", "blue", "magenta", "accent"].map((k) => h("i", { style: { background: t.colors[k] } }));
      const bg = t.wallpapers[0] ? { backgroundImage: `url("${wallpaperUrl(t.wallpapers[0].file, true)}")` } : {};
      const roles = themeIconRoles(t), ic = (n) => h("img", { class: "tc-ic", src: iconSrcFor(n, roles, c.iconStyle), alt: "" });
      return h("button", { class: "theme-card" + (t.id === c.theme ? " on" : ""), type: "button", "aria-label": t.name, "aria-pressed": t.id === c.theme ? "true" : "false",
        style: { ...bg, backgroundColor: t.colors.background, color: t.colors.foreground, "--tc-accent": t.colors.accent },
        onclick: () => { shell.setTheme(t.id); draw(); } },
      h("span", { class: "tc-bar", style: { background: t.colors.background, color: t.colors.foreground } }, h("span", { class: "tc-dot", style: { background: t.colors.accent } }), h("span", { text: "9:41" })),
      t.wallpapers[0] ? null : h("span", { class: "tc-logo", html: OMARCHY_LOGO_SVG, style: { color: t.colors.accent } }),
      h("span", { class: "tc-icons" }, ["omarchy-browser", "music", "manga", "sketch"].map(ic)),
      h("span", { class: "tc-foot", style: { background: t.colors.background } }, h("span", { class: "tc-name", text: t.name }), h("span", { class: "swatches" }, sw)));
    };
    const strip = h("div", { class: "theme-strip" }, Object.values(all).map(card));
    const isOn = (value) => c.wallpaper === value || (c.wallpaper === "auto" && (value === cur.wallpapers[0]?.file || (!cur.wallpapers.length && value === "logo")));
    const wp = (label, value, style, kids = []) => h("button", { class: "wp" + (isOn(value) ? " on" : ""), type: "button", "aria-label": label,
      style, onclick: () => { if (value === "photo") photoInput.click(); else { shell.setWallpaper(value); draw(); } } }, ...kids, h("span", { class: "wp-l", text: label }));
    wrap.replaceChildren(
      h("div", { class: "row" }, h("b", { text: cur.name }), h("span", { class: "muted small", text: ` ${cur.mode} · ${Object.keys(all).length} themes` })),
      strip,
      box("wallpaper", "", h("div", { class: "wp-row" },
        ...cur.wallpapers.map((w) => wp(w.title, w.file, { backgroundImage: `url("${wallpaperUrl(w.file, true)}")` })),
        wp("omarchy", "logo", { background: cur.colors.background, color: cur.colors.accent }, [h("span", { class: "wp-logo", html: OMARCHY_LOGO_SVG })]),
        wp("your photo", "photo", {}, [ico("image")])), photoInput),
      box("look", "",
        slider("corners", c.radius, 0, 16, 1, (v) => shell.setConfig({ radius: v }, { quiet: true })),
        slider("borders", c.border, 0, 4, 1, (v) => shell.setConfig({ border: v }, { quiet: true })),
        slider("gaps", c.gaps, 0, 16, 1, (v) => shell.setConfig({ gaps: v }, { quiet: true })),
        slider("text size", c.fontScale, 0.85, 1.3, 0.05, (v) => shell.setConfig({ fontScale: v }, { quiet: true }), (v) => Math.round(v * 100) + "%")),
      c.customThemes.length ? box("yours", "", ...c.customThemes.map((t) => h("div", { class: "list-item" }, h("span", { text: t.name }), h("span", { class: "grow" }),
        btn(ico("trash"), () => { shell.setConfig({ customThemes: c.customThemes.filter((x) => x.id !== t.id) }); draw(); }, "icon-btn", { "aria-label": "Delete " + t.name })))) : "",
      h("div", { class: "row wrap" }, btn([ico("spark"), " make a theme with AI"], () => shell.openApp("ai"), "chip"), btn("next theme", () => { const ids = Object.keys(all); shell.setTheme(ids[(ids.indexOf(c.theme) + 1) % ids.length]); draw(); }, "chip")),
      h("div", { class: "muted small", text: "Themes and wallpapers are Omarchy's own (MIT). Terminal: omarchy-theme-set nord." }));
    requestAnimationFrame(() => {
      const on = strip.querySelector(".on");
      if (on) strip.scrollLeft = on.offsetLeft - (strip.clientWidth - on.offsetWidth) / 2;
    });
  }
  draw();
}

// ---------------- Settings ----------------
function settings(body, shell) {
  const wrap = h("div", { class: "settings" });
  body.append(wrap);
  const file = h("input", { type: "file", accept: "application/json,.json", hidden: true, onchange: async (e) => {
    const obj = extractJSON(await e.target.files[0].text());
    if (!obj) return shell.toast("That file isn't a config");
    const { config, errors } = validateConfig(obj);
    shell.replaceConfig(config);
    shell.toast(errors.length ? "Imported, with fixes" : "Imported");
    draw();
  } });
  function draw() {
    const c = shell.config;
    const name = (key) => field({ value: c[key], maxlength: 20, onchange: (e) => { shell.setConfig({ [key]: e.target.value.trim() }); draw(); } });
    wrap.replaceChildren(
      box("you", "", h("label", { class: "select-row" }, h("span", { text: "user" }), name("user")), h("label", { class: "select-row" }, h("span", { text: "host" }), name("host"))),
      box("look", "", select("app icons", c.iconStyle, [["papercraft", "Papercraft"], ["arcade", "Arcade (pixel)"]], (v) => shell.setConfig({ iconStyle: v })),
        toggle("24-hour clock", c.clock24, (v) => shell.setConfig({ clock24: v })), h("div", { class: "row" }, btn([ico("palette"), " themes & wallpaper"], () => shell.openApp("themes"), "chip"))),
      box("search", "", select("ask", c.assistant, Object.entries(ASSISTANTS).map(([k, a]) => [k, a.name]), (v) => shell.setConfig({ assistant: v })),
        h("div", { class: "muted small", text: "Search shows your apps first. Anything else becomes a question for this assistant, opened on its own site." })),
      box("lock & idle clock", "",
        toggle("lock when the app opens", c.lockOnStart, (v) => shell.setConfig({ lockOnStart: v })),
        h("div", { class: "row wrap" }, btn(shell.hasPin() ? "change PIN" : "set a PIN", () => shell.pinSetup(draw), "chip"),
          shell.hasPin() ? btn("remove PIN", () => { shell.clearPin(); draw(); shell.toast("PIN removed"); }, "chip warn") : null),
        h("div", { class: "muted small", text: "The PIN is a privacy screen for this web app, not device security. It's stored as a salted hash on this device." }),
        select("idle clock after", c.screensaver, [[0, "never"], [1, "1 minute"], [2, "2 minutes"], [5, "5 minutes"], [10, "10 minutes"], [30, "30 minutes"]], (v) => shell.setConfig({ screensaver: Number(v) })),
        btn("show it now", () => shell.screensaver(), "chip")),
      box("weather", "", h("div", { class: "row wrap" }, h("span", { text: c.weather.city || "no place yet" }), h("span", { class: "grow" }), btn("change", () => shell.openApp("weather"), "chip")),
        select("units", c.weather.units, [["auto", "automatic"], ["c", "°C"], ["f", "°F"]], (v) => { shell.setConfig({ weather: { ...shell.config.weather, units: v } }); shell.weather.get(true); })),
      box("backup", "", h("div", { class: "row wrap" }, btn([ico("download"), " export"], () => {
        const a = h("a", { href: URL.createObjectURL(new Blob([JSON.stringify(shell.config, null, 2)], { type: "application/json" })), download: "omaphone-config.json" });
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 1000);
      }, "chip"), btn([ico("upload"), " import"], () => file.click(), "chip"), btn("reset to stock", () => shell.reset(), "chip warn")), file,
      h("div", { class: "muted small", text: "Your config is the look. Notes, scores and your PIN stay on this device and aren't in it." })),
      box("about this tablet", "", aboutList(shell)));
  }
  draw();
}

/** Settings > About: what this device and browser share about themselves (nothing is sent anywhere). */
function aboutList(shell) {
  const ua = navigator.userAgent;
  const ios = ua.match(/OS (\d+)[_.](\d+)(?:[_.](\d+))? like Mac/), android = ua.match(/Android ([\d.]+)/);
  const safari = ua.match(/Version\/(\d+)\.(\d+)/); // Safari 26+ keeps saying "OS 18_6"; its own version is the iOS version
  const system = ios && safari && Number(safari[1]) >= 26 ? `iOS ${safari[1]}.${safari[2]}` : ios ? `iOS ${ios[1]}.${ios[2]}${ios[3] ? "." + ios[3] : ""}` : android ? `Android ${android[1]}` : /Mac OS X/.test(ua) ? "macOS"
    : /Windows/.test(ua) ? "Windows" : /CrOS/.test(ua) ? "ChromeOS" : /Linux/.test(ua) ? "Linux" : "unknown";
  const browser = /EdgA?\//.test(ua) ? "Edge" : /CriOS|Chrome\//.test(ua) ? (/Chromium/.test(ua) ? "Chromium" : "Chrome") : /FxiOS|Firefox\//.test(ua) ? "Firefox" : /Safari\//.test(ua) ? "Safari" : "a browser";
  const standalone = window.navigator.standalone || matchMedia("(display-mode: standalone)").matches;
  const storage = h("span", { text: "…" });
  navigator.storage?.estimate?.().then(({ usage = 0, quota = 0 }) => {
    const mb = (b) => (b / 1048576 < 1 ? "<1 MB" : Math.round(b / 1048576) + " MB");
    storage.textContent = quota ? `${mb(usage)} used of ${quota > 2 ** 30 ? (quota / 2 ** 30).toFixed(1) + " GB" : mb(quota)}` : mb(usage) + " used";
  }).catch(() => { storage.textContent = "not shared"; });
  if (!navigator.storage?.estimate) storage.textContent = "not shared";
  // iPhones that share a screen size can't be told apart by a web page: let the user pick theirs once
  const dev = shell.deviceInfo();
  const device = dev.choices.length
    ? h("select", { class: "field kv-sel", "aria-label": "Your model", onchange: (e) => { shell.setDevice(e.target.value); shell.toast(e.target.value ? "This phone is now " + e.target.value : "Back to the screen size"); } },
      h("option", { value: "", text: dev.size + " (pick yours)", selected: !dev.choices.includes(dev.name) }),
      dev.choices.map((m) => h("option", { value: m, text: m, selected: m === dev.name })))
    : dev.name;
  const rows = [["device", device], ["system", system], ["browser", browser + (standalone ? " · home screen app" : "")],
    ["screen", `${screen.width}×${screen.height} @${Math.round(devicePixelRatio * 100) / 100}x`],
    ["memory", navigator.deviceMemory ? `${navigator.deviceMemory} GB or more` : "not shared"], ["storage", storage],
    ["version", "mockup, from omarchy-phone " + APP_VERSION], ["theme", shell.theme.name], ["icons", shell.config.iconStyle], ["uptime", shell.uptime()],
    ["battery", shell.battery() || "not shared"]];
  return h("div", { class: "kv" }, rows.map(([k, v]) => h("div", { class: "kv-row" }, h("span", { class: "muted", text: k }), typeof v === "string" ? h("span", { text: v }) : v)));
}

// ---------------- About ----------------
function about(body, shell) {
  const li = (a, b) => h("li", {}, h("b", { class: "accent", text: a }), " " + b);
  body.append(h("div", { class: "about" },
    h("div", { class: "about-logo", html: OMARCHY_LOGO_SVG }),
    h("p", { class: "center", text: "Tablet UI mockup, built from Omarchy-style Phone" }),
    h("p", { class: "muted small center", text: "Unofficial. Not affiliated with or endorsed by Omarchy, DHH or 37signals." }),
    box("getting around", "", h("ul", {},
      li("Back, Home, Open apps", "are always at the bottom left."),
      li("Close", "is at the top right of every app. You can also close apps from the memory box on home."),
      li("Beside", "opens a second app next to the one you're in."),
      li("Full screen", "hides everything but the app."),
      li("Time, Wi-Fi or battery", "opens quick settings."))),
    box("credits", "", h("p", { class: "small", text: "Shell, small apps and games: Omarchy-style Phone by Expatrocious (MIT). Logo, themes, wallpapers and icon style: Omarchy by David Heinemeier Hansson and contributors (MIT). Font: JetBrains Mono (OFL)." })),
    h("div", { class: "row wrap" }, btn("omarchy-phone \u2197", () => shell.openSite("https://github.com/Expatrocious/omarchy-phone"), "chip"))));
}

export const MOUNTS = { terminal, notes, calculator, clock, weather, snake, mines, bricks, themes, settings, about, activity,
  browser, music, manga, sketch, t3 };
