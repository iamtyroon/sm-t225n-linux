#!/bin/sh
# Turns the tablet's screen on or off: screen.sh on|off, and press|release for the power button.
# A tap on the button turns the screen off or on. Holding it opens the power menu; it never turns the tablet off by itself.
# This does the light, touch and lock; the gta7lite-screen service then powers down the panel and lets the tablet sleep.
HOLD=.6 # seconds
tell() { [ -p /run/gta7lite-screen ] && echo "$1" 1<>/run/gta7lite-screen; } # <> does not wait for the service
woke="$XDG_RUNTIME_DIR/screen-woke" key="$XDG_RUNTIME_DIR/power-key"
light() { brightnessctl -q -c backlight "$@"; }
on() {
  if [ "$(brightnessctl -c backlight get)" -eq 0 ]; then
    date +%s >"$woke"
    tell on
    pkill -f '^python3 .*idle-clock.py' # you wake it to use it
    n=0
    while [ -e /run/gta7lite-screen.off ] && [ $n -lt 100 ]; do sleep .02; n=$((n + 1)); done
    # The panel forgot its picture, and sway only sends one when something changes: up to a minute of light on a black screen.
    swaymsg 'output * power on'
    sleep .05 # three pictures long
    light -r
  fi
  swaymsg 'input type:touch events enabled'
}
off() { [ "$(brightnessctl -c backlight get)" -eq 0 ] || { light -s set 0; tell off; }; }
case $1 in
press)
  rm -f "$key".*
  # Waking takes a moment, so a second press right after it doesn't count. swayidle may also have woken the screen just now.
  if [ "$(brightnessctl -c backlight get)" -eq 0 ] || [ $(($(date +%s) - $(cat "$woke" 2>/dev/null || echo 0))) -le 2 ]; then
    : >"$key.waking"
    on
  else
    : >"$key.down"
    sleep $HOLD
    # whoever moves the file away decides: still there means still held
    mv "$key.down" "$key.held" 2>/dev/null &&
      gdbus call --session -d io.github.tablet.Shell -o /io/github/tablet/Shell -m org.gtk.Actions.Activate power '[]' '{}' >/dev/null
  fi ;;
release)
  n=0
  while [ $n -lt 20 ]; do # the press may still be looking whether the screen is on
    rm "$key.waking" 2>/dev/null || rm "$key.held" 2>/dev/null && exit
    if mv "$key.down" "$key.up" 2>/dev/null; then
      swaymsg 'input type:touch events disabled' # off on purpose, so touches in the dark do nothing
      off
      exec "$SHELL_DIR/lock.sh" # if there is a PIN
    fi
    sleep .05; n=$((n + 1))
  done ;;
off) off; exec "$SHELL_DIR/lock.sh" ;;
on) on ;;
esac
