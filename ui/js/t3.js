// T3: the coding threads running on the computer, cut down to what's useful from the sofa: see what needs an answer,
// approve or decline, reply, stop. Made-up threads; nothing here connects to a real computer. On the real tablet
// this is T3 Code's own web app in the browser (docs/T3.md).
import { h, btn, ico } from "./dom.js";

const STATUS = { waiting: "Needs you", working: "Working", done: "Done", stopped: "Stopped" };
const ORDER = Object.keys(STATUS);
const WORK_MS = 3500;
let seq = 4;
let threads = [
  { id: 1, title: "Fix the login loop", project: "storefront", agent: "Claude", status: "waiting", ask: "npm run migrate -- --name session_expiry", log: [
    ["you", "People get sent back to the login page right after signing in. Find out why and fix it."],
    ["agent", "Found it. The session is saved without an expiry date, so the next page treats it as expired. I changed the save and added a test. The database needs one new column before this works."]] },
  { id: 2, title: "Make photo uploads faster", project: "storefront", agent: "Codex", status: "working", log: [
    ["you", "Uploading ten photos takes almost a minute. Can we shrink them in the browser first?"],
    ["agent", "Yes. I'm resizing them to 2000 pixels before sending, three at a time. Measuring before and after now."]] },
  { id: 3, title: "Write the 2.1 release notes", project: "notes-app", agent: "Claude", status: "done", log: [
    ["you", "Write short release notes from everything merged since 2.0."],
    ["agent", "Done. RELEASE.md has nine entries in three groups: new, faster and fixed. I left out two changes nobody would notice."]] },
  { id: 4, title: "Why is the build red?", project: "weather-bot", agent: "Codex", status: "stopped", log: [
    ["you", "The build failed on main last night. What happened?"],
    ["agent", "Stopped before I finished looking. So far: the failure started when the test server's address changed."]] },
];
const listeners = new Set();
const change = (id, f) => { threads = threads.map((t) => (t.id === id ? { ...t, ...f(t) } : t)); for (const l of [...listeners]) l(); };
const say = (t, who, text) => [...t.log, [who, text]];
/** The agent "works" for a moment, then answers, unless it was stopped or given something else to do meanwhile. */
function work(id, answer) {
  const run = {};
  change(id, () => ({ status: "working", ask: null, run }));
  setTimeout(() => { if (threads.find((t) => t.id === id)?.run === run) change(id, (t) => ({ status: "done", run: null, log: say(t, "agent", answer) })); }, WORK_MS);
}
/** How many threads are waiting for an answer (home and the idle clock show it). */
export const waiting = () => threads.filter((t) => t.status === "waiting").length;
export const onThreads = (f) => { listeners.add(f); return () => listeners.delete(f); };

export function t3(body) {
  body.classList.add("flush");
  let open = (threads.find((t) => t.status === "waiting") || threads[0]).id; // null: writing a new thread
  const drafts = {}, list = h("div", { class: "t3-list" }), head = h("div", { class: "t3-head" }), log = h("div", { class: "t3-log", role: "log" }), ask = h("div", { class: "t3-ask" });
  const input = h("textarea", { class: "t3-in", rows: 1, maxlength: 2000, oninput: () => { drafts[open] = input.value; fit(); } });
  const send = btn([ico("send"), "Send"], () => submit(), "btn t3-send");
  const root = h("div", { class: "t3" },
    h("div", { class: "t3-side" }, h("div", { class: "t3-pc" }, h("b", { text: "Desk PC" }), h("span", { class: "muted", text: "Sample threads, not connected" })), btn([ico("plus"), "New thread"], () => show(null), "btn quiet t3-new"), list),
    h("div", { class: "t3-main" }, head, log, ask, h("div", { class: "t3-write" }, input, send)));
  body.append(root);
  const fit = () => { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight + 4, 150) + "px"; send.disabled = !input.value.trim(); };
  function show(id) { open = id; root.classList.add("reading"); input.value = drafts[id] || ""; draw(); fit(); if (id === null) input.focus(); }
  function submit() {
    const text = input.value.trim();
    if (!text) return;
    delete drafts[open];
    if (open === null) {
      open = ++seq;
      threads = [{ id: open, title: text.split("\n")[0].slice(0, 60), project: "storefront", agent: "Claude", status: "working", log: [] }, ...threads];
    }
    input.value = "";
    change(open, (t) => ({ log: say(t, "you", text) }));
    work(open, "This is a sample answer. On the real tablet the agent on your computer replies here.");
    fit();
  }
  input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); } });
  const badge = (s) => h("span", { class: "t3-st " + s, text: STATUS[s] });
  function drawList() {
    const sorted = [...threads].sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status));
    list.replaceChildren(...sorted.map((x) => h("button", { class: "t3-t" + (x.id === open ? " on" : ""), type: "button", "aria-current": x.id === open ? "true" : null, onclick: () => show(x.id) },
      h("b", { text: x.title }), h("span", { class: "t3-m" }, badge(x.status), h("span", { class: "muted", text: x.project })))));
  }
  function drawAsk(t) {
    ask.hidden = !t?.ask;
    if (!t?.ask) return ask.replaceChildren();
    ask.replaceChildren(h("b", { text: `${t.agent} wants to run this on your computer` }), h("code", { text: t.ask }), h("div", { class: "row" },
      btn("Approve", () => work(t.id, "The column is in and all 42 tests pass. Signing in works again."), "btn"),
      btn("Decline", () => change(t.id, (x) => ({ status: "stopped", ask: null, log: say(x, "agent", "OK, I didn't run it. Tell me what to do instead.") })), "btn quiet")));
  }
  function draw() {
    const t = threads.find((x) => x.id === open), busy = t?.status === "working";
    drawList();
    head.replaceChildren(btn([ico("back"), "Threads"], () => root.classList.remove("reading"), "btn quiet t3-back"),
      h("div", { class: "t3-ti" }, h("h2", { text: t ? t.title : "New thread" }), h("span", { class: "muted", text: t ? `${t.agent} in ${t.project}` : "Claude in storefront" })),
      ...(busy ? [btn([ico("close"), "Stop"], () => change(t.id, () => ({ status: "stopped", run: null })), "btn quiet")] : []));
    log.replaceChildren(...(t ? t.log.map(([who, text]) => h("p", { class: "t3-p " + who, text })) : [h("p", { class: "muted", text: "Say what you want done. The agent works on your computer, so you can put the tablet down." })]),
      ...(busy ? [h("p", { class: "t3-busy muted", text: `${t.agent} is working…` })] : []));
    drawAsk(t);
    input.placeholder = t ? "Reply" : "What should it do?";
    input.setAttribute("aria-label", input.placeholder);
    log.scrollTop = log.scrollHeight;
  }
  draw(); fit();
  return onThreads(draw);
}
