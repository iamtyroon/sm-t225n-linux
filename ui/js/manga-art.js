// Draws made-up comic pages and covers on a canvas: ink, paper and screentone, the same page every time for a seed.
const rng = (seed) => () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const INK = "#16151a", PAPER = "#f4f1ea", MID = "#8f8c88";

function dots(g, x, y, w, h, step, size, color = INK) {
  g.fillStyle = color;
  for (let j = 0, r = 0; j < h + step; j += step * 0.86, r++) for (let i = (r % 2) * step / 2; i < w + step; i += step) {
    const s = typeof size === "function" ? size(i / w, j / h) : size;
    if (s > 0.2) { g.beginPath(); g.arc(x + i, y + j, s, 0, 7); g.fill(); }
  }
}
function figure(g, x, base, k, R) { // someone in a long coat, seen from behind
  g.fillStyle = INK;
  g.beginPath(); g.arc(x, base - 92 * k, 13 * k, 0, 7); g.fill();
  g.beginPath(); g.moveTo(x - 9 * k, base - 82 * k); g.lineTo(x + 9 * k, base - 82 * k); g.lineTo(x + 20 * k, base - 60 * k);
  g.lineTo(x + (24 + R() * 14) * k, base); g.lineTo(x - (20 + R() * 8) * k, base); g.lineTo(x - 19 * k, base - 60 * k); g.fill();
  g.beginPath(); g.moveTo(x - 6 * k, base - 80 * k); g.quadraticCurveTo(x - 40 * k, base - 84 * k, x - 58 * k, base - (66 + R() * 20) * k); g.lineTo(x - 50 * k, base - 60 * k); g.quadraticCurveTo(x - 30 * k, base - 72 * k, x, base - 72 * k); g.fill();
}
const SCENES = {
  moon(g, x, y, w, h, R) {
    g.fillStyle = INK; g.fillRect(x, y, w, h);
    const r = Math.min(w, h) * 0.27, mx = x + w * (0.3 + R() * 0.4), my = y + h * 0.36;
    g.fillStyle = PAPER; g.beginPath(); g.arc(mx, my, r, 0, 7); g.fill();
    for (let i = 0; i < 26; i++) g.fillRect(x + R() * w, y + R() * h * 0.7, 2, 2);
    g.fillStyle = MID; hills(g, x, y + h * 0.72, w, h * 0.28, R, 5); figure(g, mx + r * 0.2, y + h * 0.88, Math.min(w, h) / 260, R);
    g.fillStyle = INK; hills(g, x, y + h * 0.86, w, h * 0.14, R, 4);
  },
  city(g, x, y, w, h, R) {
    dots(g, x, y, w, h * 0.8, 9, (_, v) => 3.4 * (1 - v));
    for (const [tone, top] of [[MID, 0.3], [INK, 0.5]]) for (let i = x; i < x + w;) {
      const bw = w * (0.08 + R() * 0.12), bh = h * (1 - top) * (0.55 + R() * 0.45);
      g.fillStyle = tone; g.fillRect(i, y + h - bh, bw, bh);
      if (tone === INK) { g.fillStyle = PAPER; for (let a = i + 6; a < i + bw - 7; a += 11) for (let b = y + h - bh + 9; b < y + h - 8; b += 14) if (R() > 0.55) g.fillRect(a, b, 5, 7); }
      i += bw + 2;
    }
  },
  speed(g, x, y, w, h, R) {
    const cx = x + w * (0.35 + R() * 0.3), cy = y + h * 0.5, far = Math.hypot(w, h);
    g.fillStyle = INK;
    for (let a = 0; a < Math.PI * 2; a += 0.035 + R() * 0.06) { const near = Math.min(w, h) * (0.32 + R() * 0.2), t = 0.006 + R() * 0.014;
      g.beginPath(); g.moveTo(cx + Math.cos(a) * near, cy + Math.sin(a) * near); g.lineTo(cx + Math.cos(a - t) * far, cy + Math.sin(a - t) * far); g.lineTo(cx + Math.cos(a + t) * far, cy + Math.sin(a + t) * far); g.fill(); }
    figure(g, cx, cy + Math.min(w, h) * 0.27, Math.min(w, h) / 190, R);
  },
  sea(g, x, y, w, h, R) {
    dots(g, x, y, w, h * 0.5, 8, (_, v) => 2.8 * v);
    g.fillStyle = PAPER; g.beginPath(); g.arc(x + w * 0.7, y + h * 0.3, Math.min(w, h) * 0.14, 0, 7); g.fill(); g.lineWidth = 2.5; g.strokeStyle = INK; g.stroke();
    for (let i = 0; i < 6; i++) { g.fillStyle = i % 2 ? PAPER : INK; const yy = y + h * (0.5 + i * 0.09); g.beginPath(); g.moveTo(x, y + h); g.lineTo(x, yy);
      for (let a = 0; a <= w; a += w / 8) g.quadraticCurveTo(x + a + w / 16, yy - h * (0.05 + R() * 0.05), x + a + w / 8, yy); g.lineTo(x + w * 1.2, y + h); g.fill(); }
  },
  hills(g, x, y, w, h, R) {
    dots(g, x, y, w, h * 0.7, 10, (u) => 3.4 * u); g.fillStyle = MID; hills(g, x, y + h * 0.42, w, h * 0.6, R, 4);
    g.fillStyle = INK; hills(g, x, y + h * 0.64, w, h * 0.4, R, 5); figure(g, x + w * 0.3, y + h * 0.78, Math.min(w, h) / 320, R);
  },
  eye(g, x, y, w, h, R) {
    const cx = x + w / 2, cy = y + h * 0.55, ew = Math.min(w * 0.36, h * 0.8), eh = ew * 0.5;
    dots(g, x, y, w, h, 7, (u, v) => (v < 0.35 ? 2.6 : v > 0.85 ? 1.6 : 0));
    g.strokeStyle = INK; g.lineWidth = Math.max(4, ew * 0.07); g.lineCap = "round";
    g.fillStyle = "#fff"; g.beginPath(); g.moveTo(cx - ew, cy); g.quadraticCurveTo(cx, cy - eh * 1.7, cx + ew, cy); g.quadraticCurveTo(cx, cy + eh * 1.1, cx - ew, cy); g.fill();
    g.fillStyle = INK; g.beginPath(); g.ellipse(cx, cy - eh * 0.12, eh * 0.62, eh * 0.72, 0, 0, 7); g.fill();
    g.fillStyle = "#fff"; g.beginPath(); g.arc(cx + eh * 0.2, cy - eh * 0.38, eh * 0.17, 0, 7); g.fill();
    g.beginPath(); g.moveTo(cx - ew, cy); g.quadraticCurveTo(cx, cy - eh * 1.7, cx + ew, cy); g.stroke();
    g.lineWidth *= 1.5; g.beginPath(); g.moveTo(cx - ew * 0.9, cy - eh * 1.35); g.quadraticCurveTo(cx, cy - eh * 2.1, cx + ew, cy - eh * 1.25); g.stroke();
  },
};
function hills(g, x, y, w, h, R, n) { g.beginPath(); g.moveTo(x, y + h); for (let i = 0; i <= n; i++) g.lineTo(x + (w * i) / n, y + h * (i % 2 ? R() * 0.4 : 0.35 + R() * 0.5)); g.lineTo(x + w, y + h); g.fill(); }
const LINES = ["Still up there?", "It's gone out again.", "...you came back.", "Don't look down.", "The letter said midnight.", "Then we walk.", "Did you hear that?", "One more street.", "I kept it lit."];
function bubble(g, x, y, text, size) {
  g.font = `700 ${size}px JBM, monospace`; g.textAlign = "center"; g.textBaseline = "middle";
  const words = text.split(" "), lines = [""]; for (const w of words) { if ((lines.at(-1) + " " + w).length > 11 && lines.at(-1)) lines.push(w); else lines[lines.length - 1] = (lines.at(-1) + " " + w).trim(); }
  const bw = Math.max(...lines.map((l) => g.measureText(l).width)) / 2 + size * 1.3, bh = lines.length * size * 0.62 + size * 1.1;
  g.fillStyle = "#fff"; g.strokeStyle = INK; g.lineWidth = 2.5;
  g.beginPath(); g.ellipse(x, y, bw, bh, 0, 0, 7); g.fill(); g.stroke();
  g.fillStyle = INK; lines.forEach((l, i) => g.fillText(l, x, y + (i - (lines.length - 1) / 2) * size * 1.2));
}
function panel(g, name, x, y, w, h, R) { g.save(); g.beginPath(); g.rect(x, y, w, h); g.clip(); g.fillStyle = PAPER; g.fillRect(x, y, w, h); SCENES[name](g, x, y, w, h, R); g.restore(); g.strokeStyle = INK; g.lineWidth = 3.5; g.strokeRect(x, y, w, h); }

