"""The themes: those that came with the tablet, and those from the theme store. A theme is a set of colors and some wallpapers,
in the format of Omarchy. Nothing else from a downloaded theme is used, and nothing in it is ever run."""
import json, re, shutil, tomllib, urllib.parse, urllib.request
from pathlib import Path

ASSETS = Path(__file__).parent / "assets"
MINE = Path.home() / ".local/share/tablet-themes"
CONFIG = Path.home() / ".config"
CHOICE, WALLS = CONFIG / "tablet-shell-theme", CONFIG / "tablet-wallpapers.json"
DEFAULT = "retro-82"
FIRST = {"retro-82": 1}  # the others start with their first wallpaper
RAW = "https://raw.githubusercontent.com/"
INDEX = RAW + "iamtyroon/sm-t225n-linux/main/store/themes.json"
SMALL = "https://wsrv.nl/?output=jpg&w={}&q=84&url={}"  # a free service that shrinks pictures; the originals are up to 10 MB
NEEDED = ("accent", "selection", "background", "dark_background", "darker_background", "bright_foreground", "red", "yellow", "orange", "green", "magenta")
PICTURE = re.compile(r"\.(jpe?g|png|webp)$", re.I)


def fetch(url, limit=12_000_000):
    if not url.startswith("https://"):
        raise ValueError("not a safe address")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "tablet-store"}), timeout=20) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("too large")
    return data


def _mix(a, b, part):
    rgb = lambda c: [int(c[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x * (1 - part) + y * part):02x}" for x, y in zip(rgb(a), rgb(b)))


def light(color):
    """How light a color looks, 0 to 1."""
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return .299 * r + .587 * g + .114 * b


def parse(text):
    """(mode, colors) from a colors.toml, or None if it isn't one. Only real colors get through: they end up in style sheets."""
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return None
    ok = {k: v.lower() for k, v in raw.items() if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v)}
    # themes from before Omarchy 4 only have the sixteen terminal colors
    for name, old in dict(red="color1", green="color2", yellow="color3", blue="color4", magenta="color5", cyan="color6", bright_foreground="color15").items():
        if old in ok:
            ok.setdefault(name, ok[old])
    if "background" not in ok or "foreground" not in ok:
        return None
    bg, fg = ok["background"], ok["foreground"]
    dark = raw.get("mode") != "light" if raw.get("mode") in ("dark", "light") else light(bg) < .5
    ok.setdefault("accent", ok.get("blue", fg))
    ok.setdefault("bright_foreground", fg)
    ok.setdefault("dark_background", _mix(bg, "#000000", .15 if dark else .05))
    ok.setdefault("darker_background", _mix(bg, "#000000", .35 if dark else .1))
    ok.setdefault("selection", _mix(bg, fg, .2))
    for name, other in dict(red="accent", yellow="accent", green="accent", magenta="accent", orange="yellow", blue="accent", cyan="green").items():
        ok.setdefault(name, ok[other])
    return "dark" if dark else "light", {k: ok[k] for k in (*NEEDED, "foreground", "blue", "cyan")}


def slug(repo):
    """omarchy-forest-night-theme -> forest-night"""
    return re.sub(r"^omarchy-|-(omarchy-)?theme$", "", re.sub(r"[^a-z0-9]+", "-", repo.split("/")[-1].lower())).strip("-") or "theme"


def title(repo):
    return slug(repo).replace("-", " ").title()


def raw_url(repo, path):
    return RAW + urllib.parse.quote(f"{repo}/HEAD/{path}")


def small(url, width):
    return SMALL.format(width, urllib.parse.quote(url.removeprefix("https://"), safe=""))


def from_github(repo):
    """Looks at a project on GitHub. An entry for the store, or an error that says why not."""
    found = re.search(r"(?:github\.com/)?([\w.-]+/[\w.-]+?)(?:\.git)?/?$", repo.strip())
    if not found:
        raise ValueError("That isn't a GitHub address.")
    repo = found[1]
    try:
        theme = parse(fetch(raw_url(repo, "colors.toml"), 100_000).decode("utf-8", "replace"))
    except OSError:
        theme = None
    if not theme:
        raise ValueError("No Omarchy theme found there.")
    tree = json.loads(fetch(f"https://api.github.com/repos/{repo}/git/trees/HEAD?recursive=1"))["tree"]
    return entry(repo, theme, [f["path"] for f in tree if f["type"] == "blob"])


