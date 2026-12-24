// Music: albums and songs on the left, what's playing on the right (Spotify through Riff on the real tablet).
import { h, btn, ico } from "./dom.js";
import { ALBUMS, TRACKS, albumOf, player, cover, clock } from "./library.js";

export function music(body) {
  body.classList.add("flush");
  let show = null; // an album id, or null for everything
  const list = h("div", { class: "mu-list" }), albums = h("div", { class: "mu-albums" }), art = h("div", { class: "mu-art" });
  const title = h("h2"), artist = h("p", { class: "muted" }), at = h("span"), len = h("span");
  const seek = h("input", { type: "range", min: 0, value: 0, "aria-label": "Position", oninput: (e) => player.seek(Number(e.target.value)) });
  const play = btn(ico("play"), () => player.toggle(), "pl pl-main");
  const heart = btn(ico("heart"), () => { const s = player.liked, i = player.track; s.has(i) ? s.delete(i) : s.add(i); player.emit(); }, "pl");
  const vol = h("input", { type: "range", min: 0, max: 1, step: 0.01, value: player.volume, "aria-label": "Volume", oninput: (e) => (player.volume = Number(e.target.value)) });
  body.append(h("div", { class: "mu" }, h("div", { class: "mu-lib" }, albums, list),
    h("div", { class: "mu-now" }, art, h("div", { class: "mu-meta" }, h("div", {}, title, artist), heart), seek, h("div", { class: "prog-t muted" }, at, len),
      h("div", { class: "pl-row" }, btn(ico("prev"), () => player.skip(-1), "pl", { "aria-label": "Previous" }), play, btn(ico("next"), () => player.skip(1), "pl", { "aria-label": "Next" })),
      h("label", { class: "mu-vol" }, ico("sound"), vol))));
  function drawList() {
    albums.replaceChildren(...ALBUMS.map((a) => h("button", { class: "mu-al" + (show === a.id ? " on" : ""), type: "button", "aria-pressed": String(show === a.id), onclick: () => { show = show === a.id ? null : a.id; drawList(); draw(); } },
      h("span", { class: "art", html: cover(a) }), h("b", { text: a.title }), h("span", { class: "muted", text: a.artist }))));
    list.replaceChildren(...TRACKS.filter((t) => !show || t.album === show).map((t) => h("button", { class: "mu-t", type: "button", "data-t": t.id, onclick: () => (player.track === t.id ? player.toggle() : player.go(t.id)) },
      h("span", { class: "mu-i" }), h("span", { class: "mu-n" }, h("b", { text: t.title }), h("span", { class: "muted", text: albumOf(t).artist })), h("span", { class: "muted", text: clock(t.secs) }))));
  }
  let artOf = "", listKey = "";
  function draw() {
    const t = player.now, a = albumOf(t);
    if (artOf !== a.id) { art.innerHTML = cover(a); artOf = a.id; } // constant SVG from library.js
    title.textContent = t.title; artist.textContent = a.artist;
    seek.max = t.secs; seek.value = player.at; at.textContent = clock(player.at); len.textContent = clock(t.secs);
    const k = [player.track, player.playing, show, player.liked.has(player.track)].join();
    if (k === listKey) return;
    listKey = k;
    play.replaceChildren(ico(player.playing ? "pause" : "play")); play.setAttribute("aria-label", player.playing ? "Pause" : "Play");
    heart.classList.toggle("on", player.liked.has(player.track)); heart.setAttribute("aria-label", player.liked.has(player.track) ? "Remove from favourites" : "Add to favourites");
    for (const el of list.children) { const on = Number(el.dataset.t) === player.track; el.classList.toggle("on", on); el.querySelector(".mu-i").replaceChildren(ico(on && player.playing ? "pause" : "play")); }
  }
  drawList(); draw();
  const off = player.on(draw);
  return () => { off(); player.stop(); };
}
