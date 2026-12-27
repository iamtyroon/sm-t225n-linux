"""The home screen: pages with apps and widgets. Each page is a surface of its own, so swiping between them only moves pictures.
What is on the pages is kept in tablet-home.json; where exactly is worked out again for every shape of the screen."""
import calendar, json, threading, time, urllib.request
from functools import partial
from pathlib import Path
import cairo
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Graphene, Gtk

import data, themes, weather
from look import cover, shade
from motion import Slide
from widgets import Canvas, box, button, clear, label

SITES = [("Wikipedia", "wikipedia.org", "bright"), ("YouTube", "youtube.com", "red"), ("Reddit", "reddit.com", "orange"),
         ("GitHub", "github.com", "magenta"), ("Maps", "openstreetmap.org", "green"), ("News", "bbc.com/news", "yellow")]
FILE = Path(GLib.get_user_config_dir()) / "tablet-home.json"
# widget: (name, columns, rows)
WIDGETS = dict(clock=("Clock", 3, 2), calendar=("Calendar", 2, 2), weather=("Weather", 3, 2), search=("Search", 4, 1), browser=("Websites", 3, 2), music=("Now playing", 3, 2),
               manga=("Keep reading", 3, 2), sketch=("Last drawing", 3, 2), memory=("Memory", 2, 2), battery=("Battery", 2, 1))
START = [[["widget", "clock"], ["widget", "weather"], ["widget", "calendar"], *(["app", a] for a in ("browser", "music", "manga", "sketch", "t3", "store", "themes", "notes", "calculator", "clock", "weather", "files", "terminal", "settings"))],
         [["widget", w] for w in ("music", "manga", "memory", "browser", "sketch", "battery")]]
TOP, FOOT, SIDE = 46, 150, 20  # room for the bar, the dock and the edges
ART = 150
gb = lambda mb: f"{mb / 1024:.1f}"
mins = lambda s: f"{s // 60}:{s % 60:02d}"


def pack(items, size, cols, rows):
    """Puts items on pages of cols x rows, each in the first gap it fits: [[(item, col, row, wide, high)]]."""
    pages, taken = [[]], [set()]
    for item in items:
        w, h = size(item)
        w, h = min(w, cols), min(h, rows)
        for n in range(len(pages) + 1):
            if n == len(pages):
                pages.append([]), taken.append(set())
            spot = next(((c, r) for r in range(rows - h + 1) for c in range(cols - w + 1) if not any((c + i, r + j) in taken[n] for i in range(w) for j in range(h))), None)
            if spot:
                pages[n].append((item, *spot, w, h))
                taken[n] |= {(spot[0] + i, spot[1] + j) for i in range(w) for j in range(h)}
                break
    return pages


