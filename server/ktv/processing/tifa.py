"""Align a full vocal track with OpenVPI TIFA."""

from collections.abc import Callable
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Lock
import unicodedata
from zipfile import ZipFile

import yaml

from .aligned_lyrics import source_lines, write_lyrics
from .tools import TOOLS, download_verified, model_path


MODEL_RELEASE = 'https://github.com/openvpi/TIFA/releases/download/v1.0.0/TIFA-1.0.zip'
MODEL_SHA256 = '36595b2746f0d1183346fd448c7b99df9d7c51fd403bc45025438c3ebf439396'
MODEL_LOCK = Lock()
TOKEN = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)*|[0-9]+|[^\W\d_]", re.UNICODE)
NUMERALS = str.maketrans('0123456789', '零一二三四五六七八九')


def model_checkpoint(log: Callable[[str], None]) -> Path:
    with MODEL_LOCK:
        cached = model_path('tifa/TIFA-1.0/model.pt')
        if cached.is_file():
            return cached
        installed = TOOLS / 'tifa-src/TIFA-1.0/model.pt'  # Legacy local model assets.
        if installed.is_file():
            return installed
        cache = cached.parents[1]
        log('Downloading TIFA 1.0 weights (166 MB, first use).')
        cache.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix='.download-', dir=cache) as temporary:
            work = Path(temporary)
            archive = work / 'model.zip'
            download_verified(MODEL_RELEASE, archive, MODEL_SHA256)
            with ZipFile(archive) as release:
                release.extractall(work)
            extracted = work / 'TIFA-1.0'
            # Publish the checkpoint last when repairing an incomplete cache.
            if cached.parent.is_dir() and not cached.is_file():
                for source in extracted.rglob('*'):
                    relative = source.relative_to(extracted)
                    if source.is_file() and relative != Path(cached.name):
                        destination = cached.parent / relative
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        source.replace(destination)
                (extracted / cached.name).replace(cached)
            elif not cached.is_file():
                try:
                    extracted.rename(cached.parent)
                except OSError:
                    if not cached.is_file():
                        raise
        log('TIFA 1.0 weights cached.')
    return cached


def pronunciation_text(display: str, convert: Callable[[str], str]) -> str:
    normalized = unicodedata.normalize('NFKC', display)
    token = ''.join(TOKEN.findall(normalized)).lower()
    return convert(token.translate(NUMERALS))


def transcript_lines(document, convert: Callable[[str], str]):
    lines = []
    for text in source_lines(document):
        matches = list(TOKEN.finditer(text))
        if not matches:
            continue
        tokens = []
        for index, match in enumerate(matches):
            start = match.start() if index else 0
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            tokens.append((text[start:end], pronunciation_text(match[0], convert)))
        lines.append((text, tokens))
    if not lines:
        raise ValueError('No lyrics to align.')
    return lines


def align(folder: Path, audio: Path, device: str, log: Callable[[str], None], checkpoint: Path) -> None:
    import soundfile
    from opencc import OpenCC

    from .tifa_inference import infer

    document = yaml.safe_load((folder / 'normalized.yaml').read_text(encoding='utf-8'))
    lines = transcript_lines(document, OpenCC('t2s').convert)
    expected = [pronunciation for _, tokens in lines for _, pronunciation in tokens]
    log(f'Aligning the full track with TIFA 1.0 ({len(expected)} lyric tokens).')

    samples, rate = soundfile.read(audio, dtype='float32', always_2d=True)
    if not samples.size:
        raise ValueError('No audio to align.')
    waveform = samples.mean(axis=1)
    del samples
    spans = iter(infer(checkpoint, waveform, rate, expected, device))
    timings = [[next(spans) for _ in tokens] for _, tokens in lines]
    metadata = dict(document['metadata'], duration_ms=round(len(waveform) / rate * 1000))
    with TemporaryDirectory(prefix='.tifa-', dir=folder) as temporary:
        result = Path(temporary) / 'lyrics.yaml'
        write_lyrics(result, metadata, lines, timings, 1)
        result.replace(folder / 'lyrics.yaml')
