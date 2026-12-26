#!/bin/sh
# Turns the picture the way the tablet is held, from the accelerometer (mm/s2: x to the right and y to the top of the
# upright panel). Flat on a table nothing changes. "off" in tablet-rotation (quick settings) keeps it as it is.
sensor=/sys/bus/platform/drivers/gsensor/sensordata
[ -r "$sensor" ] || exec sleep infinity
last='' shown=''
while sleep 0.8; do
  read -r lock 2>/dev/null <"$HOME/.config/tablet-rotation" || lock=''
  read -r light 2>/dev/null </sys/class/backlight/*/brightness || light=1
  if [ "$lock" = off ] || [ "$light" = 0 ]; then last='' shown=''; sleep 2; continue; fi
  read -r x y _ <"$sensor" || continue
  x=$((0x$x)) y=$((0x$y))
  [ $x -gt 2147483647 ] && x=$((x - 4294967296))
  [ $y -gt 2147483647 ] && y=$((y - 4294967296))
  ax=${x#-} ay=${y#-}
  if [ $ax -gt 5500 ] && [ $ax -gt $((ay * 3 / 2)) ]; then [ $x -gt 0 ] && to=90 || to=270
  elif [ $ay -gt 5500 ] && [ $ay -gt $((ax * 3 / 2)) ]; then [ $y -gt 0 ] && to=0 || to=180
  else last=''; continue; fi
  # twice in a row, so a bump doesn't turn it
  [ $to = "$last" ] && [ $to != "$shown" ] && swaymsg -q "output * transform $to" && shown=$to
  last=$to
done
