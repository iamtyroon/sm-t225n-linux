"""The home screen: the time and what's open on the left, the four main apps with something useful on each, small apps below."""
import threading, time, urllib.request
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

import data
from look import cover
from widgets import box, button, clear, label

SITES = [("Wikipedia", "wikipedia.org", "bright"), ("YouTube", "youtube.com", "red"), ("Reddit", "reddit.com", "orange"),
         ("GitHub", "github.com", "magenta"), ("Maps", "openstreetmap.org", "green"), ("News", "bbc.com/news", "yellow")]
ART, SIDE = 172, 356
gb = lambda mb: f"{mb / 1024:.1f}"
mins = lambda s: f"{s // 60}:{s % 60:02d}"


class Home:
    def __init__(self, shell):
        self.shell, self.measuring, self.art_url = shell, False, None

    def build(self):
        s, look = self.shell, self.shell.look
        main = {a.key: a for a in s.apps}
        self.time, self.date = label("", "time"), label("", "date")
        for l in (self.time, self.date):
            l.set_xalign(0)
        clock = button(box(self.time, self.date, vertical=True), lambda: s.open(main["clock"]), "when", tip="Open Clock")
        clock.set_valign(Gtk.Align.START)
        gap = box()
        gap.set_vexpand(True)
        self.mem = box(vertical=True, gap=10, cls="card mem")

        addr = button(box(look.line("search", 20, "quiet"), label("Search or type an address"), gap=12), lambda: s.toggle("search", s.drawer, True), "addr", tip="Search or type an address")
        sites = Gtk.Grid(column_homogeneous=True, row_homogeneous=True, vexpand=True, column_spacing=4)
        for i, (name, host, color) in enumerate(SITES):
            dot = Gtk.Label(css_classes=["dot"], use_markup=True, label=f'<span foreground="{look.colors[color]}">{name[0]}</span>', valign=Gtk.Align.CENTER)
            site = button(box(dot, label(name, cut=True), gap=9), lambda host=host: s.browse(host), "site", tip=name)
            site.set_valign(Gtk.Align.CENTER)
            sites.attach(site, i % 3, i // 3, 1, 1)
        self.b_music, self.b_manga, self.b_sketch = box(gap=16), box(gap=16), box(gap=14)
        cards = Gtk.Grid(column_homogeneous=True, row_homogeneous=True, column_spacing=14, row_spacing=14, hexpand=True, vexpand=True)
        for i, (key, body) in enumerate(dict(browser=box(addr, sites, vertical=True, gap=10), music=self.b_music, manga=self.b_manga, sketch=self.b_sketch).items()):
            a = main[key]
            body.set_vexpand(True)
            for side_, px in (("start", 16), ("end", 16), ("bottom", 16), ("top", 2)):
                getattr(body, "set_margin_" + side_)(px)
            head = button(box(look.app(a.icon, 28), label(a.name, grow=True), look.line("chevron", 20, "quiet"), gap=10), lambda a=a: s.open(a), "cardh", tip="Open " + a.name)
            cards.attach(box(head, body, vertical=True, cls="card"), i % 2, i // 2, 1, 1)
        row = box(gap=4, cls="apps")
        row.set_homogeneous(True)
        for a in s.small:
            row.append(button(box(look.app(a.icon, 48), label(a.name), vertical=True, gap=5, middle=True), lambda a=a: s.open(a), "ap", tip=a.name))
        if s.upright:
            top = box(clock, cards, self.mem, vertical=True, gap=14)
        else:
            side = box(clock, gap, self.mem, vertical=True)
            side.set_size_request(SIDE, -1)
            top = box(side, cards, gap=22)
        top.set_vexpand(True)
        page = self.page = box(top, row, vertical=True, gap=14)
        page.set_margin_start(18), page.set_margin_end(18), page.set_margin_top(16), page.set_margin_bottom(12)

        self.wall = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True)
        over = Gtk.Overlay(child=self.wall, css_classes=["home"])
        over.add_overlay(page)
        s.back.set_child(over)
        size = Gdk.Display.get_default().get_monitors()[0].get_geometry()
        self.wall.set_paintable(look.wallpaper(size.width, size.height - 128))
        self.art_url = None
        self.tick(), self.draw_music(), self.update()

    def tick(self):
        now = time.localtime()
        self.time.set_text(time.strftime("%H:%M", now))
        self.date.set_text(time.strftime("%A, %B ", now) + str(now.tm_mday))
        if self.shell.space == "home":
            self.progress()
            if now.tm_sec < 2:
                self.measure()

    def update(self):
        """Home is showing again, or an app opened or closed."""
        self.draw_sketch(), self.measure()
        threading.Thread(target=lambda: GLib.idle_add(self.draw_manga, data.last_manga()), daemon=True).start()  # a big library is slow to read

    # ---------- memory ----------
    def measure(self):
        if self.measuring:
            return
        self.measuring = True
        pids = [w["pid"] for w in self.shell.windows]

        def work():
            result = data.memory(pids)
            GLib.idle_add(self.draw_memory, result)
            GLib.idle_add(lambda: pids != [w["pid"] for w in self.shell.windows] and self.measure() and False)  # changed meanwhile
        threading.Thread(target=work, daemon=True).start()

    def draw_memory(self, result):
        self.measuring = False
        s, (used, total, apps) = self.shell, result
        clear(self.mem)
        self.mem.set_css_classes(["card", "mem"] + (["full"] if used / total > .8 else []))
        head = box(label("Memory", "b", grow=True), label(f"{gb(used)} of {gb(total)} GB"))
        head.set_margin_start(16), head.set_margin_end(16), head.set_margin_top(14)
        bar = Gtk.ProgressBar(fraction=min(1, used / total), margin_start=16, margin_end=16)
        self.mem.append(head), self.mem.append(bar)
        rows = box(vertical=True)
        for w in s.windows:
            a = s.app_of(w)
            go = button(box(s.look.app(a.icon, 28), label(a.name, cut=True, grow=True), label(f"{apps.get(w['pid'], 0)} MB", "muted"), gap=11), lambda w=w: s.sway.do(f'[con_id={w["id"]}] focus'), "row", tip="Go to " + a.name)
            go.set_hexpand(True)
            rows.append(box(go, button(s.look.line("close", 20), lambda w=w: s.close(w), "x46", tip="Close " + a.name)))
        if s.windows:
            rows.set_margin_start(8), rows.set_margin_end(8), rows.set_margin_bottom(8)
            self.mem.append(Gtk.ScrolledWindow(child=rows, propagate_natural_height=True, max_content_height=232, hscrollbar_policy=Gtk.PolicyType.NEVER))
        else:
            none = label("No apps open.", "muted")
            none.set_xalign(0), none.set_margin_start(16), none.set_margin_bottom(14)
            self.mem.append(none)
        return False

    # ---------- cards ----------
    def empty(self, body, icon, title, text, action, app):
        """A card with nothing to show yet says what will be here and offers the way to start."""
        clear(body)
        words = box(label(title, "big", cut=True), label(text, "muted", cut=True, lines=3), button(action, lambda: self.shell.open(app), "btn"), vertical=True, gap=10, middle=True)
        words.get_last_child().set_halign(Gtk.Align.START)
        words.set_hexpand(True)
        frame = box(self.shell.look.app(icon, 88), cls="art", center=False, middle=True)
        frame.set_size_request(132, 132)
        frame.get_first_child().set_hexpand(True)
        body.append(frame), body.append(words)

    def app(self, key):
        return next(a for a in self.shell.apps if a.key == key)

    def draw_music(self):
        s = self.shell
        now = s.music.now() if hasattr(s, "music") else None
        if not now:
            self.bar = None
            return self.empty(self.b_music, "music", "Nothing playing", "Songs you play in Spotify show up here.", "Open Music", self.app("music"))
        clear(self.b_music)
        self.art = Gtk.Picture(css_classes=["art"], content_fit=Gtk.ContentFit.COVER, overflow=Gtk.Overflow.HIDDEN, valign=Gtk.Align.CENTER)
        self.art.set_size_request(ART, ART)
        self.bar, self.at, self.length = Gtk.ProgressBar(margin_top=8), label("0:00", "small muted", grow=True), now["length"]
        do = lambda method: lambda: s.music.do(method)
        play = button(s.look.line("pause" if now["playing"] else "play", 24, "onaccent"), do("PlayPause"), "pl main", tip="Pause" if now["playing"] else "Play")
        keys = box(button(s.look.line("prev"), do("Previous"), "pl", tip="Previous"), play, button(s.look.line("next"), do("Next"), "pl", tip="Next"), gap=6)
        words = box(label(now["title"], "big", cut=True), label(now["artist"], "muted", cut=True), self.bar, box(self.at, label(mins(self.length), "small muted")), keys, vertical=True, gap=5, middle=True)
        words.set_hexpand(True)
        self.b_music.append(self.art), self.b_music.append(words)
        self.load_art(now["art"])
        self.progress()

    def progress(self):
        if getattr(self, "bar", None):
            self.shell.music.position(self.show_position)

    def show_position(self, at):
        if self.bar:
            self.at.set_text(mins(at))
            self.bar.set_fraction(min(1, at / self.length) if self.length else 0)

    def load_art(self, url):
        if url == self.art_url:
            return self.art.set_paintable(self.art_tex)
        self.art_url, self.art_tex, target = url, None, self.art

        def work():
            try:
                raw = urllib.request.urlopen(url, timeout=10).read(5_000_000) if url.startswith(("https://", "file://")) else b""
                pix = GdkPixbuf.Pixbuf.new_from_stream(Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(raw)), None)
            except (OSError, GLib.Error):
                return  # no cover: the empty square stays
            GLib.idle_add(done, pix)

        def done(pix):
            if url == self.art_url:
                self.art_tex = cover(pix, ART, ART)
                self.art.set_paintable(self.art_tex)
            return False
        threading.Thread(target=work, daemon=True).start()

    def draw_manga(self, m):
        app = self.app("manga")
        if not m:
            return self.empty(self.b_manga, "manga", "Nothing to read yet", "Add a series in Komikku and it waits here where you left off.", "Find manga", app)
        clear(self.b_manga)
        if m["cover"]:
            try:
                pic = Gtk.Picture.new_for_paintable(cover(GdkPixbuf.Pixbuf.new_from_file(m["cover"]), 124, 178))
                self.b_manga.append(pic)
                pic.set_valign(Gtk.Align.CENTER)
            except GLib.Error:
                pass  # a cover that can't be read is left out
        where = f"{m['chapter']}, page {m['page']}" + (f" of {m['pages']}" if m["pages"] else "") if m["chapter"] else "Not started"
        words = box(label(m["name"], "big", cut=True, lines=2), label(where, "muted", cut=True, lines=2), vertical=True, gap=8, middle=True)
        if m["pages"]:
            words.append(Gtk.ProgressBar(fraction=min(1, m["page"] / m["pages"])))
        words.append(button("Keep reading" if m["chapter"] else "Start reading", lambda: self.shell.open(app), "btn"))
        words.get_last_child().set_halign(Gtk.Align.START)
        words.set_hexpand(True)
        self.b_manga.append(words)

    def draw_sketch(self):
        f, app, s = data.last_sketch(), self.app("sketch"), self.shell
        if not f:
            return self.empty(self.b_sketch, "sketch", "A blank page", "Save a drawing and you can pick it up again from here.", "New sketch", app)
        clear(self.b_sketch)
        note = box(label(f.stem, "big", cut=True, lines=2), label(time.strftime("%d %B, %H:%M", time.localtime(f.stat().st_mtime))), vertical=True, gap=6, middle=True)
        note.set_margin_start(18), note.set_hexpand(True)
        sheet = box(note, cls="paper")
        sheet.set_hexpand(True)
        self.b_sketch.append(sheet)
        look = s.look
        self.b_sketch.append(box(button(box(look.line("edit", 18, "accent"), label("Continue"), gap=8), lambda: s.open(app, f.as_uri()), "btn"), button(box(look.line("plus", 18), label("New sketch"), gap=8), lambda: s.open(app), "btn quiet"), vertical=True, gap=10, middle=True))
