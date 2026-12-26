"""Apps from Flathub: the ones built for this processor that say they fit a touch screen. Installing needs no password, because
they are kept in the home folder."""
import json, re, threading, urllib.parse, urllib.request
from pathlib import Path

import themes

API, REMOTE = "https://flathub.org/api/v2/", "flathub"
ALWAYS = [dict(filterType="arches", value="aarch64"), dict(filterType="isMobileFriendly", value="true"), dict(filterType="type", value="desktop-application")]
KINDS = [("All", None), ("Games", "game"), ("Internet", "network"), ("Music and video", "audiovideo"), ("Pictures", "graphics"), ("Office", "office"), ("Learning", "education"), ("Tools", "utility"), ("System", "system")]


# a camera without a driver, other app stores, and tools for a desktop that isn't here
USELESS = {"org.gnome.Snapshot", "io.github.kolunmi.Bazaar", "com.mattjakeman.ExtensionManager", "io.gitlab.adhami3310.Impression"}


def wanted(app_id):
    return app_id not in USELESS and not Path(f"/usr/share/applications/{app_id}.desktop").exists()  # those came with the tablet


def search(words="", kind=None, page=1):
    """(apps, number of pages)"""
    filters = ALWAYS + ([dict(filterType="main_categories", value=kind)] if kind else [])
    body = dict(query=words, filters=filters, page=page, hits_per_page=24) | ({} if words else dict(sort=["installs_last_month:desc"]))
    request = urllib.request.Request(API + "search?locale=en", json.dumps(body).encode(), {"Content-Type": "application/json", "User-Agent": "tablet-store"})
    with urllib.request.urlopen(request, timeout=20) as r:
        d = json.load(r)
    return [dict(id=h["app_id"], name=h["name"], summary=h["summary"] or "", icon=h["icon"] or "", maker=h.get("developer_name") or "", checked=bool(h.get("verification_verified"))) for h in d["hits"] if wanted(h["app_id"])], d["totalPages"]


def details(app_id):
    d = json.loads(themes.fetch(API + "appstream/" + urllib.parse.quote(app_id)))
    size = json.loads(themes.fetch(API + "summary/" + urllib.parse.quote(app_id)))
    text = re.sub(r"<li>\s*", "\u2022 ", d.get("description") or "")
    text = re.sub(r"\s*\n\s*", " ", text)
    text = re.sub(r"</(p|li|ul|ol)>\s*", "\n", text)
    text = re.sub(r"\n{2,}", "\n", re.sub(r"<[^>]+>", "", text)).strip()
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&#39;", "'")):
        text = text.replace(a, b)
    shots = []
    for s in (d.get("screenshots") or [])[:5]:
        sizes = sorted((z for z in s.get("sizes", []) if z.get("scale") in ("1x", None)), key=lambda z: abs(int(z["width"]) - 620))
        if sizes:
            shots.append(sizes[0]["src"])
    return dict(text=text, shots=shots, size=size.get("download_size") or 0, licence=d.get("project_license") or "")


class Apps:
    """What is installed, and installing. The work happens in threads; tell(...) comes back in the main one."""

    def __init__(self):
        import gi
        gi.require_version("Flatpak", "1.0")
        from gi.repository import Flatpak, Gio, GLib
        self.F, self.Gio, self.GLib = Flatpak, Gio, GLib
        self.home = Flatpak.Installation.new_user()
        self.busy = {}  # app id: (Gio.Cancellable)

    def installed(self):
        """{app id: (name, size in bytes)}"""
        self.home.drop_caches()
        return {r.get_name(): (r.get_appdata_name() or r.get_name(), r.get_installed_size()) for r in self.home.list_installed_refs_by_kind(self.F.RefKind.APP)}

    def updates(self):
        """Ids of the apps with something newer. Asks the internet."""
        return [r.get_name() for r in self.home.list_installed_refs_for_update() if r.get_kind() == self.F.RefKind.APP]

    def run(self, what, app_id, tell):
        """what: install, update or remove. Calls tell(part done, None), and at the end tell(1, "" or what went wrong)."""
        if app_id in self.busy:
            return
        stop = self.busy[app_id] = self.Gio.Cancellable()
        say = lambda part, end=None: self.GLib.idle_add(lambda: tell(part, end) and False)

        def work():
            error = ""
            try:
                home = self.F.Installation.new_user()  # its own: they may not be shared between threads
                t = self.F.Transaction.new_for_installation(home)
                ref = f"app/{app_id}/{self.F.get_default_arch()}/stable"
                if what == "install":
                    self.remote(home)
                    t.add_install(REMOTE, ref, None)
                elif what == "update":
                    t.add_update(home.get_current_installed_app(app_id, None).format_ref(), None, None)
                else:
                    t.add_uninstall(home.get_current_installed_app(app_id, None).format_ref())
                steps, far = [0, 1], [0]

                def new(t, _op, progress):
                    steps[0], steps[1] = steps[0] + 1, max(1, len(t.get_operations()))
                    progress.set_update_frequency(300)

                    def changed(p):  # more parts may turn up on the way; the number never goes back
                        far[0] = max(far[0], min(.99, (steps[0] - 1 + p.get_progress() / 100) / steps[1]))
                        say(far[0])
                    progress.connect("changed", changed)
                t.connect("new-operation", new)
                t.connect("choose-remote-for-ref", lambda *_: 0)
                t.connect("operation-error", lambda _t, op, _err, how: bool(int(how) & 1))  # an optional part (a language) may fail
                t.run(stop)
                if what == "remove":  # and what only this app needed
                    rest = self.F.Transaction.new_for_installation(home)
                    for r in home.list_unused_refs(None, None):
                        rest.add_uninstall(r.format_ref())
                    if not rest.is_empty():
                        rest.run(None)
            except self.GLib.Error as err:
                error = "Stopped." if stop.is_cancelled() else plain(err.message)
            self.busy.pop(app_id, None)
            say(1, error)
        threading.Thread(target=work, daemon=True).start()

    def remote(self, home):
        """Makes sure Flathub is known."""
        if not any(r.get_name() == REMOTE for r in home.list_remotes()):
            data = themes.fetch("https://dl.flathub.org/repo/flathub.flatpakrepo", 100_000)
            home.add_remote(self.F.Remote.new_from_file(REMOTE, self.GLib.Bytes.new(data)), True, None)


def plain(message):
    low = message.lower()
    if "space" in low:
        return "There isn't enough space for it."
    if any(w in low for w in ("resolve", "connect", "network", "timed out", "unreachable")):
        return "No connection to Flathub."
    return message[:160]
