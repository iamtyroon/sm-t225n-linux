#!/bin/sh
# Starts everything that runs beside the apps. Called by sway.
swaymsg workspace home >/dev/null
mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications"
cp "$SHELL_DIR"/*.desktop "$HOME/.local/share/applications/"
install -m 755 "$SHELL_DIR/browse.py" "$HOME/.local/bin/tablet-browse"
printf '#!/bin/sh\nexec python3 "%s/store.py" "$@"\n' "$SHELL_DIR" >"$HOME/.local/bin/tablet-store"
chmod +x "$HOME/.local/bin/tablet-store"
printf '[Default Applications]\nx-scheme-handler/http=tablet-browser.desktop\nx-scheme-handler/https=tablet-browser.desktop\n' >"$HOME/.config/mimeapps.list"
update-desktop-database "$HOME/.local/share/applications"
# Rnote's pen strokes show as pink blocks with GTK's basic (cairo) drawing, unless flat-strokes.so corrects them.
# OpenGL also works, but without a graphics chip it needs minutes to open on the tablet.
fix=/usr/lib/tablet-shell/flat-strokes.so
[ -e "$fix" ] && fix="LD_PRELOAD=$fix${LD_PRELOAD:+:$LD_PRELOAD}" || fix=GSK_RENDERER=gl
sed "s|^Exec=rnote|Exec=env $fix rnote|" /usr/share/applications/com.github.flxzt.rnote.desktop \
  >"$HOME/.local/share/applications/com.github.flxzt.rnote.desktop"
# The file indexer. Nothing here searches with it, and it would read every file.
mkdir -p "$HOME/.local/share/dbus-1/services"
printf '[D-BUS Service]\nName=org.freedesktop.LocalSearch3\nExec=/bin/false\n' >"$HOME/.local/share/dbus-1/services/org.freedesktop.LocalSearch3.service"
# Without this, every app waits several seconds for a screen-sharing helper that cannot run here.
mkdir -p "$HOME/.config/xdg-desktop-portal"
printf '[preferred]\ndefault=gtk\norg.freedesktop.impl.portal.Secret=gnome-keyring\norg.freedesktop.impl.portal.ScreenCast=none\norg.freedesktop.impl.portal.Screenshot=none\n' \
  >"$HOME/.config/xdg-desktop-portal/portals.conf"
# The keyboard comes up by itself when you type on the tablet. A PC has real keys, so there it waits for its button.
gsettings set org.gnome.desktop.a11y.applications screen-keyboard-enabled "$([ -n "${PREVIEW:-}" ] && echo false || echo true)"
gsettings set com.github.flxzt.rnote touch-drawing true # no pen sensor here: a pen counts as a finger
# No title bar buttons: the shell has its own Close button. And letters exactly as large as GTK thinks. Hinted ones are a pixel
# taller, and that pixel stays behind when the text changes, see all-cores.c. (GTK doesn't look at the GNOME setting here.)
mkdir -p "$HOME/.config/gtk-4.0"
printf '[Settings]\ngtk-decoration-layout=:\ngtk-font-rendering=manual\ngtk-hint-font-metrics=false\ngtk-xft-hinting=0\ngtk-xft-hintstyle=hintnone\n' \
  >"$HOME/.config/gtk-4.0/settings.ini"
gsettings set org.gnome.desktop.wm.preferences button-layout : # the shell has its own Close button
# Komikku lists almost no sources until a language is chosen. Only until one is: its menu has the others.
grep -qs servers-languages "$HOME/.var/app/info.febvre.Komikku/config/glib-2.0/settings/keyfile" ||
  flatpak run --command=gsettings info.febvre.Komikku set info.febvre.Komikku servers-languages "['en']" &
fix="$HOME/.var/app/info.febvre.Komikku/config/tablet-fix" # keeps Komikku from getting stuck, see komikku-fix.py
mkdir -p "$fix" && cp "$SHELL_DIR/komikku-fix.py" "$fix/sitecustomize.py"
flatpak override --user --env=PYTHONPATH="$fix" info.febvre.Komikku
# Flatpak apps can't see system files, so each gets a copy of the library that draws on all processor cores
fast=/usr/lib/tablet-shell/all-cores.so
if [ -e $fast ]; then
  for app in info.febvre.Komikku dev.diegovsky.Riff; do
    to="$HOME/.var/app/$app/config/all-cores.so"
    mkdir -p "${to%/*}" && { cmp -s $fast "$to" || cp $fast "$to"; } && flatpak override --user --env=LD_PRELOAD="$to" $app
  done
fi
flatpak override --user --filesystem=xdg-config/gtk-4.0:ro # lets Riff and Komikku use the theme colors
dbus-update-activation-environment WAYLAND_DISPLAY SWAYSOCK XDG_CURRENT_DESKTOP XDG_RUNTIME_DIR XDG_DATA_DIRS \
  LIBGL_ALWAYS_SOFTWARE GSK_RENDERER PULSE_SERVER QT_QPA_PLATFORM QT_QPA_PLATFORMTHEME QT_QUICK_CONTROLS_MOBILE \
  QT_QUICK_BACKEND QTWEBENGINE_CHROMIUM_FLAGS
# Riff waits forever without an unlocked keyring. The tablet logs in without a password, so its keyring opens
# with a random one kept in this file: saved logins are only as safe as the tablet itself.
key="$HOME/.local/state/keyring-key"
if [ -n "${PREVIEW:-}" ]; then
  printf preview | gnome-keyring-daemon --unlock --components=secrets >/dev/null
else
  mkdir -p "${key%/*}"
  [ -s "$key" ] || (umask 077; head -c 32 /dev/urandom | base64 | tr -d '\n' >"$key")
  gnome-keyring-daemon --unlock --components=secrets <"$key" >/dev/null
  pulseaudio -n -F /etc/pulse/speakers.pa --daemonize --exit-idle-time=-1
fi
# Tells the interface when a computer logs in, see "debugging" in shell.py.
if [ -z "${PREVIEW:-}" ] && [ -d "$HOME/.ssh" ]; then
  echo 'echo "$SSH_CONNECTION" >"/run/user/$(id -u)/debugging"' >"$HOME/.ssh/rc"
fi
export IDLE_CLOCK="$SHELL_DIR/idle-clock.py"
# Restarts a program whenever it stops, until sway itself is gone.
keep() { while swaymsg -t get_version >/dev/null 2>&1; do "$@"; echo "$1 stopped, starting it again"; sleep 1; done; }
keep env GTK_THEME=Adwaita:dark squeekboard &
command -v mako >/dev/null && keep mako & # notifications
# A touch while the clock is still starting stops it (it ignores USR1 once it shows).
# Only the clock may get USR1: swayidle takes it as "go idle now".
# Then the screen goes off, after the minutes chosen in quick settings (0 is never).
watch_idle() {
  off=$(cat "$HOME/.config/tablet-screen-off" 2>/dev/null || echo 10)
  set --
  [ -n "${PREVIEW:-}" ] || [ "$off" = 0 ] || set -- timeout $((off * 60)) "$SHELL_DIR/screen.sh off" resume "$SHELL_DIR/screen.sh on"
  swayidle timeout "${IDLE_SECONDS:-120}" "$IDLE_CLOCK" resume 'pkill -USR1 -f "^python3 .*idle-clock.py"' "$@"
}
keep watch_idle &
[ -n "${PREVIEW:-}" ] || keep "$SHELL_DIR/rotate.sh" &
[ -n "${PREVIEW:-}" ] || "$SHELL_DIR/read-ahead.sh" &
[ -n "${PREVIEW:-}" ] || keep "$SHELL_DIR/speakers.sh" &
keep env GDK_DEBUG=no-portals python3 "$SHELL_DIR/shell.py"
