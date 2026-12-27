#!/bin/sh
# Reads the files of the slowest apps once after login, so that their first start is as quick as the next ones.
# They stay in memory that Linux gives to anything else that needs it.
sleep 10
renice -n 19 $$ >/dev/null
cd "$HOME/.local/share/flatpak" || exit 0
runtime=runtime/org.gnome.Platform/aarch64/*/active/files/lib
# shellcheck disable=SC2046,SC2086 # several words
find -L app/info.febvre.Komikku/current/active/files app/dev.diegovsky.Riff/current/active/files/bin \
  $runtime/python3*/ $runtime/aarch64-linux-gnu/girepository-1.0 \
  $runtime/aarch64-linux-gnu/libwebkitgtk-6* $runtime/aarch64-linux-gnu/libjavascriptcoregtk-6* $runtime/aarch64-linux-gnu/libicu* \
  $runtime/aarch64-linux-gnu/libgtk-4* $runtime/aarch64-linux-gnu/libadwaita* $runtime/aarch64-linux-gnu/libpython3* $runtime/aarch64-linux-gnu/libgst* \
  $(ldd /usr/bin/angelfish | awk '$3 ~ "^/" { print $3 }') /usr/bin/angelfish /usr/share/icu /usr/lib/qt6/qml/org/kde /usr/share/qt6/resources /usr/lib/qt6/libexec/QtWebEngineProcess \
  -type f -exec cat {} + 2>/dev/null >/dev/null
