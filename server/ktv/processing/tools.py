from pathlib import Path
from shutil import which
import subprocess

ROOT = Path(__file__).resolve().parents[3]
APP_DIR = ROOT.parent if ROOT == Path('/app/project') else ROOT
TOOLS = APP_DIR / '.tools'
FFMPEG = Path(which("ffmpeg") or "/usr/bin/ffmpeg")


def run_tool(command: list[str], *, timeout: int) -> bytes:
    try:
        return subprocess.run(command, check=True, capture_output=True, timeout=timeout).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        output = error.stderr or getattr(error, 'stdout', None) or b''
        if output:
            raise RuntimeError(output[-4000:].decode('utf-8', errors='replace').strip()) from error
        raise