def entry(repo, theme, paths, stars=0):
    walls = sorted(p for p in paths if p.startswith("backgrounds/") and p.count("/") == 1 and PICTURE.search(p))[:8]
    return dict(id=f"{repo.split('/')[0].lower()}-{slug(repo)}", repo=repo, name=title(repo), mode=theme[0], colors=theme[1], walls=walls, stars=stars)


def search_github(words):
    """Themes on GitHub that aren't in the list yet."""
    query = urllib.parse.quote(f"{words} topic:omarchy-theme")
    hits = json.loads(fetch(f"https://api.github.com/search/repositories?per_page=12&sort=stars&q={query}"))["items"]
    return [h["full_name"] for h in hits]


def clean(e):
    """An entry of the downloaded list, or None if anything in it looks wrong."""
    try:
        good = (re.fullmatch(r"[a-z0-9_-][a-z0-9._-]*", e["id"]) and re.fullmatch(r"[\w.-]+/[\w.-]+", e["repo"]) and e["mode"] in ("dark", "light")
                and all(re.fullmatch(r"#[0-9a-f]{6}", e["colors"][k]) for k in NEEDED) and all(isinstance(w, str) for w in e["walls"]))
        return e | dict(colors={k: v for k, v in e["colors"].items() if re.fullmatch(r"#[0-9a-f]{6}", v)}, name=str(e["name"])[:40]) if good else None
    except (KeyError, TypeError):
        return None


def installed():
    """{id: theme} with the ones that came with the tablet first."""
    every = {k: v | dict(id=k, walls=[ASSETS / "wallpapers" / f"{w}.jpg" for w in v["wallpapers"]]) for k, v in json.loads((ASSETS / "theme.json").read_text(encoding="utf-8")).items()}
    for f in sorted(MINE.glob("*/theme.json")):
        try:
            t = json.loads(f.read_text(encoding="utf-8"))
            every[f.parent.name] = t | dict(id=f.parent.name, walls=sorted(f.parent.glob("*.jpg")), mine=True)
        except (OSError, ValueError):
            continue  # damaged: leave it out
    return every


def install(e, progress=lambda part: None):
    """Downloads the wallpapers of a store entry, small enough for this screen, and keeps the theme."""
    from gi.repository import Gio, GLib, GdkPixbuf
    if not clean(e):
        raise ValueError("This theme is damaged.")
    folder = MINE / e["id"]
    part = MINE / (e["id"] + ".part")
    shutil.rmtree(part, ignore_errors=True)
    part.mkdir(parents=True)
    try:
        for i, path in enumerate(e["walls"][:5]):
            try:
                data = fetch(small(raw_url(e["repo"], path), 1600))
                GdkPixbuf.Pixbuf.new_from_stream(Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(data)), None)  # is it really a picture?
                (part / f"{i}.jpg").write_bytes(data)
            except (OSError, ValueError, GLib.Error):
                pass  # one wallpaper less
            progress((i + 1) / len(e["walls"][:5]))
        (part / "theme.json").write_text(json.dumps({k: e[k] for k in ("name", "mode", "colors", "repo")}), encoding="utf-8")
        shutil.rmtree(folder, ignore_errors=True)
        part.rename(folder)
    finally:
        shutil.rmtree(part, ignore_errors=True)
    return e["id"]


def remove(name):
    if (MINE / name / "theme.json").exists():
        shutil.rmtree(MINE / name)


def chosen():
    """(theme id, theme) in use."""
    every = installed()
    name = CHOICE.read_text().strip() if CHOICE.exists() else DEFAULT
    name = name if name in every else DEFAULT
    return name, every[name]


def _walls():
    try:
        return json.loads(WALLS.read_text())
    except (OSError, ValueError):
        return {}


def wallpaper(name, theme):
    """The file of the wallpaper in use with this theme, or None."""
    walls = theme["walls"]
    if not walls:
        return None
    n = _walls().get(name, FIRST.get(name, 0))
    return walls[n if isinstance(n, int) and n < len(walls) else 0]


def choose(name, wall=None):
    CONFIG.mkdir(parents=True, exist_ok=True)
    CHOICE.write_text(name)
    if wall is not None:
        WALLS.write_text(json.dumps(_walls() | {name: wall}))
