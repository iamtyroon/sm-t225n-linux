#!/bin/sh
# Locks the screen if a PIN is set. Started again if it crashes, because sway stays locked without it.
[ -e "$HOME/.config/tablet-pin" ] || exit 0
exec 9>"$XDG_RUNTIME_DIR/tablet-lock"
flock -n 9 || exit 0 # locked already
until python3 "$SHELL_DIR/lock.py" 9>&-; do sleep 1; done
