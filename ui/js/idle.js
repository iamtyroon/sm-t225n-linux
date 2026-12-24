// The idle clock: what the tablet shows when nobody has touched it for a while. Two faces (swipe between them), red
// and dim at night. It redraws once a minute and never animates, so an idle tablet stays idle.
import { h, btn, ico, fmtTime } from "./dom.js";
import { player, albumOf, cover } from "./library.js";
import { waiting } from "./t3.js";
import { store } from "./store.js";

const FACES = 2, NIGHT_FROM = 22, NIGHT_TO = 6;
const isNight = (d) => d.getHours() >= NIGHT_FROM || d.getHours() < NIGHT_TO;
// Clock hands and ticks as rotated bars. Numbers only, never user text.
const bar = (deg, w, from, to, cls) => `<rect class="${cls}" x="${100 - w / 2}" y="${100 - to}" width="${w}" height="${to - from}" rx="${w / 2}" transform="rotate(${deg} 100 100)"/>`;
const dial = (d) => {
  const m = d.getMinutes(), hr = (d.getHours() % 12) + m / 60;
  const ticks = Array.from({ length: 60 }, (_, i) => (i % 5 ? bar(i * 6, 1.2, 92, 97, "id-tk") : bar(i * 6, 3, 84, 97, "id-tk on"))).join("");
  return `<svg viewBox="0 0 200 200" aria-hidden="true">${ticks}${bar(hr * 30, 8, -10, 52, "hh")}${bar(m * 6, 5, -14, 80, "mh")}<circle class="mh" cx="100" cy="100" r="6"/></svg>`;
};

/** Fills el with the idle clock. night: true or false forces the night look, undefined follows the time. */
export function mountIdle(el, shell, { night } = {}) {
  let face = store.get("idleFace", 0) % FACES, key = "";
  const main = h("div", { class: "id-main" }), foot = h("div", { class: "id-foot" }), dots = h("div", { class: "id-dots", "aria-hidden": "true" });
  el.replaceChildren(main, foot, dots, h("div", { class: "id-hint", text: "Tap to wake, swipe for another clock" }));

  const digits = (now) => {
    const [hh, mm] = fmtTime(now, shell.config.clock24).replace(/\s?[AP]M$/i, "").split(":");
    return [h("div", { class: "id-dig" }, h("span", { text: hh }), h("i", { text: ":" }), h("span", { class: "mm", text: mm })),
      h("div", { class: "id-date", text: now.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" }) })];
  };
  const month = (now) => {
    const y = now.getFullYear(), m = now.getMonth(), lead = (new Date(y, m, 1).getDay() + 6) % 7, days = new Date(y, m + 1, 0).getDate();
    return h("div", { class: "id-cal" }, h("b", { text: now.toLocaleDateString([], { month: "long" }) }),
      h("div", { class: "id-days" }, ["M", "T", "W", "T", "F", "S", "S"].map((d) => h("span", { class: "wd", text: d })), Array.from({ length: lead }, () => h("span")),
        Array.from({ length: days }, (_, i) => h("span", { class: i + 1 === now.getDate() ? "now" : "", text: String(i + 1) }))));
  };
  const footer = () => {
    const t = player.now, a = albumOf(t), need = waiting(), b = shell.batteryInfo(), only = (f) => (e) => { e.stopPropagation(); f(); };
    foot.replaceChildren(...[
      player.playing ? h("div", { class: "id-music" }, h("span", { class: "art", html: cover(a) }), h("span", { class: "id-song" }, h("b", { text: t.title }), h("span", { text: a.artist })),
        btn(ico("pause"), only(() => player.toggle()), "pl", { "aria-label": "Pause" }), btn(ico("next"), only(() => player.skip(1)), "pl", { "aria-label": "Next" })) : null,
      need ? h("div", { class: "id-need" }, ico("bell"), h("span", { text: need === 1 ? "1 thread needs you" : `${need} threads need you` })) : null,
      b ? h("div", { class: "id-bat" }, ico(b.charging ? "charging" : "battery"), h("span", { text: Math.round(b.level * 100) + "%" })) : null].filter(Boolean));
  };
  const api = {
    update(now = new Date()) {
      const k = [face, now.getHours(), now.getMinutes(), player.playing, player.track, waiting(), JSON.stringify(shell.batteryInfo())].join();
      if (k === key) return;
      key = k;
      el.classList.toggle("night", night ?? isNight(now));
      el.dataset.face = String(face);
      // a few pixels of drift every minute, so nothing sits in exactly the same place all night
      main.style.transform = `translate(${((now.getMinutes() * 7) % 17) - 8}px, ${((now.getMinutes() * 5) % 13) - 6}px)`;
      main.replaceChildren(...(face ? [h("div", { class: "id-dial", html: dial(now) }), month(now)] : digits(now)));
      dots.replaceChildren(...Array.from({ length: FACES }, (_, i) => h("i", { class: i === face ? "on" : "" })));
      footer();
    },
    turn(step) { face = (face + step + FACES) % FACES; store.set("idleFace", face); api.update(); },
    cleanup() { off(); el.replaceChildren(); el.classList.remove("night"); },
  };
  const off = player.on(() => api.update());
  api.update();
  return api;
}
