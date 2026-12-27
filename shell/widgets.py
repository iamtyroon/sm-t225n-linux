"""Small helpers, so the screens read like a layout."""
from gi.repository import Gtk, Pango


class Canvas(Gtk.Widget):
    def __init__(self, draw):
        super().__init__(hexpand=True, vexpand=True)
        self.draw = draw

    def do_snapshot(self, snapshot):
        self.draw(snapshot, self.get_width(), self.get_height())


def box(*kids, vertical=False, gap=0, cls="", center=False, middle=False, grow=False):
    b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=gap, css_classes=cls.split(), hexpand=grow)
    if center:
        b.set_halign(Gtk.Align.CENTER)
    if middle:
        b.set_valign(Gtk.Align.CENTER)
    for k in kids:
        b.append(k)
    return b


def label(text, cls="", cut=False, grow=False, lines=1, left=True):
    l = Gtk.Label(label=text, css_classes=cls.split(), hexpand=grow)
    if cut:
        l.set_ellipsize(Pango.EllipsizeMode.END)
        if lines > 1:
            l.set_wrap(True)
            l.set_lines(lines)
    if left and (cut or grow):
        l.set_xalign(0)
    return l


def button(child, act, cls="", tip=""):
    b = Gtk.Button(css_classes=cls.split())
    b.set_label(child) if isinstance(child, str) else b.set_child(child)
    b.connect("clicked", lambda *_: act())
    if tip:
        b.update_property([Gtk.AccessibleProperty.LABEL], [tip])
    return b


def clear(b):
    while b.get_first_child():
        b.remove(b.get_first_child())
