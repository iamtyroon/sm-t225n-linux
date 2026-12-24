// What the phone knows about: apps, widgets, widget sizes, AI assistants. Plain data, no DOM.

export const APP_META = [
  { id: "browser", name: "Browser", icon: "omarchy-browser", mb: 560 },
  { id: "music", name: "Music", icon: "music", mb: 100 },
  { id: "manga", name: "Manga", icon: "manga", mb: 275 },
  { id: "sketch", name: "Sketch", icon: "sketch", mb: 140 },
  { id: "t3", name: "T3", icon: "t3", mb: 150 },
  { id: "notes", name: "Notes", icon: "omawrite", mb: 40 },
  { id: "calculator", name: "Calculator", icon: "omacalc", mb: 45 },
  { id: "clock", name: "Clock", icon: "clock", mb: 40 },
  { id: "weather", name: "Weather", icon: "weather", mb: 40 },
  { id: "terminal", name: "Terminal", icon: "omarchy-terminal", mb: 30 },
  { id: "themes", name: "Themes", icon: "themes", mb: 40 },
  { id: "settings", name: "Settings", icon: "settings", mb: 60 },
  { id: "activity", name: "Activity", icon: "btop", mb: 25 },
  { id: "snake", name: "Snake", icon: "snake", game: true, mb: 25 },
  { id: "mines", name: "Mines", icon: "mines", game: true, mb: 25 },
  { id: "bricks", name: "Bricks", icon: "bricks", game: true, mb: 25 },
  { id: "about", name: "About", icon: "omarchy", mb: 20 },
];
/** The four apps this tablet is for; they get the big cards on home and a fixed place in the dock. */
export const MAIN_APPS = ["browser", "music", "manga", "sketch"];
/** Rough memory figures in MB. `mb` above and SYSTEM_MB come from the Phosh preview on a PC; small apps are guesses. */
export const TOTAL_MB = 2757, SYSTEM_MB = 700;
export const APP_IDS = APP_META.map((a) => a.id);

export const SIZES = { "1x1": [1, 1], "2x1": [2, 1], "2x2": [2, 2], "4x1": [4, 1], "4x2": [4, 2], "4x3": [4, 3] };

export const WIDGET_META = {
  fetch: { name: "System info", size: "4x2", desc: "fastfetch for your phone" },
  weather: { name: "Date & weather", size: "4x2", desc: "uses the internet once you pick a place" },
  clock: { name: "Clock", size: "2x2", desc: "big time, small date" },
  calendar: { name: "Calendar", size: "4x3", desc: "this month" },
  note: { name: "Note", size: "2x2", desc: "the top of your notes" },
  toggles: { name: "Quick toggles", size: "4x1", desc: "do not disturb, torch, night light, awake" },
  pet: { name: "Pixel pet", size: "2x2", desc: "feed it now and then" },
  games: { name: "Games", size: "4x1", desc: "your best scores" },
  life: { name: "Life", size: "2x2", desc: "Conway's Game of Life, forever" },
  battery: { name: "Battery", size: "2x1", desc: "where the browser shares it" },
  motd: { name: "Message", size: "4x1", desc: "your message of the day" },
};

// Custom widgets (made with AI): what each kind shows and which fields it reads
export const WIDGET_KINDS = {
  text: "a big line and a small one",
  countdown: "days until a date",
  counter: "a number you tap to count up (habits, glasses of water)",
  checklist: "up to 8 items to tick off",
  links: "up to 4 buttons that open https:// links",
  ascii: "monospace art, up to 14 lines of 40 characters",
  progress: "a bar from 0 to max",
};
export const WIDGET_COLORS = ["accent", "red", "orange", "yellow", "green", "cyan", "blue", "magenta", "fg"];

// Search falls back to an AI assistant (the query goes in the link; nothing is sent from the phone)
export const ASSISTANTS = {
  claude: { name: "Claude", url: "https://claude.ai/new?q=" },
  chatgpt: { name: "ChatGPT", url: "https://chatgpt.com/?q=" },
  grok: { name: "Grok", url: "https://grok.com/?q=" },
  perplexity: { name: "Perplexity", url: "https://www.perplexity.ai/search?q=" },
};

// Web apps with an icon drawn in Omarchy's style (both icon styles, theme colors), found by the link's site.
// Anything else shows the site's own icon. "themed" or "original" is the user's pick (config.webIcons).
export const WEB_ICON_STYLES = ["themed", "original"];
const WEB_ICON_HOSTS = {
  "mail.google.com": "g-gmail", "gmail.com": "g-gmail", "www.gmail.com": "g-gmail", "inbox.google.com": "g-gmail",
  "calendar.google.com": "g-calendar", "drive.google.com": "g-drive", "photos.google.com": "g-photos", "photos.app.goo.gl": "g-photos",
  "maps.google.com": "g-maps", "maps.app.goo.gl": "g-maps", "keep.google.com": "g-keep", "meet.google.com": "g-meet",
  "messages.google.com": "g-messages", "sheets.google.com": "g-sheets", "slides.google.com": "g-slides", "gemini.google.com": "g-gemini",
  "youtube.com": "g-youtube", "www.youtube.com": "g-youtube", "m.youtube.com": "g-youtube", "youtu.be": "g-youtube",
};
/** The drawn icon's name for a web app link, or "" when it has none (other sites keep their own icon). */
export function drawnWebIcon(url) {
  let u;
  try { u = new URL(url); } catch { return ""; }
  if (u.protocol !== "https:") return "";
  const host = u.hostname.toLowerCase();
  if (host === "docs.google.com") return u.pathname.startsWith("/spreadsheets") ? "g-sheets" : u.pathname.startsWith("/presentation") ? "g-slides" : "g-docs";
  if ((host === "www.google.com" || host === "google.com") && u.pathname.startsWith("/maps")) return "g-maps";
  return WEB_ICON_HOSTS[host] || "";
}
