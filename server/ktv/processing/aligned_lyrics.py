"""Read lyrics and serialize model-independent line and word timings."""

import yaml


def source_lines(document):
    timed = [(line['text'].strip(), line.get('start_ms')) for line in document.get('lines', []) if line['text'].strip()]
    return timed or [(line.strip(), None) for line in (document.get('plain') or '').splitlines() if line.strip()]


def write_lyrics(path, metadata, lines, timings, frame_ms):
    result = []
    for (line, tokens), row in zip(lines, timings, strict=True):
        words = []
        for (original, _), (start, end) in zip(tokens, row, strict=True):
            words.append({'text': original, 'start_ms': round(start * frame_ms),
                          'end_ms': round(end * frame_ms)})
        result.append({'text': line, 'start_ms': words[0]['start_ms'],
                       'end_ms': words[-1]['end_ms'], 'words': words})
    lyrics = {'version': '1.0', 'metadata': metadata, 'lines': result}
    path.write_text(yaml.safe_dump(lyrics, allow_unicode=True, sort_keys=False), encoding='utf-8')
