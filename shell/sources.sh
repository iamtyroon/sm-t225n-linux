#!/bin/sh
# The Keiyoushi app: Mihon's sources through Suwayomi, a server that runs only while its window is open,
# because it takes some 400 MB. Only this tablet can reach it.
exec 9>"${XDG_RUNTIME_DIR:-/tmp}/keiyoushi.lock"
flock -w 20 9 || exit 0 # closed a moment ago and still stopping, or already starting
address=http://127.0.0.1:4567
data=$HOME/.local/share/suwayomi
mkdir -p "$data"
set_() { echo "-Dsuwayomi.tachidesk.config.server.$1"; }
java -Xmx256m -XX:+UseSerialGC -XX:TieredStopAtLevel=1 -XX:MaxMetaspaceSize=192m -Djava.awt.headless=true \
  -XX:+AutoCreateSharedArchive -XX:SharedArchiveFile="$data/java.jsa" \
  "$(set_ "rootDir=$data")" "$(set_ ip=127.0.0.1)" "$(set_ port=4567)" "$(set_ systemTrayEnabled=false)" \
  "$(set_ initialOpenInBrowserEnabled=false)" "$(set_ kcefEnabled=false)" \
  -jar /usr/share/suwayomi/suwayomi.jar >/tmp/suwayomi.log 2>&1 9>&- &
server=$!
trap 'kill $server; wait $server' EXIT
until wget -q -O /dev/null "$address/" 2>/dev/null; do
  kill -0 $server 2>/dev/null || { notify-send -a Tablet "Keiyoushi didn't start" "$(tail -n 1 /tmp/suwayomi.log)"; exit 1; }
  sleep .5
done
if [ ! -e "$data/keiyoushi-added" ]; then
  wget -q -O - --header 'Content-Type: application/json' --post-data '{"query":"mutation{addExtensionStore(input:{indexUrl:\"https://raw.githubusercontent.com/keiyoushi/extensions/repo/index.pb\"}){extensionStore{name}}}"}' \
    "$address/api/graphql" | grep -q '"name"' && touch "$data/keiyoushi-added"
fi
angelfish-webapp keiyoushi.desktop
