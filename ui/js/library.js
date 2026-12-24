// Sample content for the mockup (all made up) and the little bits of state home and the apps share.
import { store } from "./store.js";

export const ALBUMS = [
  { id: "low", title: "Low Tide", artist: "Harbour Static", art: ["blue", "cyan", "yellow"], shape: "waves" },
  { id: "night", title: "Night Bus Home", artist: "Mira Oduya", art: ["magenta", "orange", "bg-darker"], shape: "road" },
  { id: "paper", title: "Paper Suns", artist: "The Long Weekend", art: ["yellow", "red", "orange"], shape: "sun" },
  { id: "moss", title: "Moss & Wire", artist: "Field Recorder", art: ["green", "cyan", "bg-darker"], shape: "hills" },
];
export const TRACKS = [
  ["low", "Slack Water", 224], ["low", "Buoy Lights", 198], ["low", "Everything Drifts", 251], ["low", "Harbour at Four", 187],
  ["night", "Last Stop", 212], ["night", "Window Seat", 176], ["night", "Neon in the Rain", 243],
  ["paper", "Paper Suns", 205], ["paper", "Kite Weather", 189], ["paper", "August Forever", 231],
  ["moss", "Undergrowth", 262], ["moss", "Fence Hum", 171],
].map(([album, title, secs], i) => ({ id: i, album, title, secs }));
export const albumOf = (t) => ALBUMS.find((a) => a.id === t.album);

const listeners = new Set();
export const player = {
  track: 0, at: 71, playing: false, volume: 0.7, liked: new Set([0]),
  get now() { return TRACKS[this.track]; },
  on(f) { listeners.add(f); return () => listeners.delete(f); },
  emit() { for (const f of listeners) f(); },
  toggle() { this.playing = !this.playing; this.emit(); },
  go(i) { this.track = (i + TRACKS.length) % TRACKS.length; this.at = 0; this.playing = true; this.emit(); },
  skip(d) { d < 0 && this.at > 4 ? ((this.at = 0), this.emit()) : this.go(this.track + d); },
  seek(s) { this.at = s; this.emit(); },
  stop() { this.playing = false; this.emit(); },
};
setInterval(() => { if (!player.playing) return; player.at += 1; if (player.at >= player.now.secs) player.go(player.track + 1); else player.emit(); }, 1000);
export const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/** Album art drawn from the theme's own colors, so it follows whichever theme is on. */
export function cover(album) {
  const [a, b, c] = album.art.map((x) => `var(--${x})`);
  const inner = {
    waves: `<rect width="100" height="100" fill="${a}"/><circle cx="70" cy="28" r="13" fill="${c}"/>` + [46, 58, 70, 82].map((y, i) => `<path d="M0 ${y}q12.5-9 25 0t25 0 25 0 25 0v60H0z" fill="${b}" opacity="${0.35 + i * 0.2}"/>`).join(""),
    road: `<rect width="100" height="100" fill="${c}"/><path d="M0 62h100v38H0z" fill="${a}" opacity=".45"/><path d="M46 44h8l32 56H14z" fill="${a}"/>` + [52, 64, 80].map((y, i) => `<rect x="${49 - i}" y="${y}" width="${2 + i * 2}" height="${6 + i * 4}" fill="${b}"/>`).join("") + `<circle cx="50" cy="32" r="9" fill="${b}"/>`,
    sun: `<rect width="100" height="100" fill="${a}"/>` + [44, 34, 24, 14].map((r, i) => `<circle cx="50" cy="58" r="${r}" fill="${i % 2 ? c : b}"/>`).join(""),
    hills: `<rect width="100" height="100" fill="${c}"/><path d="M0 56l26-24 22 20 20-28 32 34v42H0z" fill="${b}"/><path d="M0 78l34-26 24 18 18-12 24 20v22H0z" fill="${a}"/>`,
  }[album.shape];
  return `<svg viewBox="0 0 100 100" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${inner}</svg>`;
}

export const SERIES = [
  { id: "lamplighter", title: "The Lamplighter's Moon", by: "R. Asagi", chapters: 24, seed: 7, tone: "blue" },
  { id: "ironkite", title: "Iron Kite", by: "Teo Marsh", chapters: 61, seed: 21, tone: "red" },
  { id: "saltroad", title: "Salt Road", by: "Hana Ueda", chapters: 12, seed: 33, tone: "cyan" },
  { id: "quietcity", title: "Quiet City 9", by: "Jun Park", chapters: 40, seed: 48, tone: "magenta" },
  { id: "foxfire", title: "Foxfire Post Office", by: "N. Okafor", chapters: 18, seed: 55, tone: "orange" },
  { id: "deepwell", title: "Deep Well", by: "Ilse Brandt", chapters: 9, seed: 64, tone: "green" },
];
export const PAGES = 18;
const read = store.get("manga", { last: "lamplighter", at: { lamplighter: [12, 7], ironkite: [31, 0], saltroad: [4, 11] }, rtl: true });
export const reading = {
  get last() { return SERIES.find((s) => s.id === read.last) || SERIES[0]; },
  get rtl() { return read.rtl; }, set rtl(v) { read.rtl = v; store.set("manga", read); },
  at: (id) => read.at[id] || [1, 0],
  started: (id) => !!read.at[id],
  set(id, chapter, page) { read.last = id; read.at[id] = [chapter, page]; store.set("manga", read); },
};

export const SITES = [
  { name: "Wikipedia", host: "wikipedia.org", c: "fg-bright" }, { name: "YouTube", host: "youtube.com", c: "red" },
  { name: "Reddit", host: "reddit.com", c: "orange" }, { name: "GitHub", host: "github.com", c: "magenta" },
  { name: "Maps", host: "openstreetmap.org", c: "green" }, { name: "News", host: "bbc.com/news", c: "yellow" },
];
