"""The mockup's colors, icons and sizes. Every size and color below comes from ui/css/tablet.css."""
import json, re, subprocess
from pathlib import Path
import cairo
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Rsvg

ASSETS = Path(__file__).parent / "assets"
DATA = json.loads((ASSETS / "theme.json").read_text(encoding="utf-8"))
# icons the mockup doesn't have, drawn the same way
DATA["line"] |= {name: f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="square">{shape}</svg>' for name, shape in dict(
    bluetooth='<path d="M7 7.5l10 9-5 4.5V3l5 4.5-10 9"/>',
    camera='<path d="M3 7.5h4l1.5-2.5h7L17 7.5h4v12H3z"/><circle cx="12" cy="13" r="3.6"/>',
    hide='<path d="M3 4h18v10H3zM7 8h.01M12 8h.01M17 8h.01M8 11h8M9 18l3 3 3-3"/>',
    sun='<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6L7 7M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4"/>',
    lock='<path d="M5 11h14v9.5H5zM8 11V7.5a4 4 0 0 1 8 0V11M12 15v2"/>',
    timer='<circle cx="12" cy="13.5" r="7.5"/><path d="M12 9.5v4l2.5 2M9.5 2.5h5"/>',
    restart='<path d="M19.5 12a7.5 7.5 0 1 1-2.4-5.5M19.5 3.5v4h-4"/>').items()}
