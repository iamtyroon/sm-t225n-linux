#!/bin/sh
# Turns the tablet's screen on or off: screen.sh on|off|button
# This does the light, touch and lock; the gta7lite-screen service then powers down the panel and lets the tablet sleep.
tell() { [ -p /run/gta7lite-screen ] && echo "$1" 1<>/run/gta7lite-screen; } # <> does not wait for the service
woke="$XDG_RUNTIME_DIR/screen-woke"
light() { brightnessctl -q -c backlight "$@"; }
now=$(brightnessctl -c backlight get) || exit 1
# The button also counts as activity, so swayidle may have just turned the screen on: don't turn it off again.
[ "$1" = button ] && [ $(($(date +%s) - $(cat "$woke" 2>/dev/null || echo 0))) -le 1 ] && exit
if [ "$1" = button ] && [ "$now" -gt 0 ]; then
  swaymsg 'input type:touch events disabled' # off on purpose, so touches in the dark do nothing
  light -s set 0
  tell off
  "$SHELL_DIR/lock.sh" & # if there is a PIN
elif [ "$1" = off ]; then
  [ "$now" -eq 0 ] || { light -s set 0; tell off; }
  "$SHELL_DIR/lock.sh" &
else
  [ "$now" -gt 0 ] || { date +%s >"$woke"; tell on; sleep .3; light -r; }
  swaymsg 'input type:touch events enabled'
fi
