#!/usr/bin/env python3
"""The tablet's interface: home pages, the status bar, gestures, open apps, all apps and quick settings, around real apps.
Runs inside sway, which places the windows. Each app gets its own workspace; "home" is the empty one.

Gestures: up from the bottom edge shrinks the app into a card. A flick is Home, a slower one or a stop shows the open apps
(overview.py). Along the bottom edge: the previous or next app. In from the left or right edge: Back. Down from the top: quick settings."""
import ctypes, json, os, signal, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ctypes.CDLL("libgtk4-layer-shell.so.0")  # must load before GTK
import gi
for name, version in dict(Gtk="4.0", Gdk="4.0", Gtk4LayerShell="1.0", Rsvg="2.0", GdkPixbuf="2.0").items():
    gi.require_version(name, version)
import cairo
from gi.repository import Gdk, GdkPixbuf, Gio, GioUnix, GLib, Gtk, Gtk4LayerShell as Layer

import cable, data, weather
from home import WIDGETS, Home
from look import Look
from motion import CLOSE, Slide
from overview import AWAY, FLICK, Overview, picture, speed
from radios import SHARE, WIFI, Radios
from sway import Sway
from widgets import box, button, clear, label

BAR, NAV = 36, 20
EDGE = 16  # how far in from the side a Back swipe may start
PANEL = 660  # quick settings
SCREEN_OFF = [5, 10, 30, 0]  # minutes to choose from; 0 is never. session.sh reads the choice
SCREEN_OFF_FILE = Path(GLib.get_user_config_dir()) / "tablet-screen-off"
DEBUG_QUIET = 600  # seconds without a login before the next one is announced
LOW, VERY_LOW, EMPTY = 15, 7, 2  # battery percent: warn, warn again, turn off before the power cuts out
ROTATION = Path.home() / ".config/tablet-rotation"
RECENT = Path(GLib.get_user_state_dir()) / "tablet-recent.json"
IN_DOCK = 5
OSK = "sm.puri.OSK0"  # the on-screen keyboard
OPEN_TIMEOUT = 90  # seconds before we admit an app isn't starting
SETTLE = 3  # seconds in which an app that just opened may not bring up the keyboard
TYPING, NOT_TYPING = {"notes", "terminal"}, {"manga", "calculator"}  # these always may; these only with the button


class App:
    def __init__(self, key, name, icon, desktop, window=None):
        self.key, self.name, self.icon, self.desktop = key, name, icon, desktop
        self.window = (window or desktop).lower()  # what its windows call themselves


OURS = [App("browser", "Browser", "browser", "tablet-browser", "org.kde.angelfish"), App("music", "Music", "music", "dev.diegovsky.Riff", "riff"),
        App("manga", "Manga", "manga", "info.febvre.Komikku"), App("sketch", "Sketch", "sketch", "com.github.flxzt.rnote"),
        App("t3", "T3", "t3", "t3", "org.kde.t3-code-angelfish-webapp"), App("keiyoushi", "Keiyoushi", "keiyoushi", "keiyoushi", "org.kde.keiyoushi-angelfish-webapp"),
        App("store", "App Store", "store", "tablet-store", "io.github.tablet.store"), App("themes", "Themes", "themes", "tablet-themes", "io.github.tablet.themes"),
        App("notes", "Notes", "notes", "org.gnome.TextEditor"), App("calculator", "Calculator", "calculator", "org.gnome.Calculator"),
        App("clock", "Clock", "clock", "org.gnome.clocks"), App("weather", "Weather", "weather", "org.gnome.Weather"),
        App("files", "Files", "files", "org.gnome.Nautilus"), App("terminal", "Terminal", "terminal", "org.gnome.Console"), App("settings", "Settings", "settings", "org.gnome.Settings")]
HIDDEN = {"org.kde.angelfish", "idle-clock", "sm.puri.OSK0", "mobi.phosh.MobileSettings", "org.freedesktop.MalcontentControl"}


