#!/bin/sh
# Show the tablet interface in a window on a PC (WSL or Linux). Run as root in Alpine.
# It uses the same interface and apps as the tablet, but not the tablet's kernel or drivers.
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
HOST_RUNTIME=${XDG_RUNTIME_DIR:?needs a graphical session}
HOST_DISPLAY=${WAYLAND_DISPLAY:-wayland-0}

id tablet >/dev/null 2>&1 || adduser -D -s /bin/sh tablet
RUN=/run/tablet-preview
rm -rf "$RUN" && install -d -m 700 -o tablet -g tablet "$RUN"
cp "$HERE/phoc.ini" "$RUN/phoc.ini" && chmod 644 "$RUN/phoc.ini"
ln -s "$HOST_RUNTIME/$HOST_DISPLAY" "$RUN/host-wayland"
mkdir -p /run/dbus && [ -e /run/dbus/system_bus_socket ] || { dbus-uuidgen --ensure; dbus-daemon --system --fork; }

# The tablet has no working graphics acceleration, so draw with the processor here too.
exec su tablet -c "
  cd ~
  export XDG_RUNTIME_DIR=$RUN WAYLAND_DISPLAY=host-wayland WLR_BACKENDS=wayland WLR_WL_OUTPUTS=1
  export LIBGL_ALWAYS_SOFTWARE=1 GSK_RENDERER=cairo XDG_CURRENT_DESKTOP=Phosh:GNOME XDG_SESSION_TYPE=wayland
  export PULSE_SERVER=${PULSE_SERVER:-} LANG=C.UTF-8
  export IDLE_SECONDS=${IDLE_SECONDS:-120}
  # set before dbus starts, or Flatpak apps that it launches (Komikku) never open
  export XDG_DATA_DIRS=/home/tablet/.local/share/flatpak/exports/share:/usr/local/share:/usr/share
  unset DISPLAY
  exec dbus-run-session -- phoc -C $RUN/phoc.ini -E '$HERE/session.sh'
"
