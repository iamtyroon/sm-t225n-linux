#!/usr/bin/env python3
"""The tablet's interface: the bars, home screen, search, open apps and quick settings from the mockup in ui/,
around real apps. Runs inside sway, which places the windows. Each app gets its own workspace; "home" is the empty one."""
import ctypes, os, signal, subprocess, sys, time
from pathlib import Path

ctypes.CDLL("libgtk4-layer-shell.so.0")  # must load before GTK
import gi
for name, version in dict(Gtk="4.0", Gdk="4.0", Gtk4LayerShell="1.0", Rsvg="2.0", GdkPixbuf="2.0").items():
    gi.require_version(name, version)
import cairo
from gi.repository import Gdk, Gio, GioUnix, GLib, Gtk, Gtk4LayerShell as Layer

import data
from home import Home
from look import THEMES, Look
from motion import CLOSE, Slide
from sway import Sway
from widgets import box, button, clear, label

BAR, HEAD, NAV = 44, 50, 84
PANEL = 660  # quick settings
SCREEN_OFF = [5, 10, 30, 0]  # minutes to choose from; 0 is never. session.sh reads the choice
SCREEN_OFF_FILE = Path(GLib.get_user_config_dir()) / "tablet-screen-off"
LOW, VERY_LOW, EMPTY = 15, 7, 2  # battery percent: warn, warn again, turn off before the power cuts out
ROTATION = Path.home() / ".config/tablet-rotation"
OSK = "sm.puri.OSK0"  # the on-screen keyboard
OPEN_TIMEOUT = 90  # seconds before we admit an app isn't starting
SETTLE = 3  # seconds in which an app that just opened may not bring up the keyboard


class App:
    def __init__(self, key, name, icon, desktop, window=None):
        self.key, self.name, self.icon, self.desktop = key, name, icon, desktop
        self.window = (window or desktop).lower()  # what its windows call themselves


MAIN = [App("browser", "Browser", "omarchy-browser", "tablet-browser", "org.kde.angelfish"), App("music", "Music", "music", "dev.diegovsky.Riff", "riff"),
        App("manga", "Manga", "manga", "info.febvre.Komikku"), App("sketch", "Sketch", "sketch", "com.github.flxzt.rnote")]
SMALL = [App("t3", "T3", "t3", "t3", "org.kde.t3-code-angelfish-webapp"), App("keiyoushi", "Keiyoushi", "manga", "keiyoushi", "org.kde.keiyoushi-angelfish-webapp"), App("notes", "Notes", "omawrite", "org.gnome.TextEditor"), App("calculator", "Calculator", "omacalc", "org.gnome.Calculator"),
         App("clock", "Clock", "clock", "org.gnome.clocks"), App("weather", "Weather", "weather", "org.gnome.Weather"), App("terminal", "Terminal", "omarchy-terminal", "org.gnome.Console"),
         App("themes", "Themes", "themes", None, "-"), App("settings", "Settings", "settings", "org.gnome.Settings")]
HIDDEN = {"org.kde.angelfish", "idle-clock", "sm.puri.OSK0", "mobi.phosh.MobileSettings", "org.freedesktop.MalcontentControl"}