const LAYOUTS = [ // rows of [height, ...widths]
  [[0.42, 1], [0.28, 0.45, 0.55], [0.3, 1]], [[0.3, 0.6, 0.4], [0.4, 1], [0.3, 0.35, 0.65]], [[0.55, 1], [0.45, 0.5, 0.5]], [[0.26, 1], [0.44, 0.62, 0.38], [0.3, 0.5, 0.5]], [[1, 1]],
];
/** One page, 700x1000. */
export function drawPage(canvas, seed, n) {
  canvas.width = 700; canvas.height = 1000;
  const g = canvas.getContext("2d"), R = rng(seed * 1000 + n * 17 + 3), names = Object.keys(SCENES).sort(() => R() - 0.5);
  g.fillStyle = PAPER; g.fillRect(0, 0, 700, 1000);
  const m = 34, gap = 13; let y = m, k = 0;
  for (const [hh, ...ws] of LAYOUTS[Math.floor(R() * (n % 6 === 5 ? 5 : 4))]) {
    const ph = (1000 - 2 * m - 24) * hh - gap; let x = m;
    for (const wf of ws) { const pw = (700 - 2 * m) * wf - (ws.length > 1 ? gap / 2 : 0); panel(g, names[k++ % names.length], x, y, pw, ph, R);
      if (R() > 0.42) bubble(g, x + pw * (R() > 0.5 ? 0.72 : 0.3), y + ph * 0.24, LINES[Math.floor(R() * LINES.length)], 19); x += pw + gap; }
    y += ph + gap;
  }
  g.fillStyle = INK; g.font = "400 16px JBM, monospace"; g.textAlign = "center"; g.fillText(String(n + 1), 350, 981);
}
/** A cover, 300x430, tinted with a theme color. */
export function drawCover(canvas, s, tint) {
  canvas.width = 300; canvas.height = 430;
  const g = canvas.getContext("2d"), R = rng(s.seed), names = Object.keys(SCENES);
  g.fillStyle = PAPER; g.fillRect(0, 0, 300, 430); SCENES[["moon", "speed", "sea", "city", "hills", "eye"][Math.floor(s.seed / 9) % names.length]](g, 0, 0, 300, 430, R);
  g.globalCompositeOperation = "multiply"; g.fillStyle = tint; g.globalAlpha = 0.85; g.fillRect(0, 0, 300, 430);
  g.globalCompositeOperation = "source-over"; g.globalAlpha = 1;
  g.fillStyle = PAPER; g.fillRect(0, 322, 300, 108); g.fillStyle = tint; g.fillRect(0, 322, 300, 6);
  g.fillStyle = INK; g.textAlign = "left"; g.textBaseline = "alphabetic"; g.font = "700 25px JBM, monospace";
  const lines = [""]; for (const w of s.title.split(" ")) { if ((lines.at(-1) + " " + w).length > 17 && lines.at(-1)) lines.push(w); else lines[lines.length - 1] = (lines.at(-1) + " " + w).trim(); }
  lines.slice(0, 2).forEach((l, i) => g.fillText(l, 16, 358 + i * 28)); g.font = "400 15px JBM, monospace"; g.fillText(s.by, 16, 414);
}
