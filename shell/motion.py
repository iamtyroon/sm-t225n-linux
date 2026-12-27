"""Slides whole surfaces. sway only moves a picture it already has, which it does 60 times a second here;
redrawing the picture for every step manages 12 to 22. Nothing runs, and no memory is kept, between slides."""
import ctypes
from gi.repository import GLib, Gtk, Gtk4LayerShell as Layer

OPEN, CLOSE = 240, 170  # milliseconds
COMMIT = 6  # wl_surface.commit
_gtk, _wayland = ctypes.CDLL("libgtk-4.so.1"), ctypes.CDLL("libwayland-client.so.0")
_gtk.gdk_wayland_surface_get_wl_surface.restype = ctypes.c_void_p


def send(window):
    """Tells sway the new place now. GTK would do it with its next picture, up to 16 ms later."""
    if window.get_mapped():
        surface = _gtk.gdk_wayland_surface_get_wl_surface(ctypes.c_void_p(hash(window.get_surface())))  # hash: its address
        _wayland.wl_proxy_marshal(ctypes.c_void_p(surface), COMMIT)


class Slide:
    def __init__(self, window, top=0, bottom=0):
        self.window, self.top, self.bottom, self.x, self.y, self.run = window, top, bottom, 0, 0, 0
        self.friend = None  # (another slide, how far to the right of this one it is): it comes along

    def put(self, y, x=0):
        """y pixels below and x to the right of its place. Also takes over from a slide that is still going."""
        self.run += 1
        self._move(x, y)
        slide = self
        while slide:
            send(slide.window)
            slide = slide.friend and slide.friend[0]

    def _move(self, x, y):
        self.x, self.y = round(x), round(y)
        edge = Layer.Edge
        for side, far in ((edge.TOP, self.top + self.y), (edge.BOTTOM, self.bottom - self.y), (edge.LEFT, self.x), (edge.RIGHT, -self.x)):
            Layer.set_margin(self.window, side, far)
        if self.friend:
            other, right = self.friend
            other._move(self.x + right, self.y)

    def to(self, y, done=None, ms=OPEN, x=0):
        """Slides from wherever it is now, and then calls done, unless another slide takes over."""
        self.run += 1
        run, x0, y0, began = self.run, self.x, self.y, []

        def finish():
            if run == self.run:
                self.run += 1
                self._move(x, y)
                if done:
                    done()
            return False

        def step(_window, clock):
            if run != self.run:
                return False
            now = clock.get_frame_time() / 1000
            began.append(now)
            if len(began) < 3:
                return True  # the first picture takes long to draw; starting the clock before it would skip the slide
            part = (now - began[2]) / ms
            if part >= 1:
                return finish()
            left = (1 - part) ** 3
            self._move(x + (x0 - x) * left, y + (y0 - y) * left)
            return True

        if (x, y) == (x0, y0) or not Gtk.Settings.get_default().get_property("gtk-enable-animations"):
            return finish()
        self.window.add_tick_callback(step)
        GLib.timeout_add(ms + 600, finish)  # a covered window gets no frames