class Shell(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="io.github.tablet.Shell")
        self.space, self.windows, self.known, self.opening, self.beside = "home", [], set(), None, False
        self.sheet = self.sheet_kind = None
        self.queued = 0
        self.closing = {}  # windows asked to close, and when
        self.typing, self.warned, self.awake = False, 100, None
        self.launched = self.night = None
        self.leaving = False  # home is sliding over an app
        self.quiet = self.asked = False  # this app may not bring up the keyboard; the button did

    # ---------- start ----------
    def do_activate(self):
        if self.get_windows():
            return
        self.look = Look()
        self.small, self.apps = SMALL, MAIN + SMALL + self.other_apps()
        edge = Layer.Edge
        self.bar = self.layer(Layer.Layer.TOP, (edge.TOP, edge.LEFT, edge.RIGHT), BAR)
        self.nav = self.layer(Layer.Layer.TOP, (edge.BOTTOM, edge.LEFT, edge.RIGHT), NAV)
        self.head = self.layer(Layer.Layer.TOP, (edge.TOP, edge.LEFT, edge.RIGHT), HEAD)
        self.back = self.layer(Layer.Layer.BOTTOM, (edge.TOP, edge.BOTTOM, edge.LEFT, edge.RIGHT), -1)
        self.curtain = Slide(self.back, BAR, NAV)  # home keeps its size whatever else is on screen, so it needs no redrawing
        self.curtain.put(0)
        self.unfull = self.layer(Layer.Layer.OVERLAY, (edge.TOP, edge.RIGHT), -1)
        self.a11y = Gio.Settings.new("org.gnome.desktop.a11y.applications")
        self.music = data.Music(self.music_changed)
        self.home = Home(self)
        self.sway = Sway(self.sway_event)
        self.build()
        self.music.bus.signal_subscribe(OSK, "org.freedesktop.DBus.Properties", "PropertiesChanged", "/sm/puri/OSK0", None, Gio.DBusSignalFlags.NONE, self.keyboard_moved)
        Gdk.Display.get_default().get_monitors()[0].connect("notify::geometry", lambda *_: GLib.idle_add(lambda: self.resized() and False))
        self.sway.do("workspace home")
        for w in (self.bar, self.nav, self.back):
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

    def other_apps(self):
        """Everything else that is installed, for the All apps page."""
        ours = {(a.desktop or "") + ".desktop" for a in MAIN + SMALL}
        return [App(i.get_id(), i.get_display_name(), i.get_icon(), i.get_id()[:-8]) for i in sorted(Gio.AppInfo.get_all(), key=lambda i: i.get_display_name().casefold())
                if i.should_show() and i.get_id() not in ours and i.get_id()[:-8] not in HIDDEN]

    def build(self):
        self.laid_out = self.shape()
        self.upright = self.laid_out[0] < self.laid_out[1]
        self.build_bar()
        self.build_nav()
        self.home.build()
        self.unfull_text = label("Exit full screen")
        self.unfull.set_child(button(box(self.look.line("full", 18), self.unfull_text, gap=8), lambda: self.sway.do("fullscreen disable"), "btn quiet sheet", tip="Exit full screen"))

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

    def tell(self, title, text="", urgency="normal"):
        try:
            subprocess.Popen(["notify-send", "-a", "Tablet", "-u", urgency, title, text])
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
        self.launched = time.time()
        self.opened()

    def refresh(self):
        self.queued = 0
        self.space, every = self.sway.state()
        self.windows = [w for w in every if not w["dialog"]]
        here = [w for w in self.windows if w["ws"] == self.space]
        if self.space != "home" and not any(w["ws"] == self.space for w in every):
            self.sway.do("workspace home")  # its last window closed
            return False
        if here or self.sheet_kind != "opening":
            self.draw_head(here)
        was, self.quiet = self.quiet, any(self.app_of(w).key == "manga" for w in here)
        if self.quiet and not was and self.typing:
            self.keyboard()
        self.let_keys()
        self.keys_text.set_visible(self.quiet)
        full = any(w["full"] for w in here)
        if full and not self.unfull.get_visible():
            self.shrink_unfull(False)
            GLib.timeout_add_seconds(3, self.shrink_unfull, True)
        self.unfull.set_visible(full)
        self.draw_nav()
        ids = {w["id"] for w in self.windows}
        self.closing = {i: at for i, at in self.closing.items() if i in ids}
        if ids != self.known or self.space == "home":
            self.known = ids
            self.home.update()
        if self.sheet_kind == "switcher":
            self.switcher()
        return False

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
        if app.key == "themes":
            return self.themes()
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
            if not have:  # the title bar comes first, so the app starts at the size it keeps
                self.draw_head([dict(app=app.window, id=0, pid=0, title=app.name)])
            self.let_keys()
        try:
            info.launch_uris(list(files), None)
        except GLib.Error as err:
            self.say(app, f"{app.name} didn't start: {err.message}")

    def say(self, app, text, timeout=0):
        page = box(self.look.app(app.icon, 96), label(text), vertical=True, gap=22, cls="opening")
        page.set_valign(Gtk.Align.CENTER)
        self.show(page, "opening", "home")
        if timeout:
            page = self.sheet
            GLib.timeout_add_seconds(timeout, lambda: self.sheet is page and self.say(app, f"{app.name} is taking too long. Go Home and try again.") and False)

    def opened(self):
        if self.sheet_kind == "opening":
            self.sheet.away = -self.room()  # on in the same direction, off the app
            self.close_sheet()

    def close(self, w):
        """Asks the app to close. If it's still there on a later tap it may be frozen, so offer to force it."""
        if not w["id"]:
            return self.go_home()  # the title bar of an app that is still opening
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
        """The height between the bars."""
        return self.shape()[1] - BAR - NAV

    def go_home(self):
        """Home slides up over the app."""
        self.close_sheet()
        if self.space == "home" and not self.leaving:
            return
        self.lift_home()
        self.curtain.to(0, self.home_landed)

    def lift_home(self):
        if not self.leaving:
            self.leaving = True
            self.sway.do("fullscreen disable")
            self.curtain.put(self.room())
            Layer.set_layer(self.back, Layer.Layer.TOP)

    def home_landed(self):
        """Now it can take its normal place, below the apps."""
        if self.leaving:
            self.leaving = False
            self.sway.do("workspace home")
            self.curtain.put(0)
            Layer.set_layer(self.back, Layer.Layer.BOTTOM)

    def home_dropped(self):
        """The finger let go too early: back to the app."""
        self.leaving = False
        Layer.set_layer(self.back, Layer.Layer.BOTTOM)
        self.curtain.put(0)

    def reveal(self, w):
        """From home to an app that is already open: home slides down, off the app."""
        if self.space != "home":
            return self.sway.do(f'[con_id={w["id"]}] focus')
        Layer.set_layer(self.back, Layer.Layer.TOP)
        self.sway.do(f'[con_id={w["id"]}] focus')
        self.curtain.to(self.room(), self.home_dropped, CLOSE)

    def go_back(self):
        if self.typing:
            return self.keyboard()
        self.close_sheet() if self.sheet else self.go_home()

    # ---------- bars ----------
    def build_bar(self):
        self.clock, self.today, self.status = label("", "b"), label(""), box(gap=14)
        self.keys_text = label("Keyboard")
        self.keys_text.set_visible(False)
        bar = Gtk.CenterBox(css_classes=["bar"])
        self.when = button(box(self.clock, self.today, gap=10), self.quick, tip="Quick settings")
        bar.set_start_widget(box(button(self.look.line("omarchy", 19), self.menu, tip="Menu"), self.when))
        bar.set_end_widget(box(button(box(self.look.line("keypad", 20), self.keys_text, gap=8), self.keyboard, tip="Show or hide the keyboard"), button(self.status, self.quick, tip="Quick settings")))
        self.bar.set_child(bar)
        self.pull(bar, 1, self.pull_quick)

    def draw_bar(self):
        now = time.localtime()
        self.clock.set_text(time.strftime("%H:%M", now))
        self.today.set_text(time.strftime("%a %b ", now) + str(now.tm_mday))
        clear(self.status)
        self.status.append(self.look.line("wifi" if data.online() else "offline", 19))
        power = data.battery()
        if power:
            self.status.append(box(label(f"{power[0]}%"), self.look.line("charging" if power[1] else "battery", 22), gap=6))

    def build_nav(self):
        self.count = label("", "count")
        nav = lambda icon, text, act, *extra: button(box(self.look.line(icon, 25), box(label(text), *extra, gap=5, center=True), vertical=True, gap=5, middle=True), act, tip=text)
        self.b_back = nav("back", "Back", self.go_back)
        self.b_hide = nav("hide", "Hide keys", self.go_back)
        self.b_back.set_visible(not self.typing), self.b_hide.set_visible(self.typing)
        self.dock = box(gap=4)
        bar = Gtk.CenterBox(css_classes=["nav", "narrow"] if self.upright else ["nav"])
        bar.set_start_widget(box(self.b_back, self.b_hide, nav("home", "Home", self.go_home), nav("recents", "Open apps", lambda: self.toggle("switcher", self.switcher), self.count), gap=4))
        bar.set_center_widget(self.dock)
        bar.set_end_widget(box(nav("search", "Search", lambda: self.toggle("search", self.drawer, True)), nav("apps", "All apps", lambda: self.toggle("drawer", self.drawer)), gap=4))
        self.nav.set_child(bar)
        self.pull(bar, -1, self.pull_home)

    def swipe(self, widget, way, act):
        """Runs act once on a swipe down (way 1) or up (way -1) that starts on widget, even on one of its buttons."""
        def moved(g, x, y):
            if y * way > 36 and abs(y) > 1.5 * abs(x) and g.get_current_sequence() != g.done:
                g.done = g.get_current_sequence()
                g.set_state(Gtk.EventSequenceState.CLAIMED)  # so the button under the finger isn't pressed too
                GLib.idle_add(lambda: act() and False)
        g = Gtk.GestureDrag(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        g.done = None
        g.connect("drag-begin", lambda g, *_: setattr(g, "done", None))
        g.connect("drag-update", moved)
        widget.add_controller(g)

    def pull(self, widget, way, begin):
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
        g.connect("drag-begin", lambda *_: hand.clear())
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

    def pull_home(self):
        if self.sheet:
            return self.close_sheet()
        if self.space == "home":
            self.drawer()
            self.sheet_kind = "drawer"
            return self.pull_sheet()
        room = self.room()
        self.lift_home()
        return lambda y: self.curtain.put(max(0, room + y)), lambda ok: self.curtain.to(0, self.home_landed) if ok else self.curtain.to(room, self.home_dropped, CLOSE)

    def draw_nav(self):
        clear(self.dock)
        open_apps = {}
        for w in self.windows:
            a = self.app_of(w)
            open_apps.setdefault(a.key, (a, set()))[1].add(w["ws"])
        extra = [a for k, (a, _) in open_apps.items() if a not in MAIN][-3:] if not self.upright else []
        for a in MAIN + extra:
            on, here = a.key in open_apps, a.key in open_apps and self.space in open_apps[a.key][1]
            mark = box(cls="mark" + (" here" if here else " open" if on else ""))
            mark.set_halign(Gtk.Align.CENTER)
            self.dock.append(button(box(self.look.app(a.icon, 42), label(a.name[:12]), mark, vertical=True, gap=2, middle=True), lambda a=a: self.open(a), "dk" + (" here" if here else ""), tip=a.name))
        self.count.set_text(str(len(self.windows)))
        self.count.set_visible(bool(self.windows))
        self.b_back.set_sensitive(self.space != "home" or bool(self.sheet))

    def draw_head(self, here):
        self.head.set_visible(bool(here))
        self.when.set_visible(bool(here))
        if not here:
            return
        row = box(cls="heads")
        row.set_homogeneous(True)
        for w in here:
            a, solo = self.app_of(w), len(here) == 1
            title = label(a.name, "t", cut=True)
            part = box(self.look.app(a.icon, 26), title, gap=10, cls="head")
            fill = box()
            fill.set_hexpand(True)
            part.append(fill)
            tool = lambda icon, text, act, cls="": button(box(self.look.line(icon, 18), *([label(text)] if solo or cls else []), gap=7), act, cls, tip=f"{text} {a.name}" if cls else text)
            if solo:
                part.append(tool("beside", "Beside", lambda: self.toggle("beside", self.drawer, False, True)))
                part.append(tool("full", "Full screen", lambda w=w: self.sway.do(f'[con_id={w["id"]}] fullscreen enable')))
            part.append(tool("close", "Close", lambda w=w: self.close(w), "x"))
            row.append(part)
        self.head.set_child(row)

    # ---------- pages that cover the app: search, all apps, open apps, quick settings, themes ----------
    def show(self, child, kind, cls="", keys=False, away=None):
        """Slides a page in from away, below the screen if not given. A page that replaces another just takes its place."""
        old, edge = self.sheet, Layer.Edge
        w = self.layer(Layer.Layer.TOP, (edge.TOP, edge.BOTTOM, edge.LEFT, edge.RIGHT), 0)
        Layer.set_keyboard_mode(w, Layer.KeyboardMode.EXCLUSIVE if keys else Layer.KeyboardMode.NONE)
        child.set_hexpand(True)
        frame = box(child, cls=cls)
        w.set_child(frame)
        esc = Gtk.EventControllerKey()
        esc.connect("key-pressed", lambda _c, key, *_: key == Gdk.KEY_Escape and (self.close_sheet() or True))
        w.add_controller(esc)
        self.sheet, self.sheet_kind = w, kind
        w.slide, w.away = Slide(w), away or self.room()
        if not old:
            w.slide.put(w.away)
        w.present()
        if old:
            GLib.timeout_add(150, lambda: old.destroy())  # once the new one is drawn
        else:
            w.slide.to(0)
        self.b_back.set_sensitive(True)

    def close_sheet(self):
        if self.sheet:
            if self.sheet_kind in ("drawer", "search") and self.typing:
                self.keys(False)
            if self.sheet_kind == "opening" and not self.queued:
                self.queued = GLib.timeout_add(30, self.refresh)  # nothing may have opened: then the title bar goes again
            sheet, self.sheet, self.sheet_kind = self.sheet, None, None
            sheet.get_surface().set_input_region(cairo.Region())  # what's below can be touched right away
            sheet.slide.to(sheet.away, sheet.destroy, CLOSE)
            self.b_back.set_sensitive(self.space != "home")

    def toggle(self, kind, show, *args):
        if self.sheet_kind == kind:
            return self.close_sheet()
        show(*args)
        self.sheet_kind = kind

    def drawer(self, typing=False, beside=False):
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=5, max_children_per_line=10, row_spacing=10, column_spacing=10, valign=Gtk.Align.START)
        shown = [a for a in self.apps if not (beside and a.key == "themes")]
        for a in shown:
            tile = Gtk.FlowBoxChild(child=button(box(self.look.app(a.icon, 54), label(a.name, cut=True, left=False), vertical=True, gap=8, middle=True), lambda a=a: self.open(a, beside=beside), "tile", tip=a.name), focusable=False)
            tile.app = a
            flow.append(tile)
        find = Gtk.SearchEntry(placeholder_text="Open beside this app" if beside else "Search apps or the web", css_classes=["find"])
        web = button("", lambda: self.search_web(find.get_text()), "btn quiet")
        web.set_visible(False)
        hit = lambda c: find.get_text().strip().casefold() in c.app.name.casefold()
        flow.set_filter_func(hit)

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
        page = box(find, web, scroll, vertical=True, gap=14)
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

    def search_web(self, text):
        self.browse(text if "." in text and " " not in text else "https://duckduckgo.com/?q=" + GLib.uri_escape_string(text, None, True))

    def browse(self, address):
        self.open(MAIN[0], address if "://" in address else "https://" + address)

    def switcher(self):
        cards = box(gap=20, center=True)
        for w in self.windows:
            a = self.app_of(w)
            go = lambda w=w: (self.close_sheet(), self.sway.do(f'[con_id={w["id"]}] focus'))
            card = box(button(self.look.app(a.icon, 96), go, "go", tip="Go to " + a.name),
                             box(label(a.name, "b", cut=True, grow=True), button(box(self.look.line("close", 16), label("Close"), gap=7), lambda w=w: self.close(w), "x", tip="Close " + a.name), gap=10), vertical=True, gap=12, cls="sw")
            self.swipe(card, -1, lambda w=w: self.close(w))
            cards.append(card)
        if not self.windows:
            cards.append(label("No apps open.", "muted"))
        page = box(Gtk.ScrolledWindow(child=cards, hexpand=True, vscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True), vertical=True, gap=24)
        page.set_valign(Gtk.Align.CENTER)
        if len(self.windows) > 1:
            every = button("Close all", lambda: [self.close(w) for w in self.windows], "btn quiet")
            every.set_halign(Gtk.Align.CENTER)
            page.append(every)
        self.show(page, "switcher", "dim")

    def quick(self):
        self.toggle("quick", self._quick)

    def _quick(self):
        item = lambda icon, text, act, on=False: button(box(self.look.line(icon, 22), label(text), gap=14), act, "qs on" if on else "qs", tip=text)
        wifi, blue = data.wifi_on(), data.bluetooth_on()
        grid = Gtk.Grid(row_spacing=10, column_spacing=10, column_homogeneous=True)
        items = [item("moon", "Idle clock", self.idle), item("palette", "Themes", self.themes),
                 item("sun", "Night light", self.night_light, bool(self.night)), item("camera", "Screenshot", self.screenshot), item("gear", "Settings", lambda: self.open(SMALL[-1]))]
        if not os.environ.get("PREVIEW"):  # these would change the PC
            items = [item("wifi", "Wi-Fi on" if wifi else "Wi-Fi off", lambda: self.switch(f"nmcli radio wifi {'off' if wifi else 'on'}"), wifi),
                     item("bluetooth", "Bluetooth on" if blue else "Bluetooth off", lambda: self.switch(f"bluetoothctl power {'off' if blue else 'on'}"), blue), *items, item("full", "Auto-rotate", self.auto_turn, self.turns_itself()), item("full", "Turn", self.turn), item("timer", self.screen_off_text(), self.screen_off), item("lock", "Lock" if self.has_pin() else "Set a PIN", self.lock)]
        items.append(item("power", "Turn off", self.power))
        for i, w in enumerate(items):
            grid.attach(w, i % 3, i // 3, 1, 1)
        used, total, _ = data.memory([])
        page = box(label(time.strftime("%A, %B ") + str(time.localtime().tm_mday), "big"), *self.playing(), *self.sliders(), grid, label(f"Memory: {used / 1024:.1f} of {total / 1024:.1f} GB used", "muted"), *([button("Change or remove the PIN", lambda: self.run_lock("lock.py", "set"), "btn quiet")] if self.has_pin() else []), vertical=True, gap=16, cls="panel")
        page.set_size_request(PANEL, -1)
        page.set_valign(Gtk.Align.START)
        page.set_halign(Gtk.Align.END)
        self.show(page, "quick", away=-page.measure(Gtk.Orientation.VERTICAL, PANEL)[1])
        sheet = self.sheet
        self.pull(page, -1, lambda: (lambda y: sheet.slide.put(min(0, y)), lambda ok: self.sheet is sheet and (self.close_sheet() if ok else sheet.slide.to(0))))
        away = Gtk.GestureClick()
        away.connect("released", lambda _g, _n, x, y: self.sheet and (x < self.sheet.get_width() - PANEL or y > page.get_height()) and self.close_sheet())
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
        return [box(box(label(song["title"], "b", cut=True), label(song["artist"], "muted", cut=True), vertical=True, gap=2, grow=True), key("prev", "Previous", "Previous"),
                    key("pause" if song["playing"] else "play", "Play or pause", "PlayPause"), key("next", "Next", "Next"), gap=8)]

    def sliders(self):
        """Volume and brightness, for whichever of the two this device has."""
        rows = []
        for name, value, change in (("Volume", data.volume(), "pactl set-sink-volume @DEFAULT_SINK@ {}%"), ("Brightness", data.brightness(), "brightnessctl -q -c backlight set {}%")):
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
            self.close_sheet()
            self.build()
            self.draw_bar()
            self.refresh()

    @staticmethod
    def shape():
        size = Gdk.Display.get_default().get_monitors()[0].get_geometry()
        return size.width, size.height

    def menu(self):
        self.toggle("drawer", self.drawer)

    def keyboard(self):
        """Show the on-screen keyboard, or hide it if it's up."""
        self.keys(not self.typing)

    def keys(self, up):
        self.asked = up
        try:
            self.music.bus.call_sync(OSK, "/sm/puri/OSK0", OSK, "SetVisible", GLib.Variant("(b)", (up,)), None, 0, 1000, None)
        except GLib.Error as err:
            print("keyboard:", err.message, file=sys.stderr)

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
            self.b_back.set_visible(not up), self.b_hide.set_visible(up)

    def idle(self):
        self.close_sheet()
        subprocess.Popen([os.environ.get("IDLE_CLOCK", "idle-clock")])

    def power(self):
        ask = box(label("Turn off?", "big"), label("Open apps will close.", "muted"),
                  box(button("Cancel", self.close_sheet, "btn quiet"), button("Restart", lambda: subprocess.Popen(os.environ.get("RESTART", "loginctl reboot"), shell=True), "btn"), button("Turn off", lambda: subprocess.Popen(os.environ.get("POWER_OFF", "loginctl poweroff"), shell=True), "btn"), gap=12, center=True), vertical=True, gap=18)
        ask.set_valign(Gtk.Align.CENTER)
        self.show(ask, "power", "dim")

    def themes(self):
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=3, max_children_per_line=5, row_spacing=10, column_spacing=10, valign=Gtk.Align.START)
        for key, t in THEMES.items():
            swatch = Gtk.DrawingArea(content_width=72, content_height=24, can_target=False)
            swatch.set_draw_func(self.swatch, t["colors"])
            on = key == self.look.name
            flow.append(Gtk.FlowBoxChild(child=button(box(swatch, label(t["name"], "b" if on else "", cut=True), *([self.look.line("check", 18, "accent")] if on else []), gap=12), lambda key=key: self.set_theme(key), "qs", tip=t["name"]), focusable=False))
        self.show(box(label("Themes", "big"), label("Apps that are already open change after you reopen them.", "muted"), Gtk.ScrolledWindow(child=flow, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER), vertical=True, gap=16), "themes", "sheet")

    @staticmethod
    def swatch(_area, cr, w, h, colors):
        for i, k in enumerate(("background", "accent", "red", "green")):
            c = Gdk.RGBA()
            c.parse(colors[k])
            cr.set_source_rgb(c.red, c.green, c.blue)
            cr.rectangle(i * w / 4, 0, w / 4, h)
            cr.fill()

    def set_theme(self, key):
        self.look.choose(key)
        self.build()
        self.draw_bar()
        self.refresh()
        self.themes()


if __name__ == "__main__":
    sys.exit(Shell().run())