class Home:
    def __init__(self, shell):
        self.shell, self.measuring, self.art_url = shell, False, None
        self.sheets, self.at, self.editing = [], 0, False  # sheets: (window, slide, which stored page, its items)
        try:
            self.pages = [[i for i in p if isinstance(i, list) and len(i) == 2] for p in json.loads(FILE.read_text())["pages"]] or [[]]
        except (OSError, ValueError, KeyError, TypeError):
            self.pages = [[list(i) for i in p] for p in START]

    def save(self):
        self.pages = [p for p in self.pages if p] or [[]]
        FILE.write_text(json.dumps({"pages": self.pages}))

    # ---------- pages ----------
    @property
    def slide(self):
        """Of the page that is showing. The ones beside it come along."""
        return self.sheets[self.at][1]

    @property
    def window(self):
        return self.sheets[self.at][0]

    def build(self):
        """Lays every page out for the shape the screen has now."""
        old, self.sheets = self.sheets, []
        for name in ("mem", "b_music", "b_manga", "b_sketch", "time", "date", "cal", "sky", "power", "bar"):
            setattr(self, name, None)
        self.apps = {a.key: a for a in self.shell.apps}
        w, h = self.shell.shape()
        cols, rows = (8, 4) if w > h else (5, 7)
        self.cell = (w - 2 * SIDE) // cols, (h - TOP - FOOT) // rows
        self.grid = cols, rows
        size = lambda i: WIDGETS[i[1]][1:] if i[0] == "widget" else (1, 1)
        known = lambda i: i[1] in (WIDGETS if i[0] == "widget" else self.apps)
        plan = [(n, page) for n, items in enumerate(self.pages) for page in pack([i for i in items if known(i)], size, cols, rows)]
        self.at = min(self.at, len(plan) - 1)
        self.walls = self.papers(w, h)
        for n, (stored, spots) in enumerate(plan):
            window = self.shell.page()
            slide = Slide(window)
            window.set_child(self.draw_page(n, stored, spots, w, h))
            self.sheets.append((window, slide, stored, spots))
        self.rest()
        for window, *_ in self.sheets:
            window.present()
        GLib.timeout_add(250, lambda: [o[0].destroy() for o in old] and False)  # once the new ones are drawn
        self.art_url = None
        self.tick(), self.draw_music(), self.update()
        self.shell.dots()

    def papers(self, w, h):
        """The wallpaper, and its mirror image for every second page: so the picture simply goes on while you swipe."""
        file = themes.wallpaper(self.shell.look.name, self.shell.look.theme)
        try:
            pix = GdkPixbuf.Pixbuf.new_from_file(str(file)) if file else None
        except GLib.Error:
            pix = None
        dark = self.shell.look.colors["darker"]
        return [pix and shade(p, w, h, dark) for p in (pix, pix and pix.flip(True))]

    @staticmethod
    def paper(wall, snapshot, w, h):
        if wall:
            cr = snapshot.append_cairo(Graphene.Rect().init(0, 0, w, h))
            cr.set_source_surface(wall, 0, 0)
            cr.paint()

    def draw_page(self, n, stored, spots, w, h):
        wall = Canvas(partial(self.paper, self.walls[n % 2]))
        field = Gtk.Fixed()
        cw, ch = self.cell
        for item, c, r, wide, high in spots:
            inner = self.widget(item[1], cw * wide - 12, ch * high - 12) if item[0] == "widget" else self.icon(self.apps[item[1]])
            inner.set_size_request(cw * wide - 12, ch * high - 12)
            inner.set_overflow(Gtk.Overflow.HIDDEN)
            if self.editing:
                inner.set_sensitive(True)
                holder = Gtk.Overlay(child=inner)
                inner.set_can_target(False)
                off = button(self.shell.look.line("x", 18, "white"), lambda item=item: self.drop(item), "badge", tip="Remove")
                off.set_halign(Gtk.Align.START), off.set_valign(Gtk.Align.START)
                holder.add_overlay(off)
                self.draggable(holder, item, stored, field, (SIDE + c * cw + 6, TOP + r * ch + 6))
                inner = holder
            field.put(inner, SIDE + c * cw + 6, TOP + r * ch + 6)
        over = Gtk.Overlay(child=wall, css_classes=["home"])
        over.add_overlay(field)
        self.gestures(over)
        return over

    def icon(self, a):
        s = self.shell
        return button(box(s.look.app(a.icon, 76), label(a.name, cut=True, left=False), vertical=True, gap=8, middle=True), lambda: s.open(a), "ap", tip=a.name)

    def gestures(self, page):
        """Sideways: the next page. Up: all apps. Down: search. Holding: change the page."""
        hand = {}
        s, width = self.shell, self.shell.shape()[0]

        def moved(g, x, y):
            if "way" not in hand and max(abs(x), abs(y)) > 14:
                if self.editing and hand.get("busy"):
                    return
                hand["way"] = "side" if abs(x) > abs(y) else "up" if y < 0 else "down"
                g.set_state(Gtk.EventSequenceState.CLAIMED)  # so what is under the finger isn't pressed too
                if hand["way"] == "side":
                    self.beside()
                elif self.editing:
                    hand["way"] = "none"
                elif hand["way"] == "up":
                    hand["pull"] = s.pull_drawer()
                else:
                    hand["way"] = "none"
                    s.search()
            if hand.get("way") == "side":
                hand["slow"], hand["x"] = x - hand.get("x", x), x
                stop = (x > 0 and self.at == 0) or (x < 0 and self.at == len(self.sheets) - 1)
                self.slide.put(0, x / 3 if stop else x)
            elif "pull" in hand:
                hand["y"], hand["back"] = y, y - hand.get("y", y) > 2
                hand["pull"][0](y)

        def ended(_g, *_):
            way, x = hand.get("way"), hand.get("x", 0)
            if way == "side":
                step = -1 if x > 0 else 1
                if (abs(x) > width * .18 or hand["slow"] * -step > 6) and hand["slow"] * -step >= -2:
                    self.go(self.at + step)
                else:
                    self.go(self.at)
            elif "pull" in hand:
                hand["pull"][1](hand["y"] < -50 and not hand["back"])
            hand.clear()
        g = Gtk.GestureDrag(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        g.connect("drag-begin", lambda *_: hand.clear())
        g.connect("drag-update", moved)
        g.connect("drag-end", ended)
        g.connect("cancel", ended)
        page.add_controller(g)
        if not self.editing:
            hold = Gtk.GestureLongPress(propagation_phase=Gtk.PropagationPhase.CAPTURE, delay_factor=1.2)

            def held(g, *_):
                g.set_state(Gtk.EventSequenceState.CLAIMED)
                GLib.idle_add(lambda: self.edit(True) and False)
            hold.connect("pressed", held)
            page.add_controller(hold)
            hold.group(g)

    def rest(self):
        """This page in its place, and the others beside the screen. A hair of each stays on it: sway gives a surface it can't
        see no chance to draw. The mirrored wallpaper goes on across the seam, so it doesn't show."""
        w, last = self.shell.shape()[0], len(self.sheets) - 1
        for n, (_, slide, *_) in enumerate(self.sheets):
            slide.put(0, 0 if n == self.at else w - (last - n + 1) if n > self.at else -(w - (n + 1)))

    def beside(self):
        """The two pages next to this one follow it."""
        w = self.shell.shape()[0]
        for n, (_, slide, *_) in enumerate(self.sheets):
            slide.friend = None
        # a chain: this page pulls the next, which pulls the one after it, and the same to the left
        here = self.sheets[self.at][1]
        near = [(self.sheets[n][1], (n - self.at) * w) for n in (self.at - 1, self.at + 1) if 0 <= n < len(self.sheets)]
        here.friend = near[0] if near else None
        if len(near) == 2:
            (a, da), (b, db) = near
            a.friend = (b, db - da)

    def go(self, to, done=None):
        """Slides to a page."""
        w = self.shell.shape()[0]
        to = max(0, min(to, len(self.sheets) - 1))
        self.beside()
        start, move = self.slide, (self.at - to) * w

        def there():
            self.at = to
            for n, (_, slide, *_) in enumerate(self.sheets):
                slide.friend = None
            self.rest()
            self.shell.dots()
            if done:
                done()
        start.to(0, there, 260, move)

    # ---------- changing the pages ----------
    def edit(self, on):
        if on != self.editing:
            self.editing = on
            self.shell.editing(on)
            self.build()

    def drop(self, item):
        for p in self.pages:
            p[:] = [i for i in p if i is not item]
        self.save()
        self.build()

    def add(self, kind, key):
        """Onto the page that is showing."""
        page = self.pages[self.sheets[self.at][2]] if self.sheets else self.pages[0]
        if any(i == [kind, key] for p in self.pages for i in p):
            return self.shell.tell("It is already on Home")
        page.append([kind, key])
        self.save()
        self.build()
        return True

    def new_page(self):
        self.pages.append([["widget", "search"]] if not any(i == ["widget", "search"] for p in self.pages for i in p) else [["app", "store"]])
        self.save()
        self.at = 99
        self.build()

    def draggable(self, holder, item, stored, field, start):
        """Drag to another place, or past the edge of the screen to another page."""
        g = Gtk.GestureDrag(propagation_phase=Gtk.PropagationPhase.BUBBLE)
        w = self.shell.shape()[0]
        cw, ch = self.cell

        def begin(g, x, y):
            g.set_state(Gtk.EventSequenceState.CLAIMED)
            holder.add_css_class("moving")
            holder.insert_before(field, None)  # above the others

        def move(_g, x, y):
            field.move(holder, start[0] + x, start[1] + y)

        def end(g, x, y):
            _, x0, y0 = g.get_start_point()
            fx = start[0] + x0 + x
            page = self.pages[stored]
            page[:] = [i for i in page if i is not item]
            if fx < 40 and stored > 0 or fx > w - 40:
                to = stored - 1 if fx < 40 else stored + 1
                if to == len(self.pages):
                    self.pages.append([])
                self.pages[to].append(item)
                self.at = max(0, self.at + (1 if to > stored else -1))
            else:
                c, r = (start[0] + x + cw / 2 - SIDE) // cw, (start[1] + y + ch / 2 - TOP) // ch
                after = [i for i, ic, ir, *_ in self.sheets[self.at][3] if i is not item and (ir, ic) >= (r, c)]
                spot = next((n for n, i in enumerate(page) if after and i is after[0]), len(page))
                page.insert(spot, item)
            self.save()
            GLib.idle_add(lambda: self.build() and False)
        g.connect("drag-begin", begin)
        g.connect("drag-update", move)
        g.connect("drag-end", end)
        holder.add_controller(g)

    # ---------- widgets ----------
    def widget(self, key, w, h):
        s, look = self.shell, self.shell.look
        pad = lambda b, m=16: ([getattr(b, "set_margin_" + side)(m) for side in ("start", "end", "top", "bottom")], b)[1]
        if key == "clock":
            self.time, self.date = label("", "time"), label("", "date")
            for l in (self.time, self.date):
                l.set_xalign(0)
            return button(pad(box(self.time, self.date, vertical=True, middle=True), 10), lambda: s.open(self.apps["clock"]), tip="Open Clock")
        if key == "search":
            find = button(box(look.line("search", 20, "quiet"), label("Search apps or the web"), gap=12), s.search, "addr", tip="Search")
            find.set_valign(Gtk.Align.CENTER)
            return box(pad(box(find, vertical=True, middle=True, grow=True), 6))
        if key == "browser":
            sites = Gtk.Grid(column_homogeneous=True, row_homogeneous=True, vexpand=True, hexpand=True, column_spacing=2)
            for i, (name, host, color) in enumerate(SITES):
                dot = Gtk.Label(css_classes=["dot"], use_markup=True, label=f'<span foreground="{look.colors[color]}">{name[0]}</span>', valign=Gtk.Align.CENTER)
                site = button(box(dot, label(name, cut=True), gap=8), lambda host=host: s.browse(host), "site", tip=name)
                site.set_valign(Gtk.Align.CENTER)
                sites.attach(site, i % 3, i // 3, 1, 1)
            addr = button(box(look.line("globe", 20, "quiet"), label("Search or type an address"), gap=12), s.search, "addr", tip="Search or type an address")
            return box(pad(box(addr, sites, vertical=True, gap=8, grow=True)), cls="card")
        if key in ("music", "manga", "sketch"):
            body = box(gap=16)
            setattr(self, "b_" + key, body)
            return box(pad(body), cls="card")
        if key == "memory":
            self.mem = box(vertical=True, gap=10, cls="card mem")
            return self.mem
        if key == "battery":
            self.power = box(cls="card")
            return self.power
        if key == "calendar":
            self.cal = box(vertical=True, gap=4, cls="card")
            self.cal_day = None
            return self.cal
        self.sky = box(cls="card")
        return self.sky

    def draw_calendar(self, now):
        if not self.cal or self.cal_day == now[:3]:
            return
        self.cal_day = now[:3]
        clear(self.cal)
        head = label(time.strftime("%B", now), "b")
        head.set_margin_top(12)
        days = Gtk.Grid(column_homogeneous=True, row_homogeneous=True, vexpand=True, margin_start=10, margin_end=10, margin_bottom=8)
        weeks = calendar.monthcalendar(now.tm_year, now.tm_mon)
        for c, name in enumerate("MTWTFSS"):
            days.attach(label(name, "muted small", left=False), c, 0, 1, 1)
        for r, week in enumerate(weeks):
            for c, d in enumerate(week):
                if d:
                    l = label(str(d), "day today" if d == now.tm_mday else "day", left=False)
                    l.set_halign(Gtk.Align.CENTER), l.set_valign(Gtk.Align.CENTER)
                    days.attach(l, c, r + 1, 1, 1)
        self.cal.append(head), self.cal.append(days)

    def draw_weather(self):
        if not self.sky:
            return False
        clear(self.sky)
        s, w = self.shell, weather.last()
        if not w:
            words = box(label("Weather", "big", cut=True), label("Choose your town to see its weather here." if not weather.place() else "No weather yet. It comes when the tablet is online.", "muted", cut=True, lines=3),
                        button("Choose a town", s.choose_town, "btn"), vertical=True, gap=12, middle=True, grow=True)
            words.get_last_child().set_halign(Gtk.Align.START)
            words.set_margin_start(20), words.set_margin_end(20)
            self.sky.append(words)
            return False
        now = box(s.look.line(w["icon"], 58, "accent"), box(label(f"{w['temp']}\u00b0", "huge"), label(w["text"], "muted", cut=True), vertical=True, middle=True), gap=14)
        place = label(w["place"], "b", cut=True)
        days = box(gap=4)
        days.set_homogeneous(True)
        for name, icon, high, low in w["days"]:
            days.append(box(label(name, "muted small", left=False), s.look.line(icon, 24), label(f"{high}\u00b0", "b small", left=False), label(f"{low}\u00b0", "muted small", left=False), vertical=True, gap=3))
        page = box(place, now, days, vertical=True, gap=8, middle=True, grow=True)
        go = button(page, s.choose_town, tip="Change the town")
        go.set_hexpand(True)
        page.set_margin_start(18), page.set_margin_end(18)
        self.sky.append(go)
        return False

    def draw_battery(self):
        now = data.battery()
        if not self.power or not now:
            return
        clear(self.power)
        level = Gtk.ProgressBar(fraction=now[0] / 100, valign=Gtk.Align.CENTER)
        words = box(box(label("Charging" if now[1] else "Battery", "b", grow=True), label(f"{now[0]}%", "big")), level, vertical=True, gap=12, middle=True, grow=True)
        words.set_margin_start(20), words.set_margin_end(20)
        self.power.append(words)

    def tick(self):
        now = time.localtime()
        if self.time:
            self.time.set_text(time.strftime("%H:%M", now))
            self.date.set_text(time.strftime("%A, %B ", now) + str(now.tm_mday))
        self.draw_calendar(now)
        if self.shell.space == "home":
            self.progress()
            if now.tm_sec < 2 or not self.sheets:
                self.measure(), self.draw_battery()
            if self.sky:
                weather.refresh(lambda: GLib.idle_add(self.draw_weather))

    def update(self):
        """Home is showing again, or an app opened or closed."""
        self.draw_sketch(), self.measure(), self.draw_battery(), self.draw_weather()
        if self.b_manga:
            threading.Thread(target=lambda: GLib.idle_add(self.draw_manga, data.last_manga()), daemon=True).start()  # a big library is slow to read

    # ---------- memory ----------
    def measure(self):
        if self.measuring or not self.mem:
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
        if not self.mem:
            return False
        clear(self.mem)
        self.mem.set_css_classes(["card", "mem"] + (["full"] if used / total > .8 else []))
        head = box(label("Memory", "b", grow=True), label(f"{gb(used)} of {gb(total)} GB", "small"))
        head.set_margin_start(18), head.set_margin_end(18), head.set_margin_top(18)
        self.mem.append(head), self.mem.append(Gtk.ProgressBar(fraction=min(1, used / total), margin_start=18, margin_end=18))
        rows = box(vertical=True)
        rows.set_margin_start(10), rows.set_margin_end(10)
        for w in sorted(s.windows, key=lambda w: -apps.get(w["pid"], 0))[:4]:
            a = s.app_of(w)
            rows.append(button(box(s.look.app(a.icon, 32), label(a.name, cut=True, grow=True), label(f"{apps.get(w['pid'], 0)} MB", "muted small"), gap=10), lambda w=w: s.reveal(w), "row", tip="Go to " + a.name))
        if not s.windows:
            rows.append(label("No apps open.", "muted"))
            rows.get_first_child().set_xalign(0), rows.get_first_child().set_margin_start(8)
        self.mem.append(rows)
        return False

    # ---------- cards ----------
    def empty(self, body, icon, title, text, action, app):
        """A card with nothing to show yet says what will be here and offers the way to start."""
        if not body:
            return
        clear(body)
        words = box(label(title, "big", cut=True), label(text, "muted", cut=True, lines=3), button(action, lambda: self.shell.open(app), "btn"), vertical=True, gap=10, middle=True)
        words.get_last_child().set_halign(Gtk.Align.START)
        words.set_hexpand(True)
        body.append(self.shell.look.app(icon, 96)), body.append(words)

    def app(self, key):
        return next(a for a in self.shell.apps if a.key == key)

    def draw_music(self):
        s = self.shell
        if not self.b_music:
            return
        now = s.music.now() if hasattr(s, "music") else None
        if not now:
            self.bar = None
            return self.empty(self.b_music, "music", "Nothing playing", "Songs you play in Spotify show up here.", "Open Music", self.app("music"))
        clear(self.b_music)
        self.art = Gtk.Picture(css_classes=["art"], content_fit=Gtk.ContentFit.COVER, overflow=Gtk.Overflow.HIDDEN, valign=Gtk.Align.CENTER)
        self.art.set_size_request(ART, ART)
        self.bar, self.passed, self.length = Gtk.ProgressBar(margin_top=8), label("0:00", "small muted", grow=True), now["length"]
        do = lambda method: lambda: s.music.do(method)
        play = button(s.look.line("pause" if now["playing"] else "play", 24, "onaccent"), do("PlayPause"), "pl main", tip="Pause" if now["playing"] else "Play")
        keys = box(button(s.look.line("skip-back"), do("Previous"), "pl", tip="Previous"), play, button(s.look.line("skip-forward"), do("Next"), "pl", tip="Next"), gap=6)
        words = box(label(now["title"], "big", cut=True), label(now["artist"], "muted", cut=True), self.bar, box(self.passed, label(mins(self.length), "small muted")), keys, vertical=True, gap=5, middle=True)
        words.set_hexpand(True)
        self.b_music.append(self.art), self.b_music.append(words)
        self.load_art(now["art"])
        self.progress()

    def progress(self):
        if getattr(self, "bar", None):
            self.shell.music.position(self.show_position)

    def show_position(self, at):
        if self.bar:
            self.passed.set_text(mins(at))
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
        if not self.b_manga:
            return
        if not m:
            return self.empty(self.b_manga, "manga", "Nothing to read yet", "Add a series in Komikku and it waits here where you left off.", "Find manga", app)
        clear(self.b_manga)
        if m["cover"]:
            try:
                pic = Gtk.Picture.new_for_paintable(cover(GdkPixbuf.Pixbuf.new_from_file(m["cover"]), 112, 160))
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
        if not self.b_sketch:
            return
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
        self.b_sketch.append(box(button(box(look.line("pencil", 18, "accent"), label("Continue"), gap=8), lambda: s.open(app, f.as_uri()), "btn"), button(box(look.line("plus", 18), label("New sketch"), gap=8), lambda: s.open(app), "btn quiet"), vertical=True, gap=10, middle=True))
