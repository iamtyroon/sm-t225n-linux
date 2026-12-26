#!/bin/sh
# Turns the tablet's screen on or off: screen.sh on|off|button
# The display driver only switches the backlight too, and sway's "output power on" failed in the emulator,
# which would leave a black screen.
light() { brightnessctl -q -c backlight "$@"; }
now=$(brightnessctl -c backlight get) || exit 1
if [ "$1" = button ] && [ "$now" -gt 0 ]; then
  swaymsg 'input type:touch events disabled' # off on purpose, so touches in the dark do nothing
  light -s set 0
  "$SHELL_DIR/lock.sh" & # if there is a PIN
elif [ "$1" = off ]; then
  [ "$now" -eq 0 ] || light -s set 0 # the idle clock is showing, and a touch wakes it
  "$SHELL_DIR/lock.sh" &
else
  [ "$now" -gt 0 ] || light -r
  swaymsg 'input type:touch events enabled'
fi
