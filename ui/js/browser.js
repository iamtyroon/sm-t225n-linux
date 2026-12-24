// A stand-in for the real browser (Firefox on the tablet): tabs, an address bar and a start page.
import { h, btn, ico } from "./dom.js";
import { SITES } from "./library.js";

const READ = [["The quiet return of the paper map", "6 min"], ["How tide pools keep time", "9 min"], ["A beginner's guide to repairing old tablets", "12 min"], ["Why night trains are back", "7 min"]];
let tabs = [{ url: "" }], cur = 0;

export function browser(body, shell, opts) {
  body.classList.add("flush");
  const strip = h("div", { class: "br-tabs", role: "tablist" }), page = h("div", { class: "br-page" });
  const addr = h("input", { class: "br-addr", placeholder: "Search or type an address", autocapitalize: "off", autocomplete: "off", spellcheck: "false", enterkeyhint: "go", "aria-label": "Address" });
  const go = (url) => { tabs[cur] = { url, back: tabs[cur].url || tabs[cur].back }; draw(); };
  const open = (url) => { if (!url) return; if (!tabs[cur].url) return go(url); tabs.push({ url }); cur = tabs.length - 1; draw(); };
  const name = (u) => SITES.find((s) => s.host === u)?.name || u.replace(/^https?:\/\//, "");
  function draw() {
    const t = tabs[cur];
    strip.replaceChildren(...tabs.map((x, i) => h("div", { class: "br-tab" + (i === cur ? " on" : "") }, h("button", { type: "button", role: "tab", "aria-selected": String(i === cur), onclick: () => { cur = i; draw(); } }, h("span", { text: x.url ? name(x.url) : "New tab" })),
      btn(ico("close"), () => { tabs.splice(i, 1); if (!tabs.length) tabs = [{ url: "" }]; cur = Math.min(cur - (i < cur ? 1 : 0), tabs.length - 1); draw(); }, "br-x", { "aria-label": "Close tab" }))),
      btn(ico("plus"), () => { tabs.push({ url: "" }); cur = tabs.length - 1; draw(); addr.focus(); }, "br-new", { "aria-label": "New tab" }));
    addr.value = t.url;
    if (!t.url) {
      page.replaceChildren(h("div", { class: "br-start" }, h("div", { class: "br-sites" }, SITES.map((s) => h("button", { class: "site big", type: "button", onclick: () => go(s.host) }, h("i", { style: { color: `var(--${s.c})` }, text: s.name[0] }), h("span", { text: s.name })))),
        h("h2", { text: "Saved to read" }), h("div", { class: "br-read" }, READ.map(([a, b]) => h("button", { type: "button", onclick: () => go(a) }, h("b", { text: a }), h("span", { class: "muted", text: b }))))));
      return;
    }
    const saved = READ.some(([a]) => a === t.url), web = /^[^\s]+\.[^\s]+$/.test(t.url);
    page.replaceChildren(h("div", { class: "br-mock" }, h("h1", { text: name(t.url) }),
      h("p", { text: "This is a mockup, so pages don't load here. On the tablet, this space is Firefox." }),
      saved ? null : btn([web ? "Open in this computer's browser" : "Search on DuckDuckGo", " ↗"], () => shell.openSite(web ? "https://" + t.url.replace(/^https?:\/\//, "") : "https://duckduckgo.com/?q=" + encodeURIComponent(t.url)), "btn"),
      btn("Back to the start page", () => go(""), "btn quiet")));
  }
  const nav = h("form", { class: "br-nav", onsubmit: (e) => { e.preventDefault(); if (addr.value.trim()) go(addr.value.trim()); addr.blur(); } },
    btn(ico("back"), () => go(tabs[cur].url ? "" : tabs[cur].back || ""), "tb", { "aria-label": "Page back" }), btn(ico("restart"), draw, "tb", { "aria-label": "Reload" }), addr);
  body.append(strip, nav, page);
  const onUrl = (e) => open(e.detail);
  addEventListener("tablet:url", onUrl);
  draw();
  if (opts.focus) setTimeout(() => addr.focus({ preventScroll: true }), 120);
  return () => removeEventListener("tablet:url", onUrl);
}
