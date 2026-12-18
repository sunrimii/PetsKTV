#!/bin/bash
# Build the private runtime on an arm64 Mac, never on the user's machine.
set -euo pipefail
runtime=$1
work=$2
mkdir -p "$runtime/bin" "$runtime/llama"
fetch() {
  curl --fail --silent --show-error --location --retry 3 "$1" -o "$work/archive"
  echo "$2  $work/archive" | shasum -a 256 -c -
}

fetch 'https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.11.18%2B20261215-aarch64-apple-darwin-install_only_stripped.tar.gz' 4532afc17efb9c01267f8ff8e691b5cbd7479e5dfa77c8987043c8d6124af2c8
tar -xzf "$work/archive" -C "$runtime"
fetch 'https://github.com/astral-sh/uv/releases/download/0.13.17/uv-aarch64-apple-darwin.tar.gz' 12d7e5283a4107716389940d8b7b9eff3e5e8152edf3cf51b26d3a7b6736b4ab
tar -xzf "$work/archive" -C "$work" --strip-components 1 uv-aarch64-apple-darwin/uv
"$work/uv" export --locked --no-dev --no-emit-project -o "$work/requirements.txt"
"$work/uv" pip install --python "$runtime/python/bin/python3" --break-system-packages -r "$work/requirements.txt"

fetch 'https://registry.npmjs.org/@ffmpeg-installer/darwin-arm64/-/darwin-arm64-4.1.5.tgz' 8a4306e64ed3ba3cb5e51093266c8c72f65314bec146c899a50426f21aaa0f44
tar -xzf "$work/archive" -C "$runtime/bin" --strip-components 1 package/ffmpeg
fetch 'https://registry.npmjs.org/@ffprobe-installer/darwin-arm64/-/darwin-arm64-5.0.1.tgz' 27069fc32879761968823c3ce5353d3c6573f5df7d83d40b60bc2d878e886d39
tar -xzf "$work/archive" -C "$runtime/bin" --strip-components 1 package/ffprobe
cp "$(command -v deno)" "$runtime/bin/deno"
fetch 'https://github.com/ggml-org/llama.cpp/releases/download/b13373/llama-b13373-bin-macos-arm64.tar.gz' 0791281e1631eda5a27f6ee864ed05a8ae0054629e354d25465a200816d9e410
tar -xzf "$work/archive" -C "$runtime/llama" --strip-components 1
export PATH="$runtime/bin:$runtime/llama:/usr/bin:/bin"
ffmpeg -v error -f lavfi -i anullsrc -t 0.1 -c:a libmp3lame "$work/test.mp3"
ffprobe -v error "$work/test.mp3"
deno --version
llama-server --version
"$runtime/python/bin/python3" -c 'from server.ktv.main import create_app; from audio_separator.separator import Separator; import torch; create_app()'
