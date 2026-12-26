#!/bin/sh
# Show the tablet's interface in a window on a PC (WSL or Linux). Run as root in Alpine.
# Same interface and apps as the tablet, but not the tablet's kernel or drivers.
set -eu

REPO=$(cd "$(dirname "$0")/.." && pwd)
HOST_RUNTIME=${XDG_RUNTIME_DIR:?needs a graphical session}
HOST_DISPLAY=${WAYLAND_DISPLAY:-wayland-0}
BACKEND=${PREVIEW_BACKEND:-wayland} # "headless" for tests

id tablet >/dev/null 2>&1 || adduser -D -s /bin/sh tablet
RUN=/run/tablet-$BACKEND
rm -rf "$RUN" && install -d -m 700 -o tablet -g tablet "$RUN"
# a local copy: reading Python and pictures from a Windows folder is slow
cp -r "$REPO/shell" "$RUN/shell" && chmod +x "$RUN"/shell/*.sh "$RUN/shell/idle-clock.py" "$RUN/shell/lock.py"
echo 'output * mode --custom 1340x800' >"$RUN/output.conf"
chown -R tablet:tablet "$RUN"
[ "$BACKEND" = headless ] || ln -s "$HOST_RUNTIME/$HOST_DISPLAY" "$RUN/host-wayland"
mkdir -p /run/dbus && [ -e /run/dbus/system_bus_socket ] || { dbus-uuidgen --ensure; dbus-daemon --system --fork; }

# The tablet has no working graphics acceleration, so draw with the processor here too.
exec su tablet -c "
  cd ~
  export PATH=/home/tablet/.local/bin:/usr/local/bin:/usr/bin:/bin # not the PC's own PATH: searching Windows folders is very slow
  export PREVIEW=1 SHELL_TOTAL_MB=2757 POWER_OFF='swaymsg exit' RESTART='swaymsg exit' IDLE_SECONDS=${IDLE_SECONDS:-120}
  export SHELL_DIR=$RUN/shell SHELL_OUTPUT_CONF=$RUN/output.conf XDG_RUNTIME_DIR=$RUN
  export WLR_BACKENDS=$BACKEND WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 LIBGL_ALWAYS_SOFTWARE=1 GSK_RENDERER=cairo QT_QUICK_BACKEND=software QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu
  export XDG_CURRENT_DESKTOP=sway:GNOME XDG_SESSION_TYPE=wayland QT_QPA_PLATFORM=wayland QT_QPA_PLATFORMTHEME=kde QT_QUICK_CONTROLS_MOBILE=1
  export PULSE_SERVER=${PULSE_SERVER:-} LANG=C.UTF-8
  # set before dbus starts, or Flatpak apps that it launches (Komikku) never open
  export XDG_DATA_DIRS=/home/tablet/.local/share/flatpak/exports/share:/usr/local/share:/usr/share
  unset DISPLAY WAYLAND_DISPLAY
  [ $BACKEND = headless ] || export WAYLAND_DISPLAY=host-wayland
  exec dbus-run-session -- sway -c $RUN/shell/sway.conf
"
