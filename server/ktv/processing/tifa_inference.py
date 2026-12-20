"""Segmented Chinese and English alignment using TIFA 1.0 model assets."""

from collections.abc import Callable
from dataclasses import dataclass
import json
from pathlib import Path

import librosa
import numpy as np
import torch
from torch.nn import functional as F
import yaml
from g2pflow import G2PPipelineConfig, Language, build_pipeline_from_config

from .tifa_decode import decode, fill_missing, word_spans
from .tifa_model import TifaModel
from .tifa_pronunciation import SPACE, best_readings, masked_transcript


SAMPLE_RATE = 48_000
HOP = 480
FFT_SIZE = 2048
FPS = SAMPLE_RATE // HOP
FRAME_MS = 1000 // FPS
MAX_SAMPLE = 24 * FPS
EDGE_CONTEXT = 3 * FPS // 4
LANGUAGES = ('zh', 'en')


@dataclass(frozen=True)
class Pronunciation:
    phones: tuple[int, ...]
    group_starts: tuple[bool, ...]


def pronunciations(model_dir: Path, lyrics: list[str]) -> list[tuple[int, list[Pronunciation]]]:
    config = yaml.safe_load((model_dir / 'config.yaml').read_text(encoding='utf-8'))['inference']['g2p']
    config['converters'] = [converter for converter in config['converters']
                            if converter['id'] in ('chinese-pinyin', 'lstm')]
    pipeline = build_pipeline_from_config(G2PPipelineConfig.model_validate(config), root_path=model_dir)
    vocabulary = json.loads((model_dir / 'vocabulary.json').read_text(encoding='utf-8'))['symbols']

    encoded = []
    owner = 0
    offset = 0
    for word in pipeline.convert(' '.join(lyrics), languages=list(LANGUAGES)):
        label = word.text.lower()
        if owner >= len(lyrics) or not label or not lyrics[owner].startswith(label, offset):
            raise ValueError('TIFA pronunciation text does not match the lyric transcript.')
        languages = LANGUAGES if word.language is Language.ANY else (word.language,)
        candidates = []
        for reading in word.readings:
            for path in reading.paths:
                phones = []
                starts = []
                for group in path:
                    for index, symbol in enumerate(group.phonemes):
                        phone = vocabulary.get(symbol)
                        if phone is None:
                            phone = next((vocabulary[f'{lang}/{symbol}'] for lang in languages
                                          if f'{lang}/{symbol}' in vocabulary), None)
                        if phone is None or phone <= SPACE:
                            raise ValueError(f'TIFA cannot encode phoneme {symbol!r} in {word.text!r}.')
                        phones.append(phone)
                        starts.append(index == 0)
                if phones:
                    candidates.append(Pronunciation(tuple(phones), tuple(starts)))
        if not candidates:
            raise ValueError(f'TIFA has no pronunciation for {word.text!r}.')
        encoded.append((owner, candidates))
        offset += len(label)
        if offset == len(lyrics[owner]):
            owner += 1
            offset = 0
    if owner != len(lyrics):
        raise ValueError('TIFA pronunciation text does not cover the lyric transcript.')
    return encoded


def select_pronunciations(model, mel, encoded):
    candidates = [[reading.phones for reading in readings] for _, readings in encoded]
    template, segments, fragments, capacity = masked_transcript(candidates)
    if len(segments) == 1:
        return [readings[0] for _, readings in encoded], capacity
    template.extend([0] * (capacity - len(template)))
    _, _, logits = model(mel, torch.tensor(template, device=mel.device))
    choices = best_readings(logits.log_softmax(-1).cpu().numpy(), segments, fragments,
                            [len(readings) for readings in candidates])
    return [readings[choice] for (_, readings), choice in zip(encoded, choices)], capacity


def spectrogram(waveform: np.ndarray, rate: int, device: str):
    # Preserve the model input from the previous PCM16 WAV handoff without disk I/O.
    waveform = np.clip(np.floor(waveform * 32768), -32768, 32767) / 32768
    if rate != SAMPLE_RATE:
        waveform = librosa.resample(waveform, orig_sr=rate, target_sr=SAMPLE_RATE)
    padding = (FFT_SIZE - HOP) // 2
    if len(waveform) <= padding:
        raise ValueError('Audio is too short for TIFA alignment.')
    signal = torch.from_numpy(waveform).to(device)
    signal = F.pad(signal.unsqueeze(0), (padding, padding), mode='reflect').squeeze(0)
    spectrum = torch.stft(signal, FFT_SIZE, hop_length=HOP, center=False,
                          window=torch.hann_window(FFT_SIZE, device=device), return_complex=True).abs()
    mel_basis = librosa.filters.mel(sr=SAMPLE_RATE, n_fft=FFT_SIZE, n_mels=80, fmin=0, fmax=8000)
    mel = torch.from_numpy(mel_basis).to(device) @ spectrum
    return mel.clamp_min(1e-5).log().transpose(0, 1).contiguous()


