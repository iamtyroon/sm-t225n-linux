#!/usr/bin/env python3
"""PIN lock. "lock.py" locks the screen if there is a PIN; "lock.py set" chooses, changes or removes it.
The lock is sway's own: if this program dies, the screen stays locked until lock.sh starts it again.
Forgotten PIN: log in over SSH and delete ~/.config/tablet-pin."""
import ctypes, hashlib, hmac, os, sys, time
from pathlib import Path

ctypes.CDLL("libgtk4-layer-shell.so.0")  # must load before GTK
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("Gtk4SessionLock", "1.0")
from gi.repository import Gdk, GLib, Gtk, Gtk4LayerShell as Layer, Gtk4SessionLock as Session

from look import Look
from widgets import box, button, label

PIN = Path(GLib.get_user_config_dir()) / "tablet-pin"
LENGTH = 4
TRIES, WAIT = 5, 30  # after this many wrong PINs, wait this many seconds


def digest(pin, salt):
    return hashlib.scrypt(pin.encode(), salt=salt, n=2 ** 14, r=8, p=1)


def right(pin):
    salt, want = (bytes.fromhex(x) for x in PIN.read_text().split())
    return hmac.compare_digest(digest(pin, salt), want)


def save(pin):
    salt = os.urandom(16)
    PIN.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(PIN.with_suffix(".new"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(f"{salt.hex()} {digest(pin, salt).hex()}")
    PIN.with_suffix(".new").replace(PIN)


class Pad(Gtk.Application):
    def __init__(self, setting):
        super().__init__(application_id="io.github.tablet.Lock" + ("Settings" if setting else ""))
        self.setting, self.typed, self.first, self.wrong, self.until = setting, "", None, 0, 0
        self.step = "old" if PIN.exists() else "new"

    def do_activate(self):
        if self.get_windows():
            return
        self.look = Look(tell=False)
        win = Gtk.ApplicationWindow(application=self)
        self.clock, self.say, self.dots = label("", "time"), label("", "big"), label("", "pin")
        keys = Gtk.Grid(row_spacing=10, column_spacing=10, halign=Gtk.Align.CENTER)
        for i, k in enumerate("123456789"):
            keys.attach(button(label(k, "digit"), lambda k=k: self.press(k), "key", tip=k), i % 3, i // 3, 1, 1)
        if self.setting:
            keys.attach(button("Cancel", self.quit, "key"), 0, 3, 1, 1)
        keys.attach(button(label("0", "digit"), lambda: self.press("0"), "key", tip="0"), 1, 3, 1, 1)
        keys.attach(button("Delete", self.back, "key"), 2, 3, 1, 1)
        left = box(self.clock, self.say, self.dots, vertical=True, gap=18, middle=True)
        self.remove = button("Remove the PIN", self.forget, "btn quiet")
        self.remove.set_visible(False)
        left.append(self.remove)
        left.set_size_request(460, -1)
        page = box(left, keys, gap=90, center=True, middle=True)
        page.set_hexpand(True)
        win.set_child(box(page, cls="sheet"))
        typed = Gtk.EventControllerKey()
        typed.connect("key-pressed", self.key)
        win.add_controller(typed)
        self.ask(), self.tick()
        if self.setting:
            Layer.init_for_window(win)
            Layer.set_layer(win, Layer.Layer.OVERLAY)
            Layer.set_exclusive_zone(win, -1)
            Layer.set_keyboard_mode(win, Layer.KeyboardMode.EXCLUSIVE)
            for e in (Layer.Edge.TOP, Layer.Edge.BOTTOM, Layer.Edge.LEFT, Layer.Edge.RIGHT):
                Layer.set_anchor(win, e, True)
            win.present()
        else:
            self.lock = Session.Instance.new()
            self.lock.connect("failed", lambda *_: self.quit())  # locked already
            if self.lock.lock():
                self.lock.assign_window_to_monitor(win, Gdk.Display.get_default().get_monitors()[0])

    def tick(self):
        self.clock.set_text(time.strftime("%H:%M"))
        GLib.timeout_add(int((60 - time.time() % 60) * 1000) + 30, self.tick)
        return False

    def ask(self, text=None):
        self.say.set_text(text or ("Enter your PIN" if not self.setting else dict(old="Your PIN now", new="Choose a new PIN", again="The same PIN again")[self.step]))
        self.dots.set_text(" ".join("\u25cf" if i < len(self.typed) else "\u25cb" for i in range(LENGTH)))

    def key(self, _c, code, *_):
        char = chr(Gdk.keyval_to_unicode(code) or 32)
        if char in "0123456789":
            self.press(char)
        elif code == Gdk.KEY_BackSpace:
            self.back()
        elif code == Gdk.KEY_Escape and self.setting:
            self.quit()
        return True

    def back(self):
        self.typed = self.typed[:-1]
        self.ask()

    def press(self, digit):
        if time.time() < self.until or len(self.typed) >= LENGTH:
            return
        self.typed += digit
        self.ask()
        if len(self.typed) == LENGTH:
            GLib.timeout_add(120, self.done)  # so the last dot shows

    def done(self):
        pin, self.typed = self.typed, ""
        if self.step == "old":
            if not right(pin):
                self.refuse()
            elif not self.setting:
                self.lock.unlock()
                Gdk.Display.get_default().sync()
                self.quit()
            else:
                self.step, self.wrong = "new", 0
                self.remove.set_visible(True)
                self.ask()
        elif self.step == "new":
            self.first, self.step = pin, "again"
            self.ask()
        elif pin == self.first:
            save(pin)
            self.quit()
        else:
            self.step = "new"
            self.ask("Those didn't match. Choose a new PIN")
        return False

    def refuse(self):
        self.wrong += 1
        if self.wrong % TRIES:
            return self.ask("Wrong PIN, try again")
        self.until = time.time() + WAIT
        self.ask(f"Wrong {self.wrong} times. Wait {WAIT} seconds")
        GLib.timeout_add_seconds(WAIT, lambda: self.ask() and False)

    def forget(self):
        PIN.unlink(missing_ok=True)
        self.quit()


if __name__ == "__main__":
    setting = sys.argv[1:] == ["set"]
    if setting or PIN.exists():
        Pad(setting).run()
