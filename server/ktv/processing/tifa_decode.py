"""Monotonic, per-sample phoneme alignment for PetsKTV."""

from numba import njit
import numpy as np


@njit(cache=True)
def decode(similarity, can_wait, skip_penalty=np.float32(0.5)):
    """Return frame intervals using Viterbi with optional zero-frame phones.

    A phone can consume another frame, finish, or be skipped with a penalty.
    Silence can consume frames only at a pronunciation group boundary.
    """
    frames, phones = similarity.shape
    silent = np.empty(phones + 1, dtype=np.float32)
    sounding = np.full(phones, -np.inf, dtype=np.float32)
    phone_starts = np.zeros((frames + 1, phones), dtype=np.bool_)
    silence_sources = np.full((frames + 1, phones + 1), 2, dtype=np.uint8)
    for index in range(phones + 1):
        silent[index] = -index * skip_penalty

    for frame in range(1, frames + 1):
        for phone in range(phones):
            enter = silent[phone] > sounding[phone]
            phone_starts[frame, phone] = enter
            previous = silent[phone] if enter else sounding[phone]
            sounding[phone] = previous + similarity[frame - 1, phone]

        if not can_wait[0]:
            silent[0] = -np.inf
        for phone in range(phones):
            wait = silent[phone + 1] if can_wait[phone + 1] else -np.inf
            finish = sounding[phone]
            skip = np.float32(silent[phone] - skip_penalty)
            if skip > max(wait, finish):
                silent[phone + 1] = skip
                silence_sources[frame, phone + 1] = 2
            elif finish > wait:
                silent[phone + 1] = finish
                silence_sources[frame, phone + 1] = 1
            else:
                silent[phone + 1] = wait
                silence_sources[frame, phone + 1] = 0

    spans = np.zeros((phones, 2), dtype=np.int64)
    frame, completed = frames, phones
    while completed:
        source = silence_sources[frame, completed]
        if source == 0:
            frame -= 1
            continue
        completed -= 1
        end = frame
        if source == 1:
            while not phone_starts[frame, completed]:
                frame -= 1
            frame -= 1
        spans[completed, 0] = frame
        spans[completed, 1] = end
    return spans


def word_spans(spans, owners, similarity):
    """Ignore skipped phones as in TIFA --skip-handling omit, retaining word indices."""
    words = np.zeros((owners[-1] + 1, 2), dtype=np.int64)
    confidence = np.zeros(len(words))
    found = np.zeros(len(words), dtype=bool)
    for i, ((start, end), owner) in enumerate(zip(spans, owners, strict=True)):
        if not found[owner]:
            words[owner] = start, end
        if end > start:
            found[owner] = True
            words[owner, 1] = end
            confidence[owner] += similarity[start:end, i].mean()
    return words, confidence / np.bincount(owners)


def fill_missing(words, duration):
    """Estimate whole missing words locally, keeping pauses outside the repair."""
    if duration < len(words):
        raise ValueError('Audio too short for the number of lyric tokens.')
    i = 0
    while i < len(words):
        if words[i, 1] > words[i, 0]:
            i += 1
            continue
        j = i + 1
        while j < len(words) and words[j, 1] == words[j, 0]:
            j += 1
        left = int(words[i - 1, 1]) if i else 0
        right = int(words[j, 0]) if j < len(words) else duration
        count = j - i
        # Borrow at most half of each adjacent syllable when no pause exists.
        deficit = max(0, count * 8 - (right - left))
        if deficit and i:
            take = min((left - int(words[i - 1, 0])) // 2, (deficit + 1) // 2 if j < len(words) else deficit)
            left -= take
            words[i - 1, 1] = left
            deficit -= take
        if deficit and j < len(words):
            right += min((int(words[j, 1]) - right) // 2, deficit)
            words[j, 0] = right
        width = min(right - left, 18 * count)
        start = max(left, min(int(words[i, 0]), right - width))
        bounds = np.linspace(start, start + width, count + 1, dtype=int)
        words[i:j, 0], words[i:j, 1] = bounds[:-1], bounds[1:]
        i = j

    # If there was no gap, share time with neighbours without crossing track bounds.
    cursor = 0
    for i, (start, end) in enumerate(words):
        limit = duration - (len(words) - i - 1)
        start = min(max(cursor, start), limit - 1)
        cursor = min(max(start + 1, end), limit)
        words[i] = start, cursor
    return words
