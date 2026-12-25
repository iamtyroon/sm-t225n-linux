"""What the home cards show: memory, battery, the song playing, the last manga and the last drawing."""
import os, re, sqlite3, subprocess
from pathlib import Path
from gi.repository import Gio, GLib

HOME = Path.home()
KOMIKKU = HOME / ".var/app/info.febvre.Komikku/data"
MPRIS = "org.mpris.MediaPlayer2"


def battery():
    for d in Path("/sys/class/power_supply").glob("*"):
        try:
            return int((d / "capacity").read_text()), (d / "status").read_text().strip() == "Charging"
        except (OSError, ValueError):
            continue
    return None


def _number(command, pattern):
    """The first match in what a command prints, or None if the command is missing or fails."""
    try:
        found = re.search(pattern, subprocess.run(command.split(), capture_output=True, text=True, timeout=1).stdout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return int(found[1]) if found else None


def volume():
    return _number("pactl get-sink-volume @DEFAULT_SINK@", r"(\d+)%")


def brightness():
    return _number("brightnessctl -m -c backlight", r"(\d+)%")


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
    size = {p: _pss(p) for p in parent}
    apps = dict.fromkeys(pids, 0)
    for p in parent:
        owner = p
        while owner in parent and owner not in apps:
            owner = parent[owner]
        if owner in apps:
            apps[owner] += size[p]
    fake = os.environ.get("SHELL_TOTAL_MB")  # the PC preview counts its own programs against the tablet's memory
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
    """The player that is running, if any (Riff on this tablet)."""

    def __init__(self, changed):
        self.changed, self.proxy = changed, None
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged", None, MPRIS,
                                  Gio.DBusSignalFlags.MATCH_ARG0_NAMESPACE, lambda *_: self.find())
        self.find()

    def _call(self, name, path, iface, method, args=None):
        return self.bus.call_sync(name, path, iface, method, args, None, 0, 1000).unpack()

    def find(self):
        names = self._call("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "ListNames")[0]
        name = next((n for n in names if n.startswith(MPRIS)), None)
        self.proxy = None
        if name:  # never wait for the player here: a frozen one would freeze the whole interface
            Gio.DBusProxy.new(self.bus, 0, None, name, "/org/mpris/MediaPlayer2", MPRIS + ".Player", None, self._found)
        self.changed()

    def _found(self, _source, result):
        try:
            self.proxy = Gio.DBusProxy.new_finish(result)
        except GLib.Error:
            return  # it closed again
        self.proxy.connect("g-properties-changed", lambda *_: self.changed())
        self.changed()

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
