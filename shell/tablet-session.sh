#!/bin/sh
# Starts the interface on the tablet after it logs in by itself. The PC preview uses preview/run.sh instead.
export SHELL_DIR=/usr/share/tablet-shell SHELL_OUTPUT_CONF=/usr/share/tablet-shell/tablet.conf
# There is no working graphics acceleration, so everything is drawn by the processor.
export WLR_RENDERER=pixman LIBGL_ALWAYS_SOFTWARE=1 GSK_RENDERER=cairo
fast=/usr/lib/tablet-shell/all-cores.so # draws on all processor cores instead of one
[ ! -e $fast ] || export LD_PRELOAD=$fast
# Empty OpenGL and Samba libraries. Nothing here can use the real ones, and linking them kept Settings closed for three more seconds.
unused=/usr/lib/tablet-shell/unused
[ ! -d $unused ] || export LD_LIBRARY_PATH=$unused
export QT_QUICK_BACKEND=software QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu # OpenGL without a graphics chip made the browser four times slower
export XDG_CURRENT_DESKTOP=sway:GNOME XDG_SESSION_TYPE=wayland QT_QPA_PLATFORM=wayland QT_QPA_PLATFORMTHEME=kde QT_QUICK_CONTROLS_MOBILE=1
# set before dbus starts, or Flatpak apps that it launches never open
export XDG_DATA_DIRS=$HOME/.local/share/flatpak/exports/share:/var/lib/flatpak/exports/share:/usr/local/share:/usr/share
export PATH=$HOME/.local/bin:$PATH
mkdir -p "$HOME/.config" "$HOME/.local/state"
[ -e "$HOME/.config/tablet-output.conf" ] || echo '# empty: the normal direction' >"$HOME/.config/tablet-output.conf"
# the driver starts at 0, which the power button would take for "off"
[ "$(brightnessctl -c backlight get)" != 0 ] || brightnessctl -q -c backlight set 60%
exec dbus-run-session -- sway -c "$SHELL_DIR/sway.conf" >"$HOME/.local/state/tablet-session.log" 2>&1
