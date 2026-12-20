from collections.abc import Callable
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from pydantic import BaseModel, Field, ValidationError

import yaml

from .youtube import VideoInfo

CJK_TITLE = re.compile(r'[\u3400-\u9fff][\u3400-\u9fff·・ ]*')
TITLE_SUFFIX = re.compile(r'\s*[\[(（]|\s+official\b|\s+music video\b|\s+mv\b', re.I)


class LyricsUnavailable(ValueError):
    """A downloaded video is ready for user-supplied lyrics."""


class LyricMatch(BaseModel):
    id: int | None = None
    title: str = Field(validation_alias="trackName")
    artist: str | None = Field(default=None, validation_alias="artistName")
    duration: float | None = None
    instrumental: bool = False
    lyricsfile: str | None = None
    synced_lyrics: str | None = Field(default=None, validation_alias="syncedLyrics")
    plain_lyrics: str | None = Field(default=None, validation_alias="plainLyrics")


def norm(text: str) -> str:
    return ''.join(char for char in unicodedata.normalize('NFKC', str(text)).casefold() if char.isalnum())


def aliases(text: str) -> set[str]:
    compact = norm(text)
    chinese = CJK_TITLE.search(text)
    return {value for value in (compact, norm(chinese[0]) if chinese else '') if value}


def title_without_suffix(text: str) -> str:
    return TITLE_SUFFIX.split(text, maxsplit=1)[0].strip()


def resolve_music_names(info: VideoInfo, log: Callable[[str], None]) -> tuple[str, str]:
    title = (info.track or '').strip() or title_without_suffix(info.title or '')
    artist = (info.artist or '').strip()
    if not artist and (info.uploader or '').endswith(' - Topic'):
        artist = info.uploader.removesuffix(' - Topic').strip()
    if not title:
        raise LyricsUnavailable('No searchable song title was found. Search manually or paste the lyrics.')
    log(f'Lyrics lookup metadata: {title} — {artist or "unknown artist"}')
    return title, artist


class LyricCandidate(BaseModel):
    id: int
    title: str
    artist: str | None
    duration: float | None
    text: str


def request_lrclib(path: str) -> object:
    request = Request(f'https://lrclib.net/api{path}', headers={'User-Agent': 'KTV Local/1.0 (LRCLIB client)'})
    try:
        with urlopen(request, timeout=20) as reply:
            return json.load(reply)
    except (OSError, ValueError) as error:
        raise LyricsUnavailable('LRCLIB could not be reached or returned an invalid response.') from error


def search_lyrics(title: str, artist: str, log: Callable[[str], None], *, query: str = '') -> list[LyricMatch]:
    queries = ([{'q': query}] if query else
               ([{'track_name': title, 'artist_name': artist}] if title and artist else []) +
               ([{'track_name': title}] if title else []))
    candidates: list[LyricMatch] = []
    for parameters in queries:
        log(f'LRCLIB search: {parameters}')
        results = request_lrclib(f'/search?{urlencode(parameters)}')
        if not isinstance(results, list):
            raise LyricsUnavailable("LRCLIB returned an unexpected response. Paste the lyrics to continue.")
        log(f"LRCLIB returned {len(results)} candidates")
        for result in results:
            try:
                candidates.append(LyricMatch.model_validate(result))
            except ValidationError:
                continue
    return candidates


def lyric_candidates(info: VideoInfo, log: Callable[[str], None], *, query: str = '',
                     saved_names: tuple[str, str] | None = None) -> list[LyricCandidate]:
    query = query.strip()
    title, artist = saved_names or (('', '') if query else resolve_music_names(info, log))
    title_names, artist_names = aliases(title), aliases(artist)

    def rank(row: LyricMatch) -> tuple[bool, bool, float]:
        return (
            not bool(title_names.intersection(aliases(title_without_suffix(row.title)))),
            not bool(artist_names.intersection(aliases(row.artist or ''))),
            abs(row.duration - info.duration) if row.duration is not None and info.duration is not None else float('inf'),
        )

    choices: dict[int, LyricCandidate] = {}
    rows = search_lyrics(title, artist, log, query=query)
    for row in sorted(rows, key=rank):
        if row.id is None or row.id in choices or row.instrumental:
            continue
        text = lyric_text(row)
        if text:
            choices[row.id] = LyricCandidate(id=row.id, title=row.title, artist=row.artist,
                                             duration=row.duration, text=text)
    return list(choices.values())


