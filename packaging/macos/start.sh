#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:$PATH"
if [[ $(uname -m) != arm64 ]] || ! command -v brew >/dev/null; then
  echo 'PetsKTV requires Apple Silicon and native Homebrew (https://brew.sh).'
  exit 1
fi
missing=()
for tool in uv deno ffmpeg llama-server; do
  if ! command -v "$tool" >/dev/null; then
    if [[ $tool == llama-server ]]; then missing+=(llama.cpp); else missing+=("$tool"); fi
  fi
done
if (( ${#missing[@]} )); then brew install "${missing[@]}"; fi
app="$HOME/Library/Application Support/PetsKTV/app"
mkdir -p "$app"
for dir in server web; do
  mkdir -p "$app/$dir"
  rsync -a --delete "payload/$dir/" "$app/$dir/"
done
cp payload/{pyproject.toml,uv.lock,installed.ini} "$app/"
cd "$app"
uv sync --locked --python 3.11
exec .venv/bin/python -m server.ktv.main --open-browser
