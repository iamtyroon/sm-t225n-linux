// Sketch: a real drawing canvas. Works with a finger, a mouse or a stylus; a pen that reports pressure gets it.
import { h, btn, ico } from "./dom.js";
import { store } from "./store.js";

const COLORS = ["#1d1c22", "#d2452f", "#e8932c", "#f2c94c", "#3f8f5b", "#2b7fa8", "#6d5bb8", "#f7f4ec"];
const SIZES = [3, 8, 20];
const W = 1600, H = 1000, PAPER = "#f7f4ec";
let strokes = store.get("sketch", null) || sample();

function sample() { // a small doodle so the first look isn't an empty page: hills, a sun and a kite
  const s = [], line = (color, size, pts) => s.push({ tool: "pen", color, size, pts: pts.map(([x, y]) => [x, y, 0.5]) }), curve = (n, f) => Array.from({ length: n + 1 }, (_, i) => f(i / n));
  line(COLORS[2], 20, curve(48, (t) => [1180 + 105 * Math.cos(t * 6.4), 300 + 105 * Math.sin(t * 6.4)]));
  line(COLORS[5], 20, curve(60, (t) => [120 + t * 1360, 720 - 130 * Math.sin(t * 5) - 40 * Math.sin(t * 13)]));
  line(COLORS[0], 8, curve(60, (t) => [120 + t * 1360, 830 - 60 * Math.sin(t * 7 + 1)]));
  for (const [x, y, r] of [[420, 330, 90], [640, 250, 64], [600, 420, 50]]) line(COLORS[0], 8, curve(24, (t) => [x - r + t * 2 * r, y - Math.abs(Math.sin(t * 6.283)) * r * 0.42 + (t < 0.5 ? 0.5 - t : t - 0.5) * r * 0.3]));
  line(COLORS[4], 20, curve(30, (t) => [900 + t * 560, 905 - 34 * Math.sin(t * 3.1)]));
  return s;
}
function paint(g, s, from = 1) {
  g.save(); g.lineCap = g.lineJoin = "round"; g.strokeStyle = g.fillStyle = s.tool === "eraser" ? PAPER : s.color; g.globalAlpha = 1;
  const wide = (p) => s.size * (s.tool === "eraser" ? 3 : 0.55 + p * 0.9);
  if (s.pts.length === 1) { g.beginPath(); g.arc(s.pts[0][0], s.pts[0][1], wide(s.pts[0][2]) / 2, 0, 7); g.fill(); }
  for (let i = Math.max(1, from); i < s.pts.length; i++) { // midpoint curves: smooth without waiting for the end of the stroke
    const a = s.pts[i - 2] || s.pts[i - 1], b = s.pts[i - 1], c = s.pts[i]; g.lineWidth = wide(c[2]); g.beginPath();
    g.moveTo((a[0] + b[0]) / 2, (a[1] + b[1]) / 2); g.quadraticCurveTo(b[0], b[1], (b[0] + c[0]) / 2, (b[1] + c[1]) / 2);
    if (i === s.pts.length - 1 && from === 1) g.lineTo(c[0], c[1]); g.stroke();
  }
  g.restore();
}
function render(cv, w) { cv.width = w; cv.height = (w * H) / W; const g = cv.getContext("2d"); g.fillStyle = PAPER; g.fillRect(0, 0, cv.width, cv.height); g.scale(w / W, w / W); for (const s of strokes) paint(g, s); return g; }
let thumb = "";
export function lastSketch() { if (!thumb) { const c = document.createElement("canvas"); render(c, 480); thumb = c.toDataURL("image/webp", 0.8); } return thumb; }

