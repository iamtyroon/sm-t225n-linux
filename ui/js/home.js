// The tablet's home: the time and what's open on the left, the four main apps on the right with something
// useful on each (what's playing, where you stopped reading), and the small apps underneath.
import { h, btn, ico, appIcon, fmtTime, cssVar } from "./dom.js";
import { APP_META, MAIN_APPS } from "./catalog.js";
import { player, albumOf, cover, clock, reading, SERIES, SITES, PAGES } from "./library.js";
import { drawCover } from "./manga-art.js";
import { lastSketch } from "./sketch.js";
import { waiting, onThreads } from "./t3.js";

const gb = (mb) => (mb / 1024).toFixed(1);

export function mountHome(root, shell) {
  const time = h("div", { class: "hm-time" }), date = h("div", { class: "hm-date" }), mem = h("section", { class: "hm-mem card", "aria-label": "Memory and open apps" });
  const card = (id, ...kids) => {
    const m = APP_META.find((a) => a.id === id);
    return h("section", { class: "card hm-" + id }, h("button", { class: "card-h", type: "button", "aria-label": "Open " + m.name, onclick: () => shell.openApp(id) }, appIcon(m.icon, "card-ic"), h("span", { text: m.name }), ico("chevron")), h("div", { class: "card-b" }, kids));
  };

  // browser
  const web = card("browser",
    h("button", { class: "hm-addr", type: "button", onclick: () => shell.openApp("browser", { focus: true }) }, ico("search"), h("span", { text: "Search or type an address" })),
    h("div", { class: "hm-sites" }, SITES.map((s) => h("button", { class: "site", type: "button", onclick: () => shell.openWeb(s.host) }, h("i", { style: { color: `var(--${s.c})` }, text: s.name[0] }), h("span", { text: s.name })))));

  // music
  const art = h("button", { class: "art", type: "button", "aria-label": "Open Music", onclick: () => shell.openApp("music") }), title = h("b"), artist = h("span", { class: "muted" }), bar = h("i"), at = h("span"), len = h("span");
  const play = btn(ico("play"), () => player.toggle(), "pl pl-main");
  const music = card("music", art, h("div", { class: "hm-now" }, title, artist, h("div", { class: "prog" }, bar), h("div", { class: "prog-t muted" }, at, len),
    h("div", { class: "pl-row" }, btn(ico("prev"), () => player.skip(-1), "pl", { "aria-label": "Previous" }), play, btn(ico("next"), () => player.skip(1), "pl", { "aria-label": "Next" }))));

  // manga and sketch are drawn again whenever home comes back
  const mangaB = h("div", { class: "hm-read" }), sketchB = h("div", { class: "hm-sk" });
  const need = h("span", { class: "ap-n" });
  const drawNeed = () => { const n = waiting(); need.textContent = n ? String(n) : ""; };
  const small = h("div", { class: "hm-apps" }, APP_META.filter((a) => !MAIN_APPS.includes(a.id) && !["activity", "about", "snake", "mines", "bricks"].includes(a.id)).map((m) =>
    h("button", { class: "ap", type: "button", onclick: () => shell.openApp(m.id) }, appIcon(m.icon), h("span", { text: m.name }), m.id === "t3" ? need : null)));
  root.replaceChildren(h("div", { class: "hm" },
    h("div", { class: "hm-side" }, h("button", { class: "hm-clock", type: "button", "aria-label": "Open Clock", onclick: () => shell.openApp("clock") }, time, date), mem),
    h("div", { class: "hm-cards" }, web, music, card("manga", mangaB), card("sketch", sketchB)), small));

  let artOf = "";
  const drawMusic = () => {
    const t = player.now, a = albumOf(t);
    if (artOf !== a.id) { art.innerHTML = cover(a); artOf = a.id; } // constant SVG from library.js
    title.textContent = t.title; artist.textContent = a.artist;
    bar.style.width = (player.at / t.secs) * 100 + "%"; at.textContent = clock(player.at); len.textContent = clock(t.secs);
    play.replaceChildren(ico(player.playing ? "pause" : "play")); play.setAttribute("aria-label", player.playing ? "Pause" : "Play");
  };
  const mini = (s, cls) => { const c = h("canvas", { class: cls, "aria-hidden": "true" }); drawCover(c, s, cssVar("--" + s.tone)); return c; };
  const drawReading = () => {
    const s = reading.last, [ch, p] = reading.at(s.id), open = (id) => () => shell.openApp("manga", { series: id, to: true });
    mangaB.replaceChildren(h("button", { class: "cv", type: "button", "aria-label": "Keep reading " + s.title, onclick: open(s.id) }, mini(s, "")),
      h("div", { class: "hm-rd" }, h("b", { text: s.title }), h("span", { class: "muted", text: `Chapter ${ch}, page ${p + 1} of ${PAGES}` }), h("div", { class: "prog" }, h("i", { style: { width: ((p + 1) / PAGES) * 100 + "%" } })),
        btn("Keep reading", open(s.id), "btn")),
      h("div", { class: "hm-more" }, SERIES.filter((x) => x !== s && reading.started(x.id)).slice(0, 2).map((x) => h("button", { class: "cv", type: "button", "aria-label": "Read " + x.title, onclick: open(x.id) }, mini(x, "")))));
  };
  const drawSketch = () => sketchB.replaceChildren(h("button", { class: "sk-prev", type: "button", "aria-label": "Open your last sketch", onclick: () => shell.openApp("sketch") }, h("img", { src: lastSketch(), alt: "Your last sketch" })),
    h("div", { class: "hm-skb" }, btn([ico("edit"), "Continue"], () => shell.openApp("sketch"), "btn"), btn([ico("plus"), "New sketch"], () => shell.openApp("sketch", { fresh: true, to: true }), "btn quiet")));
  const drawMem = () => {
    const m = shell.memory(), pct = (x) => (x / m.total) * 100 + "%", list = [...m.apps].sort((a, b) => b.mb - a.mb);
    mem.replaceChildren(...[h("div", { class: "mem-h" }, h("b", { text: "Memory" }), h("span", { text: `${gb(m.used)} of ${gb(m.total)} GB` })),
      h("div", { class: "mem-bar" + (m.used / m.total > 0.8 ? " full" : "") }, h("i", { class: "sys", style: { width: pct(m.system) } }), list.map((a) => h("i", { style: { width: pct(a.mb) } }))),
      list.length ? h("ul", { class: "mem-l" }, list.map((a) => h("li", {}, h("button", { class: "mem-a", type: "button", onclick: () => shell.goTo(a.wid) }, appIcon(APP_META.find((x) => x.id === a.id).icon, "mem-ic"), h("span", { text: a.name }), h("span", { class: "muted", text: a.mb + " MB" })),
        btn(ico("close"), () => { shell.kill(a.wid); api.update(); }, "mem-x", { "aria-label": "Close " + a.name })))) : h("p", { class: "muted mem-none", text: "No apps open." }),
      list.length > 1 ? btn("Close all", () => { for (const a of list) shell.kill(a.wid); api.update(); }, "btn quiet mem-all") : null].filter(Boolean));
  };
  let key = "";
  const api = {
    update(now = new Date()) {
      time.textContent = fmtTime(now, shell.config.clock24).replace(/\s?[AP]M$/i, "");
      date.textContent = now.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" });
      const k = shell.memory().apps.map((a) => a.wid).join() + reading.last.id + reading.at(reading.last.id) + shell.config.theme + lastSketch().length;
      if (k !== key) { key = k; drawMem(); drawReading(); drawSketch(); }
    },
    cleanup() { off(); offTheme(); offT3(); },
  };
  const off = player.on(drawMusic), offTheme = shell.onTheme(() => { key = ""; api.update(); });
  const offT3 = onThreads(drawNeed);
  drawMusic(); drawNeed(); api.update();
  return api;
}
