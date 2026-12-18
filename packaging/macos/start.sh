#!/bin/bash
set -eu
cd "$(dirname "$0")"
runtime="$PWD/runtime"
export PATH="$runtime/bin:$runtime/llama:/usr/bin:/bin:/usr/sbin:/sbin"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
app="$HOME/Library/Application Support/PetsKTV/app"
mkdir -p "$app"
for dir in server web; do
  mkdir -p "$app/$dir"
  rsync -a --delete "payload/$dir/" "$app/$dir/"
done
cp payload/{pyproject.toml,uv.lock,installed.ini} "$app/"
cd "$app"
exec "$runtime/python/bin/python3" -m server.ktv.main --open-browser