export function sketch(body, shell, opts) {
  body.classList.add("flush");
  if (opts.fresh) { strokes = []; thumb = ""; store.set("sketch", strokes); }
  let tool = "pen", color = COLORS[0], size = SIZES[1], undone = [], live = null, penOnly = store.get("penOnly", false);
  const cv = h("canvas", { class: "sk-cv", "aria-label": "Drawing" }), bar = h("div", { class: "sk-bar", role: "toolbar", "aria-label": "Drawing tools" });
  let g = render(cv, W);
  const changed = () => { thumb = ""; store.set("sketch", strokes); tools(); };
  const at = (e) => { const r = cv.getBoundingClientRect(); return [Math.round(((e.clientX - r.left) / r.width) * W * 10) / 10, Math.round(((e.clientY - r.top) / r.height) * H * 10) / 10, e.pointerType === "pen" && e.pressure ? Math.round(e.pressure * 100) / 100 : 0.5]; };
  cv.addEventListener("pointerdown", (e) => {
    if (live || (penOnly && e.pointerType === "touch") || e.button > 0) return;
    e.preventDefault(); try { cv.setPointerCapture(e.pointerId); } catch {}
    live = { id: e.pointerId, s: { tool, color, size, pts: [at(e)] } }; undone = []; strokes.push(live.s); paint(g, live.s);
  });
  cv.addEventListener("pointermove", (e) => {
    if (live?.id !== e.pointerId) return;
    const n = live.s.pts.length; const evs = e.getCoalescedEvents?.() || []; for (const ev of evs.length ? evs : [e]) live.s.pts.push(at(ev)); paint(g, live.s, n);
  });
  const end = (e) => { if (live?.id !== e.pointerId) return; paint(g, live.s); live = null; changed(); };
  cv.addEventListener("pointerup", end); cv.addEventListener("pointercancel", end);
  const T = (label, on, fn, cls = "", attrs = {}) => btn(label, fn, "sk-b " + cls + (on ? " on" : ""), { "aria-pressed": String(!!on), ...attrs });
  function tools() {
    bar.replaceChildren(
      h("div", { class: "sk-g" }, T([ico("edit"), "Pen"], tool === "pen", () => { tool = "pen"; tools(); }), T([ico("eraser"), "Eraser"], tool === "eraser", () => { tool = "eraser"; tools(); })),
      h("div", { class: "sk-g" }, SIZES.map((s, i) => T(h("i", { class: "dotz", style: { width: 6 + i * 7 + "px", height: 6 + i * 7 + "px" } }), size === s, () => { size = s; tools(); }, "sq", { "aria-label": ["Thin", "Medium", "Thick"][i] }))),
      h("div", { class: "sk-g sk-colors" }, COLORS.map((c, i) => T(h("i", { class: "sw", style: { background: c } }), tool === "pen" && color === c, () => { color = c; tool = "pen"; tools(); }, "sq", { "aria-label": ["Ink", "Red", "Orange", "Yellow", "Green", "Blue", "Violet", "Paper"][i] }))),
      h("div", { class: "sk-g" }, T([ico("undo"), "Undo"], false, () => { if (strokes.length) { undone.push(strokes.pop()); g = render(cv, W); changed(); } }, "", { disabled: !strokes.length }),
        T([ico("redo"), "Redo"], false, () => { if (undone.length) { strokes.push(undone.pop()); g = render(cv, W); changed(); } }, "", { disabled: !undone.length }),
        T([ico("trash"), "Clear"], false, () => { undone = [...strokes].reverse(); strokes = []; g = render(cv, W); changed(); shell.toast("Cleared. Redo brings it back, one stroke at a time."); }, "", { disabled: !strokes.length })));
    shell.slot.replaceChildren(btn(penOnly ? "Pen only: on" : "Pen only: off", () => { penOnly = !penOnly; store.set("penOnly", penOnly); tools(); shell.toast(penOnly ? "Fingers and palms won't draw" : "Fingers draw too"); }, "win-b" + (penOnly ? " on" : ""), { "aria-pressed": String(penOnly) }));
  }
  body.append(h("div", { class: "sk" }, h("div", { class: "sk-st" }, cv), bar));
  tools();
}
