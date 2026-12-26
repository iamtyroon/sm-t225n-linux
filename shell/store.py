#!/usr/bin/env python3
"""The App Store and the theme store: store.py apps|themes. A program of its own, so all its memory is free again when it closes."""
import hashlib, json, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import gi
for name, version in dict(Gtk="4.0", Gdk="4.0", Rsvg="2.0", GdkPixbuf="2.0").items():
    gi.require_version(name, version)
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

import themes
from look import Look, thumbnail
from widgets import box, button, clear, label

CACHE = Path.home() / ".cache/tablet-store"
mb = lambda n: f"{n / 1e9:.1f} GB" if n > 1e9 else f"{max(1, round(n / 1e6))} MB"


class Pictures:
    """Fetches pictures a few at a time and keeps them on disk, so the next time they are there at once."""

    def __init__(self):
        self.pool = ThreadPoolExecutor(4)
        CACHE.mkdir(parents=True, exist_ok=True)
        old = sorted(CACHE.glob("*.img"), key=lambda f: f.stat().st_mtime, reverse=True)[500:]
        for f in old:
            f.unlink(missing_ok=True)

    def get(self, url, done, width=None, height=None):
        """Calls done(pixbuf) when it is there. Nothing happens if it can't be had."""
        file = CACHE / (hashlib.sha1(url.encode()).hexdigest() + ".img")

        def work():
            try:
                if not file.exists():
                    file.write_bytes(themes.fetch(url))
                pix = GdkPixbuf.Pixbuf.new_from_file_at_size(str(file), width or -1, height or -1) if width or height else GdkPixbuf.Pixbuf.new_from_file(str(file))
            except (OSError, ValueError):
                return
            except GLib.Error:
                return file.unlink(missing_ok=True)
            GLib.idle_add(lambda: done(pix) and False)
        self.pool.submit(work)


class Store(Gtk.Application):
    def __init__(self, kind):
        super().__init__(application_id=f"io.github.tablet.{'Store' if kind == 'apps' else 'Themes'}")
        self.kind = kind

    def do_activate(self):
        if self.get_windows():
            return self.get_windows()[0].present()
        self.look, self.pictures, self.serial = Look(tell=False), Pictures(), 0
        self.win = Gtk.ApplicationWindow(application=self, title="App Store" if self.kind == "apps" else "Themes", decorated=False, css_classes=["store"])
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.NONE)
        self.win.set_child(self.stack)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.key)
        self.win.add_controller(keys)
        self.trail = []
        self.front = Apps_(self) if self.kind == "apps" else Themes_(self)
        self.win.present()

    def width(self):
        """Of the window, or of the screen while the window isn't there yet."""
        return self.win.get_width() or Gdk.Display.get_default().get_monitors()[0].get_geometry().width

    def key(self, _c, key, _code, state):
        """The Back gesture sends Alt+Left."""
        if key == Gdk.KEY_Escape or (key == Gdk.KEY_Left and state & Gdk.ModifierType.ALT_MASK):
            return self.back()
        return False

    def push(self, page):
        self.trail.append(page)
        self.stack.add_child(page)
        self.stack.set_visible_child(page)

    def back(self):
        if len(self.trail) < 2:
            return False
        gone = self.trail.pop()
        self.stack.set_visible_child(self.trail[-1])
        self.stack.remove(gone)
        self.win.set_focus(None)
        self.front.shown()
        return True

    def frame(self, *kids, title=""):
        """A page that scrolls."""
        inside = box(*kids, vertical=True, gap=18)
        for side in ("start", "end", "top", "bottom"):
            getattr(inside, "set_margin_" + side)(22)
        scroll = Gtk.ScrolledWindow(child=inside, vexpand=True, hexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        if not title:
            return scroll
        head = box(button(self.look.line("arrow-left", 24), self.back, "pl", tip="Back"), label(title, "big", cut=True, grow=True), gap=8)
        head.set_margin_start(14), head.set_margin_top(8), head.set_margin_end(22)
        return box(head, scroll, vertical=True)

    def chips(self, names, chosen, act):
        row = box(gap=8)
        for n in names:
            b = button(label(n), lambda n=n: act(n), "chip on" if n == chosen else "chip", tip=n)
            row.append(b)
        return Gtk.ScrolledWindow(child=row, vscrollbar_policy=Gtk.PolicyType.NEVER, hexpand=True, hscrollbar_policy=Gtk.PolicyType.EXTERNAL)

    @staticmethod
    def flow(least, most, gap=14):
        return Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=least, max_children_per_line=most, row_spacing=gap, column_spacing=gap, valign=Gtk.Align.START)

    def later(self, work, done):
        """work in a thread, then done(result, error text) here, unless something else was asked for meanwhile."""
        self.serial += 1
        mine = self.serial

        def run():
            try:
                result, error = work(), ""
            except (OSError, ValueError, KeyError, GLib.Error) as err:
                result, error = None, str(err) if isinstance(err, ValueError) and not isinstance(err, json.JSONDecodeError) else "No answer. Is the tablet online?"
            GLib.idle_add(lambda: mine == self.serial and done(result, error) and False)
        threading.Thread(target=run, daemon=True).start()


