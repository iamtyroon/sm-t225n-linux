"""The Wi-Fi, Bluetooth and hotspot pages of quick settings."""
import itertools, secrets, string, sys
from gi.repository import Gio, GLib, Gtk

import data
from widgets import box, button, clear, label

WIFI, SHARE = "wlan0", "swlan0"  # the same radio twice; the driver only makes a hotspot on the second
HOTSPOT = "tablet-hotspot"  # its name in NetworkManager
BLUEZ, ADAPTER, AGENT = "org.bluez", "/org/bluez/hci0", "/tablet/agent"
KINDS = {"audio": "headphones", "phone": "smartphone", "computer": "laptop", "input-keyboard": "keyboard", "input-mouse": "mouse", "input-gaming": "gamepad-2"}
PAIR_TIMEOUT = 60  # seconds
AGENT_XML = """<node><interface name="org.bluez.Agent1"><method name="Release"/><method name="Cancel"/>
<method name="RequestPinCode"><arg type="o" direction="in"/><arg type="s" direction="out"/></method>
<method name="DisplayPinCode"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
<method name="RequestPasskey"><arg type="o" direction="in"/><arg type="u" direction="out"/></method>
<method name="DisplayPasskey"><arg type="o" direction="in"/><arg type="u" direction="in"/><arg type="q" direction="in"/></method>
<method name="RequestConfirmation"><arg type="o" direction="in"/><arg type="u" direction="in"/></method>
<method name="RequestAuthorization"><arg type="o" direction="in"/></method>
<method name="AuthorizeService"><arg type="o" direction="in"/><arg type="s" direction="in"/></method></interface></node>"""


OUTPUT = Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_MERGE


def run(args, done):
    """Runs a command without making the interface wait, then done(worked, what it said)."""
    try:
        Gio.Subprocess.new(args, OUTPUT).communicate_utf8_async(None, None, lambda p, result: done(p.get_successful(), p.communicate_utf8_finish(result)[1] or ""))
    except GLib.Error as err:
        done(False, err.message)


def join(name, password, done):
    """Joins a new network. nmcli asks for the password, so that it isn't in the list of running programs. It asks again
    for as long as it is wrong, so the second time is the end."""
    process = Gio.Subprocess.new(["nmcli", "--ask", "-w", "40", "dev", "wifi", "connect", name, "ifname", WIFI], OUTPUT | Gio.SubprocessFlags.STDIN_PIPE)
    process.get_stdin_pipe().write_all(password.encode() + b"\n")
    lines, said = Gio.DataInputStream.new(process.get_stdout_pipe()), []

    def read(stream, result):
        text = stream.read_line_finish_utf8(result)[0]
        if text is None:
            return process.wait_async(None, lambda p, _r: done(p.get_successful(), "\n".join(said)))
        said.append(text)
        if sum("Passwords or" in t for t in said) == 2:
            process.force_exit()
        lines.read_line_async(GLib.PRIORITY_DEFAULT, None, read)
    lines.read_line_async(GLib.PRIORITY_DEFAULT, None, read)


def networks(text):
    """The answer of nmcli as [(name, signal, security, connected)]: each name once, connected first, then the strongest."""
    best = {}
    for line in text.splitlines():
        used, signal, security, name = (line.split(":", 3) + [""] * 3)[:4]
        if name and signal.isdigit():
            new = (name, int(signal), security, used == "*")
            best[name] = max(new, best.get(name, new), key=lambda n: (n[3], n[1]))
    return sorted(best.values(), key=lambda n: (not n[3], -n[1]))


