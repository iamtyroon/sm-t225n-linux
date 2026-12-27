"""What is plugged in, and whether the cable carries data as well as power. The kernel says when something changes."""
import socket, time
from pathlib import Path
from gi.repository import GLib

SUPPLY, UDC = Path("/sys/class/power_supply"), Path("/sys/class/udc")
WAIT = 6  # seconds a computer may take to start talking
LOOSE, WITHIN = 3, 30  # this often unplugged in so many seconds: the plug or cable is loose
ABOUT = {
    None: ("Cable unplugged", ""),
    "charger": ("Charger connected", "Charging."),
    "computer": ("Computer connected", "The cable works: charging and data."),
    "power": ("Only power, no data", "Fine for charging. If this is a computer, turn the plug over, or try another cable or port."),
    "device": ("USB device connected", "The tablet gives it power."),
    "loose": ("Loose connection", "It keeps disconnecting. Push the plug in, clean the port, or try another cable.")}


def _read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def state():
    """None, "charger", "computer" (data works), "power" (no data) or "device"."""
    if _read(SUPPLY / "otg/online") == "1":
        return "device"
    if not any(_read(SUPPLY / n / "online") == "1" for n in ("usb", "ac")):
        return None
    for udc in UDC.glob("*"):
        if _read(udc / "state") == "configured" or _read(udc / "state") == "suspended" and _read(udc / "current_speed") != "UNKNOWN":  # suspended: the computer sleeps
            return "computer"
    # chargers join the two data lines, which tells them from a computer
    return "charger" if "POWER_SUPPLY_TYPE=USB_DCP" in _read(SUPPLY / "mtk_charger_type/uevent") or _read(SUPPLY / "ac/online") == "1" else "power"


class Cable:
    def __init__(self, told):
        """told(what) is called when something else is plugged in, with a key of ABOUT."""
        self.told, self.now, self.since, self.pulled, self.timer = told, state(), 0, [], 0
        try:
            self.kernel = socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM | socket.SOCK_NONBLOCK, 15)  # 15: device events
            self.kernel.bind((0, 1))
            GLib.io_add_watch(self.kernel.fileno(), GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN, self.event)
        except OSError:
            pass  # then only quick settings shows it

    def event(self, *_):
        heard = b""
        try:
            while True:
                heard += self.kernel.recv(8192)
        except OSError:
            pass  # that was all, or too much at once
        if any(s in heard for s in (b"power_supply", b"udc", b"typec", b"android_usb")):
            self.later(400)
        return True

    def later(self, ms):
        if not self.timer:
            self.timer = GLib.timeout_add(ms, self.look)

    def look(self):
        self.timer = 0
        self.see(state(), time.monotonic())
        return False

    def see(self, found, at):
        if found == self.now:
            self.since = 0
            return
        self.since = self.since or at
        if found == "power" and at - self.since < WAIT:  # a computer needs a moment
            return self.later(1000)
        self.now, self.since = found, 0
        if found is None:
            self.pulled = [t for t in self.pulled if at - t < WITHIN] + [at]
            if len(self.pulled) >= LOOSE:
                self.pulled = []
                return self.told("loose")
        self.told(found)


if __name__ == "__main__":  # a check without a cable
    said = []
    c = Cable(said.append)
    c.now, c.later = None, lambda ms: None
    for at, found in ((0, "power"), (2, "power"), (3, "computer"), (50, None), (60, "power"), (67, "power"), (90, None), (91, "charger"), (92, None), (93, "charger"), (94, None)):
        c.see(found, at)
    assert said == ["computer", None, "power", None, "charger", None, "charger", "loose"], said
    print("ok", state())
