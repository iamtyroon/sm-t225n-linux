#!/bin/bash
# Mix the sound of the start-up animation from Wyzowl's SFX Kit (CC0, github.com/wyzowl/sfx-kit). Needs curl and ffmpeg.
# The times are those in pmos/device-samsung-gta7lite/splash.c. Change both.
set -eu
KIT=https://raw.githubusercontent.com/wyzowl/sfx-kit/main/sounds
OUT=$(cd "$(dirname "$0")/.." && pwd)/pmos/device-samsung-gta7lite/splash.raw
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
inputs=() filter="" mix="" n=0
# folder/name  start in ms  volume
while read -r sound start volume; do
  file=$TMP/${sound##*/}.wav
  [ -s "$file" ] || curl -sfL --retry 3 -o "$file" "$KIT/$sound.wav"
  inputs+=(-i "$file")
  filter+="[$n]aresample=48000,pan=mono|c0=.5*c0+.5*c1,adelay=$start:all=1,volume=$volume[s$n];"
  mix+="[s$n]"; n=$((n + 1))
done <<'S'
digital/digital-power-up 0 0.8
digital/digital-blip-subtle 890 0.5
digital/digital-blip-subtle 1060 0.5
digital/digital-blip-subtle 1230 0.55
digital/digital-blip-subtle 1400 0.6
digital/digital-blip-subtle 1570 0.65
digital/digital-blip-clear 1740 0.6
digital/digital-scan-subtle 1950 0.5
risers-and-fallers/riser-1s-strong 2216 0.7
impacts/impact-deep-hard 3190 1
booms-and-bass/boom-drop-strong 3105 0.9
digital/digital-hacker 3700 0.45
digital/digital-scramble 4000 0.5
data/data-progress-long 5200 0.6
digital/digital-glitch-clear 6985 0.9
digital/digital-interference 7050 0.4
reverse-whooshes/reverse-whoosh-medium-strong 7218 0.8
impacts/impact-deep-firm 7890 0.9
logo-stings/sting-tech-short 7745 1
S
# the low cut spares the small speakers what they cannot play
ffmpeg -v error -y "${inputs[@]}" -filter_complex "$filter${mix}amix=inputs=$n:normalize=0,highpass=f=110,alimiter=limit=0.7:level=0,volume=${VOLUME:-0.6},apad,atrim=0:11,afade=t=out:st=10.2:d=0.8" \
  -ac 1 -ar 48000 -f s16le "$OUT"
ls -l "$OUT"
