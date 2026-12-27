#!/usr/bin/env bash
# GitHub runs this on Mac and Linux: install the packed app, connect an AI app and open the window.
# If something fails, the last lines appear on the public page of the run.
set -euo pipefail

log=$(mktemp)
exec > >(tee "$log") 2>&1
show_problem() {
  status=$?
  set +x
  pkill -i tooldock || true
  if [ "$status" -ne 0 ]; then
    sleep 1 # Let the last lines arrive.
    text=$(tail -n 30 "$log" | tail -c 3000 | sed 's/%/%25/g' | awk '{ printf "%s%%0A", $0 }')
    echo "::error title=The app did not start::$text"
  fi
}
trap show_problem EXIT
set -x

bundles=desktop/src-tauri/target/release/bundle
if [ "$(uname)" = Darwin ]; then
  app=$bundles/macos/ToolDock.app
  codesign --verify --deep --strict --verbose=2 "$app"
  engine=$app/Contents/Resources/engine/tooldock-engine
  start=("$app/Contents/MacOS/tooldock")
else
  sudo apt-get install -y -qq xvfb dbus-daemon ./"$bundles"/deb/*.deb > /dev/null
  engine=/usr/lib/ToolDock/engine/tooldock-engine
  start=(xvfb-run -a dbus-run-session tooldock)
fi

mkdir -p "$HOME/papers"
"$engine" connect gemini-cli
"$engine" allow "$HOME/papers"
"$engine" doctor
grep -q tooldock "$HOME/.gemini/settings.json"

"${start[@]}" > "$log.window" 2>&1 & # Its own file, so GitHub does not wait for the app.
window=$!
sleep 20
cat "$log.window"
kill -0 "$window"                               # The window is still open.
pgrep -f "tooldock-engine desktop-worker"       # The engine answers it.
kill "$window"