THEMES = DATA["themes"]
CHOICE = Path(GLib.get_user_config_dir()) / "tablet-shell-theme"
DEFAULT = "retro-82"
WALLPAPER = {"retro-82": "retro-82-2"}  # the mockup's pick; other themes use their first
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
        name = CHOICE.read_text().strip() if CHOICE.exists() else DEFAULT
        self.use(name if name in THEMES else DEFAULT)

    def use(self, name):
        self.name, self.theme, self.cache = name, THEMES[name], {}
        c = self.theme["colors"]
        bg, bright = c["background"], c["bright_foreground"]
        self.colors = dict(bg=bg, dark=c["dark_background"], darker=c["darker_background"], bright=bright, sel=c["selection"], accent=c["accent"], onaccent=bg,
                           red=c["red"], orange=c["orange"], yellow=c["yellow"], green=c["green"], magenta=c["magenta"],
                           card=mix(bg, bright, .07), hair=mix(bg, bright, .14), quiet=mix(bg, bright, .66), closebg=mix(c["dark_background"], c["red"], .24), here=mix(c["darker_background"], c["accent"], .16))
        self.css.load_from_string("".join(f"@define-color {k} {v};\n" for k, v in self.colors.items()) + CSS)
        if self.tell:
            self.tell_apps(c)

    def choose(self, name):
        CHOICE.parent.mkdir(parents=True, exist_ok=True)
        CHOICE.write_text(name)
        self.use(name)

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
        (mako / "config").write_text(f"font=JetBrains Mono 11\nanchor=top-center\nwidth=460\nheight=160\nmargin=10\npadding=14\nborder-size=1\nborder-radius=8\ndefault-timeout=6000\nlayer=overlay\n"
                                     f"background-color={k['card']}\ntext-color={k['bright']}\nborder-color={k['hair']}\nprogress-color=over {k['here']}\non-touch=dismiss\n[urgency=critical]\nborder-color={k['red']}\ndefault-timeout=0\n")
        try:
            subprocess.Popen(["makoctl", "reload"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass  # no notifications in a preview without mako

    def svg(self, text, size):
        """Draws an SVG once at this size."""
        key = (text, size)
        if key not in self.cache:
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
            box = Rsvg.Rectangle()
            box.x = box.y = 0
            box.width = box.height = size
            Rsvg.Handle.new_from_data(text.encode()).render_document(cairo.Context(surface), box)
            surface.flush()
            self.cache[key] = Gdk.MemoryTexture.new(size, size, Gdk.MemoryFormat.B8G8R8A8_PREMULTIPLIED, GLib.Bytes.new(bytes(surface.get_data())), surface.get_stride())
        return self.cache[key]

    def image(self, texture, size):
        pic = Gtk.Image.new_from_paintable(texture)
        pic.set_pixel_size(size)
        pic.set_can_target(False)
        return pic

    def app(self, icon, size):
        """An app's icon: one of the mockup's by name, or whatever the app came with."""
        if icon in DATA["app"]:
            return self.image(self.svg(re.sub(r"\{\{(\w+)\}\}", lambda m: self.theme["roles"][m[1]], DATA["app"][icon]), size), size)
        pic = Gtk.Image.new_from_gicon(icon) if icon else Gtk.Image.new_from_icon_name("application-x-executable")
        pic.set_pixel_size(size)
        return pic

    def line(self, name, size=24, color="bright"):
        text = DATA["line"][name].replace("currentColor", self.colors[color])
        if "xmlns" not in text:
            text = text.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
        return self.image(self.svg(text, size), size)

    def wallpaper(self, w, h):
        """The theme's wallpaper, cut to exactly this size so drawing it costs nothing later."""
        names = self.theme["wallpapers"]
        if not names:
            return None
        pix = GdkPixbuf.Pixbuf.new_from_file(str(ASSETS / "wallpapers" / (WALLPAPER.get(self.name, names[0]) + ".jpg")))
        return cover(pix, w, h)


def cover(pix, w, h):
    """Scales and crops a picture to fill w x h."""
    s = max(w / pix.get_width(), h / pix.get_height())
    pix = pix.scale_simple(max(w, round(pix.get_width() * s)), max(h, round(pix.get_height() * s)), GdkPixbuf.InterpType.BILINEAR)
    pix = pix.new_subpixbuf((pix.get_width() - w) // 2, (pix.get_height() - h) // 2, w, h)
    return Gdk.Texture.new_for_pixbuf(pix)


CSS = """
* { font-family: "JetBrains Mono"; font-size: 15px; -gtk-icon-shadow: none; }
window { background: none; color: @bright; }
button { background: none; border: none; box-shadow: none; outline: none; text-shadow: none; color: @bright; font-weight: 400; min-height: 0; min-width: 0; padding: 0; border-radius: 8px; }
button:active { background: @sel; }
button:disabled { opacity: .38; }
button:focus-visible { box-shadow: inset 0 0 0 2px @accent; }
.muted { color: @quiet; }
.b { font-weight: 700; }
.btn { min-height: 44px; padding: 0 18px; border: 1px solid @accent; color: @accent; font-weight: 700; }
.btn.quiet { border-color: @hair; color: @bright; font-weight: 400; }

.bar { background: @darker; }
.bar button { min-height: 44px; padding: 0 14px; }
.nav { background: @darker; border-top: 1px solid @hair; padding: 6px 10px; }
.nav button { min-width: 86px; padding: 0 4px; }
.nav.narrow button { min-width: 66px; padding: 0 2px; }
.nav label { font-size: 13px; }
.count { min-width: 9px; padding: 1px 5px; border-radius: 10px; background: @accent; color: @onaccent; font-size: 12px; }
.dk.here { background: @here; }
.mark { min-height: 4px; border-radius: 2px; background: none; }
.mark.open { background: @bright; min-width: 12px; }
.mark.here { background: @accent; min-width: 40px; }

.head { background: @dark; border-bottom: 1px solid @hair; padding: 2px 4px 2px 14px; }
.head + .head { border-left: 1px solid @hair; }
.head button { min-height: 44px; min-width: 22px; padding: 0 12px; }
.head button label { font-size: 14px; }
.head .t { font-size: 16px; font-weight: 700; }
.head .x { background: @closebg; }
.head .x:active { background: @red; }

.home { background: @bg; }
.time { font-size: 106px; font-weight: 700; letter-spacing: -6px; margin: -18px 0 -14px; }
.date { font-size: 19px; }
.when { background: alpha(@bg, .72); padding: 14px 16px 12px; }
.card { background: @card; border-radius: 8px; }
.cardh { min-height: 46px; padding: 0 12px; border-radius: 8px 8px 0 0; }
.cardh label { font-weight: 700; }
.addr { min-height: 50px; padding: 0 16px; border-radius: 25px; background: @darker; }
.addr label { color: @quiet; }
.site { min-height: 44px; padding: 0 8px; }
.site label { font-size: 14px; }
.dot { min-width: 32px; min-height: 32px; border-radius: 16px; background: @darker; font-weight: 700; }
.big { font-size: 18px; font-weight: 700; }
.small { font-size: 13px; }
.art, .paper { border-radius: 8px; background: @darker; }
.paper { background: #f7f4ec; color: #5a564c; border-radius: 4px; }
.pl { min-width: 48px; min-height: 48px; border-radius: 24px; }
.pl.main { background: @accent; }
progressbar, progressbar trough, progressbar progress { min-height: 5px; border-radius: 3px; border: none; }
progressbar trough { background: @hair; }
progressbar progress { background: @accent; }
.mem progressbar, .mem progressbar trough, .mem progressbar progress { min-height: 12px; }
.mem.full progressbar progress { background: @red; }
.row { min-height: 46px; padding: 0 8px; }
.x46 { min-width: 46px; min-height: 46px; border-radius: 23px; }
.x46:active { background: @red; }
.apps { background: alpha(@bg, .8); border-radius: 8px; }
.ap { min-height: 84px; }
.ap label { font-size: 14px; text-shadow: 0 1px 4px @darker, 0 0 2px @darker; }

.sheet { background: @bg; padding: 18px; }
.dim { background: alpha(@darker, .97); }
.find { min-height: 50px; padding: 0 18px; border-radius: 25px; border: 2px solid @hair; background: @darker; color: @bright; font-size: 16px; box-shadow: none; outline: none; }
.find:focus-within { border-color: @accent; }
.tile { min-height: 104px; min-width: 118px; }
.tile label { font-size: 14px; }
.panel { background: @bg; padding: 18px; border-radius: 0 0 0 8px; }
.qs { min-height: 64px; padding: 0 16px; background: @card; }
.qs.on { background: @here; box-shadow: inset 0 0 0 1px @accent; }
scale trough { min-height: 8px; border-radius: 4px; background: @hair; }
scale highlight { background: @accent; border-radius: 4px; }
scale slider { min-width: 28px; min-height: 28px; border-radius: 14px; background: @bright; }
.sw { background: @card; border-radius: 8px; padding: 14px; }
.sw .x { background: @closebg; min-height: 46px; padding: 0 14px; }
.sw .go { min-height: 190px; min-width: 230px; background: @darker; }
.night { background: rgba(255, 110, 10, .2); }
.pin { font-size: 34px; letter-spacing: 6px; }
.key { min-width: 104px; min-height: 88px; background: @card; }
.digit { font-size: 30px; }
.opening label { font-size: 20px; font-weight: 700; }
scrollbar { opacity: .4; }
"""
