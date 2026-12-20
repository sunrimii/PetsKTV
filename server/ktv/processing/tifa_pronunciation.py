"""Score complete pronunciations using the TIFA masked-phone head."""

from collections import Counter
from itertools import groupby

import numpy as np


MASK, SPACE = 1, 2


def edit_columns(reference: list[int], reading: tuple[int, ...]) -> list[tuple[int, int]]:
    """Align a reading to a profile, using 0 for an inserted gap."""
    height, width = len(reference), len(reading)
    costs = np.zeros((height + 1, width + 1), dtype=np.int32)
    costs[:, 0] = np.arange(height + 1)
    costs[0, :] = np.arange(width + 1)
    for i, base_phone in enumerate(reference, 1):
        for j, new_phone in enumerate(reading, 1):
            costs[i, j] = min(costs[i - 1, j - 1] + (base_phone != new_phone),
                              costs[i - 1, j] + 1, costs[i, j - 1] + 1)
    columns = []
    i, j = height, width
    while i or j:
        if i and j and costs[i, j] == costs[i - 1, j - 1] + (reference[i - 1] != reading[j - 1]):
            columns.append((reference[i - 1], reading[j - 1]))
            i -= 1
            j -= 1
        elif i and costs[i, j] == costs[i - 1, j] + 1:
            columns.append((reference[i - 1], 0))
            i -= 1
        else:
            columns.append((0, reading[j - 1]))
            j -= 1
    return columns[::-1]


def profile(readings: list[tuple[int, ...]]) -> list[tuple[int, ...]]:
    """Keep common phones visible even when an alternative contains an indel."""
    columns = [(phone,) for phone in readings[0]]
    for index, reading in enumerate(readings[1:], 1):
        consensus = [Counter(phone for phone in column if phone).most_common(1)[0][0] for column in columns]
        existing = iter(columns)
        columns = [(next(existing) if base else (0,) * index) + (phone,)
                   for base, phone in edit_columns(consensus, reading)]
    return columns


def masked_transcript(words: list[list[tuple[int, ...]]]):
    """Build the model input and map each candidate's fragments to MASK runs."""
    tokens: list[int] = []
    segments: list[tuple[int, int]] = [(0, 0)]
    fragments = []
    capacity = 0
    for readings in words:
        word = []
        columns = profile(readings)
        capacity += len(columns)
        for shared, region in groupby(columns, key=lambda column: len(set(column)) == 1):
            if shared:
                tokens.extend(column[0] for column in region)
                continue
            alternatives = [tuple(phone for phone in row if phone) for row in zip(*region)]
            length = max(map(len, alternatives))
            if tokens and tokens[-1] == MASK:
                start, size = segments[-1]
                segments[-1] = (start, size + length)
            else:
                segments.append((len(tokens), length))
            tokens.extend([MASK] * length)
            word.append((len(segments) - 1, alternatives))
        fragments.append(word)
    return tokens, segments, fragments, capacity


def best_readings(scores: np.ndarray, segments, fragments, counts: list[int]) -> list[int]:
    """Choose whole readings while sharing contiguous masked slots across word boundaries."""
    space_tails = [
        np.append(scores[start:start + size, SPACE][::-1].cumsum()[::-1], 0)
        for start, size in segments
    ]
    results = {(0, 0): (0.0, ())}
    positions = np.arange(len(scores))
    for pieces, count in zip(fragments, counts):
        following = {}
        for (segment, used), (score, choices) in results.items():
            for candidate in range(count):
                current, offset, total = segment, used, score
                for next_segment, alternatives in pieces:
                    if next_segment != current:
                        total += float(space_tails[current][offset])
                        current, offset = next_segment, 0
                    phones = alternatives[candidate]
                    start, size = segments[current]
                    end = offset + len(phones)
                    if end > size:
                        break
                    total += float(scores[positions[start + offset:start + end], phones].sum())
                    offset = end
                else:
                    state = (current, offset)
                    choice = choices + (candidate,)
                    previous = following.get(state)
                    if previous is None or (-total, choice) < (-previous[0], previous[1]):
                        following[state] = (total, choice)
        results = following
    return list(min(
        (-(score + float(space_tails[segment][used])), choices)
        for (segment, used), (score, choices) in results.items()
    )[1])
