from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
import re
from shutil import which
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import Lock
import time
from urllib.request import urlopen

from .normalize import clean
from .tools import EXE, TOOLS, download_verified, model_path


MODEL_NAME = 'gemma-4-E2B-it-Q4_K_M.gguf'
MODEL_URL = (
    'https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF/resolve/'
    f'0314792d7f1f7e229411f620751375812bb9faf2/{MODEL_NAME}'
)
MODEL_SHA256 = '740185b21d22ceb83a11c3aa62ad5842ef32c70f6096d756bbee85a1e4ec34b8'
MODEL_LOCK = Lock()


def model_weights(log: Callable[[str], None]) -> Path:
    with MODEL_LOCK:
        model = model_path(MODEL_NAME)
        if not model.is_file():
            log('Downloading Gemma 4 weights (3.1 GB, first use).')
            model.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(prefix='.download-', dir=model.parent) as temporary:
                download = Path(temporary) / MODEL_NAME
                download_verified(MODEL_URL, download, MODEL_SHA256)
                if not model.is_file():
                    download.replace(model)
            log('Gemma 4 weights cached.')
    return model


@contextmanager
def gemma_server(folder: Path, executable: Path, model: Path, *, accelerated: bool = False) -> Iterator[int]:
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    filename = 'gemma-gpu.log' if accelerated else 'gemma.log'
    with (folder / filename).open('w', encoding='utf-8') as log:
        process = subprocess.Popen([
            str(executable), '-m', str(model), '--host', '127.0.0.1', '--port', str(port),
            '-c', '4096', '-t', '6', '-ngl', '99' if accelerated else '0', '--reasoning', 'off',
        ], stdout=log, stderr=log)
        try:
            for _ in range(120):
                if process.poll() is not None:
                    raise RuntimeError('The local Gemma process failed to start.')
                try:
                    with urlopen(f'http://127.0.0.1:{port}/health', timeout=1):
                        break
                except OSError:
                    time.sleep(.5)
            else:
                raise RuntimeError('Timed out waiting for the local Gemma process.')
            yield port
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def gpu_llama_server(cpu_server: Path) -> Path | None:
    bundled = TOOLS / 'llama-gpu' / f'llama-server{EXE}'
    candidate = bundled if bundled.is_file() else cpu_server
    if not candidate.is_file():
        return None
    try:
        probe = subprocess.run([str(candidate), '--list-devices'], capture_output=True, check=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    devices = probe.stdout + probe.stderr
    if re.search(rb'^\s*(?:CUDA|Vulkan|Metal|ROCm|HIP|SYCL)\w*\s*:', devices, re.I | re.M):
        return candidate
    return None


def clean_with_gemma(document: dict, folder: Path, log: Callable[[str], None]) -> int:
    bundled = TOOLS / 'llama-cpu' / f'llama-server{EXE}'
    cpu_server = bundled if bundled.is_file() else Path(which('llama-server') or bundled)
    if not cpu_server.is_file():
        cpu_server = TOOLS / 'llama-gpu' / f'llama-server{EXE}'
    if not cpu_server.is_file():
        raise ValueError('llama-server was not found. Install it before using local Gemma.')
    model = model_weights(log)
    gpu_server = gpu_llama_server(cpu_server)
    if gpu_server:
        log('Gemma: using GPU')
        try:
            with gemma_server(folder, gpu_server, model, accelerated=True) as port:
                return clean(document, port)
        except (OSError, RuntimeError) as error:
            log(f'Gemma GPU inference failed; retrying on CPU: {error}')
    log('Gemma: using CPU')
    with gemma_server(folder, cpu_server, model) as port:
        return clean(document, port)
