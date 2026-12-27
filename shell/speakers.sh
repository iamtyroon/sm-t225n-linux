#!/bin/sh
# Switches the speakers off and on whenever the sound chip starts again. It powers down after 10 quiet seconds and when the
# tablet sleeps. Its driver was made for Android, which does the same; without it, everything plays but nothing is heard.
amixer -q -c0 cget name=Ext_Speaker_Amp_Switch >/dev/null 2>&1 || exec sleep infinity # another device
switch() { value=$1; shift; for name; do amixer -q -c0 cset name="$name" "$value"; done; }
was=SUSPENDED
pactl subscribe | while read -r event; do
  case $event in *"on sink #"*) ;; *) continue ;; esac
  now=$(pactl list short sinks | awk '$2 == "speakers" { print $NF }')
  if [ "$was" = SUSPENDED ] && [ "$now" = RUNNING ]; then
    switch Off Ext_Speaker_Amp_Switch Audio_Amp_L_Switch Audio_Amp_R_Switch
    switch On Audio_Amp_R_Switch Audio_Amp_L_Switch Ext_Speaker_Amp_Switch
    echo "speakers: switched on again"
  fi
  # from asleep to running it can be idle for a moment
  [ "$now" = IDLE ] && [ "$was" = SUSPENDED ] || was=$now
done
