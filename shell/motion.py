"""Slides whole surfaces up and down. sway only moves a picture it already has, which it does 60 times a second here;
redrawing the picture for every step manages 12 to 22. Nothing runs, and no memory is kept, between slides."""
from gi.repository import GLib, Gtk, Gtk4LayerShell as Layer

OPEN, CLOSE = 240, 170  # milliseconds


class Slide:
    def __init__(self, window, top=0, bottom=0):
        self.window, self.top, self.bottom, self.y, self.run = window, top, bottom, 0, 0

    def put(self, y):
        """y pixels below its place. Also takes over from a slide that is still going."""
        self.run += 1
        self._move(y)

    def _move(self, y):
        self.y = round(y)
        Layer.set_margin(self.window, Layer.Edge.TOP, self.top + self.y)
        Layer.set_margin(self.window, Layer.Edge.BOTTOM, self.bottom - self.y)

    def to(self, y, done=None, ms=OPEN):
        """Slides from wherever it is now, and then calls done, unless another slide takes over."""
        self.run += 1
        run, start, began = self.run, self.y, []

        def finish():
            if run == self.run:
                self.run += 1
                self._move(y)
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
            self._move(y + (start - y) * (1 - part) ** 3)
            return True

        if y == start or not Gtk.Settings.get_default().get_property("gtk-enable-animations"):
            return finish()
        self.window.add_tick_callback(step)
        GLib.timeout_add(ms + 600, finish)  # a covered window gets no frames
