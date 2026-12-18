#!/bin/bash
# Exercise the packaged entry point, capturing the browser URL instead of opening Safari.
set -eu
resources=$1
work=$2
export HOME="$work/test user"
mkdir -p "$HOME"
cat > "$work/browser" <<'BROWSER'
#!/bin/sh
echo "$1" >> "$HOME/browser-urls"
BROWSER
chmod +x "$work/browser"
export BROWSER="$work/browser %s"
"$resources/start.sh" > "$work/start.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true' EXIT
for ((i=0; i<60; i++)); do
  if [[ -s "$HOME/browser-urls" ]]; then break; fi
  if ! kill -0 "$pid" 2>/dev/null; then cat "$work/start.log"; exit 1; fi
  sleep 1
done
url=$(cat "$HOME/browser-urls")
[[ "$url" =~ ^http://127\.0\.0\.1:[0-9]+/$ ]]
curl -fsS "$url" -o "$work/player.html"
grep -qi '<!doctype html>' "$work/player.html"
