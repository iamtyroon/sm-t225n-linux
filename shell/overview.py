"""The open apps as a row of cards, and everything that moves between an app, its card, the app beside it and home.
The app shrinks into its card under the finger. The older ones are to the left.

Two numbers say where everything is: z, from 0 (the app fills the screen) to 1 (a card), and s, which card is in the middle.
It is all drawn from small pictures in one go, without copies: that makes about 30 pictures a second on the tablet."""
import cairo, math, time
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango, PangoCairo, Gtk4LayerShell as Layer

from look import paint
from widgets import box, button, label

GAP, ROUND = 26, 26
FLICK = 600  # pixels a second: faster is a flick
AWAY = -1.3  # s when all cards are off the screen


def picture(raw):
    """A drawing surface from the output of grim (ppm), half as large."""
    head, size, _, rest = raw.split(b"\n", 3)
    w, h = map(int, size.split())
    if head != b"P6" or len(rest) < w * h * 3:
        raise ValueError("not a picture")
    pix = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(rest), GdkPixbuf.Colorspace.RGB, False, 8, w, h, w * 3)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w // 2, h // 2)  # without alpha, growing it takes four times as long
    cr = cairo.Context(surface)
    cr.scale(.5, .5)  # exactly half: then each new pixel is the average of four, and it is quick
    Gdk.cairo_set_source_pixbuf(cr, pix, 0, 0)
    cr.get_source().set_filter(cairo.FILTER_BILINEAR)
    cr.paint()
    return surface


def surface_of(texture):
    """The same picture for cairo to draw with."""
    get = Gdk.TextureDownloader.new(texture)
    data, stride = get.download_bytes()
    return cairo.ImageSurface.create_for_data(bytearray(data.get_data()), cairo.FORMAT_RGB24, texture.get_width(), texture.get_height(), stride)


class Card:
    def __init__(self, w, app, at):
        self.w, self.app, self.at, self.up, self.gone = w, app, at, 0, False  # up: how far it is pushed up


class Canvas(Gtk.Widget):
    def __init__(self, draw):
        super().__init__(hexpand=True, vexpand=True)
        self.draw = draw

    def do_snapshot(self, snapshot):
        self.draw(snapshot, self.get_width(), self.get_height())


