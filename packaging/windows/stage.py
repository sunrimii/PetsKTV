"""Stage the Windows app and uv bootstrap files for Inno Setup."""

import argparse
from pathlib import Path, PurePosixPath
from shutil import copy2, copyfileobj, copytree, ignore_patterns
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]


def unpack(archive: Path, destination: Path, files: set[str], *, dlls: bool = False) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive) as release:
        for member in release.infolist():
            name = PurePosixPath(member.filename).name
            if not member.is_dir() and (name.lower() in files or (dlls and name.lower().endswith('.dll'))):
                with release.open(member) as source, (destination / name).open('wb') as output:
                    copyfileobj(source, output)


def stage_app(build: Path, payload: Path) -> None:
    app = payload / 'app'
    copytree(ROOT / 'server', app / 'server', ignore=ignore_patterns('__pycache__'))
    copytree(ROOT / 'web' / 'dist', app / 'web' / 'dist')
    unpack(build / 'ffmpeg.zip', app / '.tools' / 'ffmpeg' / 'bin', {'ffmpeg.exe', 'ffprobe.exe', 'license.txt'})
    unpack(build / 'deno.zip', app / '.tools', {'deno.exe'})
    unpack(build / 'llama-cpu.zip', app / '.tools' / 'llama-cpu', {'llama-server.exe', 'license'}, dlls=True)
    copy2(build / 'uv.exe', app)
    copy2(build / 'python-windows.tar.gz', app)
    copy2(ROOT / 'pyproject.toml', app)
    copy2(ROOT / 'uv.lock', app)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', type=Path, help='Directory with uv.exe and Windows tool ZIPs')
    args = parser.parse_args()
    build = args.build.resolve()
    payload = build / 'release' / 'payload'
    stage_app(build, payload)


if __name__ == '__main__':
    main()
