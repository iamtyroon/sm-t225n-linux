#!/bin/sh
# Starts everything that runs beside the apps. Called by sway.
swaymsg workspace home >/dev/null
mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications"
cp "$SHELL_DIR/t3.desktop" "$SHELL_DIR/tablet-browser.desktop" "$HOME/.local/share/applications/"
install -m 755 "$SHELL_DIR/browse.py" "$HOME/.local/bin/tablet-browse"
printf '[Default Applications]\nx-scheme-handler/http=tablet-browser.desktop\nx-scheme-handler/https=tablet-browser.desktop\n' >"$HOME/.config/mimeapps.list"
update-desktop-database "$HOME/.local/share/applications"
# Rnote's pen strokes show as pink blocks with GTK's basic (cairo) drawing, so give it OpenGL.
sed 's/^Exec=rnote/Exec=env GSK_RENDERER=gl rnote/' /usr/share/applications/com.github.flxzt.rnote.desktop \
  >"$HOME/.local/share/applications/com.github.flxzt.rnote.desktop"
# Without this, every app waits several seconds for a screen-sharing helper that cannot run here.
mkdir -p "$HOME/.config/xdg-desktop-portal"
printf '[preferred]\ndefault=gtk\norg.freedesktop.impl.portal.Secret=gnome-keyring\norg.freedesktop.impl.portal.ScreenCast=none\norg.freedesktop.impl.portal.Screenshot=none\n' \
  >"$HOME/.config/xdg-desktop-portal/portals.conf"
# The keyboard comes up by itself when you type on the tablet. A PC has real keys, so there it waits for its button.
gsettings set org.gnome.desktop.a11y.applications screen-keyboard-enabled "$([ -n "${PREVIEW:-}" ] && echo false || echo true)"
gsettings set org.gnome.desktop.wm.preferences button-layout : # the shell has its own Close button
flatpak override --user --filesystem=xdg-config/gtk-4.0:ro # lets Riff and Komikku use the theme colors
dbus-update-activation-environment WAYLAND_DISPLAY SWAYSOCK XDG_CURRENT_DESKTOP XDG_RUNTIME_DIR XDG_DATA_DIRS \
  LIBGL_ALWAYS_SOFTWARE GSK_RENDERER PULSE_SERVER QT_QPA_PLATFORM QT_QPA_PLATFORMTHEME QT_QUICK_CONTROLS_MOBILE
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
export IDLE_CLOCK="$SHELL_DIR/idle-clock.py"
# Restarts a program whenever it stops, until sway itself is gone.
keep() { while swaymsg -t get_version >/dev/null 2>&1; do "$@"; echo "$1 stopped, starting it again"; sleep 1; done; }
keep env GTK_THEME=Adwaita:dark squeekboard &
# after ten minutes the screen goes off
[ -n "${PREVIEW:-}" ] || set -- timeout 600 'swaymsg "output * power off"' resume 'swaymsg "output * power on"'
keep swayidle -w timeout "${IDLE_SECONDS:-120}" "$IDLE_CLOCK" "$@" &
keep env GDK_DEBUG=no-portals python3 "$SHELL_DIR/shell.py"
