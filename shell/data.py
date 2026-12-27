"""What the home cards show: memory, battery, the song playing, the last manga and the last drawing."""
import os, re, sqlite3, subprocess
from pathlib import Path
from gi.repository import Gio, GLib

HOME = Path.home()
KOMIKKU = HOME / ".var/app/info.febvre.Komikku/data"
MPRIS = "org.mpris.MediaPlayer2"


# Resting voltage of a 4.38 V lithium cell -> percent full
CHARGE = [(3.40, 0), (3.60, 5), (3.68, 10), (3.74, 20), (3.77, 30), (3.80, 40), (3.86, 50), (3.93, 60), (4.01, 70), (4.11, 80), (4.22, 90), (4.33, 100)]


def _from_voltage(volts):
    if volts <= CHARGE[0][0]:
        return 0
    for (v1, p1), (v2, p2) in zip(CHARGE, CHARGE[1:]):
        if volts < v2:
            return round(p1 + (p2 - p1) * (volts - v1) / (v2 - v1))
    return 100


def battery():
    """(percent, charging). This tablet's driver leaves the percentage to a program that only Android has and says -1,
    so then it is estimated from the voltage."""
    for d in Path("/sys/class/power_supply").glob("*"):
        read = lambda name: int((d / name).read_text())
        try:
            level, charging = read("capacity"), (d / "status").read_text().strip() == "Charging"
            if level < 0:
                amps = read("current_now") / 1e6  # above zero while charging
                level = _from_voltage(read("voltage_now") / 1e6 - amps * .15)
            return level, charging
        except (OSError, ValueError):
            continue
    return None


def _output(command):
    """What a command prints, or nothing if it is missing or takes too long."""
    try:
        return subprocess.run(command.split(), capture_output=True, text=True, timeout=1).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _number(command, pattern):
    """The first match in what a command prints, or None."""
    found = re.search(pattern, _output(command))
    return int(found[1]) if found else None


def volume():
    return _number("pactl get-sink-volume @DEFAULT_SINK@", r"(\d+)%")


def brightness():
    return _number("brightnessctl -m -c backlight", r"(\d+)%")


def _system(name, path, iface, prop):
    """A yes or no from a system service. Asking nmcli and bluetoothctl instead made quick settings 0.15 s slower."""
    try:
        return bool(Gio.bus_get_sync(Gio.BusType.SYSTEM).call_sync(name, path, "org.freedesktop.DBus.Properties", "Get", GLib.Variant("(ss)", (iface, prop)), None,
                                                                   Gio.DBusCallFlags.NO_AUTO_START, 500).unpack()[0])
    except GLib.Error:
        return False


def wifi_on():
    return _system("org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager", "org.freedesktop.NetworkManager", "WirelessEnabled")


def bluetooth_on():
    return _system("org.bluez", "/org/bluez/hci0", "org.bluez.Adapter1", "Powered")


def connection(device):
    """What a network device is connected to, or None."""
    name, root = "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager"
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
    ask = lambda path, iface, method, *args: bus.call_sync(name, path, iface, method, GLib.Variant("(" + "s" * len(args) + ")", args), None, Gio.DBusCallFlags.NO_AUTO_START, 500).unpack()[0]
    try:
        active = ask(ask(root, name, "GetDeviceByIpIface", device), "org.freedesktop.DBus.Properties", "Get", name + ".Device", "ActiveConnection")
        if active != "/" and ask(active, "org.freedesktop.DBus.Properties", "Get", name + ".Connection.Active", "State") == 2:
            return ask(active, "org.freedesktop.DBus.Properties", "Get", name + ".Connection.Active", "Id")
    except GLib.Error:
        pass  # no such device, or the service isn't running
    return None


def online():
    return Gio.NetworkMonitor.get_default().get_network_available()


def _pss(pid):
    try:
        for line in open(f"/proc/{pid}/smaps_rollup"):
            if line.startswith("Pss:"):
                return int(line.split()[1])
    except (OSError, ValueError):
        pass  # the process ended, or isn't ours
    return 0


