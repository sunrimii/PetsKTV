"""Monotonic, full-track phoneme alignment for PetsKTV."""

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


def word_timings(spans, groups: list[bool], owners: list[int], duration_ms: int, frame_ms: int) -> list[tuple[int, int]]:
    # Match the previous preserve behavior: place skipped phones at the edges
    # of the first allowed silence gap, then aggregate by original lyric token.
    intervals = []
    index = 0
    while index < len(spans):
        start, end = (int(frame) * frame_ms for frame in spans[index])
        left = intervals[-1][1] if intervals else 0
        if end > start:
            start = max(start, left)
            intervals.append((start, max(start + 1, end)))
            index += 1
            continue
        stop = index + 1
        while stop < len(spans) and spans[stop, 0] == spans[stop, 1]:
            stop += 1
        right = int(spans[stop, 0]) * frame_ms if stop < len(spans) else duration_ms
        split = next((i for i in range(index, stop + 1) if groups[i]), stop)
        left_count = split - index
        right_start = max(left + left_count, right - (stop - split))
        starts = list(range(left, left + left_count)) + list(range(right_start, right_start + stop - split))
        intervals.extend((start, start + 1) for start in starts)
        index = stop

    timings = []
    start = 0
    while start < len(owners):
        end = start + 1
        while end < len(owners) and owners[end] == owners[start]:
            end += 1
        timings.append((intervals[start][0], intervals[end - 1][1]))
        start = end
    if timings[-1][1] > duration_ms:
        raise ValueError('TIFA returned timing outside the track.')
    return timings