class Overview:
    def __init__(self, shell, bar, nav):
        self.shell, self.bar, self.nav = shell, bar, nav
        self.window, self.cards, self.wall = None, [], None

    def prepare(self):
        """Gets the wallpaper ready while the picture of the app is being taken. That is 40 ms less to wait for."""
        walls = self.shell.home.walls
        if not self.wall and walls and walls[0]:
            self.wall = surface_of(walls[0])
            GLib.timeout_add_seconds(5, self.unprepare, self.wall)

    def unprepare(self, wall):
        if self.window:
            return True
        if self.wall is wall:
            self.wall = None  # 4 MB
        return False

    # ---------- open and close ----------
    def begin(self, z, s=None):
        """Shows the cards. z 0 without s looks exactly like the app that is in front."""
        shell, edge = self.shell, Layer.Edge
        self.home = shell.space == "home"  # where it started
        if not self.home:
            shell.sway.do("fullscreen disable")
        self.z, self.s, self.fly, self.moves, self.done, self.stop, self.settled = z, s, 0, [], [], None, False
        self.see_through = self.home and z == 0  # home stays visible below the app that slides in
        self.cards = [Card(w, shell.app_of(w), i) for i, w in enumerate(self.order())]
        self.s = self.place() if s is None else s
        if not self.see_through:
            self.prepare()
        self.canvas = Canvas(self.draw)
        self.tools = box(gap=10, center=True, cls="tools")
        self.tools.set_valign(Gtk.Align.END)
        over = Gtk.Overlay(child=self.canvas)
        over.add_overlay(self.tools)
        self.window = w = shell.layer(Layer.Layer.TOP, (edge.TOP, edge.BOTTOM, edge.LEFT, edge.RIGHT), -1)
        w.set_child(over)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", lambda _c, key, *_: key == Gdk.KEY_Escape and (self.back() or True))
        w.add_controller(keys)
        self.touch()
        shell.sheet, shell.sheet_kind = w, "switcher"
        w.present()
        shell.dress()

    def order(self):
        """One window for each workspace, the one used last first. The order stays while you go from one to the next."""
        shell = self.shell
        latest = sorted(shell.windows, key=lambda w: -shell.used.get(w["id"], 0))
        first = {}
        for w in latest:
            first.setdefault(w["ws"], w)
        spaces = list(first)
        kept, when, front = shell.walk
        if time.time() - when < 6 and set(kept) == set(spaces) and front == shell.space:
            spaces = kept
        elif not self.home and shell.space in spaces:
            spaces = [shell.space] + [x for x in spaces if x != shell.space]
        self.spaces = spaces
        return [first[x] for x in spaces]

    def place(self):
        """Which card is the app in front."""
        return self.spaces.index(self.shell.space) if self.shell.space in self.spaces else -1

    def finish(self, wait=0):
        """Takes the cards away. wait: the app below still has to draw itself."""
        window, self.window, self.cards, self.stop = self.window, None, [], None
        if not window:
            return
        if self.shell.sheet is window:
            self.shell.sheet = self.shell.sheet_kind = None
        window.get_surface() and window.get_surface().set_input_region(cairo.Region())
        GLib.timeout_add(max(1, wait), lambda: window.destroy() and False)
        self.shell.dress()

    def back(self):
        """Never mind: to the app or the home screen where this began."""
        at = self.place()
        if at >= 0 and at < len(self.cards) and not self.cards[at].gone:
            return self.enter(self.cards[at])
        self.to(dict(s=AWAY), self.finish, 200)

    def enter(self, card):
        """The card grows into the app."""
        def there():
            shell = self.shell
            shell.walk = self.spaces, time.time(), card.w["ws"]
            shell.focus(card.w)
            window = self.window
            shell.refresh()
            if self.window is window:
                self.finish(180)
        self.to(dict(s=card.at, z=0), there, 230)

    def go_home(self):
        """The card shrinks into the dock."""
        def there():
            self.shell.sway.do("workspace home")
            self.shell.refresh()
            self.finish(60)
        if self.see_through or not self.cards:
            return self.to(dict(s=AWAY), there, 180)
        self.to(dict(fly=1), there, 230)

    def settle(self):
        """Stays open as cards."""
        self.see_through = False
        self.prepare()
        if not self.cards:
            return self.draw_soon()
        self.to(dict(z=1, s=min(max(0, round(self.s)), len(self.cards) - 1)), self.rest, 230)

    def rest(self):
        """The buttons for the card in the middle."""
        self.settled = True
        while self.tools.get_first_child():
            self.tools.remove(self.tools.get_first_child())
        left = [c for c in self.cards if not c.gone]
        card = next((c for c in left if c.at == round(self.s)), None)
        if not card:
            return
        shell, name = self.shell, card.app.name
        line = lambda icon, text, act: button(box(shell.look.line(icon, 20), label(text), gap=9), act, "btn quiet", tip=f"{text}: {name}")

        def beside():
            shell.focus(card.w)
            shell.refresh()
            shell.drawer(beside=True)

        def full():
            self.enter(card)
            GLib.timeout_add(600, lambda: shell.sway.do(f'[con_id={card.w["id"]}] fullscreen enable') and False)
        self.tools.append(line("columns-2", "Beside", beside))
        self.tools.append(line("maximize", "Full screen", full))
        self.tools.append(line("x", "Close", lambda: self.throw(card)))
        if len(left) > 1:
            self.tools.append(button("Close all", lambda: [self.throw(c) for c in list(left)], "btn quiet"))
        _, h, _, _, low = self.sizes()
        self.tools.set_margin_bottom(max(self.nav + 14, round((h - low - 46) / 2)))

    def throw(self, card):
        """The card leaves at the top and its app closes."""
        def gone():
            self.shell.close(card.w)
            GLib.timeout_add(2500, still)

        def still():  # it asks something first, or hangs: its card comes back
            if self.window and card in self.cards:
                card.gone = False
                self.to({}, self.rest, 200, [(card, "up", 0)])
            return False
        card.gone = True
        self.to({}, gone, 170, [(card, "up", -self.sizes()[1])], also=True)

    def update(self):
        """The list of open windows changed."""
        if not self.window:
            return
        alive = {w["id"] for w in self.shell.windows}
        left = [c for c in self.cards if c.w["id"] in alive]
        if len(left) == len(self.cards) or self.stop and not self.settled:
            return
        self.cards, self.spaces = left, [c.w["ws"] for c in left]
        if not left:
            return self.go_home()
        self.to(dict(s=min(round(self.s), len(left) - 1)), self.rest, 200, [(c, "at", i) for i, c in enumerate(left)])

    # ---------- movement ----------
    def to(self, goal, done=None, ms=220, more=(), also=False):
        """Moves smoothly to these values, then calls done. also: what already moves goes on."""
        self.settled = False
        now = time.monotonic()
        if not also:
            self.moves = []
        self.moves += [(self, k, getattr(self, k), v, now, ms) for k, v in goal.items()] + [(o, k, getattr(o, k), v, now, ms) for o, k, v in more]
        self.done = (self.done if also and self.stop else []) + ([done] if done else [])
        window = self.window
        if not self.stop:
            self.stop = object()
            self.canvas.add_tick_callback(lambda *_: self.window is window and self.step())
        GLib.timeout_add(ms + 700, lambda: self.window is window and self.step() and False)  # a covered window gets no frames

    def step(self):
        if not self.stop:
            return False
        now, going = time.monotonic(), []
        for move in self.moves:
            thing, key, a, b, began, ms = move
            part = min(1, (now - began) * 1000 / ms)
            setattr(thing, key, b + (a - b) * (1 - part) ** 3)
            if part < 1:
                going.append(move)
        self.moves = going
        self.canvas.queue_draw()
        if going:
            return True
        done, self.done, self.stop = self.done, [], None
        for act in done:
            act()
        return False

    def hold(self):
        """A finger takes over."""
        self.moves, self.done, self.stop, self.settled = [], [], None, False

    def draw_soon(self):
        self.canvas.queue_draw()

    def follow(self, z, s):
        self.z, self.s = z, s
        self.draw_soon()

    # ---------- a finger on the cards ----------
    def touch(self):
        hand = {}

        def begin(g, x, y):
            hand.clear()
            hand.update(card=self.under(x, y), marks=[(g.get_current_event_time() / 1000, 0, 0)], s=self.s)

        def moved(g, x, y):
            if "card" not in hand or self.z < .9 or self.fly:
                return
            if "way" not in hand and max(abs(x), abs(y)) > 12:
                hand["way"] = "side" if abs(x) > abs(y) or not hand["card"] else "up"
                self.hold()
            hand["marks"] = hand["marks"][-6:] + [(g.get_current_event_time() / 1000, x, y)]
            if hand.get("way") == "side":
                last = len(self.cards) - 1
                s = hand["s"] + x / self.step_x()
                self.s = s / 3 if s < 0 else last + (s - last) / 3 if s > last else s  # it gives way less at the ends
                self.draw_soon()
            elif hand.get("way") == "up":
                hand["card"].up = y if y < 0 else y / 4
                self.draw_soon()

        def ended(g, *_):
            if "marks" not in hand:
                return
            vx, vy = speed(hand["marks"], g.get_current_event_time() / 1000)
            card, way = hand["card"], hand.get("way")
            far = hand["marks"][-1][2]
            hand.clear()
            if way == "side":
                target = min(max(0, round(self.s + vx * .16 / self.step_x())), len(self.cards) - 1)
                self.to(dict(s=target), self.rest, 260)
            elif way == "up" and (far < -self.sizes()[1] * .2 or vy < -FLICK):
                self.throw(card)
            elif way == "up":
                self.to({}, self.rest, 200, [(card, "up", 0)])
            elif self.z > .9 and not self.fly:
                self.enter(card) if card else self.go_home()
        g = Gtk.GestureDrag()
        g.connect("drag-begin", begin)
        g.connect("drag-update", moved)
        g.connect("drag-end", ended)
        self.canvas.add_controller(g)

    def under(self, x, y):
        for card in self.cards:
            cx, cy, cw, ch = self.rect(card)
            if cx <= x <= cx + cw and cy <= y <= cy + ch and not card.gone:
                return card
        return None

    # ---------- where things are ----------
    def sizes(self):
        """(width, height, height of an app, how small a card is, bottom of a card)."""
        w, h = self.shell.shape()
        high = h - self.bar - self.nav
        k = .52 if w > h else .64
        return w, h, high, k, h * .47 + high * k / 2

    def travel(self):
        """How far up the finger goes for a whole card: then the bottom of the app stays at the finger."""
        _, h, _, _, low = self.sizes()
        return h - self.nav - low

    def step_x(self):
        w, _, _, k, _ = self.sizes()
        return w * (1 + (k - 1) * min(1, self.z)) + GAP * min(1, self.z * 4)

    def rect(self, card):
        w, h, high, k, _ = self.sizes()
        size = 1 + (k - 1) * self.z
        cw, ch = w * size, high * size
        x = w / 2 - (card.at - self.s) * self.step_x()
        y = self.bar + high / 2 + (h * .47 - self.bar - high / 2) * self.z + card.up
        if self.fly:
            if card.at == round(self.s):
                part = self.fly
                cw, ch = cw * (1 - .88 * part), ch * (1 - .88 * part)
                x, y = x + (w / 2 - x) * part, y + (h - self.nav - 50 - y) * part
            else:
                x += (-w if card.at > self.s else w) * self.fly
        return round(x - cw / 2), round(y - ch / 2), round(cw), round(ch)

    # ---------- drawing ----------
    def draw(self, snapshot, w, h):
        if not self.window or not w:
            return
        everything = Gdk.Rectangle()
        colors = self.shell.look.colors
        area = _rect(w, h)
        if not self.see_through:
            back = Gdk.RGBA()
            back.parse(colors["darker"])
            snapshot.append_color(back, area)  # tells sway that nothing below needs drawing
        cr = snapshot.append_cairo(area)
        cards = sorted(((*self.rect(c), c) for c in self.cards), key=lambda r: r[0])
        cards = [r for r in cards if r[0] < w and r[0] + r[2] > 0 and r[1] + r[3] > 0]
        if self.wall and not self.see_through:
            self.behind(cr, cards, w, h)
        turn = ROUND * min(1, self.z * 5) * (1 - .7 * self.fly)
        for x, y, cw, ch, card in cards:
            self.face(cr, x, y, cw, ch, card, colors)
            if turn > 2 and not self.see_through:
                self.corners(cr, x, y, cw, ch, min(turn, cw / 2), colors)
        shown = min(1, max(0, (self.z - .55) / .4)) * (1 - min(1, self.fly * 3))
        if shown:
            for x, y, cw, _, card in cards:
                self.name(cr, x, y, cw, card, shown, colors)
        if not self.cards and self.z > .9:
            self.words(cr, "No open apps", w / 2, h * .45, 20, colors, True)

    def behind(self, cr, cards, w, h):
        """The wallpaper, only where it can be seen."""
        at = 0
        for x, y, cw, ch, _ in cards:
            cr.rectangle(at, 0, max(0, x - at), h)
            cr.rectangle(x, 0, cw, max(0, y))
            cr.rectangle(x, y + ch, cw, max(0, h - y - ch))
            at = max(at, x + cw)
        cr.rectangle(at, 0, max(0, w - at), h)
        cr.set_source_surface(self.wall, 0, 0)
        cr.fill()

    def face(self, cr, x, y, cw, ch, card, colors):
        shot = self.shell.shots.get(card.w["id"])
        cr.rectangle(x, y, cw, ch)
        if not shot:
            paint(cr, colors["card"])
            cr.fill()
            icon = self.icon(card, 96)
            cr.set_source_surface(icon, x + cw / 2 - 48, y + ch / 2 - 48)
            cr.paint()
            return
        cr.save()
        cr.translate(x, y)
        cr.scale(cw / shot.get_width(), ch / shot.get_height())
        cr.set_source_surface(shot, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_BILINEAR)
        cr.get_source().set_extend(cairo.EXTEND_PAD)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.fill()
        cr.restore()

    def corners(self, cr, x, y, cw, ch, r, colors):
        """Rounds a card by drawing what is behind it over its corners. A rounded picture would cost far more."""
        for cx, cy, sx, sy in ((x, y, 1, 1), (x + cw, y, -1, 1), (x + cw, y + ch, -1, -1), (x, y + ch, 1, -1)):
            cr.move_to(cx, cy)
            cr.line_to(cx + sx * r, cy)
            cr.curve_to(cx + sx * r * .45, cy, cx, cy + sy * r * .45, cx, cy + sy * r)
            cr.close_path()
        if self.wall:
            cr.set_source_surface(self.wall, 0, 0)
        else:
            paint(cr, colors["darker"])
        cr.fill()

    def icon(self, card, size):
        texture = self.shell.look.app(card.app.icon, size).get_paintable()
        key = ("cairo", card.app.key, size)
        cache = self.shell.look.cache
        if key not in cache:
            data, stride = Gdk.TextureDownloader.new(texture).download_bytes()
            cache[key] = cairo.ImageSurface.create_for_data(bytearray(data.get_data()), cairo.FORMAT_ARGB32, size, size, stride)
        return cache[key]

    def name(self, cr, x, y, cw, card, shown, colors):
        """The icon and name above a card. Drawn once: writing text for every step takes too long."""
        cache, key = self.shell.look.cache, ("name", card.app.key, card.app.name, cw // 100)
        if key not in cache:
            cache[key] = made = cairo.ImageSurface(cairo.FORMAT_ARGB32, max(60, cw), 36)
            pen = cairo.Context(made)
            pen.set_source_surface(self.icon(card, 32), 10, 2)
            pen.paint()
            self.words(pen, card.app.name, 52, 18, 15, colors, room=cw - 60)
        cr.set_source_surface(cache[key], x, y - 46)
        cr.paint() if shown == 1 else cr.paint_with_alpha(shown)

    def words(self, cr, text, x, y, size, colors, middle=False, room=0):
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(Pango.FontDescription(f"Adwaita Sans Bold {size}px"))
        layout.set_text(text)
        if room > 0:
            layout.set_width(int(room * Pango.SCALE))
            layout.set_ellipsize(Pango.EllipsizeMode.END)
        wide, high = layout.get_pixel_size()
        for off, color in ((1, colors["darker"]), (0, colors["bright"])):  # a shadow, so it can be read on any wallpaper
            paint(cr, color)
            cr.move_to(x - (wide / 2 if middle else 0) + off, y - high / 2 + off)
            PangoCairo.show_layout(cr, layout)


def _rect(w, h):
    from gi.repository import Graphene
    return Graphene.Rect().init(0, 0, w, h)


def speed(marks, now):
    """Pixels a second at the end of a swipe, from (time, x, y). The times are those of the touches themselves: while
    something opens, several are handled at once."""
    now = now or marks[-1][0]
    late = [m for m in marks if now - m[0] < .12]
    if len(late) < 2 or late[-1][0] - late[0][0] < .008:
        return 0, 0
    t = late[-1][0] - late[0][0]
    return (late[-1][1] - late[0][1]) / t, (late[-1][2] - late[0][2]) / t