def lyric_text(row: LyricMatch) -> str:
    if row.plain_lyrics and row.plain_lyrics.strip():
        return row.plain_lyrics.strip()
    if row.synced_lyrics and row.synced_lyrics.strip():
        lines = [re.sub(r'^\s*(?:\[\d+:\d+(?:[.:]\d+)?\]\s*)+', '', line).strip()
                 for line in row.synced_lyrics.splitlines() if re.match(r'^\s*\[\d+:', line)]
        if any(lines):
            return '\n'.join(lines).strip()
    if row.lyricsfile:
        try:
            document = yaml.safe_load(row.lyricsfile)
        except yaml.YAMLError:
            return ''
        if isinstance(document, dict):
            plain = document.get('plain')
            if isinstance(plain, str) and plain.strip():
                return plain.strip()
            lines = document.get('lines')
            if isinstance(lines, list):
                return '\n'.join(line['text'].strip() for line in lines
                                 if isinstance(line, dict) and isinstance(line.get('text'), str)).strip()
    return ''


def selected_lyrics(candidate_id: int) -> str:
    try:
        row = LyricMatch.model_validate(request_lrclib(f'/get/{candidate_id}'))
    except ValidationError as error:
        raise LyricsUnavailable('LRCLIB did not return the selected lyrics.') from error
    text = lyric_text(row)
    if row.instrumental or not text:
        raise LyricsUnavailable('The selected result does not contain usable lyrics.')
    return text


def lookup_lyrics(info: VideoInfo, log: Callable[[str], None]) -> dict:
    title, artist = resolve_music_names(info, log)
    title_names = aliases(title)
    artist_names = aliases(artist)
    duration = info.duration or 0
    if not title_names:
        raise LyricsUnavailable('No searchable title was found. Paste the lyrics to continue.')
    candidates = search_lyrics(title, artist, log)
    matches: list[tuple[bool, float, LyricMatch]] = []
    for row in candidates:
        if row.instrumental or not title_names.intersection(aliases(title_without_suffix(row.title))):
            continue
        if not (row.lyricsfile or row.synced_lyrics or row.plain_lyrics):
            continue
        artist_match = bool(artist_names.intersection(aliases((row.artist or ''))))
        distance = abs((row.duration or duration) - duration)
        matches.append((artist_match, distance, row))
    if not matches:
        raise LyricsUnavailable(f'LRCLIB found no lyrics for {title!r}.')
    matches.sort(key=lambda item: (-int(item[0]), item[1], not item[2].synced_lyrics))
    matched_artist, distance, row = matches[0]
    log(f'Best LRCLIB match: {row.title} — {row.artist or "unknown"}'
        f' (ID {row.id or "unknown"}; artist {"matched" if matched_artist else "mismatch"}; duration difference {distance:.1f}s)')
    if not matched_artist and (distance > 15 or len({norm(item[2].artist or "") for item in matches
                                                     if item[1] <= distance + 6}) > 1):
        raise LyricsUnavailable(f'LRCLIB found {title!r}, but the artist or version could not be confirmed.')
    try:
        document = yaml.safe_load(row.lyricsfile) if row.lyricsfile else {}
    except yaml.YAMLError:
        document = {}
    if not isinstance(document, dict) or document.get('version') != '1.0':
        document = {'version': '1.0', 'metadata': {}, 'lines': [], 'plain': row.plain_lyrics or ''}
        for line in (row.synced_lyrics or '').splitlines():
            stamps = list(re.finditer(r'\[(\d+):(\d+(?:\.\d+)?)\]', line))
            if stamps:
                text = line[stamps[-1].end():].strip()
                for stamp in stamps:
                    start = round((int(stamp[1]) * 60 + float(stamp[2])) * 1000)
                    document['lines'].append({'text': text, 'start_ms': start})
        document['lines'].sort(key=lambda line: line['start_ms'])
    if not isinstance(document.get('metadata'), dict):
        document['metadata'] = {}
    document['metadata'].update(title=info.track or info.title or row.title,
                                artist=info.artist or row.artist or artist)
    return document


def source_lyrics(info: VideoInfo, pasted: Path, log: Callable[[str], None]) -> dict:
    if pasted.is_file():
        try:
            name, artist = resolve_music_names(info, log)
        except LyricsUnavailable:
            name, artist = info.track or info.title or '', info.artist or ''
        return plain_lyrics_document(name, artist, pasted.read_text(encoding='utf-8'))
    document = lookup_lyrics(info, log)
    if not (any(row.get('text', '').strip() for row in document.get('lines', []))
            or (document.get('plain') or '').strip()):
        raise LyricsUnavailable('LRCLIB has no usable lyrics. Paste the lyrics to continue.')
    return document


def plain_lyrics_document(title: str, artist: str, text: str) -> dict:
    return {'version': '1.0', 'metadata': {'title': title, 'artist': artist}, 'plain': text}
