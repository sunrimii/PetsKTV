"""Prepare verified model files for local development and Docker builds."""

import hashlib
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

TOOLS = Path(__file__).resolve().parents[1] / '.tools'
SEPARATOR_URL = 'https://github.com/nomadkaraoke/python-audio-separator/releases/download/model-configs'
CHECKS_URL = ('https://raw.githubusercontent.com/TRvlvr/application_data/'
              'faee4f38b4d87cd39951984da90c23edfc832216/filelists/download_checks.json')
TIFA_URL = 'https://github.com/openvpi/TIFA/releases/download/v1.0.0/TIFA-1.0.zip'
TIFA_ZIP_SHA256 = '36595b2746f0d1183346fd448c7b99df9d7c51fd403bc45025438c3ebf439396'
TIFA_TREE_SHA256 = 'e7d1bf1c802b8dad8cc2e0146ce1e718f17ec396621c0dab61dac46f016680ea'


def digest(path: Path) -> bytes:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').digest()


def download(url: str, destination: Path, expected: str) -> None:
    if destination.is_file() and digest(destination).hex() == expected:
        return
    print(f'Downloading {destination.name}', flush=True)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temporary:
        pending = Path(temporary) / destination.name
        with urlopen(url, timeout=120) as response, pending.open('wb') as output:
            copyfileobj(response, output, 1024 * 1024)
        if digest(pending).hex() != expected:
            raise ValueError(f'Checksum mismatch for {destination.name}')
        pending.replace(destination)


def tifa_digest(root: Path) -> str:
    # Include names and contents so missing dictionaries invalidate the cache.
    result = hashlib.sha256()
    for path in sorted(root.rglob('*')):
        if path.is_file():
            result.update(path.relative_to(root).as_posix().encode())
            result.update(digest(path))
    return result.hexdigest()


def prepare_tifa() -> None:
    target = TOOLS / 'tifa/TIFA-1.0'
    if tifa_digest(target) == TIFA_TREE_SHA256:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as directory:
        work = Path(directory)
        archive = work / 'TIFA-1.0.zip'
        download(TIFA_URL, archive, TIFA_ZIP_SHA256)
        with ZipFile(archive) as release:
            release.extractall(work)
        extracted = work / target.name
        if tifa_digest(extracted) != TIFA_TREE_SHA256:
            raise ValueError('Unexpected TIFA model files')
        for source in extracted.rglob('*'):
            if source.is_file():
                destination = target / source.relative_to(extracted)
                destination.parent.mkdir(parents=True, exist_ok=True)
                source.replace(destination)


def main() -> None:
    separator = TOOLS / 'separator'
    download(CHECKS_URL, separator / 'download_checks.json',
             'd3622e1fa19c161d3cf704927711b453d593a3f1eb0f2e0838c3136907935151')
    for filename, checksum in {
        'vocals_mel_band_roformer.ckpt': '87201f4d31afb5bc79993230fc49446918425574db48c01c405e44f365c7559e',
        'vocals_mel_band_roformer.yaml': 'b958b29c8f7195f0d86bee6759a33980db675c4ecaf2fcaa80fa125828e6cd38',
    }.items():
        download(f'{SEPARATOR_URL}/{filename}', separator / filename, checksum)
    prepare_tifa()
    print('Mel-Band RoFormer and TIFA 1.0 are ready.')


if __name__ == '__main__':
    main()
