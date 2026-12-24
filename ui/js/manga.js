// Manga: a library and a reader. Two pages side by side when the window is wide, one when it's tall.
import { h, btn, ico, cssVar } from "./dom.js";
import { SERIES, PAGES, reading } from "./library.js";
import { drawCover, drawPage } from "./manga-art.js";

export function manga(body, shell, opts) {
  body.classList.add("flush");
  let ro = null, keys = null;
  const stop = () => { ro?.disconnect(); ro = null; if (keys) removeEventListener("keydown", keys); keys = null; shell.slot.replaceChildren(); };

  function library() {
    stop();
    body.replaceChildren(h("div", { class: "mg-lib" }, SERIES.map((s) => {
      const c = h("canvas", { "aria-hidden": "true" }), [ch] = reading.at(s.id), on = reading.started(s.id);
      drawCover(c, s, cssVar("--" + s.tone));
      return h("button", { class: "mg-s", type: "button", "aria-label": s.title, onclick: () => reader(s) }, h("span", { class: "cv" }, c),
        h("span", { class: "muted", text: on ? `Chapter ${ch} of ${s.chapters}` : `${s.chapters} chapters` }));
    })));
  }

  function reader(s) {
    stop();
    let [ch, p] = reading.at(s.id), two = false;
    const spread = h("div", { class: "mg-sp" }), where = h("span", { class: "mg-w" });
    const slide = h("input", { type: "range", min: 0, max: PAGES - 1, step: 1, "aria-label": "Page", oninput: (e) => { p = Number(e.target.value); draw(); } });
    const dir = btn("", () => { reading.rtl = !reading.rtl; draw(); }, "tb wide");
    const turn = (d) => {
      const step = two ? 2 : 1; p += d * step;
      if (p >= PAGES) { if (ch >= s.chapters) { p = PAGES - 1; shell.toast("That's the last chapter"); } else { ch++; p = 0; shell.toast(`Chapter ${ch}`); } }
      else if (p < 0) { if (ch > 1 && p > -step - 1 && d < 0 && p + step === 0) { ch--; p = PAGES - 1; } else p = 0; }
      draw();
    };
    const side = (d) => turn(reading.rtl ? -d : d);
    function draw() {
      if (two) p -= p % 2;
      reading.set(s.id, ch, p);
      const shown = two ? [p, p + 1].filter((n) => n < PAGES) : [p];
      if (reading.rtl) shown.reverse();
      spread.replaceChildren(...shown.map((n) => { const c = h("canvas", { role: "img", "aria-label": `Page ${n + 1}` }); drawPage(c, s.seed + ch, n); return c; }));
      where.textContent = `Chapter ${ch}, page ${p + 1}${two && p + 1 < PAGES ? "-" + (p + 2) : ""} of ${PAGES}`;
      slide.value = p; slide.style.direction = reading.rtl ? "rtl" : "ltr";
      dir.textContent = reading.rtl ? "Right to left" : "Left to right";
    }
    const stage = h("div", { class: "mg-st" }, spread,
      h("button", { class: "mg-z l", type: "button", "aria-label": "Turn page, left side", onclick: () => side(-1) }, ico("left")),
      h("button", { class: "mg-z r", type: "button", "aria-label": "Turn page, right side", onclick: () => side(1) }, ico("right")));
    body.replaceChildren(h("div", { class: "mg-r" }, stage, h("div", { class: "mg-bar" }, where, slide, dir)));
    shell.slot.replaceChildren(btn([ico("back"), "Library"], library, "win-b"), h("span", { class: "win-sub", text: s.title }));
    keys = (e) => { if (!shell.visible()) return; if (e.key === "ArrowLeft") side(-1); if (e.key === "ArrowRight") side(1); };
    addEventListener("keydown", keys);
    ro = new ResizeObserver(() => { const t = body.clientWidth > body.clientHeight * 1.15; if (t !== two || !spread.childElementCount) { two = t; draw(); } });
    ro.observe(body);
  }
  opts.series ? reader(SERIES.find((s) => s.id === opts.series)) : library();
  return stop;
}