@torch.inference_mode()
def infer(checkpoint: Path, waveform: np.ndarray, rate: int, lyrics: list[str], device: str,
          anchors: dict[int, int | None], log: Callable[[str], None]) -> list[list[int]]:
    encoded = pronunciations(checkpoint.parent, lyrics)
    mel = spectrogram(waveform, rate, device)
    weights = torch.load(checkpoint, map_location='cpu', weights_only=True)['state_dict']
    model = TifaModel()
    model.load_state_dict({name.removeprefix('model.'): value for name, value in weights.items()})
    del weights
    model.eval().to(device)
    offsets = np.searchsorted([owner for owner, _ in encoded], range(len(lyrics) + 1))
    frames = min(len(mel), len(waveform) * FPS // rate)
    # Ignore long silent intros/outros, including those exposed by a split.
    peak = mel.amax(dim=1).cpu().numpy()
    active = np.flatnonzero(peak[:frames] > max(-10, peak.max() - 5.0))
    if not len(active):
        raise ValueError('No audible signal for TIFA alignment.')
    result = np.zeros((len(lyrics), 2), dtype=np.int64)

    def refine(first, last, left, right, parent=None):
        """Re-score both halves independently, keeping absolute frame numbers."""
        lo, hi = np.searchsorted(active, [left, right])
        if lo < hi:
            left = max(left, int(active[lo]) - EDGE_CONTEXT)
            right = min(right, int(active[hi - 1]) + EDGE_CONTEXT + 1)
        segment = [(owner - first, paths) for owner, paths in encoded[offsets[first]:offsets[last]]]
        words, confidence, agreement = align_sample(model, mel[left:right], segment)
        words += left
        split = choose_split(words, confidence, first, anchors, left, right)
        if split is None:
            fallback = parent is not None and parent[1].mean() > confidence.mean() + 0.05
            if fallback:
                words, confidence = parent
            result[first:last] = words
            source = 'kept previous pass' if fallback else f'agreement={agreement:.3f}'
            log(f'TIFA {left / FPS:.2f}–{right / FPS:.2f}s: {source}, '
                f'confidence={confidence.mean():.3f}, skipped={sum(words[:, 0] == words[:, 1])}')
            return
        index, cut = split
        refine(first, first + index, left, cut, (words[:index], confidence[:index]))
        refine(first + index, last, cut, right, (words[index:], confidence[index:]))

    refine(0, len(lyrics), 0, frames)
    return (fill_missing(result, frames) * FRAME_MS).tolist()


def align_sample(model, mel, encoded):
    """One audio/transcript pair, matching OpenVPI's score then align workflow."""
    selected, capacity = select_pronunciations(model, mel, encoded)
    phone_ids = [phone for reading in selected for phone in reading.phones]
    owners = [owner for (owner, _), reading in zip(encoded, selected) for _ in reading.phones]
    groups = [start for reading in selected for start in reading.group_starts] + [True]
    ids = torch.tensor(phone_ids + [0] * (capacity - len(phone_ids)), device=mel.device)
    frames, phones, logits = model(mel, ids)
    n = len(phone_ids)
    agreement = logits[:n].softmax(-1).gather(1, ids[:n, None]).mean().item()
    similarity = F.normalize(frames, dim=-1, eps=1e-8) @ F.normalize(phones[:n], dim=-1, eps=1e-8).T
    similarity = similarity.cpu().numpy()
    spans = decode(similarity, np.asarray(groups))
    words, confidence = word_spans(spans, owners, similarity)
    return words, confidence, agreement


def choose_split(words, confidence, first, anchors, left, right):
    """Prefer well-supported line boundaries near the middle of long samples."""
    n = len(words)
    if right - left <= MAX_SAMPLE or n < 8:
        return None
    options = []
    # Keep at least 20% of the tokens on each side to bound recursion depth.
    margin = max(2, n // 5)
    for i in range(margin, n - margin + 1):
        end, start = int(words[i - 1, 1]), int(words[i, 0])
        cut = (end + start) // 2
        if min(cut - left, right - cut) < 3 * FPS:
            continue
        score = confidence[i - 2:i + 2].mean() - 0.4 * abs(i / n - 0.5)
        if first + i in anchors:
            score += 0.12
            stamp = anchors[first + i]
            if isinstance(stamp, (float, int)) and abs(stamp / FRAME_MS - start) < FPS:
                score += 0.1
        score += min(start - end, 50) / 500
        options.append((score, i, cut))
    return max(options)[1:] if options else None