def memory(pids):
    """(MB used, MB total, {pid: MB of that app with everything it started})."""
    parent, uid = {}, os.getuid()
    for d in Path("/proc").iterdir():
        if d.name.isdigit():
            try:
                if d.stat().st_uid == uid:
                    parent[int(d.name)] = int((d / "stat").read_text().rsplit(")", 1)[1].split()[1])
            except (OSError, IndexError):
                continue
    fake = os.environ.get("SHELL_TOTAL_MB")  # the PC preview counts its own programs against the tablet's memory
    size = {p: _pss(p) for p in parent} if pids or fake else {}  # slow, so only when somebody wants to know
    apps = dict.fromkeys(pids, 0)
    for p in size:
        owner = p
        while owner in parent and owner not in apps:
            owner = parent[owner]
        if owner in apps:
            apps[owner] += size[p]
    if fake:
        used, total = sum(size.values()) // 1024, int(fake)
    else:
        info = {k: int(v.split()[0]) for k, v in (l.split(":") for l in open("/proc/meminfo"))}
        used, total = (info["MemTotal"] - info["MemAvailable"]) // 1024, info["MemTotal"] // 1024
    return used, total, {p: v // 1024 for p, v in apps.items()}


def last_manga():
    """The manga read most recently: title, chapter, page, number of pages, cover file. None if there is none."""
    db = KOMIKKU / "komikku.db"
    if not db.exists():
        return None
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=1)
        row = con.execute("""SELECT m.name, m.server_id, c.title, c.last_page_read_index, c.id FROM mangas m
            LEFT JOIN chapters c ON c.manga_id = m.id AND c.last_read IS NOT NULL
            WHERE m.in_library = 1 ORDER BY c.last_read DESC, m.last_read DESC LIMIT 1""").fetchone()
        # its list of pages is long text, so it's read for this one chapter only
        pages = con.execute("SELECT json_array_length(pages) FROM chapters WHERE id = ? AND json_valid(pages)", (row and row[4],)).fetchone()
        con.close()
    except sqlite3.Error:
        return None
    if not row:
        return None
    name, server, chapter, page, _ = row
    covers = [c for c in KOMIKKU.glob(f"{server.split(':')[0]}*/*/cover.*") if c.parent.name.casefold() == name.casefold()]
    return dict(name=name, chapter=chapter, page=(page or 0) + 1, pages=pages[0] if pages else 0, cover=str(covers[0]) if covers else None)


def last_sketch():
    found = [f for d in (HOME, HOME / "Documents", HOME / "Pictures") for f in d.glob("*.rnote") if f.exists()]
    return max(found, key=lambda f: f.stat().st_mtime, default=None)


class Music:
    """The players that are running: Riff, and the browser while a page has sound or video."""

    def __init__(self, changed):
        self.changed, self.players = changed, {}
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged", None, MPRIS,
                                  Gio.DBusSignalFlags.MATCH_ARG0_NAMESPACE, lambda *_: self.find())
        self.find()

    def _call(self, name, path, iface, method, args=None):
        return self.bus.call_sync(name, path, iface, method, args, None, 0, 1000).unpack()

    def find(self):
        names = self._call("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "ListNames")[0]
        self.players = {n: p for n, p in self.players.items() if n in names}
        for name in names:  # never wait for a player here: a frozen one would freeze the whole interface
            if name.startswith(MPRIS) and name not in self.players:
                Gio.DBusProxy.new(self.bus, 0, None, name, "/org/mpris/MediaPlayer2", MPRIS + ".Player", None, self._found)
        self.changed()

    def _found(self, _source, result):
        try:
            player = Gio.DBusProxy.new_finish(result)
        except GLib.Error:
            return  # it closed again
        self.players = {**self.players, player.get_name(): player}
        player.connect("g-properties-changed", lambda *_: self.changed())
        self.changed()

    @staticmethod
    def _playing(player):
        v = player.get_cached_property("PlaybackStatus")
        return bool(v) and v.unpack() == "Playing"

    @property
    def proxy(self):
        """The one that plays, or else the first one."""
        return max(self.players.values(), key=self._playing, default=None)

    def browser_plays(self):
        return any("chromium" in name and self._playing(p) for name, p in self.players.items())

    def _get(self, key, default):
        v = self.proxy and self.proxy.get_cached_property(key)
        return v.unpack() if v else default

    def now(self):
        meta = self._get("Metadata", {})
        if not meta.get("xesam:title") or self._get("PlaybackStatus", "Stopped") == "Stopped":
            return None
        return dict(title=meta["xesam:title"], artist=", ".join(meta.get("xesam:artist", [])), art=meta.get("mpris:artUrl", ""),
                    length=meta.get("mpris:length", 0) // 1_000_000, playing=self._get("PlaybackStatus", "") == "Playing")

    def position(self, tell):
        """Calls tell(seconds into the song) when the player answers."""
        def answered(bus, result):
            try:
                tell(bus.call_finish(result).unpack()[0] // 1_000_000)
            except GLib.Error:
                pass  # closed, or not answering: the old time stays
        if self.proxy:
            self.bus.call(self.proxy.get_name(), "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties", "Get",
                          GLib.Variant("(ss)", (MPRIS + ".Player", "Position")), None, 0, 1000, None, answered)

    def do(self, method):
        if self.proxy:
            self.proxy.call(method, None, 0, 3000, None, None)
