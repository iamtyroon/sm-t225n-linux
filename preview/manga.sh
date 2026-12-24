#!/bin/sh
# Start Suwayomi if needed, wait for it, then open it in the browser.
URL=http://127.0.0.1:4567
ready() { wget -q -O /dev/null "$URL"; }

if ! ready; then
  setsid java -Xmx256m \
    -Dsuwayomi.tachidesk.config.server.ip=127.0.0.1 \
    -Dsuwayomi.tachidesk.config.server.initialOpenInBrowserEnabled=false \
    -Dsuwayomi.tachidesk.config.server.systemTrayEnabled=false \
    -jar /opt/suwayomi/Suwayomi-Server.jar >"$HOME/suwayomi.log" 2>&1 &
  n=0 # the first start unpacks files and can take minutes
  until ready; do n=$((n + 1)); [ "$n" -lt 300 ] || exit 1; sleep 1; done
fi
exec firefox-esr "$URL"