class Radios:
    def __init__(self, shell):
        self.shell, self.page = shell, None
        self.bus = self.pairing = None

    # ---------- shared by the pages ----------
    def start(self, kind, title, on, switched, keys=False):
        """An empty page with a title and a switch. Returns the part for its content."""
        self.kind, self.open, self.busy, self.note, self.shown = kind, None, None, "", None
        look = self.shell.look
        switch = Gtk.Switch(active=on, valign=Gtk.Align.CENTER)
        switch.update_property([Gtk.AccessibleProperty.LABEL], [title])
        switch.connect("state-set", lambda _s, state: switched(state) and False)
        back = button(look.line("arrow-left", 24), lambda: (self.shell.typing and self.shell.keys(False), self.shell._quick()), "pl", tip="Back")
        body = box(vertical=True, gap=8)
        scroll = Gtk.ScrolledWindow(child=body, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True)
        scroll.set_max_content_height(max(300, self.shell.shape()[1] - 260))
        self.page, self.switch = body, switch
        self.shell.panel(box(box(back, label(title, "big", grow=True), switch, gap=10), scroll, vertical=True, gap=14), kind, keys=keys)
        return body

    def here(self, body):
        return self.page is body and self.shell.sheet_kind == self.kind

    def row(self, icon, name, state, act, on=False, more=None):
        look = self.shell.look
        color = "onaccent" if on else "bright"
        text = box(label(name, "b" if on else "", cut=True), *([label(state, "small", cut=True)] if state else []), vertical=True, gap=2, middle=True, grow=True)
        main = button(box(look.line(icon, 22, color), text, gap=14), act, "to", tip=name)
        main.set_hexpand(True)
        return box(main, *([button(look.line("ellipsis", 22, color), more, "pl", tip=f"More about {name}")] if more else []), cls="net on" if on else "net")

    def toggle(self, name, draw):
        self.open = None if self.open == name else name
        self.note = ""
        draw()

    # ---------- Wi-Fi ----------
    def wifi(self):
        def switched(state):
            run(["nmcli", "radio", "wifi", "on" if state else "off"], lambda *_: self.here(body) and self.scan(body))
            if not state:
                self.found = []
                self.draw_wifi(body)
        self.found, self.saved, self.seen, self.order = [], {}, {}, itertools.count()
        body = self.start("wifi", "Wi-Fi", data.wifi_on(), switched, keys=True)
        self.draw_wifi(body)
        self.read(body)
        self.scan(body)
        GLib.timeout_add_seconds(12, lambda: self.here(body) and (self.open or self.busy or self.scan(body) or True) and True)

    def scan(self, body):
        run(["nmcli", "dev", "wifi", "rescan", "ifname", WIFI], lambda *_: GLib.timeout_add(2500, lambda: self.read(body) and False))

    def read(self, body):
        def listed(_ok, text):
            # a row that moves away under a finger joins the wrong network
            self.found = sorted(networks(text), key=lambda n: self.seen.setdefault(n[0], next(self.order)))
            if self.here(body) and not self.open:
                self.draw_wifi(body)

        def saved(_ok, text):
            self.saved = {name: uuid for uuid, kind, name in (line.split(":", 2) for line in text.splitlines() if line.count(":") > 1) if "wireless" in kind and name != HOTSPOT}
            run(["nmcli", "-t", "-e", "no", "-f", "IN-USE,SIGNAL,SECURITY,SSID", "dev", "wifi", "list", "ifname", WIFI, "--rescan", "no"], listed)
        if self.here(body):
            run(["nmcli", "-t", "-e", "no", "-f", "UUID,TYPE,NAME", "con", "show"], saved)

    def draw_wifi(self, body):
        draw = lambda: self.draw_wifi(body)
        clear(body)
        if not self.switch.get_active():
            return body.append(label("Wi-Fi is off.", "muted"))
        if not self.found:
            return body.append(label("Looking for networks\u2026", "muted"))
        for name, signal, security, on in self.found:
            busy, known = self.busy == name, name in self.saved
            state = "Connecting\u2026" if busy else "Connected" if on else "Saved" if known else "Open, no password" if not security else ""
            icon = "wifi" if signal > 60 else "wifi-high" if signal > 35 else "wifi-low"
            menu = lambda name=name: self.toggle(name, draw)
            act = (lambda name=name: self.join(body, name)) if known and not on else menu
            body.append(self.row(icon, name, state, act, on, menu if known else None))
            if self.open == name:
                body.append(self.ask(body, name, security) if not known or self.note else self.manage(body, name, on))

    def ask(self, body, name, security):
        """The place for a password, below the network."""
        if not security:
            warning = label("Anyone can use this network, and see part of what you do on it.", "muted small", cut=True, lines=2, grow=True)
            return box(warning, button("Connect", lambda: self.join(body, name), "btn"), gap=10, cls="under-net")
        entry = Gtk.PasswordEntry(show_peek_icon=True, hexpand=True, placeholder_text="Password")
        go = lambda *_: len(entry.get_text()) > 4 and self.join(body, name, entry.get_text())
        entry.connect("activate", go)
        GLib.idle_add(lambda: entry.grab_focus() and self.shell.keys(True))  # the keyboard goes away when the focus comes after it
        return box(*([label(self.note, "warn")] if self.note else []), box(entry, button("Connect", go, "btn"), gap=10), vertical=True, gap=8, cls="under-net")

    def manage(self, body, name, on):
        def leave():
            self.open = None
            run(["nmcli", "-w", "10", "con", "down", "uuid", self.saved[name]], lambda *_: self.read(body))

        def forget():
            self.open = None
            run(["nmcli", "con", "delete", "uuid", self.saved[name]], lambda *_: self.read(body))
        return box(button("Disconnect", leave, "btn quiet") if on else button("Connect", lambda: self.join(body, name), "btn"), button("Forget", forget, "btn quiet"), gap=10, cls="under-net")

    def join(self, body, name, password=None):
        if self.busy:
            return
        known = self.saved.get(name)
        self.busy, self.open, self.note = name, None, ""
        self.shell.keys(False)
        self.draw_wifi(body)

        def done(ok, text):
            self.busy = None
            self.shell.draw_bar()
            if not ok:
                print("wifi:", text.strip()[-200:], file=sys.stderr)
                secret = "ecret" in text or "password" in text.lower() or "802-11-wireless-security" in text
                self.note = "That password didn't work." if secret else "No connection. Is it close enough?"
                if not self.here(body):
                    self.shell.tell(f"Couldn't connect to {name}", self.note)
            if not self.here(body):
                return
            if not ok and secret:
                self.open = name
                self.draw_wifi(body)
            elif not ok:
                self.draw_wifi(body)
                body.prepend(label(f"{name}: {self.note}", "warn"))
            else:
                self.read(body)

        def fresh(*_):
            join(name, password, tidy) if password else run(["nmcli", "-w", "40", "dev", "wifi", "connect", name, "ifname", WIFI], tidy)

        def tidy(ok, text):
            if ok:
                return done(ok, text)
            run(["nmcli", "con", "delete", "id", name], lambda *_: done(ok, text))  # else the wrong password is kept
        if known and not password:
            run(["nmcli", "-w", "40", "con", "up", "uuid", known, "ifname", WIFI], done)
        elif known:
            run(["nmcli", "con", "delete", "uuid", known], fresh)
        else:
            fresh()

    # ---------- hotspot ----------
    def hotspot(self):
        def switched(state):
            self.busy, self.note = True, ""
            self.draw_hotspot(body)

            def done(ok, text):
                self.busy = None
                if not ok:
                    print("hotspot:", text.strip()[-200:], file=sys.stderr)
                    self.note = "The hotspot didn't start."
                    self.switch.set_active(False) if self.here(body) else self.shell.tell(self.note)
                self.here(body) and self.draw_hotspot(body)
            self.share(done) if state else self.unshare(done)
        body = self.start("hotspot", "Hotspot", data.connection(SHARE) is not None, switched, keys=True)
        self.name = self.password = None

        def read(ok, text):
            if ok and text.count("\n") > 1:
                self.name, self.password = text.splitlines()[:2]
                self.here(body) and self.draw_hotspot(body)
            else:
                self.name, self.password = "Galaxy Tab", "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(10))
                self.save(lambda *_: self.here(body) and self.draw_hotspot(body))
        run(["nmcli", "-s", "-e", "no", "-g", "802-11-wireless.ssid,802-11-wireless-security.psk", "con", "show", HOTSPOT], read)

    def save(self, done):
        """Keeps the name and password in NetworkManager."""
        values = ["802-11-wireless.ssid", self.name, "802-11-wireless-security.psk", self.password]
        run(["nmcli", "con", "modify", HOTSPOT, *values], lambda ok, text: done(ok, text) if ok else run(
            ["nmcli", "con", "add", "type", "wifi", "con-name", HOTSPOT, "ifname", SHARE, "autoconnect", "no", "ssid", self.name, "802-11-wireless.mode", "ap", "802-11-wireless-security.key-mgmt", "wpa-psk",
             "802-11-wireless-security.proto", "rsn", "802-11-wireless-security.pairwise", "ccmp", "ipv4.method", "shared", "ipv4.addresses", "10.42.0.1/24", "ipv6.method", "disabled", *values], done))

    def share(self, done):
        """One radio can only be on one channel, so the hotspot takes that of the Wi-Fi."""
        def found(_ok, text):
            now = next((int(line[2:]) for line in text.splitlines() if line.startswith("*:") and line[2:].isdigit()), 6)
            run(["nmcli", "con", "modify", HOTSPOT, "802-11-wireless.band", "bg" if now < 15 else "a", "802-11-wireless.channel", str(now)], managed)

        def managed(*_):
            run(["nmcli", "dev", "set", SHARE, "managed", "yes", "autoconnect", "no"], lambda *_: GLib.timeout_add(1500, lambda: run(["nmcli", "-w", "20", "con", "up", HOTSPOT], done)))
        run(["nmcli", "-t", "-f", "IN-USE,CHAN", "dev", "wifi", "list", "ifname", WIFI, "--rescan", "no"], found)

    def unshare(self, done):
        run(["nmcli", "-w", "10", "con", "down", HOTSPOT], lambda *_: run(["nmcli", "dev", "set", SHARE, "managed", "no"], done))

    def draw_hotspot(self, body):
        clear(body)
        on, net = data.connection(SHARE) is not None, data.connection(WIFI)
        body.append(label(self.note, "warn") if self.note else label("Working\u2026" if self.busy else "Other devices can join it now." if on else "Lets other devices use the tablet's internet.", "muted", cut=True, lines=2))
        if self.name is None:
            return
        body.append(label(f"Internet comes from {net}." if net else "The tablet has no internet to share right now.", "muted", cut=True, lines=2))
        name, password = Gtk.Entry(text=self.name, hexpand=True, max_length=30), Gtk.Entry(text=self.password, hexpand=True, max_length=60)

        def keep():
            new = name.get_text().strip(), password.get_text().strip()
            if not new[0] or len(new[1]) < 8 or not new[1].isascii():
                self.note = "It needs a name, and a password of 8 letters or more."
                return self.draw_hotspot(body)
            (self.name, self.password), self.note = new, ""
            self.shell.keys(False)

            def saved(ok, text):
                if not ok:
                    self.note = "That couldn't be saved."
                elif data.connection(SHARE):  # start again with the new ones
                    return self.unshare(lambda *_: self.share(lambda *_: self.here(body) and self.draw_hotspot(body)))
                self.here(body) and self.draw_hotspot(body)
            self.save(saved)
        for title, entry in (("Name", name), ("Password", password)):
            text = label(title)
            text.set_size_request(100, -1)
            text.set_xalign(0)
            entry.update_property([Gtk.AccessibleProperty.LABEL], [title])
            tap = Gtk.GestureClick(propagation_phase=Gtk.PropagationPhase.CAPTURE)
            tap.connect("pressed", lambda *_: GLib.idle_add(self.shell.keys, True))
            entry.add_controller(tap)
            entry.connect("activate", lambda *_: keep())
            body.append(box(text, entry, gap=12))
        save = button("Save", keep, "btn quiet")
        save.set_halign(Gtk.Align.END)
        body.append(save)

    # ---------- Bluetooth ----------
    def call(self, path, iface, method, args=None, done=None, timeout=5000):
        """Asks the Bluetooth service, then done(worked, error or answer)."""
        def finished(bus, result):
            try:
                answer = bus.call_finish(result)
            except GLib.Error as err:
                return done and done(False, err.message)
            done and done(True, answer)
        self.bus.call(BLUEZ, path, iface, method, args, None, Gio.DBusCallFlags.NONE, timeout, None, finished)

    def set(self, path, iface, name, value, done=None):
        self.call(path, "org.freedesktop.DBus.Properties", "Set", GLib.Variant("(ssv)", (iface, name, value)), done)

    def bluetooth(self):
        if not self.bus:
            self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
            self.bus.register_object(AGENT, Gio.DBusNodeInfo.new_for_xml(AGENT_XML).interfaces[0], self.agent)
        self.call("/org/bluez", "org.bluez.AgentManager1", "RegisterAgent", GLib.Variant("(os)", (AGENT, "KeyboardDisplay")))
        look = lambda *_: self.call(ADAPTER, "org.bluez.Adapter1", "StartDiscovery")
        body = self.start("bluetooth", "Bluetooth", data.bluetooth_on(), lambda state: self.set(ADAPTER, "org.bluez.Adapter1", "Powered", GLib.Variant("b", state), look) or self.read_blue(body))
        self.seen, self.order = {}, itertools.count()
        look()
        self.read_blue(body)

        def again():
            if self.here(body):
                self.read_blue(body)
                return True
            if self.shell.sheet_kind != "bluetooth":  # searching takes power, and slows Wi-Fi down
                self.call(ADAPTER, "org.bluez.Adapter1", "StopDiscovery")
            return False
        GLib.timeout_add(1500, again)

    def read_blue(self, body):
        def read(ok, answer):
            if not self.here(body):
                return
            found = []
            for path, ifaces in (answer.unpack()[0] if ok else {}).items():
                d = ifaces.get("org.bluez.Device1")
                if d and (d.get("Paired") or d.get("Name")):  # the rest are nameless beacons
                    self.seen.setdefault(path, next(self.order))
                    kind = next((icon for start, icon in KINDS.items() if d.get("Icon", "").startswith(start)), "bluetooth")
                    found.append((not d.get("Connected"), not d.get("Paired"), self.seen[path], path, d.get("Alias", ""), kind))
            self.devices = sorted(found)
            self.draw_blue(body)
        self.call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects", done=read)

    def draw_blue(self, body):
        now = self.switch.get_active(), self.devices, self.open, self.busy, self.note
        if now == self.shown:
            return  # a row that is redrawn under a finger doesn't get the tap
        self.shown = now
        clear(body)
        if not now[0]:
            return body.append(label("Bluetooth is off.", "muted"))
        if self.note:
            body.append(label(self.note, "warn", cut=True, lines=3))
        for away, new, _order, path, name, icon in self.devices:
            menu = lambda path=path: self.toggle(path, lambda: self.draw_blue(body))
            state = "Connecting\u2026" if self.busy == path else "" if new else "Paired" if away else "Connected"
            body.append(self.row(icon, name, state, (lambda path=path, new=new, name=name: self.link(body, path, new, name)) if away else menu, not away, None if new else menu))
            if self.open == path and not new:
                body.append(box(button("Connect" if away else "Disconnect", (lambda path=path, name=name: self.link(body, path, False, name)) if away else lambda path=path: self.leave(body, path), "btn" if away else "btn quiet"),
                                button("Forget", lambda path=path: self.leave(body, path, True), "btn quiet"), gap=10, cls="under-net"))
        body.append(label("Looking for devices. Put the other one in pairing mode.", "muted small", cut=True, lines=2))

    def leave(self, body, path, forget=False):
        self.open = None
        after = lambda *_: self.read_blue(body)
        if forget:
            self.call(ADAPTER, "org.bluez.Adapter1", "RemoveDevice", GLib.Variant("(o)", (path,)), after)
        else:
            self.call(path, "org.bluez.Device1", "Disconnect", None, after)

    def link(self, body, path, new, name):
        """Pairs a new device, then connects it."""
        if self.busy:
            return
        self.busy, self.open, self.note, self.pairing = path, None, "", path if new else None
        self.draw_blue(body)

        def end(ok, text):
            self.busy = self.pairing = None
            if not ok:
                print("bluetooth:", text, file=sys.stderr)
                self.note = f"Couldn't connect to {name}. Is it on, close, and in pairing mode?"
                self.here(body) or self.shell.tell(self.note)
            self.here(body) and self.read_blue(body)

        def paired(ok, text):
            if not ok and "AlreadyExists" not in str(text):
                return end(ok, text)
            self.set(path, "org.bluez.Device1", "Trusted", GLib.Variant("b", True))  # it may connect by itself from now on
            # a phone is paired, but has nothing to connect to
            self.call(path, "org.bluez.Device1", "Connect", None, lambda ok, text: end(ok or new and "rofile" in str(text), text), PAIR_TIMEOUT * 1000)
        self.call(path, "org.bluez.Device1", "Pair", None, paired, PAIR_TIMEOUT * 1000) if new else paired(True, "")

    def agent(self, _bus, _sender, _path, _iface, method, args, reply):
        """Questions while pairing. Only the device that was just tapped gets a yes."""
        args = args.unpack()
        if args and args[0] != self.pairing:
            return reply.return_dbus_error("org.bluez.Error.Rejected", "Nobody asked for this device")
        if method in ("DisplayPasskey", "DisplayPinCode"):
            self.shell.tell("Type this on the other device", f"{args[1]:06}" if method == "DisplayPasskey" else args[1], kind="pair")
        elif method == "RequestConfirmation":
            self.shell.tell("Pairing", f"The other device should show {args[1]:06}. If not, cancel it there.", kind="pair")
        answers = {"RequestPinCode": GLib.Variant("(s)", ("0000",)), "RequestPasskey": GLib.Variant("(u)", (0,))}
        reply.return_value(answers.get(method))


if __name__ == "__main__":
    assert networks("*:40::A\n :90:WPA2:A\n :70:WPA2:b:c\n :10::\n :80::D\nbroken") == [("A", 40, "", True), ("D", 80, "", False), ("b:c", 70, "WPA2", False)]
    print("ok")
