"""Colors, icons and sizes. Everything is drawn in the colors of the theme."""
import json, math, re, subprocess
from pathlib import Path
import cairo
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Rsvg

import icons, themes

LINES = json.loads((themes.ASSETS / "icons.json").read_text(encoding="utf-8"))
# GNOME apps only know nine accent colors; the nearest one is chosen
ACCENTS = dict(blue="#3584e4", teal="#2190a4", green="#3a944a", yellow="#c88800", orange="#ed5b00", red="#e62d42", pink="#d56199", purple="#9141ac", slate="#6f8396")


def rgb(c):
    return [int(c[i:i + 2], 16) for i in (1, 3, 5)]


def mix(a, b, part):
    """part of b mixed into a."""
    return "#" + "".join(f"{round(x * (1 - part) + y * part):02x}" for x, y in zip(rgb(a), rgb(b)))


class Look:
    def __init__(self, tell=True):
        """tell: also pass the colors on to the other apps."""
        self.tell = tell
        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self.css, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        self.use()

    def use(self):
        """Takes on the theme that was chosen last."""
        self.name, self.theme = themes.chosen()
        self.cache = {}
        c = self.theme["colors"]
        bg, bright = c["background"], c["bright_foreground"]
        self.colors = dict(bg=bg, dark=c["dark_background"], darker=c["darker_background"], bright=bright, sel=c["selection"], accent=c["accent"], onaccent="#ffffff" if themes.light(c["accent"]) < .5 else mix(c["accent"], "#000000", .82),
                           red=c["red"], orange=c["orange"], yellow=c["yellow"], green=c["green"], magenta=c["magenta"], blue=c.get("blue", c["accent"]), white="#ffffff",
                           card=mix(bg, bright, .07), hair=mix(bg, bright, .14), quiet=mix(bg, bright, .66), closebg=mix(c["dark_background"], c["red"], .24), here=mix(c["darker_background"], c["accent"], .16))
        self.css.load_from_string("".join(f"@define-color {k} {v};\n" for k, v in self.colors.items()) + CSS)
        if self.tell:
            self.tell_apps(c)

    def tell_apps(self, c):
        """Give the real apps matching colors: dark or light and an accent for GNOME apps, the full palette for Qt ones."""
        dark = self.theme["mode"] == "dark"
        gs = Gio.Settings.new("org.gnome.desktop.interface")
        gs.set_string("color-scheme", "prefer-dark" if dark else "prefer-light")
        gs.set_string("accent-color", min(ACCENTS, key=lambda k: sum((x - y) ** 2 for x, y in zip(rgb(ACCENTS[k]), rgb(c["accent"])))))
        k = self.colors
        one = lambda b, alt: (f"BackgroundNormal={b}\nBackgroundAlternate={alt}\nForegroundNormal={k['bright']}\nForegroundInactive={k['quiet']}\nForegroundActive={k['accent']}\n"
                              f"ForegroundLink={k['accent']}\nForegroundVisited={k['quiet']}\nForegroundNegative={k['red']}\nForegroundNeutral={k['yellow']}\nForegroundPositive={k['green']}\n"
                              f"DecorationFocus={k['accent']}\nDecorationHover={k['accent']}\n")
        groups = dict(Window=(k["dark"], k["darker"]), View=(k["bg"], k["card"]), Button=(k["card"], k["hair"]), Header=(k["darker"], k["dark"]), Tooltip=(k["card"], k["hair"]), Complementary=(k["darker"], k["dark"]))
        gtk = Path(GLib.get_user_config_dir()) / "gtk-4.0"
        gtk.mkdir(parents=True, exist_ok=True)
        (gtk / "settings.ini").write_text("[Settings]\ngtk-decoration-layout=:\n")  # the shell has its own Close button
        (gtk / "gtk.css").write_text(":root {" + "".join(f"--{n}: {v};" for n, v in {
            "accent-bg-color": k["accent"], "accent-fg-color": k["onaccent"], "accent-color": k["accent"], "window-bg-color": k["bg"], "window-fg-color": k["bright"],
            "view-bg-color": k["dark"], "view-fg-color": k["bright"], "headerbar-bg-color": k["dark"], "headerbar-fg-color": k["bright"], "sidebar-bg-color": k["darker"],
            "sidebar-fg-color": k["bright"], "card-bg-color": k["card"], "card-fg-color": k["bright"], "popover-bg-color": k["card"], "popover-fg-color": k["bright"], "dialog-bg-color": k["card"], "dialog-fg-color": k["bright"]}.items()) + "}\n")
        text = "".join(f"[Colors:{g}]\n{one(*v)}\n" for g, v in groups.items())
        text += f"[Colors:Selection]\n{one(k['accent'], k['accent']).replace('ForegroundNormal=' + k['bright'], 'ForegroundNormal=' + k['onaccent'])}\n[General]\nColorScheme=Tablet\n[Icons]\nTheme={'breeze-dark' if dark else 'breeze'}\n"
        (Path(GLib.get_user_config_dir()) / "kdeglobals").write_text(text)
        mako = Path(GLib.get_user_config_dir()) / "mako"
        mako.mkdir(exist_ok=True)
        (mako / "config").write_text(f"font=Adwaita Sans 11\nanchor=top-center\nwidth=460\nheight=160\nmargin=10\npadding=14\nborder-size=1\nborder-radius=22\ndefault-timeout=6000\nlayer=overlay\n"
                                     f"background-color={k['card']}\ntext-color={k['bright']}\nborder-color={k['hair']}\nprogress-color=over {k['here']}\non-touch=dismiss\n[urgency=critical]\nborder-color={k['red']}\ndefault-timeout=0\n")
        try:
            subprocess.Popen(["makoctl", "reload"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass  # no notifications in a preview without mako

    def drawn(self, key, w, h, draw):
        """A picture that is drawn once and then kept."""
        if key not in self.cache:
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
            draw(cairo.Context(surface))
            surface.flush()
            self.cache[key] = Gdk.MemoryTexture.new(w, h, Gdk.MemoryFormat.B8G8R8A8_PREMULTIPLIED, GLib.Bytes.new(bytes(surface.get_data())), surface.get_stride())
        return self.cache[key]

    @staticmethod
    def image(texture, size):
        pic = Gtk.Image.new_from_paintable(texture)
        pic.set_pixel_size(size)
        pic.set_can_target(False)
        return pic

    def app(self, icon, size):
        """An app's icon: one of ours by name from the pack of the theme, or whatever the app came with, on a tile."""
        name = icon if isinstance(icon, str) else icon.to_string() if icon else ""
        draw = (lambda cr: packed(cr, icon, 0, 0, size, self.theme)) if icons.has(icon) else lambda cr: tile(cr, size, icon, self.colors, self.theme["mode"] == "dark")
        return self.image(self.drawn(("app", name, size), size, size, draw), size)

    def line(self, name, size=24, color="bright"):
        return self.image(self.drawn((name, size, color), size, size, lambda cr: symbol(cr, name, 0, 0, size, self.colors[color])), size)

    def battery(self, level, charging, low):
        """A battery filled as far as the real one, with the percentage in it. Green while charging, red when low."""
        k, w, h = self.colors, 44, 18
        color = k["green"] if charging else k["red"] if low else k["bright"]

        def draw(cr):
            def shape(x, y, ww, hh, r):
                cr.new_path()
                for cx, cy, a in ((x + ww - r, y + r, -.5), (x + ww - r, y + hh - r, 0), (x + r, y + hh - r, .5), (x + r, y + r, 1)):
                    cr.arc(cx, cy, r, a * math.pi, (a + .5) * math.pi)
                cr.close_path()
            body = w - 5
            shape(0, 0, body, h, 5.5)
            cr.save()
            cr.clip()
            paint(cr, mix(k["darker"], color, .42))
            cr.paint()
            paint(cr, color)
            cr.rectangle(0, 0, body * level / 100, h)
            cr.fill()
            cr.restore()
            shape(body + 1.5, h * .3, 2.5, h * .4, 1.2)
            paint(cr, color if level > 97 else mix(k["darker"], color, .42))
            cr.fill()
            under = color if level >= 40 else mix(k["darker"], color, .42)  # what the number is on
            ink = "#ffffff" if themes.light(under) < .5 else "#000000"
            cr.select_font_face("Adwaita Sans", 0, 1)
            cr.set_font_size(12.5)
            size = cr.text_extents(str(level))
            bolt = 9 if charging else 0
            x = (body - size.x_advance - bolt) / 2
            cr.move_to(x, h / 2 + 4.5)
            paint(cr, ink)
            cr.show_text(str(level))
            if charging:
                x += size.x_advance + 1.5
                for i, (px, py) in enumerate(((4.6, 0), (0, 5.6), (3.2, 5.6), (2.4, 10), (7, 4.2), (3.8, 4.2))):
                    (cr.line_to if i else cr.move_to)(x + px, h / 2 - 5 + py)
                cr.close_path()
                cr.fill()
        pic = Gtk.Picture(paintable=self.drawn(("battery", level, charging, low), w, h, draw), content_fit=Gtk.ContentFit.SCALE_DOWN, can_target=False, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        pic.update_property([Gtk.AccessibleProperty.LABEL], [f"Battery {level}%" + (", charging" if charging else "")])
        return pic

    def wallpaper(self, w, h):
        """The wallpaper, cut to exactly this size so drawing it costs nothing later."""
        file = themes.wallpaper(self.name, self.theme)
        try:
            return file and shade(GdkPixbuf.Pixbuf.new_from_file(str(file)), w, h, self.colors["darker"])
        except GLib.Error:
            return None


def paint(cr, color, alpha=1.0):
    r, g, b = rgb(color)
    cr.set_source_rgba(r / 255, g / 255, b / 255, alpha)


def squircle(cr, x, y, s):
    """The rounded square of phone icons: its corners start turning earlier than a plain round corner."""
    r = s * .32
    cr.new_path()
    for px, py, ax, ay, bx, by in ((x + s, y, -1, 0, 0, 1), (x + s, y + s, 0, -1, -1, 0), (x, y + s, 1, 0, 0, -1), (x, y, 0, 1, 1, 0)):
        cr.line_to(px + ax * r, py + ay * r)
        cr.curve_to(px + ax * r * .28, py + ay * r * .28, px + bx * r * .28, py + by * r * .28, px + bx * r, py + by * r)
    cr.close_path()


def render(cr, svg, x, y, size):
    spot = Rsvg.Rectangle()
    spot.x, spot.y, spot.width, spot.height = x, y, size, size
    Rsvg.Handle.new_from_data(svg.encode()).render_document(cr, spot)


def packed(cr, icon, x, y, size, theme):
    """One of our icons. The packs leave some room around theirs; here the space is already there."""
    more = size * .03
    render(cr, icons.svg(icon, theme), x - more, y - more, size + 2 * more)


def symbol(cr, name, x, y, size, color, width=2):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{LINES[name]}</svg>'
    render(cr, svg, x, y, size)


def tile(cr, size, icon, k, dark):
    edge = max(1, size * .03)
    s = size - 2 * edge
    squircle(cr, edge, edge, s)
    paint(cr, mix(k["bg"], "#ffffff", .16) if dark else "#ffffff")
    cr.fill()
    pix = own_icon(icon, round(size * .74))
    if pix:
        Gdk.cairo_set_source_pixbuf(cr, pix, (size - pix.get_width()) / 2, (size - pix.get_height()) / 2)
        cr.paint()
    else:
        symbol(cr, "package", size * .24, size * .24, size * .52, k["bright"])
    squircle(cr, edge, edge, s)  # a thin bright edge, as if light falls on it
    cr.set_line_width(max(1, size * .015))
    cr.set_source_rgba(1, 1, 1, .13)
    cr.stroke()


def own_icon(icon, size):
    """The picture an app came with, or None."""
    try:
        if isinstance(icon, Gio.FileIcon):
            path = icon.get_file().get_path()
        elif icon:
            found = Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).lookup_by_gicon(icon, size, 1, Gtk.TextDirection.LTR, 0).get_file()
            path = found and found.get_path()
        else:
            return None
        return path and "image-missing" not in path and GdkPixbuf.Pixbuf.new_from_file_at_size(path, size, size) or None
    except GLib.Error:
        return None


def fitted(pix, w, h):
    """Scales and crops a picture to fill w x h."""
    s = max(w / pix.get_width(), h / pix.get_height())
    pix = pix.scale_simple(max(w, round(pix.get_width() * s)), max(h, round(pix.get_height() * s)), GdkPixbuf.InterpType.BILINEAR)
    return pix.new_subpixbuf((pix.get_width() - w) // 2, (pix.get_height() - h) // 2, w, h)


def cover(pix, w, h):
    return Gdk.Texture.new_for_pixbuf(fitted(pix, w, h))


def shade(pix, w, h, dark, flip=False):
    """A wallpaper, darker at the top and bottom so the clock and the names of the apps stay readable."""
    pix = fitted(pix, w, h)
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    cr = cairo.Context(surface)
    Gdk.cairo_set_source_pixbuf(cr, pix, 0, 0)
    cr.paint()
    fall = cairo.LinearGradient(0, 0, 0, h)
    for at, a in ((0, .62), (.09, .22), (.3, .12), (.7, .16), (1, .7)):
        fall.add_color_stop_rgba(at, *(v / 255 for v in rgb(dark)), a)
    cr.set_source(fall)
    cr.paint()
    surface.flush()
    return Gdk.MemoryTexture.new(w, h, Gdk.MemoryFormat.B8G8R8X8, GLib.Bytes.new(bytes(surface.get_data())), surface.get_stride())


def thumbnail(theme, pix, w, h):
    """How the tablet looks with this theme: a small home screen over its wallpaper."""
    c = theme["colors"]
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surface)
    u = w / 300
    rounded = lambda x, y, ww, hh, r: (cr.new_path(), cr.arc(x + ww - r, y + r, r, -math.pi / 2, 0), cr.arc(x + ww - r, y + hh - r, r, 0, math.pi / 2),
                                       cr.arc(x + r, y + hh - r, r, math.pi / 2, math.pi), cr.arc(x + r, y + r, r, math.pi, math.pi * 1.5), cr.close_path())
    rounded(0, 0, w, h, 12 * u)
    cr.clip()
    if pix:
        Gdk.cairo_set_source_pixbuf(cr, fitted(pix, w, h), 0, 0)
        cr.paint()
        paint(cr, c["darker_background"], .22)
    else:
        paint(cr, c["background"])
    cr.paint()
    paint(cr, c["bright_foreground"])  # the clock
    cr.select_font_face("Adwaita Sans", 0, 1)
    cr.set_font_size(38 * u)
    cr.move_to(16 * u, 50 * u)
    cr.show_text("10:09")
    for x, bars in ((160, ((0, 70, "accent"), (1, 96, "bright_foreground"), (2, 52, "bright_foreground"))),):  # a widget
        rounded(x * u, 18 * u, 124 * u, 62 * u, 9 * u)
        paint(cr, c["background"], .92)
        cr.fill()
        for i, long, color in bars:
            rounded((x + 12) * u, (31 + i * 14) * u, long * u, 6 * u, 3 * u)
            paint(cr, c[color], 1 if i < 2 else .5)
            cr.fill()
    for i, icon in enumerate(("browser", "music", "manga", "sketch", "notes", "weather", "settings")):
        packed(cr, icon, (16 + i * 39.5) * u, 100 * u, 32 * u, theme)
    rounded(90 * u, h - 44 * u, 120 * u, 34 * u, 12 * u)  # the dock
    paint(cr, c["background"], .82)
    cr.fill()
    for i, icon in enumerate(("store", "files", "clock")):
        packed(cr, icon, (101 + i * 35) * u, h - 40 * u, 26 * u, theme)
    surface.flush()
    return Gdk.MemoryTexture.new(w, h, Gdk.MemoryFormat.B8G8R8A8_PREMULTIPLIED, GLib.Bytes.new(bytes(surface.get_data())), surface.get_stride())


CSS = """
* { font-family: "Adwaita Sans"; font-size: 15px; -gtk-icon-shadow: none; }
window { background: none; color: @bright; }
button { background: none; border: none; box-shadow: none; outline: none; text-shadow: none; color: @bright; font-weight: 400; min-height: 0; min-width: 0; padding: 0; border-radius: 14px; }
button:active { background: alpha(@bright, .16); }
button:disabled { opacity: .38; }
button:focus-visible { box-shadow: inset 0 0 0 2px @accent; }
.muted { color: @quiet; }
.b { font-weight: 700; }
.big { font-size: 19px; font-weight: 700; }
.huge { font-size: 30px; font-weight: 800; }
.small { font-size: 13px; }
.btn { min-height: 46px; padding: 0 22px; border-radius: 23px; background: @accent; color: @onaccent; font-weight: 700; }
.btn:active { background: alpha(@accent, .7); }
.btn.quiet { background: @card; color: @bright; font-weight: 500; }
.tools .btn { background: alpha(@bg, .88); }
.btn.bad { background: @closebg; color: @bright; }

.bar { background: @darker; padding: 0 14px; }
.bar.clear { background: none; }
.bar label { font-weight: 600; font-size: 14px; }
.bar button { min-height: 36px; padding: 0 10px; }
.pill { min-width: 150px; min-height: 5px; border-radius: 3px; background: alpha(@bright, .8); }
.nav { background: @darker; }
.nav.clear { background: none; }
.strip { background: rgba(0, 0, 0, .012); }
.hint { background: @card; border-radius: 23px; min-width: 46px; min-height: 46px; }

.home { background: @bg; }
.card { background: alpha(@bg, .9); border-radius: 24px; }
.time { font-size: 104px; font-weight: 700; letter-spacing: -4px; margin: -22px 0 -16px; }
.time, .date { text-shadow: 0 2px 12px alpha(@darker, .55); }
.date { font-size: 20px; font-weight: 500; }
.ap label { font-size: 14px; font-weight: 500; text-shadow: 0 1px 4px @darker, 0 0 2px @darker; }
.dots box { min-width: 7px; min-height: 7px; border-radius: 4px; background: alpha(@bright, .5); }
.dots box.on { min-width: 20px; background: @bright; }
.dock { background: alpha(@bg, .8); border-radius: 30px; padding: 9px 12px; }
.mark { min-width: 5px; min-height: 5px; border-radius: 3px; }
.mark.open { background: @accent; }
.badge { background: @red; color: #ffffff; min-width: 34px; min-height: 34px; border-radius: 17px; }
.moving { opacity: .75; }
.today { background: @accent; color: @onaccent; border-radius: 15px; font-weight: 700; }
.day { min-width: 30px; min-height: 30px; font-size: 14px; }

.addr { min-height: 50px; padding: 0 18px; border-radius: 25px; background: @card; }
.addr label { color: @quiet; }
.site { min-height: 46px; padding: 0 6px; }
.site label { font-size: 14px; }
.dot { min-width: 34px; min-height: 34px; border-radius: 17px; background: @card; font-weight: 700; }
.art, .paper { border-radius: 18px; background: @card; }
.paper { background: #f7f4ec; color: #5a564c; }
.pl { min-width: 48px; min-height: 48px; border-radius: 24px; }
.pl.main { background: @accent; }
progressbar, progressbar trough, progressbar progress { min-height: 6px; border-radius: 3px; border: none; }
progressbar trough { background: @hair; }
progressbar progress { background: @accent; }
.mem progressbar, .mem progressbar trough, .mem progressbar progress { min-height: 12px; border-radius: 6px; }
.mem.full progressbar progress { background: @red; }
.row { min-height: 48px; padding: 0 8px; }

.under { padding: 48px 24px 28px; }
.sheet { background: @bg; }
.dim { background: alpha(@darker, .97); }
.find, entry { min-height: 52px; padding: 0 20px; border-radius: 26px; border: 2px solid transparent; background: @card; color: @bright; font-size: 16px; box-shadow: none; outline: none; }
.find:focus-within, entry:focus-within { border-color: @accent; }
.tile { min-height: 122px; min-width: 118px; border-radius: 22px; }
.tile label { font-size: 14px; font-weight: 500; }
.panel { background: @bg; border: 1px solid @hair; padding: 20px; border-radius: 28px; }
.qs { min-height: 66px; padding: 0 18px; border-radius: 33px; background: @card; }
.qs label { font-weight: 500; }
.qs.on { background: @accent; }
.qs.on label { color: @onaccent; }
.duo { padding: 0; }
.duo .sw { min-width: 50px; border-radius: 33px; padding: 0 0 0 4px; }
.duo .to { padding: 0 12px 0 0; border-radius: 33px; }
.net { min-height: 62px; border-radius: 22px; background: @card; }
.net .to { padding: 8px 18px; border-radius: 22px; }
.net .pl { margin: 7px; }
.net.on { background: @accent; }
.net.on label { color: @onaccent; }
.under-net { padding: 4px 4px 10px; }
.warn { color: @orange; font-weight: 600; }
switch { min-width: 56px; min-height: 32px; border-radius: 16px; background: @card; border: none; outline: none; }
switch:checked { background: @accent; }
switch > slider { min-width: 26px; min-height: 26px; margin: 3px; border-radius: 13px; background: @bright; border: none; box-shadow: none; }
switch image { opacity: 0; }
scale trough { min-height: 14px; border-radius: 7px; background: @card; }
scale highlight { background: @accent; border-radius: 7px; }
scale slider { min-width: 30px; min-height: 30px; border-radius: 15px; background: @bright; margin: -8px; }
.night { background: rgba(255, 110, 10, .2); }
.pin { font-size: 34px; letter-spacing: 6px; }
.key { min-width: 104px; min-height: 88px; border-radius: 44px; background: @card; }
.digit { font-size: 30px; }
.opening label { font-size: 20px; font-weight: 700; }
.store { background: @bg; }
.chip { min-height: 42px; padding: 0 18px; border-radius: 21px; background: @card; font-weight: 500; }
.chip.on { background: @accent; }
.chip.on label { color: @onaccent; }
.entry { padding: 12px; border-radius: 22px; background: @card; }
.get { min-height: 38px; min-width: 74px; padding: 0 14px; border-radius: 19px; background: alpha(@accent, .18); color: @accent; font-weight: 700; }
.thumb { padding: 8px 8px 12px; border-radius: 24px; background: @card; }
.thumb.on { box-shadow: inset 0 0 0 3px @accent; }
.shot { border-radius: 18px; background: @card; }
scrollbar { opacity: .4; }
"""
