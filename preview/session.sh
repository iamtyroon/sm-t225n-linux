#!/bin/sh
# Runs inside the preview's own display.
HERE=$(cd "$(dirname "$0")" && pwd)
export XDG_DATA_DIRS="$HOME/.local/share/flatpak/exports/share:/usr/local/share:/usr/share"

mkdir -p "$HOME/.local/share/applications" "$HOME/.local/bin"
cp "$HERE/manga.desktop" "$HOME/.local/share/applications/"
install -m 755 "$HERE/manga.sh" "$HOME/.local/bin/manga"

gsettings set org.gnome.desktop.a11y.applications screen-keyboard-enabled true
gsettings set mobi.phosh.shell favorites "['org.mozilla.firefox-esr.desktop', 'dev.diegovsky.Riff.desktop', 'manga.desktop', 'com.github.flxzt.rnote.desktop', 'org.gnome.Nautilus.desktop']"
gsettings set org.gnome.desktop.session idle-delay 0
gsettings set org.gnome.desktop.screensaver lock-enabled false
gsettings set org.gnome.desktop.interface color-scheme prefer-dark
dbus-update-activation-environment WAYLAND_DISPLAY XDG_CURRENT_DESKTOP XDG_RUNTIME_DIR XDG_DATA_DIRS \
  LIBGL_ALWAYS_SOFTWARE GSK_RENDERER PULSE_SERVER MOZ_ENABLE_WAYLAND
phosh-osk-stevia &
exec /usr/libexec/phosh --unlocked