def add(flow, w):
    flow.append(Gtk.FlowBoxChild(child=w, focusable=False))


class Apps_:
    """The App Store."""

    def __init__(self, store):
        import flathub
        self.s, self.hub, self.flat = store, flathub, flathub.Apps()
        self.tab, self.kind, self.words, self.more = "Discover", "All", "", None
        self.have, self.newer, self.progress, self.buttons = self.flat.installed(), None, {}, {}
        self.find = Gtk.SearchEntry(placeholder_text="Search apps", css_classes=["find"], hexpand=True)
        self.find.set_search_delay(500)
        self.find.connect("search-changed", self.typed)
        self.tabs, self.filters, self.list, self.note = box(gap=8), box(), box(vertical=True, gap=12), label("", "muted")
        store.push(store.frame(box(self.tabs, self.find, gap=16), self.filters, self.note, self.list))
        GLib.idle_add(lambda: store.win.set_focus(None) and False)  # or the keyboard would come up
        self.draw()

    def shown(self):
        self.have = self.flat.installed()
        if self.tab == "Installed":
            self.draw()
        else:
            self.redraw_buttons()

    def typed(self, _):
        self.words = self.find.get_text().strip()
        self.tab = "Discover"
        self.draw()

    def go(self, tab=None, kind=None):
        self.tab, self.kind = tab or self.tab, kind or self.kind
        if kind and self.words:
            self.words = ""
            self.find.set_text("")
        self.draw()

    def draw(self):
        clear(self.tabs), clear(self.filters), clear(self.list)
        self.buttons = {}
        self.more = None
        for t in ("Discover", "Installed"):
            self.tabs.append(button(label(t), lambda t=t: self.go(tab=t), "chip on" if t == self.tab else "chip", tip=t))
        if self.tab == "Installed":
            return self.draw_installed()
        self.filters.append(self.s.chips([n for n, _ in self.hub.KINDS], "" if self.words else self.kind, lambda n: self.go(kind=n)))
        self.grid = self.s.flow(1, 2 if self.s.width() < 1000 else 3, 12)
        self.list.append(self.grid)
        self.load(1)

    def load(self, page):
        self.note.set_visible(True)
        self.note.set_text("Loading\u2026")
        self.s.later(lambda: self.hub.search(self.words, dict(self.hub.KINDS)[self.kind] if not self.words else None, page), lambda r, e: self.loaded(r, e, page))

    def loaded(self, result, error, page):
        if error:
            return self.note.set_text(error)
        apps, pages = result
        self.note.set_text("" if apps else "Nothing found that works on this tablet.")
        self.note.set_visible(not apps)
        for a in apps:
            add(self.grid, self.card(a))
        if self.more:
            self.list.remove(self.more)
            self.more = None
        if page < pages:
            def more():
                self.more.set_sensitive(False)
                self.load(page + 1)
            self.more = button("Show more", more, "btn quiet")
            self.more.set_halign(Gtk.Align.CENTER)
            self.list.append(self.more)

    def icon(self, a, size):
        """Its icon on a tile, like on home."""
        pic = Gtk.Image(pixel_size=size)
        pic.set_from_paintable(self.s.look.app(None, size).get_paintable())
        if a["icon"]:
            from look import mix, paint, squircle

            def done(pix):
                def draw(cr):
                    squircle(cr, 1, 1, size - 2)
                    paint(cr, mix(self.s.look.colors["bg"], "#ffffff", .16) if self.s.look.theme["mode"] == "dark" else "#ffffff")
                    cr.fill()
                    Gdk.cairo_set_source_pixbuf(cr, pix, (size - pix.get_width()) / 2, (size - pix.get_height()) / 2)
                    cr.paint()
                pic.set_from_paintable(self.s.look.drawn(("store", a["id"], size), size, size, draw))
            self.s.pictures.get(a["icon"], done, round(size * .74), round(size * .74))
        return pic

    def card(self, a):
        words = box(label(a["name"], "b", cut=True), label(a["summary"], "muted small", cut=True, lines=2), vertical=True, gap=3, middle=True, grow=True)
        go = button(box(self.icon(a, 64), words, gap=14), lambda: self.open(a), tip=a["name"])
        go.set_hexpand(True)
        return box(go, self.action(a), gap=8, cls="entry")

    def action(self, a):
        """Get, Open, or how far it is."""
        b = Gtk.Button(css_classes=["get"], valign=Gtk.Align.CENTER)
        b.connect("clicked", lambda *_: self.press(a))
        self.buttons.setdefault(a["id"], []).append(b)
        self.paint(a["id"])
        return b

    def paint(self, app_id):
        part = self.progress.get(app_id)
        for b in self.buttons.get(app_id, []):
            b.set_label(f"{int(part * 100)}%" if part is not None else "Update" if self.newer and app_id in self.newer else "Open" if app_id in self.have else "Get")

    def redraw_buttons(self):
        for app_id in self.buttons:
            self.paint(app_id)

    def press(self, a):
        app_id = a["id"]
        if app_id in self.progress:
            return self.flat.busy[app_id].cancel() if app_id in self.flat.busy else None
        if self.newer and app_id in self.newer:
            return self.work("update", a)
        if app_id in self.have:
            info = Gio.File.new_for_path(str(Path.home() / f".local/share/flatpak/exports/share/applications/{app_id}.desktop"))
            try:
                from gi.repository import GioUnix
                return GioUnix.DesktopAppInfo.new_from_filename(info.get_path()).launch_uris([], None)
            except (GLib.Error, TypeError, AttributeError):
                return self.say(f"{a['name']} can't be opened from here.")
        self.work("install", a)

    def work(self, what, a, after=None):
        app_id = a["id"]
        self.progress[app_id] = 0

        def tell(part, end):
            if app_id not in self.progress:
                return
            self.progress[app_id] = part
            if end is not None:
                del self.progress[app_id]
                self.have = self.flat.installed()
                if self.newer and app_id in self.newer and not end:
                    self.newer.remove(app_id)
                if end:
                    self.say(f"{a['name']}: {end}")
                elif after:
                    after()
                if self.tab == "Installed" and len(self.s.trail) == 1:
                    return self.draw()
            self.paint(app_id)
        self.flat.run(what, app_id, tell)
        self.paint(app_id)

    def say(self, text):
        self.note.set_visible(True)
        self.note.set_text(text)
        if len(self.s.trail) > 1 and self.told:
            self.told.set_text(text)

    def open(self, a):
        """The page of one app."""
        self.told = label("", "muted", cut=True, lines=3)
        about = box(vertical=True, gap=16)
        main = self.action(a)
        main.set_css_classes(["btn"])
        buttons = box(main, gap=10)

        def gone():
            self.s.back()
        if a["id"] in self.have:
            buttons.append(button("Remove", lambda: self.work("remove", a, gone), "btn bad"))
        maker = a["maker"] + ("  \u2713 checked by Flathub" if a["checked"] else "")
        head = box(self.icon(a, 112), box(label(a["name"], "huge", cut=True), label(a["summary"], "", cut=True, lines=2), label(maker, "muted small", cut=True), vertical=True, gap=5, middle=True, grow=True), buttons, gap=20)
        buttons.set_valign(Gtk.Align.CENTER)
        self.s.push(self.s.frame(head, self.told, about, title="App Store"))

        def done(d, error):
            if error:
                return about.append(label(error, "muted"))
            shots = box(gap=14)
            for url in d["shots"]:
                pic = Gtk.Picture(css_classes=["shot"], overflow=Gtk.Overflow.HIDDEN, can_shrink=False)
                pic.set_size_request(200, 330)
                shots.append(pic)
                self.s.pictures.get(url, lambda pix, pic=pic: (pic.set_size_request(-1, -1), pic.set_paintable(Gdk.Texture.new_for_pixbuf(pix))), height=330)
            if d["shots"]:
                about.append(Gtk.ScrolledWindow(child=shots, vscrollbar_policy=Gtk.PolicyType.NEVER))
            text = label(d["text"])
            text.set_wrap(True), text.set_xalign(0)
            facts = label(f"Download: {mb(d['size'])}, plus shared parts the first time.   Licence: {d['licence'][:60]}", "muted small", cut=True)
            about.append(text), about.append(facts)
        self.s.later(lambda: self.hub.details(a["id"]), done)

    def draw_installed(self):
        self.note.set_visible(False)
        rows = sorted(self.have.items(), key=lambda kv: kv[1][0].casefold())
        icons = Path.home() / ".local/share/flatpak/exports/share/icons/hicolor"
        for app_id, (name, size) in rows:
            a = dict(id=app_id, name=name, summary=mb(size), icon="", maker="", checked=False)
            pic = self.s.look.app(Gio.ThemedIcon.new(app_id), 56) if icons.exists() else self.icon(a, 56)
            go = button(box(pic, box(label(name, "b", cut=True), label(mb(size), "muted small", cut=True), vertical=True, gap=3, middle=True), gap=14), lambda a=a: self.full(a), tip=name)
            go.set_hexpand(True)
            self.list.append(box(go, self.action(a), button(self.s.look.line("trash-2", 20), lambda a=a: self.work("remove", a), "pl", tip="Remove " + name), gap=8, cls="entry"))
        if not rows:
            self.list.append(label("Nothing yet. Apps you get here show up in this list.", "muted", cut=True))
        if self.newer is None:
            self.s.later(self.flat.updates, self.found_updates)

    def full(self, a):
        """From the list of installed apps: look its page up first."""
        self.s.later(lambda: self.hub.search(a["name"])[0], lambda hits, _e: self.open(next((h for h in hits or [] if h["id"] == a["id"]), a)))

    def found_updates(self, ids, error):
        self.newer = ids or []
        if self.newer and self.tab == "Installed":
            self.redraw_buttons()


