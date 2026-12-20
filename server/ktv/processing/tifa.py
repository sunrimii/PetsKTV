"""Align vocal phrases with OpenVPI TIFA."""

from collections.abc import Callable
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unicodedata

import yaml

from .aligned_lyrics import source_lines, write_lyrics


TOKEN = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)*|[0-9]+|[^\W\d_]", re.UNICODE)
NUMERALS = str.maketrans('0123456789', '零一二三四五六七八九')


def pronunciation_text(display: str, convert: Callable[[str], str]) -> str:
    normalized = unicodedata.normalize('NFKC', display)
    token = ''.join(TOKEN.findall(normalized)).lower()
    return convert(token.translate(NUMERALS))


def transcript_lines(document, convert: Callable[[str], str]):
    lines = []
    for text, start_ms in source_lines(document):
        # Tokenize a pronunciation copy so café stays one word, but slice
        # subtitles from the original (including decomposed accent marks).
        spoken = []
        offsets = []
        for index, char in enumerate(text):
            if unicodedata.combining(char):
                continue
            base = unicodedata.normalize('NFD', char)[0]
            spoken.append(base if base.isascii() and base.isalpha() else char)
            offsets.append(index)
        matches = list(TOKEN.finditer(''.join(spoken)))
        if not matches:
            continue
        tokens = []
        for index, match in enumerate(matches):
            start = offsets[match.start()] if index else 0
            end = offsets[matches[index + 1].start()] if index + 1 < len(matches) else len(text)
            tokens.append((text[start:end], pronunciation_text(match[0], convert)))
        lines.append((text, tokens, start_ms))
    if not lines:
        raise ValueError('No lyrics to align.')
    return lines


def align(folder: Path, audio: Path, device: str, log: Callable[[str], None], checkpoint: Path) -> None:
    import soundfile
    from opencc import OpenCC

    from .tifa_inference import infer

    document = yaml.safe_load((folder / 'normalized.yaml').read_text(encoding='utf-8'))
    lines = transcript_lines(document, OpenCC('t2s').convert)
    expected = []
    anchors = {}
    for _, tokens, start_ms in lines:
        anchors[len(expected)] = start_ms
        expected.extend(pronunciation for _, pronunciation in tokens)
    log(f'Aligning {len(lines)} lines ({len(expected)} tokens) with TIFA 1.0.')

    samples, rate = soundfile.read(audio, dtype='float32', always_2d=True)
    if not samples.size:
        raise ValueError('No audio to align.')
    waveform = samples.mean(axis=1)
    del samples
    spans = iter(infer(checkpoint, waveform, rate, expected, device, anchors, log))
    timings = [[next(spans) for _ in tokens] for _, tokens, _ in lines]
    metadata = {field: document['metadata'].get(field, '') for field in ('title', 'artist')}
    metadata['duration_ms'] = round(len(waveform) / rate * 1000)
    with TemporaryDirectory(prefix='.tifa-', dir=folder) as temporary:
        result = Path(temporary) / 'lyrics.yaml'
        write_lyrics(result, metadata, [(text, tokens) for text, tokens, _ in lines], timings, 1)
        result.replace(folder / 'lyrics.yaml')
