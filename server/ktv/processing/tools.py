from hashlib import sha256
from pathlib import Path
import os
from shutil import which
import subprocess
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[3]
TOOLS = ROOT / '.tools'
INSTALLED = (ROOT / 'installed.ini').is_file()
EXE = '.exe' if os.name == 'nt' else ''
LOCAL_FFMPEG = TOOLS / 'ffmpeg' / 'bin' / f'ffmpeg{EXE}'
FFMPEG = LOCAL_FFMPEG if LOCAL_FFMPEG.is_file() else Path(which('ffmpeg') or LOCAL_FFMPEG)


def model_path(relative: str) -> Path:
    local = TOOLS / relative
    legacy = ROOT.parent / 'models' / relative
    return legacy if INSTALLED and not local.is_file() and legacy.is_file() else local


def download_verified(url: str, destination: Path, expected_sha256: str) -> None:
    """Download to a caller-owned temporary path and verify before it is published."""
    digest = sha256()
    with urlopen(url, timeout=60) as response, destination.open('wb') as output:
        while chunk := response.read(1024 * 1024):
            output.write(chunk)
            digest.update(chunk)
    if digest.hexdigest() != expected_sha256:
        raise ValueError(f'Model download checksum mismatch: {url}')


def run_tool(command: list[str], *, timeout: int) -> bytes:
    try:
        return subprocess.run(command, check=True, capture_output=True, timeout=timeout).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        output = error.stderr or getattr(error, 'stdout', None) or b''
        if output:
            raise RuntimeError(output[-4000:].decode('utf-8', errors='replace').strip()) from error
        raise