class Themes_:
    """The theme store."""

    def __init__(self, store):
        self.s = store
        self.tab, self.filter, self.words, self.shop, self.showing = "Yours", "All", "", None, 0
        self.find = Gtk.SearchEntry(placeholder_text="Search, or paste a GitHub address", css_classes=["find"], hexpand=True)
        self.find.set_search_delay(500)
        self.find.connect("search-changed", self.typed)
        self.tabs, self.filters, self.note, self.list = box(gap=8), box(), label("", "muted"), box(vertical=True, gap=14)
        store.push(store.frame(box(self.tabs, self.find, gap=16), self.filters, self.note, self.list))
        GLib.idle_add(lambda: store.win.set_focus(None) and False)
        self.draw()

    def shown(self):
        self.draw()

    def typed(self, _):
        self.words = self.find.get_text().strip()
        self.tab = "Discover" if self.words else self.tab
        self.draw()

    def go(self, tab=None, filter_=None):
        self.tab, self.filter = tab or self.tab, filter_ or self.filter
        self.draw()

    def draw(self):
        clear(self.tabs), clear(self.filters), clear(self.list)
        self.note.set_visible(False)
        for t in ("Yours", "Discover"):
            self.tabs.append(button(label(t), lambda t=t: self.go(tab=t), "chip on" if t == self.tab else "chip", tip=t))
        self.filters.append(self.s.chips(("All", "Dark", "Light"), self.filter, lambda n: self.go(filter_=n)))
        self.grid = self.s.flow(2, 2 if self.s.width() < 1000 else 4)
        self.list.append(self.grid)
        self.have = themes.installed()
        self.now = themes.chosen()[0]
        if self.tab == "Yours":
            for name, t in self.have.items():
                if self.filter in ("All", t["mode"].title()):
                    add(self.grid, self.card(t, themes.wallpaper(name, t), name == self.now, lambda name=name, t=t: self.open(name, t)))
            return
        if self.shop is None:
            self.note.set_visible(True), self.note.set_text("Loading\u2026")
            return self.s.later(self.fetch_index, self.got_index)
        words = self.words.casefold()
        self.hits = [e for e in self.shop if self.filter in ("All", e["mode"].title()) and words in (e["name"] + " " + e["repo"]).casefold()]
        self.showing = 0
        self.show_more()
        if words and len(self.hits) < 6:
            self.online(self.words)

    @staticmethod
    def fetch_index():
        """The list from our own project, at most a day old; the last one that worked if there is no internet."""
        file = CACHE / "themes.json"
        if not file.exists() or time.time() - file.stat().st_mtime > 86400:
            try:
                data = themes.fetch(themes.INDEX)
                json.loads(data)
                file.write_bytes(data)
            except (OSError, ValueError):
                if not file.exists():
                    raise
        return [e for e in map(themes.clean, json.loads(file.read_text(encoding="utf-8"))) if e]

    def got_index(self, found, error):
        if error:
            self.note.set_visible(True)
            return self.note.set_text(error)
        self.shop = found
        self.draw()

    def show_more(self):
        for e in self.hits[self.showing:self.showing + 24]:
            add(self.grid, self.online_card(e))
        self.showing += 24
        old = self.grid.get_next_sibling()
        if old:
            self.list.remove(old)
        if self.showing < len(self.hits):
            more = button("Show more", self.show_more, "btn quiet")
            more.set_halign(Gtk.Align.CENTER)
            self.list.append(more)

    def online_card(self, e):
        mine = self.have.get(e["id"])
        return self.card(e, themes.small(themes.raw_url(e["repo"], e["walls"][0]), 480) if e["walls"] else None, e["id"] == self.now,
                         lambda: self.open(e["id"], mine) if mine else self.open_online(e), "Yours" if mine else e["repo"].split("/")[0])

    def card(self, t, wall, on, act, under=""):
        many = 2 if self.s.width() < 1000 else 4
        w = (self.s.width() - 44 - 18 * many) // many - 18  # as wide as fits, or the grid makes the pictures tiny
        h = w * 5 // 8
        pic = Gtk.Picture(can_shrink=True, content_fit=Gtk.ContentFit.CONTAIN, can_target=False)
        pic.set_size_request(w, h)
        turns = [0]

        def draw(pix):
            """In the background: a screen full of these takes a second or two."""
            turns[0] += 1
            mine = turns[0]

            def work():
                done = thumbnail(t, pix, w, h)
                GLib.idle_add(lambda: mine == turns[0] and pic.set_paintable(done) and False)
            self.s.pictures.pool.submit(work)
        if isinstance(wall, Path):
            key = CACHE / (hashlib.sha1(f"{wall}{wall.stat().st_mtime_ns}".encode()).hexdigest() + ".jpg")  # small copies: reading 40 full wallpapers takes seconds

            def work():
                try:
                    if not key.exists():
                        GdkPixbuf.Pixbuf.new_from_file_at_scale(str(wall), 480, -1, True).savev(str(key), "jpeg", ["quality"], ["85"])
                    pix = GdkPixbuf.Pixbuf.new_from_file(str(key))
                    GLib.idle_add(lambda: draw(pix) and False)
                except GLib.Error:
                    GLib.idle_add(lambda: draw(None) and False)
            self.s.pictures.pool.submit(work)
        else:
            draw(None)
            if wall:
                self.s.pictures.get(wall, draw)
        name = box(label(t["name"], "b", cut=True, grow=True), *([self.s.look.line("check", 20, "accent")] if on else [label(under, "muted small", cut=True)] if under else []), gap=8)
        name.set_margin_start(8), name.set_margin_end(8)
        return button(box(pic, name, vertical=True, gap=10), act, "thumb on" if on else "thumb", tip=t["name"])

    def online(self, words):
        """Not in the list: ask GitHub, or read the address that was pasted."""
        self.note.set_visible(True), self.note.set_text("Looking on GitHub\u2026")

        def work():
            if "/" in words:
                return [themes.from_github(words)]
            known, found = {e["repo"] for e in self.shop}, []
            for repo in themes.search_github(words):
                if repo not in known and len(found) < 6:
                    try:
                        found.append(themes.from_github(repo))
                    except (OSError, ValueError):
                        continue
            return found

        def done(found, error):
            self.note.set_text(error or ("" if found or self.hits else "Nothing found."))
            self.note.set_visible(bool(error or not (found or self.hits)))
            for e in found or []:
                if themes.clean(e) and not any(e["repo"] == h["repo"] for h in self.hits):
                    add(self.grid, self.online_card(e))
        self.s.later(work, done)

    def page(self, t, walls, chosen, pick, buttons, by):
        """One theme, large, with its wallpapers."""
        big = Gtk.Picture(can_shrink=True, content_fit=Gtk.ContentFit.CONTAIN)
        big.set_size_request(640, 401)
        self.told = label("", "muted", cut=True, lines=2)
        strip, marks = box(gap=12), []

        def show(n):
            for i, m in enumerate(marks):
                m.set_css_classes(["thumb", "on"] if i == n else ["thumb"])
            load(walls[n], lambda pix: big.set_paintable(thumbnail(t, pix, 640, 401)), 960)
            pick(n)

        def load(wall, done, width):
            if isinstance(wall, Path):
                try:
                    return done(GdkPixbuf.Pixbuf.new_from_file_at_scale(str(wall), width, -1, True))
                except GLib.Error:
                    return done(None)
            self.s.pictures.get(themes.small(wall, width), done)
        big.set_paintable(thumbnail(t, None, 640, 401))
        for n, wall in enumerate(walls):
            pic = Gtk.Picture(can_shrink=True, content_fit=Gtk.ContentFit.COVER, can_target=False, overflow=Gtk.Overflow.HIDDEN, css_classes=["shot"])
            pic.set_size_request(150, 92)
            load(wall, lambda pix, pic=pic: pix and pic.set_paintable(Gdk.Texture.new_for_pixbuf(pix)), 480 if not isinstance(wall, Path) else 300)
            marks.append(button(pic, lambda n=n: show(n), "thumb", tip=f"Wallpaper {n + 1}"))
            strip.append(marks[-1])
        words = box(label(t["name"], "huge", cut=True), label(f"{t['mode'].title()} theme" + (f" by {by}" if by else ""), "muted", cut=True), box(*buttons, gap=10), self.told, vertical=True, gap=16, middle=True, grow=True)
        wide = self.s.width() >= 1000
        top = box(big, words, gap=28) if wide else box(big, words, vertical=True, gap=18)
        self.s.push(self.s.frame(top, *([label("Wallpapers", "b", cut=True)] if walls else []), Gtk.ScrolledWindow(child=strip, vscrollbar_policy=Gtk.PolicyType.NEVER), title="Themes"))
        if walls:
            show(chosen)

    def open(self, name, t):
        """One that is on the tablet."""
        state = dict(n=0)
        if t["walls"]:
            state["n"] = t["walls"].index(themes.wallpaper(name, t))
        use = button("Use this theme", lambda: self.use(name, state["n"]), "btn")

        def drop():
            used = name == themes.chosen()[0]
            themes.remove(name)
            if used:
                self.use(themes.DEFAULT, None)
            self.s.back()
        extra = [button("Remove", drop, "btn bad")] if t.get("mine") else []
        self.page(t, t["walls"], state["n"], lambda n: state.update(n=n), [use, *extra], t.get("repo", "").split("/")[0])

    def open_online(self, e):
        state = dict(n=0)
        get = Gtk.Button(label="Get and use", css_classes=["btn"])

        def go(*_):
            get.set_sensitive(False)
            get.set_label("Getting it\u2026")

            def done(name, error):
                if error:
                    get.set_sensitive(True), get.set_label("Try again")
                    return self.told.set_text(error)
                self.use(name, min(state["n"], 4))
            self.s.later(lambda: themes.install(e, lambda part: GLib.idle_add(lambda: get.set_label(f"{int(part * 100)}%") and False)), done)
        get.connect("clicked", go)
        self.page(e, [themes.raw_url(e["repo"], p) for p in e["walls"][:5]], 0, lambda n: state.update(n=n), [get], e["repo"].split("/")[0])

    def use(self, name, wall):
        themes.choose(name, wall)
        self.s.look.use()
        try:  # the shell draws itself again
            Gio.bus_get_sync(Gio.BusType.SESSION).call_sync("io.github.tablet.Shell", "/io/github/tablet/Shell", "org.gtk.Actions", "Activate", GLib.Variant("(sava{sv})", ("restyle", [], {})), None, 0, 5000, None)
        except GLib.Error as err:
            print("shell:", err.message, file=sys.stderr)
        self.s.back()  # and this page again, in the new colors
        self.open(name, themes.installed()[name])
        self.told.set_text("In use. Apps that are already open change after you reopen them.")


if __name__ == "__main__":
    sys.exit(Store(sys.argv[1] if len(sys.argv) > 1 else "apps").run([]))
