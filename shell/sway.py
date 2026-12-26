"""Talks to sway: which windows are open, and asking it to move, focus or close them."""
import json, os, socket, struct
from gi.repository import GLib

COMMAND, WORKSPACES, SUBSCRIBE, OUTPUTS, TREE = 0, 1, 2, 3, 4
HEAD = struct.Struct("=6sII")


def _connect():
    s = socket.socket(socket.AF_UNIX)
    s.connect(os.environ["SWAYSOCK"])
    return s


def _read(s, n):
    data = b""
    while len(data) < n:
        part = s.recv(n - len(data))
        if not part:
            raise ConnectionError("sway closed the connection")
        data += part
    return data


def _ask(s, kind, payload=""):
    raw = payload.encode()
    s.sendall(HEAD.pack(b"i3-ipc", len(raw), kind) + raw)
    return _answer(s)


def _answer(s):
    _, size, _ = HEAD.unpack(_read(s, HEAD.size))
    return json.loads(_read(s, size))


class Sway:
    def __init__(self, on_event):
        self.sock, self.events = _connect(), _connect()
        _ask(self.events, SUBSCRIBE, '["window", "workspace"]')
        GLib.io_add_watch(self.events.fileno(), GLib.IO_IN | GLib.IO_HUP, self._event, on_event)

    def _event(self, _fd, _cond, on_event):
        try:
            on_event(_answer(self.events))
        except ConnectionError:
            return False
        return True

    def do(self, command):
        return _ask(self.sock, COMMAND, command)

    def turned(self):
        """How far the screen is turned, in degrees."""
        now = _ask(self.sock, OUTPUTS)[0]["transform"]
        return int(now) if now.isdigit() else 0

    def state(self):
        """(current workspace name, windows in the order they appear, left to right)."""
        windows = []

        def walk(node, ws):
            if node["type"] == "workspace":
                ws = node["name"]
            if node.get("pid") and node["type"] in ("con", "floating_con"):
                windows.append(dict(id=node["id"], pid=node["pid"], ws=ws, title=node["name"] or "", x=node["rect"]["x"],
                                    app=node.get("app_id") or "", floating=node["type"] == "floating_con", full=node["fullscreen_mode"] > 0, focused=node["focused"]))
            for child in node["nodes"] + node["floating_nodes"]:
                walk(child, ws)

        walk(_ask(self.sock, TREE), None)
        current = next((w["name"] for w in _ask(self.sock, WORKSPACES) if w["focused"]), "home")
        for w in windows:  # a floating window beside others of the same app is a dialog; alone, it is the app
            w["dialog"] = w["floating"] and any(o["pid"] == w["pid"] and o["id"] != w["id"] and o["id"] < w["id"] for o in windows)
        return current, sorted(windows, key=lambda w: w["x"])
