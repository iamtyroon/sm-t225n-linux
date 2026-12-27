#!/bin/sh
# The Keiyoushi app: Mihon's sources through Suwayomi, a server that runs only while its window is open,
# because it takes some 350 MB. Only this tablet can reach it.
exec 9>"${XDG_RUNTIME_DIR:-/tmp}/keiyoushi.lock"
flock -w 20 9 || exit 0 # closed a moment ago and still stopping, or already starting
address=http://127.0.0.1:4567
data=$HOME/.local/share/suwayomi
jar=/usr/share/suwayomi/suwayomi.jar
java=/usr/lib/jvm/java-25-openjdk
mkdir -p "$data"
set_() { echo "-Dsuwayomi.tachidesk.config.server.$1"; }
run() { # run EXTRA...: becomes Java with our limits, so call it with & or in ( )
  exec "$java/bin/java" -Xmx256m -XX:+UseSerialGC -XX:TieredStopAtLevel=1 -XX:MaxMetaspaceSize=192m "$@" -jar "$jar"
}
# What Java learned in the first start makes the next ones four seconds shorter. Made again after an update of either.
learned=$data/start-$(stat -c %Y%s "$jar" "$java/lib/server/libjvm.so" | tr -d '\n').aot
if [ -e "$learned" ]; then mode=-XX:AOTCache=$learned; else mode="-XX:AOTMode=record -XX:AOTConfiguration=$data/start.conf"; fi
# shellcheck disable=SC2086 # two words
run $mode -Djava.awt.headless=true "$(set_ "rootDir=$data")" "$(set_ ip=127.0.0.1)" "$(set_ port=4567)" \
  "$(set_ systemTrayEnabled=false)" "$(set_ initialOpenInBrowserEnabled=false)" "$(set_ kcefEnabled=false)" >/tmp/suwayomi.log 2>&1 9>&- &
server=$!
finish() {
  kill $server
  wait $server
  rm -rf /tmp/tachidesk_network_cache*
  [ -n "$answered" ] || rm -f "$data/start.conf" # closed too early to learn from
  [ -e "$data/start.conf" ] || return 0
  rm -f "$data"/start-*.aot "$data/java.jsa"
  ( (run -XX:AOTMode=create -XX:AOTConfiguration="$data/start.conf" -XX:AOTCache="$learned.new") && mv "$learned.new" "$learned"
  rm -f "$data/start.conf" "$learned.new") >/tmp/suwayomi-learn.log 2>&1 9>&- &
}
# The window opens at once with a page that waits for the server
app=$HOME/.local/share/applications/keiyoushi.desktop
sed "s|^URL=.*|URL=data:text/html;base64,$(base64 -w 0 "${0%/*}/starting.html")|" "${0%/*}/keiyoushi.desktop" >"$app"
angelfish-webapp keiyoushi.desktop &
window=$!
answered=
trap finish EXIT
until wget -q -O /dev/null "$address/" 2>/dev/null; do
  kill -0 $window 2>/dev/null || exit 0
  kill -0 $server 2>/dev/null || { kill $window; notify-send -a Tablet "Keiyoushi didn't start" "$(tail -n 1 /tmp/suwayomi.log)"; exit 1; }
  sleep .5
done
answered=1
if [ ! -e "$data/keiyoushi-added" ]; then
  wget -q -O - --header 'Content-Type: application/json' --post-data '{"query":"mutation{addExtensionStore(input:{indexUrl:\"https://raw.githubusercontent.com/keiyoushi/extensions/repo/index.pb\"}){extensionStore{name}}}"}' \
    "$address/api/graphql" | grep -q '"name"' && touch "$data/keiyoushi-added"
fi
wait $window
