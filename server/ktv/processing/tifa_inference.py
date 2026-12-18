"""Whole-track Chinese and English alignment using TIFA 1.0 model assets."""

from dataclasses import dataclass
import json
from pathlib import Path

import librosa
import numpy as np
import torch
from torch.nn import functional as F
import yaml
from g2pflow import G2PPipelineConfig, Language, build_pipeline_from_config

from .tifa_decode import decode, word_timings
from .tifa_model import TifaModel
from .tifa_pronunciation import SPACE, best_readings, masked_transcript


SAMPLE_RATE = 48_000
HOP = 480
FFT_SIZE = 2048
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
def infer(checkpoint: Path, waveform: np.ndarray, rate: int, lyrics: list[str], device: str):
    encoded = pronunciations(checkpoint.parent, lyrics)
    mel = spectrogram(waveform, rate, device)
    weights = torch.load(checkpoint, map_location='cpu', weights_only=True)['state_dict']
    model = TifaModel()
    model.load_state_dict({name.removeprefix('model.'): value for name, value in weights.items()})
    del weights
    model.eval().to(device)
    selected, capacity = select_pronunciations(model, mel, encoded)
    phone_ids = [phone for reading in selected for phone in reading.phones]
    owners = [owner for (owner, _), reading in zip(encoded, selected) for _ in reading.phones]
    groups = [start for reading in selected for start in reading.group_starts] + [True]
    padded_ids = phone_ids + [0] * (capacity - len(phone_ids))
    frames, phones, _ = model(mel, torch.tensor(padded_ids, device=device))
    phones = phones[:len(phone_ids)]
    similarity = F.normalize(frames, dim=-1, eps=1e-8) @ F.normalize(phones, dim=-1, eps=1e-8).T
    spans = decode(similarity.cpu().numpy(), np.asarray(groups))
    return word_timings(spans, groups, owners, round(len(waveform) / rate * 1000), HOP * 1000 // SAMPLE_RATE)
