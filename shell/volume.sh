#!/bin/sh
# Changes the volume by this many percent and shows it: volume.sh +5|-5
now=$(pactl get-sink-volume @DEFAULT_SINK@ | grep -oE '[0-9]+%' | head -1)
new=$((${now%\%} $1))
[ "$new" -le 100 ] || new=100
[ "$new" -ge 0 ] || new=0
pactl set-sink-volume @DEFAULT_SINK@ "$new%"
last=$XDG_RUNTIME_DIR/volume-notice # its number, so the next one replaces it
id=$(notify-send -p -r "$(cat "$last" 2>/dev/null || echo 0)" -a Tablet -t 1500 -h "int:value:$new" "Volume $new%") && echo "$id" >"$last"
