#!/usr/bin/env python3
"""Full-screen clock for an idle tablet. Swipe for the other face, tap or press a key to close.
It only runs while it is showing, and redraws once a minute."""
import calendar, ctypes, math, signal, time
from pathlib import Path

ctypes.CDLL("libgtk4-layer-shell.so.0")  # must load before GTK
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import GLib, Gtk, Gtk4LayerShell as Layer

FACE_FILE = Path(GLib.get_user_state_dir()) / "idle-clock-face"
DAY = dict(ink=(.95, .95, .93), hot=(.98, .66, .41), soft=(.65, .64, .62), low=(.23, .22, .21))
NIGHT = dict(ink=(.71, .19, .12), hot=(.85, .25, .17), soft=(.66, .19, .13), low=(.23, .06, .04))  # 22:00 to 06:00
SWIPE = 60


def battery():
    for cap in Path("/sys/class/power_supply").glob("*/capacity"):
        return cap.read_text().strip() + "%"
    return ""


def text(cr, s, x, y, size, color, bold=False):
    """Draws s centred on x, y."""
    cr.select_font_face("JetBrains Mono", 0, 1 if bold else 0)
    cr.set_font_size(size)
    e = cr.text_extents(s)
    cr.move_to(x - e.width / 2 - e.x_bearing, y - e.height / 2 - e.y_bearing)
    cr.set_source_rgb(*color)
    cr.show_text(s)


def digits(cr, w, h, now, c):
    hh, mm = time.strftime("%H", now), time.strftime("%M", now)
    if w > h:
        size = min(w * .36, h * .8)
        text(cr, hh, w * .27, h * .43, size, c["ink"], True)
        text(cr, ":", w * .5, h * .43, size * .7, c["low"], True)
        text(cr, mm, w * .73, h * .43, size, c["hot"], True)
    else:
        size = min(w * .74, h * .44)
        text(cr, hh, w / 2, h * .25, size, c["ink"], True)
        text(cr, mm, w / 2, h * .60, size, c["hot"], True)
    text(cr, time.strftime("%A, %B ", now) + str(now.tm_mday), w / 2, h * .84, 30, c["soft"])


def hand(cr, x, y, angle, start, end, width, color):
    cr.set_line_width(width)
    cr.set_line_cap(1)
    cr.set_source_rgb(*color)
    cr.move_to(x + math.sin(angle) * start, y - math.cos(angle) * start)
    cr.line_to(x + math.sin(angle) * end, y - math.cos(angle) * end)
    cr.stroke()


def dial(cr, w, h, now, c):
    wide = w > h
    r = min(w * .22, h * .38) if wide else min(w * .38, h * .22)
    x, y = (w * .3, h * .46) if wide else (w / 2, h * .28)
    for i in range(60):
        hour = i % 5 == 0
        hand(cr, x, y, i * math.pi / 30, r * (.87 if hour else .95), r, 6 if hour else 2.5, c["ink"] if hour else c["low"])
    hand(cr, x, y, (now.tm_hour % 12 + now.tm_min / 60) * math.pi / 6, -r * .1, r * .52, 16, c["ink"])
    hand(cr, x, y, now.tm_min * math.pi / 30, -r * .14, r * .8, 10, c["hot"])
    cx, top = (w * .74, h * .22) if wide else (w / 2, h * .57)
    text(cr, time.strftime("%B", now), cx, top, 40, c["hot"], True)
    for col, name in enumerate("MTWTFSS"):
        text(cr, name, cx + (col - 3) * 54, top + 60, 18, c["soft"])
    for row, week in enumerate(calendar.monthcalendar(now.tm_year, now.tm_mon)):
        for col, day in enumerate(week):
            px, py = cx + (col - 3) * 54, top + 110 + row * 50
            if day == now.tm_mday:
                cr.set_source_rgb(*c["hot"])
                cr.rectangle(px - 23, py - 21, 46, 42)
                cr.fill()
            if day:
                text(cr, str(day), px, py, 22, (0, 0, 0) if day == now.tm_mday else c["ink"], day == now.tm_mday)


FACES = [digits, dial]


class Clock(Gtk.Application):
    face = 0

    def do_activate(self):
        if self.get_active_window():
            return
        try:
            self.face = int(FACE_FILE.read_text()) % len(FACES)
        except (OSError, ValueError):
            pass  # first run
        win = Gtk.ApplicationWindow(application=self)
        Layer.init_for_window(win)
        Layer.set_layer(win, Layer.Layer.OVERLAY)
        Layer.set_exclusive_zone(win, -1)  # cover the bars too
        Layer.set_keyboard_mode(win, Layer.KeyboardMode.EXCLUSIVE)
        for edge in (Layer.Edge.TOP, Layer.Edge.BOTTOM, Layer.Edge.LEFT, Layer.Edge.RIGHT):
            Layer.set_anchor(win, edge, True)
        self.area = Gtk.DrawingArea()
        self.area.set_draw_func(self.draw)
        win.set_child(self.area)
        drag = Gtk.GestureDrag()
        drag.connect("drag-end", self.released)
        self.area.add_controller(drag)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", lambda *_: self.quit() or True)
        win.add_controller(keys)
        win.present()
        signal.signal(signal.SIGUSR1, signal.SIG_IGN)  # see session.sh
        self.schedule()

    def schedule(self):
        GLib.timeout_add(int((60 - time.time() % 60) * 1000) + 50, self.minute)

    def minute(self):
        self.area.queue_draw()
        self.schedule()
        return False

    def released(self, _gesture, dx, dy):
        if abs(dx) > SWIPE and abs(dx) > abs(dy):
            self.face = (self.face + 1) % len(FACES)
            FACE_FILE.parent.mkdir(parents=True, exist_ok=True)
            FACE_FILE.write_text(str(self.face))
            self.area.queue_draw()
        else:
            self.quit()

    def draw(self, _area, cr, w, h):
        now = time.localtime()
        c = NIGHT if now.tm_hour >= 22 or now.tm_hour < 6 else DAY
        cr.set_source_rgb(0, 0, 0)
        cr.paint()
        cr.save()
        cr.translate(now.tm_min * 7 % 17 - 8, now.tm_min * 5 % 13 - 6)  # drift, so nothing stays in one place
        FACES[self.face](cr, w, h, now, c)
        cr.restore()
        text(cr, "Tap to wake, swipe for another clock", w / 2, h - 36, 16, c["soft"])
        if battery():
            text(cr, battery(), w - 60, h - 36, 18, c["soft"])


Clock(application_id="io.github.tablet.IdleClock").run()