class Shell(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="io.github.tablet.Shell")
        self.space, self.windows, self.known, self.beside = "home", [], set(), False
        self.sheet = self.sheet_kind = None
        self.radios = Radios(self)
        self.askers, self.answers = ThreadPoolExecutor(6), (0, [])
        self.queued = 0
        self.closing = {}  # windows asked to close, and when
        self.used, self.shots, self.shooting = {}, {}, 0  # by window: when it was last in front, and a picture of it
        self.walk = [], 0, ""  # the order of the apps while swiping from one to the next, when that was, and which one was in front then
        self.typing, self.warned, self.awake = False, 100, None
        self.launched = self.night = None
        self.leaving = False  # home is sliding over an app
        self.quiet = self.asked = False  # this app may not bring up the keyboard; the button did
        try:
            self.recent = [k for k in json.loads(RECENT.read_text()) if isinstance(k, str)]
        except (OSError, ValueError):
            self.recent = ["browser", "music", "manga", "sketch"]

    # ---------- start ----------
    def do_activate(self):
        if self.get_windows():
            return
        self.look = Look()
        self.apps = OURS + self.other_apps()
        edge, over = Layer.Edge, Layer.Layer.OVERLAY  # the bars stay above home while it slides
        self.bar = self.layer(over, (edge.TOP, edge.LEFT, edge.RIGHT), BAR)
        self.nav = self.layer(over, (edge.BOTTOM, edge.LEFT, edge.RIGHT), NAV)
        self.dock = self.layer(Layer.Layer.TOP, (edge.BOTTOM,), -1)
        Layer.set_margin(self.dock, edge.BOTTOM, NAV + 8)
        self.unfull = self.layer(over, (edge.TOP, edge.RIGHT), -1)
        self.sides = [self.side(edge.LEFT, 1), self.side(edge.RIGHT, -1)]
        self.a11y = Gio.Settings.new("org.gnome.desktop.a11y.applications")
        self.music = data.Music(self.music_changed)
        self.home = Home(self)
        self.overview = Overview(self, BAR, NAV)
        self.sway = Sway(self.sway_event)
        self.pull_nav()
        self.build()
        self.music.bus.signal_subscribe(OSK, "org.freedesktop.DBus.Properties", "PropertiesChanged", "/sm/puri/OSK0", None, Gio.DBusSignalFlags.NONE, self.keyboard_moved)
        self.keys(False)  # it may still be up from before a restart
        Gdk.Display.get_default().get_monitors()[0].connect("notify::geometry", lambda *_: GLib.idle_add(lambda: self.resized() and False))
        self.installed = Gio.AppInfoMonitor.get()
        self.installed.connect("changed", self.apps_changed)
        restyle = Gio.SimpleAction.new("restyle", None)  # the theme store calls this
        restyle.connect("activate", lambda *_: self.restyle())
        self.add_action(restyle)
        power = Gio.SimpleAction.new("power", None)  # holding the power button calls this
        power.connect("activate", lambda *_: self.power())
        self.add_action(power)
        self.cable = cable.Cable(self.cable_changed)
        self.debugged, seen = -DEBUG_QUIET, Path(GLib.get_user_runtime_dir()) / "debugging"  # ~/.ssh/rc writes it, see session.sh
        self.debug_file = Gio.File.new_for_path(str(seen)).monitor_file(Gio.FileMonitorFlags.NONE, None)
        self.debug_file.connect("changed", lambda _m, _f, _o, what: what == Gio.FileMonitorEvent.CHANGES_DONE_HINT and self.debugging(seen))
        self.sway.do("workspace home")
        for w in (self.bar, self.nav, self.dock):
            w.present()
        self.refresh()
        Gio.NetworkMonitor.get_default().connect("network-changed", lambda *_: self.draw_bar())
        self.tick()

    def layer(self, level, edges, zone):
        w = Gtk.ApplicationWindow(application=self)
        Layer.init_for_window(w)
        Layer.set_layer(w, level)
        for e in edges:
            Layer.set_anchor(w, e, True)
        if zone > 0:
            w.set_default_size(-1, zone)
            w.set_size_request(-1, zone)
        Layer.set_exclusive_zone(w, zone)
        return w

    def page(self):
        """A surface for one page of the home screen."""
        edge = Layer.Edge
        return self.layer(Layer.Layer.BOTTOM, (edge.TOP, edge.BOTTOM, edge.LEFT, edge.RIGHT), -1)

    def other_apps(self):
        """Everything else that is installed."""
        ours = {a.desktop + ".desktop" for a in OURS}
        return [App(i.get_id(), i.get_display_name(), i.get_icon(), i.get_id()[:-8]) for i in sorted(Gio.AppInfo.get_all(), key=lambda i: i.get_display_name().casefold())
                if i.should_show() and i.get_id() not in ours and i.get_id()[:-8] not in HIDDEN]

    def apps_changed(self, *_):
        """Something was installed or removed. It says so many times in a row, so wait until it is quiet."""
        self.change = n = getattr(self, "change", 0) + 1

        def look():
            if n != self.change:
                return False
            before = {a.key for a in self.apps}
            self.apps = OURS + self.other_apps()
            now = {a.key for a in self.apps}
            if now != before:
                fresh = [["app", k] for k in now - before if not any(["app", k] == i for p in self.home.pages for i in p)]
                self.home.pages[-1].extend(fresh)
                self.home.save()
                self.home.build()
                self.draw_dock()
            return False
        GLib.timeout_add(1500, look)

    def build(self):
        self.laid_out = self.shape()
        self.build_bar()
        self.home.build()
        self.draw_dock()
        pill = box(cls="pill", center=True, middle=True)
        self.nav.set_child(box(Gtk.CenterBox(center_widget=pill, hexpand=True), cls="nav"))
        self.unfull_text = label("Exit full screen")
        self.unfull.set_child(button(box(self.look.line("minimize", 18), self.unfull_text, gap=8), lambda: self.sway.do("fullscreen disable"), "btn quiet", tip="Exit full screen"))
        icons = [a.icon for a in self.apps]  # drawn one by one while nothing else happens, or all apps would open late the first time
        GLib.idle_add(lambda: bool(icons) and bool(self.look.app(icons.pop(), 72)))

    def restyle(self):
        self.look.use()
        self.close_sheet()
        self.build()
        self.draw_bar()
        self.refresh()

    def tick(self):
        """Once a second while a song plays on home, otherwise once a minute."""
        self.draw_bar()
        self.watch_battery()
        self.home.tick()
        busy = self.space == "home" and not self.sheet and (self.music.now() or {}).get("playing")
        GLib.timeout_add(1000 if busy else int((60 - time.time() % 60) * 1000) + 30, self.tick)
        return False

    def watch_battery(self):
        level, charging = data.battery() or (100, True)
        if charging:
            self.warned = 100
        elif level <= EMPTY and self.warned <= VERY_LOW:
            subprocess.Popen(os.environ.get("POWER_OFF", "loginctl poweroff"), shell=True)
        else:
            for limit in (VERY_LOW, LOW):
                if level <= limit < self.warned:
                    self.warned = limit
                    self.tell("Battery low", f"{level}% left. Plug the tablet in.", "critical")
                    break

    def cable_changed(self, what):
        self.draw_bar()
        title, text = cable.ABOUT[what]
        level = data.battery()
        self.tell(title, f"{text} Battery at {level[0]}%.".strip() if level and what != "loose" else text, kind="cable")

    def debugging(self, seen):
        """A computer logged in to work on the tablet. Scripts do that many times in a row, so it is only said once."""
        if time.monotonic() - self.debugged > DEBUG_QUIET:
            usb = seen.read_text().startswith("172.16.42.")
            self.tell("Debugging connected", f"A computer logged in to the tablet over {'the USB cable' if usb else 'Wi-Fi'}.", kind="debug")
        self.debugged = time.monotonic()

    def tell(self, title, text="", urgency="normal", kind=""):
        """kind: a new one takes the place of the last one of the same kind."""
        try:
            subprocess.Popen(["notify-send", "-a", "Tablet", "-u", urgency, *(["-h", f"string:x-canonical-private-synchronous:{kind}"] if kind else []), title, text])
        except OSError:
            print(title, text, file=sys.stderr)

    # ---------- windows ----------
    def sway_event(self, e):
        if e.get("change") == "new" and "container" in e:
            self.place(e["container"])
        if not self.queued:
            self.queued = GLib.timeout_add(30, self.refresh)

    def place(self, con):
        """A new window gets its own workspace, unless it is a dialog or was opened with Beside."""
        _, windows = self.sway.state()
        w = next((w for w in windows if w["id"] == con["id"]), None)
        if not w or w["dialog"]:
            return
        others = [o for o in windows if o["ws"] == w["ws"] and o["id"] != w["id"] and not o["dialog"]]
        if self.beside and others:
            self.beside = False
        elif w["ws"] == "home" or others:
            free = next(str(n) for n in range(1, 99) if str(n) not in {o["ws"] for o in windows})
            self.sway.do(f'[con_id={w["id"]}] move container to workspace {free}; workspace {free}')
            if w["floating"]:  # a window with a fixed size, like Riff's login
                self.sway.do(f'[con_id={w["id"]}] move position center')
        self.settle(self.app_of(w))
        self.opened()

    def refresh(self):
        self.queued = 0
        before = self.space
        self.space, every = self.sway.state()
        self.windows = [w for w in every if not w["dialog"]]
        here = [w for w in self.windows if w["ws"] == self.space]
        if self.space != "home" and not any(w["ws"] == self.space for w in every):
            self.sway.do("workspace home")  # its last window closed
            return False
        front = [self.app_of(w).key for w in here]
        for w in here:
            self.used[w["id"]] = time.time()
        if front and self.recent[:len(front)] != front:
            self.recent = (front + [k for k in self.recent if k not in front])[:12]
            RECENT.parent.mkdir(parents=True, exist_ok=True)
            RECENT.write_text(json.dumps(self.recent))
        if self.space != before and here:
            self.shoot_later()
        was, self.quiet = self.quiet, bool(NOT_TYPING & set(front))
        if self.quiet and not was and self.typing:
            self.keyboard()
        self.let_keys()
        full = any(w["full"] for w in here)
        if full and not self.unfull.get_visible():
            self.shrink_unfull(False)
            GLib.timeout_add_seconds(3, self.shrink_unfull, True)
        self.unfull.set_visible(full)
        self.bar.set_visible(not full)
        ids = {w["id"] for w in self.windows}
        for old in (self.used, self.shots, self.closing):
            for i in set(old) - ids:
                del old[i]
        if ids != self.known or (self.space == "home" and before != "home"):
            self.known = ids
            self.home.update()
        self.draw_dock()
        self.dress()
        self.overview.update()
        return False

    def dress(self):
        """What the bars look like, and where Back works, depends on what is below them."""
        home = self.space == "home" or self.leaving
        clear_ = home or self.sheet_kind not in (None, "quick")
        for w in (self.bar, self.nav):
            (w.get_child().add_css_class if clear_ else w.get_child().remove_css_class)("clear")
        self.b_keys.set_visible(not home and not self.sheet)
        self.dock.set_visible(self.space == "home" and not self.leaving and (self.sheet_kind != "switcher" or self.dock.get_visible()))  # else it would come up over the cards
        for w, _ in self.sides:
            w.set_visible(self.space != "home" or bool(self.sheet) or self.home.editing)

    # ---------- pictures of the open apps ----------
    def shoot_later(self):
        self.shooting += 1
        for wait in (2, 12):
            GLib.timeout_add_seconds(wait, self.shoot, self.shooting, self.space)

    def shoot(self, run, space):
        if run == self.shooting and space == self.space:
            self.grab()
        return False

    def grab(self, then=lambda: None):
        """Takes a picture of the app in front, for its card."""
        here, space = [w for w in self.windows if w["ws"] == self.space], self.space
        if self.sheet or self.leaving or not here:
            return then()
        w, h = self.shape()
        full = any(x["full"] for x in here)
        area = f"0,{0 if full else BAR} {w}x{h if full else h - BAR - NAV}"

        def done(p, result):
            try:
                ok, raw, _ = p.communicate_finish(result)
                if ok and p.get_successful() and not self.sheet and not self.leaving and space == self.space:  # else something came over it
                    shot = picture(raw.get_data())
                    for x in here:
                        self.shots[x["id"]] = shot
            except (GLib.Error, ValueError):
                pass  # then its card shows the last picture, or the icon
            then()
        try:  # grim could make it smaller itself, but takes five times as long for that
            Gio.Subprocess.new(["grim", "-t", "ppm", "-g", area, "-"], Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE).communicate_async(None, None, done)
        except GLib.Error:
            then()

    def shrink_unfull(self, small):
        """After a moment only a faint corner button is left, so it does not cover the picture."""
        self.unfull_text.set_visible(not small)
        self.unfull.set_opacity(.3 if small else 1)
        self.unfull.set_default_size(-1, -1)
        return False

    def app_of(self, w):
        name = w["app"].lower()
        return next((a for a in self.apps if name and (a.window == name or name.endswith("." + a.window))), None) or App(w["app"], w["title"] or w["app"], None, w["app"])

    def open(self, app, *files, beside=False):
        """Go to the app if it's open, else start it."""
        self.close_sheet()
        self.home_landed()
        have = next((w for w in self.windows if self.app_of(w).key == app.key), None)
        if have and beside and have["ws"] != self.space:
            return self.sway.do(f'[con_id={have["id"]}] move container to workspace {self.space}; [con_id={have["id"]}] focus')
        if have:
            self.reveal(have)
            if not files:
                return
        info = GioUnix.DesktopAppInfo.new(app.desktop + ".desktop")
        if not info:
            return self.say(app, f"{app.name} isn't installed.")
        self.beside = beside
        if not have or app.key == "browser":  # browse.py restarts the browser to add a page
            self.say(app, f"Opening {app.name}\u2026", OPEN_TIMEOUT)
            self.let_keys()
        try:
            info.launch_uris(list(files), None)
        except GLib.Error as err:
            self.say(app, f"{app.name} didn't start: {err.message}")

    def say(self, app, text, timeout=0):
        page = box(self.look.app(app.icon, 116), label(text), vertical=True, gap=24, cls="opening")
        page.set_valign(Gtk.Align.CENTER)
        self.show(page, "opening", "sheet")
        if timeout:
            page = self.sheet
            GLib.timeout_add_seconds(timeout, lambda: self.sheet is page and self.say(app, f"{app.name} is taking too long. Go Home and try again.") and False)

    def opened(self):
        if self.sheet_kind == "opening":
            self.sheet.away = -self.room()  # on in the same direction, off the app
            self.close_sheet()

    def close(self, w):
        """Asks the app to close. If it's still there on a later tap it may be frozen, so offer to force it."""
        if time.time() - self.closing.get(w["id"], time.time()) > 2:
            return self.force(w)
        self.closing.setdefault(w["id"], time.time())
        self.sway.do(f'[con_id={w["id"]}] kill')

    def force(self, w):
        name = self.app_of(w).name
        def kill():
            self.close_sheet()
            try:
                os.kill(w["pid"], signal.SIGKILL)
            except ProcessLookupError:
                pass  # it closed after all
        ask = box(label(f"{name} isn't closing", "big"), label("Force it to close? Anything not saved in it is lost.", "muted"),
                  box(button("Wait", self.close_sheet, "btn quiet"), button("Force close", kill, "btn"), gap=12, center=True), vertical=True, gap=18)
        ask.set_valign(Gtk.Align.CENTER)
        self.show(ask, "force", "dim")

    def room(self):
        """How far down a surface is out of the way. Two rows stay: sway lets nothing draw that it can't see."""
        return self.shape()[1] - 2

    # ---------- home ----------
    def go_home(self):
        """Home slides up over the app."""
        if self.sheet_kind == "switcher":
            return self.overview.go_home()
        self.close_sheet()
        if self.space == "home" and not self.leaving:
            return
        self.lift_home()
        self.home.slide.to(0, self.home_landed)

    def lift_home(self):
        if not self.leaving:
            self.leaving = True
            self.sway.do("fullscreen disable")
            self.home.slide.friend = None
            self.home.slide.put(self.room())
            Layer.set_layer(self.home.window, Layer.Layer.TOP)

    def home_landed(self):
        """Now it can take its normal place, below the apps."""
        if self.leaving:
            self.leaving = False
            self.sway.do("workspace home")
            self.home.slide.put(0)
            Layer.set_layer(self.home.window, Layer.Layer.BOTTOM)

    def home_dropped(self):
        """The finger let go too early: back to the app."""
        self.leaving = False
        Layer.set_layer(self.home.window, Layer.Layer.BOTTOM)
        self.home.slide.put(0)
        self.dress()

    def reveal(self, w):
        """From home to an app that is already open: home slides down, off the app."""
        if self.space != "home":
            return self.focus(w)
        self.home.slide.friend = None
        Layer.set_layer(self.home.window, Layer.Layer.TOP)
        self.leaving = True
        self.dock.set_visible(False)
        self.focus(w)
        self.home.slide.to(self.room(), self.home_dropped, CLOSE)

    def focus(self, w):
        """To this app, without the keyboard: many ask for it whenever they come to the front."""
        self.settle(self.app_of(w))
        self.let_keys()
        self.sway.do(f'[con_id={w["id"]}] focus')

    # ---------- gestures ----------
    def go_back(self):
        """In from the side: closes what is on top, or goes a step back in the app."""
        if self.typing:
            return self.keyboard()
        if self.sheet:
            return self.close_sheet()
        if self.home.editing:
            return self.home.edit(False)
        if any(w["full"] for w in self.windows if w["ws"] == self.space):
            return self.sway.do("fullscreen disable")
        if self.space != "home":
            subprocess.Popen(["wtype", "-M", "alt", "-k", "Left", "-m", "alt"])

    def side(self, edge, way):
        """A strip along one side where a Back swipe starts, and the arrow that comes in with the finger."""
        strip = self.layer(Layer.Layer.OVERLAY, (Layer.Edge.TOP, Layer.Edge.BOTTOM, edge), -1)
        strip.set_default_size(EDGE, -1)
        inside = box(cls="strip")  # a surface without anything on it is never shown, and gets no touches
        inside.set_size_request(EDGE, 60)
        strip.set_child(inside)
        for e, far in ((Layer.Edge.TOP, BAR), (Layer.Edge.BOTTOM, NAV + 40)):
            Layer.set_margin(strip, e, far)
        arrow = self.layer(Layer.Layer.OVERLAY, (Layer.Edge.TOP, edge), -1)
        arrow.connect("realize", lambda w: w.get_surface().set_input_region(cairo.Region()))
        Layer.set_margin(arrow, edge, -60)
        far = [0]

        def begin(g, _x, y):
            arrow.set_child(box(self.look.line("chevron-left", 24), cls="hint", center=True, middle=True))
            arrow.get_child().get_first_child().set_hexpand(True)
            Layer.set_margin(arrow, Layer.Edge.TOP, max(0, int(y) + BAR - 23))
            arrow.present()

        def moved(_g, x, _y):
            far[0] = x * way
            Layer.set_margin(arrow, edge, round(min(18, far[0] * .7 - 50)))

        def ended(*_):
            Layer.set_margin(arrow, edge, -60)
            if far[0] > 50:
                GLib.idle_add(lambda: self.go_back() and False)
            far[0] = 0
        g = Gtk.GestureDrag()
        g.connect("drag-begin", begin)
        g.connect("drag-update", moved)
        g.connect("drag-end", ended)
        strip.add_controller(g)
        return strip, arrow

    def pull_nav(self):
        """The bottom edge. Up from an app: it shrinks into its card. Sideways: the app beside it comes along.
        Up from home: all apps, or the open ones if the finger stops on the way."""
        hand, cards = {}, self.overview

        def ready(run):
            """The picture of the app is there, or it took too long."""
            if run is hand.get("run") and not hand.get("ready"):
                hand["ready"] = True
                if hand.get("cards"):
                    start()

        def start():
            if not cards.window and not self.sheet:
                if self.typing:
                    self.keys(False)
                cards.begin(0, -1 if self.space == "home" else None)
            if hand.get("cards") and cards.window:
                hand["s"], hand["z"] = cards.s, cards.z
                follow()
                if "end" in hand:
                    let_go()

        def follow():
            x, y = hand["x"], hand["y"]
            if cards.see_through:
                return cards.follow(0, max(-1, hand["s"] + x / cards.step_x()))
            z = max(0, hand["z"] - y / cards.travel())
            if hand["way"] == "side" and hand["z"] < 1:
                z = max(min(z, .3), min(.08, abs(x) / 900))
            cards.follow(1 + (z - 1) * .35 if z > 1 else z, hand["s"] + x / cards.step_x())

        def paused(run):
            if hand.get("stops") is not run or "end" in hand:
                return False
            hand["held"] = True
            if hand.get("pair") and self.space == "home" and self.sheet_kind == "drawer" and hand["y"] < -self.room() * .1:
                hand["pair"] = None
                sheet, self.sheet, self.sheet_kind = self.sheet, None, None
                sheet.slide.to(sheet.away, sheet.destroy, CLOSE)
                cards.begin(1, AWAY)
                cards.settle()
            return False

        def begin(*_):
            hand.clear()
            hand["run"] = run = object()
            if self.space != "home" and not self.sheet:
                self.grab(lambda: ready(run))
                GLib.timeout_add(260, lambda: ready(run) and False)
            else:
                hand["ready"] = True

        def moved(g, x, y):
            if "way" not in hand:
                if max(abs(x), abs(y)) <= 12:
                    return
                hand["way"] = "side" if abs(x) > abs(y) else "up"
                free = not self.sheet or self.sheet_kind == "switcher"
                if free and self.sheet_kind == "switcher" and cards.window:
                    cards.hold()
                hand["cards"] = free and (hand["way"] == "side" or self.space != "home" or self.sheet_kind == "switcher") and bool(self.windows)
                if not hand["cards"] and hand["way"] == "up":
                    hand["pair"] = self.pull_home()
                hand["marks"], hand["x"], hand["y"] = [], x, y
                if hand["cards"] and hand.get("ready"):
                    start()
            hand["marks"] = hand["marks"][-6:] + [(g.get_current_event_time() / 1000, x, y)]
            if abs(y - hand.get("still", 0)) + abs(x - hand.get("stillx", 0)) > 8:
                hand["still"], hand["stillx"], hand["stops"], hand["held"] = y, x, object(), False
                GLib.timeout_add(230, paused, hand["stops"])
            hand["x"], hand["y"] = x, y
            if "s" in hand and cards.window:
                follow()
            elif hand.get("pair"):
                hand["pair"][0](y)

        def ended(g, *_):
            if "way" not in hand:
                return hand.clear()
            hand["end"] = speed(hand["marks"], g.get_current_event_time() / 1000)
            if hand.get("pair"):
                hand["pair"][1](hand["y"] < -40 and hand["end"][1] < 200)
            elif hand.get("cards"):
                if "s" in hand and cards.window:
                    return let_go()
                if not hand.get("ready"):
                    return  # a quick flick: it goes on as soon as the picture is there
            hand.clear()

        def let_go():
            """What the finger meant."""
            now = dict(hand)
            hand.clear()
            (vx, vy), x, y = now["end"], now["x"], now["y"]
            last = len(cards.cards) - 1
            if now["way"] == "side":
                far = 1 if x > cards.step_x() * .2 or vx > 400 and x > 30 else -1 if x < -cards.step_x() * .2 or vx < -400 and x < -30 else 0
                if now["z"] >= 1:
                    cards.s += vx * .16 / cards.step_x()
                    return cards.settle()
                at = min(last, round(now["s"]) + far)
                return cards.enter(cards.cards[at]) if 0 <= at else cards.back()
            if vy > 300:
                return cards.settle() if now["z"] >= 1 else cards.back()
            if now["z"] >= 1:
                return cards.go_home() if y < -50 else cards.settle()
            if vy < -FLICK and not now.get("held"):
                return cards.go_home()
            cards.settle() if cards.z > (.12 if now.get("held") else .3) else cards.back()
        g = Gtk.GestureDrag(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        g.connect("drag-begin", begin)
        g.connect("drag-update", moved)
        g.connect("drag-end", ended)
        self.nav.add_controller(g)

    def pull(self, widget, way, begin, touched=lambda: None):
        """A slide that follows the finger, down (way 1) or up (way -1). begin gives (follow, end), or nothing."""
        hand = {}

        def moved(g, x, y):
            if "end" not in hand and "no" not in hand and y * way > 12 and abs(y) > 1.5 * abs(x):
                g.set_state(Gtk.EventSequenceState.CLAIMED)  # so the button under the finger isn't pressed too
                pair = begin()
                hand.update(dict(zip(("follow", "end"), pair)) if pair else {"no": True})
            if "end" in hand:
                hand["turned"] = (y - hand.get("y", y)) * way < -2  # moving back at the end means never mind
                hand["y"] = y
                hand["follow"](y)

        def ended(_g, *_):
            if "end" in hand:
                hand["end"](hand["y"] * way > 50 and not hand["turned"])
            hand.clear()
        g = Gtk.GestureDrag(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        g.connect("drag-begin", lambda *_: (hand.clear(), touched()))
        g.connect("drag-update", moved)
        g.connect("drag-end", ended)
        g.connect("cancel", ended)
        widget.add_controller(g)

    def pull_quick(self):
        if self.sheet_kind != "quick":
            self._quick()
        return self.pull_sheet()

    def pull_sheet(self):
        """The sheet that is just appearing follows the finger, from outside the screen to its place."""
        sheet, out = self.sheet, self.sheet.away
        inside = lambda y: min(0, out + y) if out < 0 else max(0, out + y)
        return lambda y: sheet.slide.put(inside(y)), lambda ok: self.sheet is sheet and (sheet.slide.to(0) if ok else self.close_sheet())

    def pull_drawer(self):
        self.drawer()
        return self.pull_sheet()

    def pull_home(self):
        if self.sheet:
            sheet = self.sheet

            def end(ok):
                if self.sheet is sheet:
                    sheet.away = -self.room()  # it leaves the way the finger went
                    self.go_home() if ok else sheet.slide.to(0)
            return lambda y: sheet.slide.put(min(0, y)), end
        if self.space == "home":
            return self.pull_drawer()
        return None

    # ---------- bar and dock ----------
    def build_bar(self):
        self.clock, self.status = label(""), box(gap=12)
        bar = Gtk.CenterBox(css_classes=["bar"])
        bar.set_start_widget(button(self.clock, self.quick, tip="Quick settings"))
        self.b_keys = button(self.look.line("keyboard", 20), self.keyboard, tip="Show or hide the keyboard")
        bar.set_end_widget(box(self.b_keys, button(self.status, self.quick, tip="Quick settings")))
        self.bar.set_child(bar)
        self.pull(bar, 1, self.pull_quick, self.ask)

    def draw_bar(self):
        now = time.localtime()
        self.clock.set_text(time.strftime("%H:%M   %a %b ", now) + str(now.tm_mday))
        clear(self.status)
        self.status.append(self.look.line("wifi" if data.online() else "wifi-off", 18))
        power = data.battery()
        if power:
            self.status.append(self.look.battery(*power, power[0] <= LOW))

    def draw_dock(self):
        """Only the apps used last, the latest first. A dot means it is open."""
        if self.home.editing:
            tools = box(button(box(self.look.line("plus", 20, "onaccent"), label("Add"), gap=8), self.picker, "btn"), button("New page", self.home.new_page, "btn quiet"),
                        button("Done", lambda: self.home.edit(False), "btn quiet"), gap=10, cls="dock")
            return self.dock.set_child(box(self.dot_row(), tools, vertical=True, gap=12))
        by_key, open_ = {a.key: a for a in self.apps}, {self.app_of(w).key for w in self.windows}
        row = box(gap=12, cls="dock", center=True)
        for k in [k for k in self.recent if k in by_key][:IN_DOCK]:
            a, mark = by_key[k], box(cls="mark open" if k in open_ else "mark", center=True)
            row.append(button(box(self.look.app(a.icon, 60), mark, vertical=True, gap=4), lambda a=a: self.open(a), tip=a.name))
        self.pull(row, -1, self.pull_home)
        self.dock.set_child(box(self.dot_row(), row, vertical=True, gap=12))

    def dot_row(self):
        self.dot_box = box(gap=7, cls="dots", center=True)
        self.dots()
        return self.dot_box

    def dots(self):
        """Which page of home this is."""
        if hasattr(self, "dot_box"):
            clear(self.dot_box)
            for n in range(len(self.home.sheets) if len(self.home.sheets) > 1 else 0):
                self.dot_box.append(box(cls="on" if n == self.home.at else ""))

    def editing(self, _on):
        GLib.idle_add(lambda: (self.draw_dock(), self.dress()) and False)

    # ---------- pages that cover the app: search, all apps, open apps, quick settings ----------
    def show(self, child, kind, cls="", keys=False, away=None):
        """Slides a page in from away, below the screen if not given. A page that replaces another just takes its place."""
        if self.sheet_kind == "switcher":
            self.overview.finish(150)
        old, edge = self.sheet, Layer.Edge
        w = self.layer(Layer.Layer.TOP, (edge.TOP, edge.BOTTOM, edge.LEFT, edge.RIGHT), -1)
        Layer.set_keyboard_mode(w, Layer.KeyboardMode.EXCLUSIVE if keys else Layer.KeyboardMode.NONE)
        child.set_hexpand(True)
        frame = box(child, cls=cls + " under" if cls else "")
        w.set_child(frame)
        esc = Gtk.EventControllerKey()
        esc.connect("key-pressed", lambda _c, key, *_: key == Gdk.KEY_Escape and (self.close_sheet() or True))
        w.add_controller(esc)
        self.sheet, self.sheet_kind = w, kind
        w.slide, w.away, w.frame = Slide(w), away or self.room(), frame
        if not old:
            w.slide.put(w.away)
        w.present()
        if old:
            GLib.timeout_add(150, lambda: old.destroy())  # once the new one is drawn
        else:
            w.slide.to(0)
        self.dress()

    def close_sheet(self):
        if self.sheet_kind == "switcher":
            self.overview.back()
        elif self.sheet:
            if self.sheet_kind in ("drawer", "search", "town", "wifi", "hotspot") and self.typing:
                self.keys(False)
            if self.sheet_kind == "opening" and not self.queued:
                self.queued = GLib.timeout_add(30, self.refresh)
            sheet, self.sheet, self.sheet_kind = self.sheet, None, None
            sheet.get_surface().set_input_region(cairo.Region())  # what's below can be touched right away
            sheet.slide.to(sheet.away, sheet.destroy, CLOSE)
            self.dress()

    def toggle(self, kind, show, *args):
        if self.sheet_kind == kind:
            return self.close_sheet()
        show(*args)
        self.sheet_kind = kind

    def search(self):
        self.toggle("search", self.drawer, True)

    def above_keys(self):
        """While the keyboard is up, the page ends above it."""
        if self.sheet and self.sheet_kind not in ("quick", "opening"):  # an app that opens has no page to move
            Layer.set_exclusive_zone(self.sheet, 0 if self.typing else -1)
            self.sheet.slide.top = -BAR if self.typing else 0
            self.sheet.slide.put(0)

    def grid(self, tiles):
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=4, max_children_per_line=8, row_spacing=6, column_spacing=6, valign=Gtk.Align.START)
        for w, name in tiles:
            w.set_focusable(False)
            tile = Gtk.FlowBoxChild(child=w, focusable=False)
            tile.name = name.casefold()
            flow.append(tile)
        return flow

    def drawer(self, typing=False, beside=False):
        """All apps, with search. Hold one to put it on home."""
        def tile(a):
            b = button(box(self.look.app(a.icon, 72), label(a.name, cut=True, left=False), vertical=True, gap=9, middle=True), lambda: self.open(a, beside=beside), "tile", tip=a.name)
            hold = Gtk.GestureLongPress(propagation_phase=Gtk.PropagationPhase.CAPTURE)

            def held(g, *_):
                g.set_state(Gtk.EventSequenceState.CLAIMED)
                if self.home.add("app", a.key):
                    self.tell(f"{a.name} is on Home now")
            hold.connect("pressed", held)
            b.add_controller(hold)
            return b
        shown = sorted(self.apps, key=lambda a: a.name.casefold())
        flow = self.grid([(tile(a), a.name) for a in shown])
        find = Gtk.SearchEntry(placeholder_text="Open beside this app" if beside else "Search apps or the web", css_classes=["find"])
        web = button("", lambda: self.search_web(find.get_text()), "btn quiet")
        web.set_visible(False)
        flow.set_filter_func(lambda c: find.get_text().strip().casefold() in c.name)

        def typed(_):
            flow.invalidate_filter()
            text = find.get_text().strip()
            if text:
                find.get_delegate().grab_focus_without_selecting()
            web.set_label(f"Search the web for \u201c{text}\u201d")
            web.set_visible(bool(text) and not beside)

        def go(_):
            text = find.get_text().strip().casefold()
            best = sorted((a for a in shown if text in a.name.casefold()), key=lambda a: not a.name.casefold().startswith(text))
            if best and text:
                self.open(best[0], beside=beside)
            elif text and not beside:
                self.search_web(text)
        find.connect("search-changed", typed)
        find.connect("activate", go)
        find.set_search_delay(0)
        scroll = Gtk.ScrolledWindow(child=flow, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        page = box(find, web, scroll, vertical=True, gap=16)
        self.show(page, "drawer", "sheet", keys=True)
        find.set_key_capture_widget(self.sheet)  # typing starts a search without tapping the box first
        if typing:  # the keyboard only comes by itself the first time
            find.grab_focus()
            self.keys(True)
        else:  # GTK would focus the search box, and the keyboard would come up
            page.set_focusable(True)
            page.grab_focus()
            self.launched = time.time() - 2
            tap = Gtk.GestureClick(propagation_phase=Gtk.PropagationPhase.CAPTURE)
            tap.connect("pressed", lambda *_: self.keys(True))
            find.add_controller(tap)
            self.pull_down(page, scroll)

    def pull_down(self, page, scroll):
        """Down from the top of the list closes the sheet, as on a phone."""
        sheet = self.sheet
        begin = lambda: (lambda y: sheet.slide.put(max(0, y)), lambda ok: self.sheet is sheet and (self.close_sheet() if ok else sheet.slide.to(0))) if scroll.get_vadjustment().get_value() < 2 else None
        self.pull(page, 1, begin)

    def picker(self):
        """What can be put on home."""
        have = [i for p in self.home.pages for i in p]
        pick = lambda kind, key: lambda: (self.close_sheet(), self.home.add(kind, key))
        icons = dict(clock="clock", calendar="calendar", weather="cloud-sun", search="search", browser="globe", music="music", manga="book-open", sketch="brush", memory="memory-stick", battery="battery-full")
        widgets = [(button(box(self.look.line(icons[k], 26, "accent"), box(label(name, "b", cut=True), label(f"{w} by {h} squares", "muted small", cut=True), vertical=True, middle=True), gap=14), pick("widget", k), "qs", tip=name), name) for k, (name, w, h) in WIDGETS.items() if ["widget", k] not in have]
        rows = self.grid(widgets)
        rows.set_max_children_per_line(4), rows.set_min_children_per_line(2)
        apps = self.grid([(button(box(self.look.app(a.icon, 60), label(a.name, cut=True, left=False), vertical=True, gap=8, middle=True), pick("app", a.key), "tile", tip=a.name), a.name) for a in sorted(self.apps, key=lambda a: a.name.casefold()) if ["app", a.key] not in have])
        inside = box(*([label("Widgets", "big"), rows] if widgets else []), *([label("Apps", "big"), apps] if apps.get_first_child() else []), vertical=True, gap=14)
        for l in (l for l in inside if isinstance(l, Gtk.Label)):
            l.set_xalign(0)
        self.show(Gtk.ScrolledWindow(child=inside, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER), "picker", "sheet")

    def choose_town(self):
        """For the weather."""
        import threading
        find = Gtk.SearchEntry(placeholder_text="Your town", css_classes=["find"])
        hits, note = box(vertical=True, gap=10), label("Only this town's position is sent, to open-meteo.com.", "muted")

        def pick(town):
            weather.choose(town)
            self.close_sheet()
            self.home.draw_weather()
            weather.refresh(lambda: GLib.idle_add(self.home.draw_weather))

        def show(found):
            clear(hits)
            for name, town in found or []:
                hits.append(button(box(self.look.line("map-pin", 20, "accent"), label(name, cut=True, grow=True), gap=14), lambda town=town: pick(town), "qs", tip=name))
            note.set_text("" if found else "Nothing found." if found == [] else "No answer. Is the tablet online?")
            return False

        def go(_):
            words = find.get_text().strip()

            def work():
                try:
                    GLib.idle_add(show, weather.find(words))
                except (OSError, ValueError, KeyError):
                    GLib.idle_add(show, None)
            if len(words) > 1:
                threading.Thread(target=work, daemon=True).start()
        find.set_search_delay(600)
        find.connect("search-changed", go)
        self.show(box(label("Weather", "big"), find, note, hits, vertical=True, gap=16), "town", "sheet", keys=True)
        find.grab_focus()
        self.keys(True)

    def search_web(self, text):
        self.browse(text if "." in text and " " not in text else "https://duckduckgo.com/?q=" + GLib.uri_escape_string(text, None, True))

    def browse(self, address):
        self.open(OURS[0], address if "://" in address else "https://" + address)

    def quick(self):
        self.toggle("quick", self._quick)

    def ask(self):
        """What quick settings shows, asked all at once and as soon as a finger is on the bar. One by one it kept the finger waiting."""
        self.answers = time.time(), [self.askers.submit(*q) for q in ((data.wifi_on,), (data.bluetooth_on,), (data.connection, WIFI), (data.connection, SHARE), (data.volume,), (data.brightness,))]

    def _quick(self):
        if time.time() - self.answers[0] > 1:  # not from the touch that opens it now
            self.ask()
        wifi, blue, network, shared, *levels = [a.result() for a in self.answers[1]]
        self.answers = 0, []
        item = lambda icon, text, act, on=False: button(box(self.look.line(icon, 22, "onaccent" if on else "bright"), label(text, cut=True), gap=14), act, "qs on" if on else "qs", tip=text)
        by_key = {a.key: a for a in OURS}

        def radio(icon, text, now, turn, more):
            """The round part switches it, the rest opens its page."""
            color = "onaccent" if now else "bright"
            to = button(box(label(text, cut=True, grow=True), self.look.line("chevron-right", 18, color), gap=4), more, "to", tip=f"{text}: choose")
            to.set_hexpand(True)
            return box(button(self.look.line(icon, 22, color), turn, "sw", tip=f"{text}: on or off"), to, cls="qs duo on" if now else "qs duo")
        grid = Gtk.Grid(row_spacing=10, column_spacing=10, column_homogeneous=True)
        items = [item("clock", "Idle clock", self.idle), item("palette", "Themes", lambda: self.open(by_key["themes"])),
                 item("moon", "Night light", self.night_light, bool(self.night)), item("camera", "Screenshot", self.screenshot), item("settings", "Settings", lambda: self.open(by_key["settings"]))]
        if not os.environ.get("PREVIEW"):  # these would change the PC
            shared = shared is not None
            items = [radio("wifi" if wifi else "wifi-off", wifi and network or "Wi-Fi", wifi, lambda: self.switch(f"nmcli radio wifi {'off' if wifi else 'on'}"), self.radios.wifi),
                     radio("bluetooth", "Bluetooth", blue, lambda: self.switch(f"bluetoothctl power {'off' if blue else 'on'}"), self.radios.bluetooth),
                     radio("radio-tower", "Hotspot", shared, self.radios.hotspot, self.radios.hotspot), item("rotate-cw", "Auto-rotate", self.auto_turn, self.turns_itself()), *items,
                     item("smartphone", "Turn", self.turn), item("timer", self.screen_off_text(), self.screen_off), item("lock", "Lock" if self.has_pin() else "Set a PIN", self.lock)]
        items.append(item("power", "Turn off", self.power))
        for i, w in enumerate(items):
            grid.attach(w, i % 3, i // 3, 1, 1)
        used, total, _ = data.memory([])
        page = box(label(time.strftime("%A, %B ") + str(time.localtime().tm_mday), "big"), *self.playing(), *self.sliders(*levels), grid, label(f"Memory: {used / 1024:.1f} of {total / 1024:.1f} GB used", "muted"), label("Cable: " + ("none" if self.cable.now is None else cable.ABOUT[self.cable.now][0]), "muted"), *([button("Change or remove the PIN", lambda: self.run_lock("lock.py", "set"), "btn quiet")] if self.has_pin() else []), vertical=True, gap=16)
        self.panel(page)
        sheet = self.sheet
        self.pull(sheet, -1, lambda: (lambda y: sheet.slide.put(min(0, y)), lambda ok: self.sheet is sheet and (self.close_sheet() if ok else sheet.slide.to(0))))

    def panel(self, page, kind="quick", keys=False):
        """Shows a page in the corner below the status bar. A tap beside it closes it."""
        page.set_css_classes(["panel"])
        wide = min(PANEL, self.shape()[0] - 20)
        page.set_size_request(wide, -1)
        page.set_valign(Gtk.Align.START), page.set_halign(Gtk.Align.END)
        page.set_margin_top(BAR + 6), page.set_margin_end(10)
        self.show(page, kind, keys=keys, away=-page.measure(Gtk.Orientation.VERTICAL, wide)[1])
        away = Gtk.GestureClick()
        away.connect("released", lambda _g, _n, x, y: self.sheet and (x < self.sheet.get_width() - wide - 10 or y > page.get_height() + BAR + 6) and self.close_sheet())
        self.sheet.add_controller(away)

    def switch(self, command):
        """Turns a radio on or off, then draws quick settings again with the new state."""
        try:
            Gio.Subprocess.new(command.split(), Gio.SubprocessFlags.STDOUT_SILENCE).wait_async(None, lambda *_: self.sheet_kind == "quick" and self._quick())
        except GLib.Error as err:
            self.tell("That didn't work", err.message)

    def night_light(self):
        """A warm layer over everything. Touches go through it."""
        self.close_sheet()
        if self.night:
            self.night.destroy()
            self.night = None
            return
        edge = Layer.Edge
        self.night = self.layer(Layer.Layer.OVERLAY, (edge.TOP, edge.BOTTOM, edge.LEFT, edge.RIGHT), -1)
        self.night.set_child(box(cls="night", grow=True))
        self.night.connect("realize", lambda w: w.get_surface().set_input_region(cairo.Region()))
        self.night.present()

    @staticmethod
    def minutes():
        try:
            return int(SCREEN_OFF_FILE.read_text())
        except (OSError, ValueError):
            return 10

    def screen_off_text(self):
        return f"Off in {self.minutes()} min" if self.minutes() else "Never off"

    def screen_off(self):
        """The next choice for how long until the screen turns off."""
        now = self.minutes()
        SCREEN_OFF_FILE.write_text(str(SCREEN_OFF[(SCREEN_OFF.index(now) + 1) % len(SCREEN_OFF)] if now in SCREEN_OFF else 10))
        subprocess.Popen(["pkill", "-x", "swayidle"])  # session.sh starts it again with the new time
        self._quick()

    @staticmethod
    def has_pin():
        return (Path(GLib.get_user_config_dir()) / "tablet-pin").exists()

    def lock(self):
        self.run_lock("lock.sh") if self.has_pin() else self.run_lock("lock.py", "set")

    def run_lock(self, *command):
        self.close_sheet()
        subprocess.Popen([os.environ["SHELL_DIR"] + "/" + command[0], *command[1:]])

    def screenshot(self):
        self.close_sheet()
        folder = Path.home() / "Pictures/Screenshots"
        folder.mkdir(parents=True, exist_ok=True)
        name = folder / time.strftime("%Y-%m-%d %H.%M.%S.png")

        def take():
            try:
                Gio.Subprocess.new(["grim", str(name)], Gio.SubprocessFlags.NONE).wait_async(None, lambda p, _r: self.tell("Screenshot saved", "Pictures > Screenshots") if p.get_successful() else self.tell("The screenshot failed"))
            except GLib.Error as err:
                self.tell("The screenshot failed", err.message)
        GLib.timeout_add(400, lambda: take() and False)  # let quick settings disappear first

    def music_changed(self):
        if not hasattr(self, "sway"):
            return  # still starting
        self.home.draw_music()
        awake = self.music.browser_plays()
        if awake != self.awake:  # a video you watch is not covered by the clock; other apps only when full screen
            self.awake = awake
            self.sway.do(f'[app_id="org.kde.angelfish"] inhibit_idle {"visible" if awake else "fullscreen"}')

    def playing(self):
        """The song and its buttons, if there is one."""
        song = self.music.now()
        if not song:
            return []

        def press(method):
            self.music.do(method)
            GLib.timeout_add(500, lambda: self.sheet_kind == "quick" and self._quick() and False)
        key = lambda icon, text, method: button(self.look.line(icon, 24), lambda: press(method), "pl", tip=text)
        return [box(box(label(song["title"], "b", cut=True), label(song["artist"], "muted", cut=True), vertical=True, gap=2, grow=True), key("skip-back", "Previous", "Previous"),
                    key("pause" if song["playing"] else "play", "Play or pause", "PlayPause"), key("skip-forward", "Next", "Next"), gap=8)]

    def sliders(self, volume, brightness):
        """Volume and brightness, for whichever of the two this device has."""
        rows = []
        for name, value, change in (("Volume", volume, "pactl set-sink-volume @DEFAULT_SINK@ {}%"), ("Brightness", brightness, "brightnessctl -q -c backlight set {}%")):
            if value is None:
                continue
            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0 if name == "Volume" else 5, 100, 1)  # never fully dark
            scale.set_value(value)
            scale.set_hexpand(True)
            scale.update_property([Gtk.AccessibleProperty.LABEL], [name])
            scale.connect("value-changed", lambda s, change=change: subprocess.Popen(change.format(int(s.get_value())).split()))
            text = label(name)
            text.set_size_request(110, -1)
            text.set_xalign(0)
            rows.append(box(text, scale, gap=12))
        return rows

    @staticmethod
    def turns_itself():
        return not ROTATION.exists() or ROTATION.read_text().strip() != "off"

    def auto_turn(self):
        """rotate.sh reads this file."""
        ROTATION.write_text("off\n" if self.turns_itself() else "on\n")
        self._quick()

    def turn(self):
        """A quarter turn by hand, which also stops the tablet from turning by itself."""
        ROTATION.write_text("off\n")
        now = self.sway.turned()
        line = f"output * transform {(now + 90) % 360}"
        (Path.home() / ".config/tablet-output.conf").write_text(line + "\n")
        self.sway.do(line)

    def resized(self, *_):
        """The tablet was turned: lay everything out again for the new shape."""
        if self.shape() != self.laid_out:
            self.overview.finish()
            self.close_sheet()
            self.shots.clear()
            self.build()
            self.draw_bar()
            self.refresh()

    @staticmethod
    def shape():
        size = Gdk.Display.get_default().get_monitors()[0].get_geometry()
        return size.width, size.height

    def keyboard(self):
        """Show the on-screen keyboard, or hide it if it's up."""
        self.keys(not self.typing)

    def keys(self, up):
        self.asked = up
        try:
            self.music.bus.call_sync(OSK, "/sm/puri/OSK0", OSK, "SetVisible", GLib.Variant("(b)", (up,)), None, 0, 1000, None)
        except GLib.Error as err:
            print("keyboard:", err.message, file=sys.stderr)

    def settle(self, app):
        self.launched = 0 if app.key in TYPING else time.time()

    def let_keys(self):
        """Apps bring up the keyboard as they open, some twice, and Komikku on every page. Hiding it again would flicker,
        so it is told not to listen until the app has settled. The buttons work all the same."""
        fresh = time.time() - (self.launched or 0) < SETTLE
        listen = not (self.quiet or self.sheet_kind == "opening" or fresh)
        if fresh:
            GLib.timeout_add(SETTLE * 1000 + 100, self.let_keys)
        if not os.environ.get("PREVIEW") and self.a11y.get_boolean("screen-keyboard-enabled") != listen:
            self.a11y.set_boolean("screen-keyboard-enabled", listen)
        return False

    def keyboard_moved(self, _bus, _name, _path, _iface, _signal, args):
        """The keyboard went up or down. While it's up, Back becomes Hide keys."""
        up = args.unpack()[1].get("Visible")
        if up is not None:
            self.typing = up
            asked, self.asked = self.asked, False
            if up and not asked and (self.quiet or time.time() - (self.launched or 0) < SETTLE):  # it asked before let_keys
                return self.keyboard()
            self.above_keys()

    def idle(self):
        self.close_sheet()
        subprocess.Popen([os.environ.get("IDLE_CLOCK", "idle-clock")])

    def power(self):
        ask = box(label("Turn off?", "big"), label("Open apps will close.", "muted"),
                  label("To start it again, hold the power button until the logo shows. At the yellow warning, press it once more.", "muted small"),
                  box(button("Cancel", self.close_sheet, "btn quiet"), button("Restart", lambda: subprocess.Popen(os.environ.get("RESTART", "loginctl reboot"), shell=True), "btn"), button("Turn off", lambda: subprocess.Popen(os.environ.get("POWER_OFF", "loginctl poweroff"), shell=True), "btn"), gap=12, center=True), vertical=True, gap=18)
        ask.set_valign(Gtk.Align.CENTER)
        self.show(ask, "power", "dim")


if __name__ == "__main__":
    sys.exit(Shell().run())
