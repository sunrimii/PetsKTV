from pathlib import Path
import re
from typing import Literal
from urllib.parse import parse_qs, urlsplit

from pydantic import BaseModel

from .tools import EXE, FFMPEG, TOOLS

VIDEO_ID = re.compile(r'[A-Za-z0-9_-]{11}')
PLAYLIST_ID = re.compile(r'[A-Za-z0-9_-]{10,100}')


class VideoInfo(BaseModel):
    title: str | None = None
    track: str | None = None
    artist: str | None = None
    uploader: str | None = None
    duration: float | None = None


def youtube_source(raw_url: str) -> tuple[Literal["video", "playlist"], str]:
    error = 'Enter a YouTube video or playlist URL.'
    try:
        url = urlsplit(raw_url.strip())
        host = url.hostname
    except ValueError as exc:
        raise ValueError(error) from exc
    if url.scheme not in ('https', 'http') or host not in (
            'youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com', 'youtu.be'):
        raise ValueError(error)
    query = parse_qs(url.query)
    path = url.path.strip('/').split('/')
    if host == 'youtu.be':
        video_id = path[0] if len(path) == 1 else ''
    elif path == ['watch']:
        video_id = query.get('v', [''])[0]
    elif len(path) == 2 and path[0] in ('shorts', 'live', 'embed'):
        video_id = path[1]
    else:
        video_id = ''
    if VIDEO_ID.fullmatch(video_id):
        return 'video', video_id
    playlist = query.get('list', [''])[0]
    if path in (['playlist'], ['watch']) and PLAYLIST_ID.fullmatch(playlist):
        return 'playlist', playlist
    raise ValueError(error)


def watch_url(video_id: str) -> str:
    return f'https://www.youtube.com/watch?v={video_id}'


def downloader():
    deno = TOOLS / f'deno{EXE}'
    return {
        'socket_timeout': 20, 'retries': 2, 'encoding': 'utf-8', 'quiet': True, 'noprogress': True,
        'js_runtimes': {'deno': {'path': str(deno)} if deno.is_file() else {}},
    }


def playlist_entries(playlist_id: str) -> tuple[str, dict[str, str]]:
    from yt_dlp import YoutubeDL

    with YoutubeDL({**downloader(), 'extract_flat': 'in_playlist', 'ignoreerrors': True}) as youtube:
        data = youtube.extract_info(f'https://www.youtube.com/playlist?list={playlist_id}', download=False) or {}
    entries = {}
    for item in data.get('entries', []):
        if item and VIDEO_ID.fullmatch(item.get('id') or ''):
            entries.setdefault(item['id'], item.get('title') or item['id'])
    if not entries:
        raise ValueError('No readable public videos were found in this playlist.')
    return data.get('title') or 'YouTube playlist', entries


def download(video_id: str, folder: Path) -> None:
    from yt_dlp import YoutubeDL

    options = {
        **downloader(), 'noplaylist': True, 'ffmpeg_location': str(FFMPEG.parent),
        'format': ('bv*[height<=1080][vcodec^=avc1]+ba[ext=m4a]/b[height<=1080][vcodec^=avc1]/'
                   'bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080][ext=mp4]/'
                   'bv*[height<=1080]+ba/b[height<=1080]'),
        'merge_output_format': 'mp4', 'writeinfojson': True, 'writethumbnail': True,
        'outtmpl': str(folder / 'input.%(ext)s'),
        'postprocessors': [
            {'key': 'FFmpegThumbnailsConvertor', 'format': 'jpg', 'when': 'before_dl'},
            {'key': 'FFmpegVideoRemuxer', 'preferedformat': 'mp4'},
        ],
    }
    with YoutubeDL(options) as youtube:
        youtube.extract_info(watch_url(video_id), download=True)
