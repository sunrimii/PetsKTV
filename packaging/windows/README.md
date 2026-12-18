# Windows x64 online installer

Run `PetsKTV-Setup.exe` with internet access. The installer bundles the
player, the CPU tools, a portable CPython, uv and [the project lockfile](../../uv.lock).
It chooses CUDA 12.8 if the NVIDIA GPU and driver qualify, otherwise CPU.
Pass `/CPU` to test or force CPU. There are no PetsKTV runtime ZIPs to publish:
uv installs from the locked public package sources and the CUDA llama.cpp tools
come from their GitHub release. Setup does not download model weights.

The first installation lets you choose a destination, defaulting to
`%LOCALAPPDATA%\Programs\PetsKTV`. Upgrades reuse the previous destination,
including installations in the older location.
Setup keeps the portable CPython, uv cache and project environment inside the
selected PetsKTV folder. It does not install global packages, change PATH, or
register Python with Windows. The shortcut runs the private interpreter
directly; uv is not required when launching the application. The application
files are in `app/`, separate from the song library and Python environment.
As in development, PetsKTV looks in `app/.tools/` for weights and downloads
missing models from public upstreams on first use. Existing installations can
still use weights in the old `models/` directory without redownloading them.
Uninstall retains the song library and model weights.

## Build

1. Build `web/dist` using Deno as described in the [project README](../../README.md).
2. Prepare a build directory with Windows x64 [uv 0.13.17](https://github.com/astral-sh/uv/releases/tag/0.13.17)
   as `uv.exe`, the [pinned portable CPython archive](https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.11.18%2B20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz)
   as `python-windows.tar.gz`, and Windows x64 ZIPs named `deno.zip`, `ffmpeg.zip` and
   `llama-cpu.zip`. Use [Deno](https://github.com/denoland/deno/releases),
   [FFmpeg with libmp3lame and ffprobe](https://github.com/BtbN/FFmpeg-Builds/releases),
   and [llama.cpp](https://github.com/ggml-org/llama.cpp/releases). Keep their
   license notices. The CUDA assets are pinned separately in the installer.
3. Run `python packaging/windows/stage.py <build-directory>`. Neither a prepared
   Python runtime nor model weights are needed on the build machine.
4. Compile with Inno Setup 6.7 or newer:
   `ISCC.exe /DAppPath="<build-directory>\release\payload\app" /O"<installer-directory>" packaging\windows\PetsKTV.iss`.
   Distribute only `PetsKTV-Setup.exe`.

For a published build, also pass `/DBuildVersion=1.2.3 /DReleaseRepo=OWNER/REPO`
and publish stable releases with tags such as `v1.2.3` in that public GitHub
repository. Settings checks its latest stable release and links to the release
page when the tag is newer. This does not automatically download or install an
update. A build without `ReleaseRepo` reports that the source is not configured.

Update Python dependencies in [pyproject.toml](../../pyproject.toml), regenerate
`uv.lock` with `uv lock`, and test both CPU and CUDA before publishing.
