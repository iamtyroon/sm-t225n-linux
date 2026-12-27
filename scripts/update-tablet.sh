#!/bin/bash
# Update a tablet that already runs our system, over Wi-Fi. No buttons needed.
# Usage: KEY=ssh key  PASSWORD_FILE=file  update-tablet.sh address [interface|kernel boot.img]
#   PORT=2200 before it uses another SSH port, for example a tunnel over USB
#   interface  send shell/ and restart it; open apps stay open (default)
#   kernel     write a new boot.img, check it, and restart; press Power at the bootloader warning
set -eu
HOST=${1:?address of the tablet}
REPO=$(cd "$(dirname "$0")/.." && pwd)
on() { ssh -i "$KEY" ${PORT:+-p "$PORT"} -o ConnectTimeout=10 "tablet@$HOST" "$@"; }
# runs a script as root; the password goes through the encrypted connection, not the command line
root() { { cat "$PASSWORD_FILE"; echo; cat; } | on 'read -r p; cat >/tmp/update.sh; echo "$p" | sudo -S -p "" sh /tmp/update.sh; r=$?; rm -f /tmp/update.sh; exit $r'; }

case "${2:-interface}" in
  interface)
    tar -C "$REPO" --exclude=__pycache__ -cf - shell | on 'rm -rf /tmp/shell; tar -C /tmp -xf - && python3 -m compileall -q /tmp/shell'
    root <<'E2'
set -e
new=/usr/share/tablet-shell.new
rm -rf $new && cp -r /tmp/shell $new && rm -rf /tmp/shell
chown -R root:root $new && chmod -R a+rX $new && chmod +x $new/*.sh $new/idle-clock.py $new/lock.py
rm -rf /usr/share/tablet-shell.old && mv /usr/share/tablet-shell /usr/share/tablet-shell.old && mv $new /usr/share/tablet-shell
E2
    on 'export SWAYSOCK=$(ls -t /run/user/$(id -u)/sway-ipc.*.sock | head -1); swaymsg -q reload; pkill -f "tablet-shell/[s]hell.py"; sleep 6; pgrep -f "tablet-shell/[s]hell.py" >/dev/null && echo "updated" || { echo "the interface did not start"; exit 1; }'
    ;;
  kernel)
    IMG=${3:?boot.img}
    want=$(sha256sum "$IMG" | cut -d' ' -f1) size=$(stat -c %s "$IMG")
    on 'cat >/tmp/boot.img' <"$IMG"
    root <<E2
set -e
P=/dev/disk/by-partlabel/boot
[ "\$(sha256sum /tmp/boot.img | cut -d' ' -f1)" = $want ] || { echo "damaged on the way; nothing was changed"; exit 1; }
[ "\$(blockdev --getsize64 \$P)" -ge $size ]
dd if=\$P of=/var/lib/boot-previous.img bs=1M 2>/dev/null
dd if=/tmp/boot.img of=\$P bs=1M conv=fsync 2>/dev/null
echo 3 >/proc/sys/vm/drop_caches
[ "\$(head -c $size \$P | sha256sum | cut -d' ' -f1)" = $want ] || { dd if=/var/lib/boot-previous.img of=\$P bs=1M conv=fsync; echo "did not verify; the old kernel was put back"; exit 1; }
echo "written; restarting"
(sleep 2; reboot) >/dev/null 2>&1 &
E2
    ;;
  *) echo "Usage: $0 address [interface|kernel boot.img]" >&2; exit 2 ;;
esac
