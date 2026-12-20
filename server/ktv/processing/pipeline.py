"""Prepare playable media and then enhance it with vocals and subtitles."""

from collections.abc import Callable
from pathlib import Path

import yaml

from .normalize import clean
from .lyric_source import source_lyrics
from .media import align_audio, extract_audio, finish_media, make_accompaniment, make_mp3, separate_audio, torch_device
from .youtube import VideoInfo, download, watch_url

def build_song(
    video_id: str, folder: Path, stage: Callable[[int, str, str | None], None],
    metadata: Callable[[str, str], None], log: Callable[[str], None], *,
    generate_subtitles: bool = True, separate_vocals: bool | None = None,
    on_playable: Callable[[], None] | None = None, playback_only: bool = False,
) -> None:
    if separate_vocals is None:
        separate_vocals = generate_subtitles
    checkpoint = folder / '.pipeline-step'
    try:
        completed = int(checkpoint.read_text())
    except (OSError, ValueError):
        completed = 0

    def mark(step: int) -> None:
        temporary = checkpoint.with_suffix('.tmp')
        temporary.write_text(str(step))
        temporary.replace(checkpoint)

    def run(step: int, label: str, tool: str | None, outputs: tuple[Path, ...], action: Callable[[], None]) -> None:
        nonlocal completed
        if step <= completed and all(path.is_file() and path.stat().st_size > 0 for path in outputs):
            log(f'Resuming after completed step: {label}')
            return
        if step <= completed:
            completed = step - 1
            mark(completed)
        stage(step, label, tool)
        action()
        if not all(path.is_file() and path.stat().st_size > 0 for path in outputs):
            raise ValueError(f'{label} did not produce all required files.')
        mark(step)

    pasted = folder / 'pasted-lyrics.txt'
    input_video = folder / 'input.mp4'
    info_file = folder / 'input.info.json'
    raw = folder / 'source-lyrics.yaml'
    normalized = folder / 'normalized.yaml'
    vocals = folder / 'htdemucs/mix/vocals.wav'
    accompaniment = folder / 'htdemucs/mix/no_vocals.wav'

    def download_video() -> None:
        # An older job waiting for pasted lyrics already completed the download.
        if generate_subtitles and pasted.is_file() and input_video.is_file() and info_file.is_file():
            return
        log(f'Source: {watch_url(video_id)}')
        download(video_id, folder)
        if (folder / 'input.jpg').is_file():
            (folder / 'input.jpg').replace(folder / 'poster.jpg')

    run(1, 'Download video and cover', 'yt-dlp', (input_video, info_file), download_video)
    info = VideoInfo.model_validate_json(info_file.read_text(encoding='utf-8'))
    # Show the source metadata while the video becomes playable, without guessing.
    name, artist = info.track or info.title or video_id, info.artist or ''
    log(f'Video: {name} — {artist or "unknown"}; duration: {info.duration or "unknown"} seconds')
    metadata(name, artist)

    preview = folder / '.playback-ready'
    base = ('mv.mp4', 'poster.jpg', 'backing.mp3')
    if not preview.is_file() or not all((folder / name).is_file() and (folder / name).stat().st_size for name in base):
        stage(1, 'Prepare original video for playback', 'FFmpeg')
        finish_media(folder, log)
        make_mp3(folder / 'mv.mp4', folder / 'backing.mp3')
        if not all((folder / name).is_file() and (folder / name).stat().st_size for name in base):
            raise ValueError('No playable original video was produced.')
        preview.touch()
    if on_playable is not None:
        on_playable()
    if playback_only:
        return

    step = 2
    accompaniment_files = ('accompaniment.mp4', 'accompaniment.mp3', 'guide.mp3')
    if separate_vocals:
        run(step, 'Separate vocals', 'Audio Separator', (vocals, accompaniment),
            lambda: separate_audio(input_video, folder, log, torch_device()))
        separated = folder / '.accompaniment-ready'
        outputs = [folder / name for name in accompaniment_files]
        if not separated.is_file() or not all(path.is_file() and path.stat().st_size for path in outputs):
            stage(step, 'Prepare accompaniment and guide audio', 'FFmpeg')
            make_accompaniment(folder / 'mv.mp4', accompaniment, folder / 'accompaniment.mp4')
            make_mp3(vocals, folder / 'guide.mp3')
            make_mp3(folder / 'accompaniment.mp4', folder / 'accompaniment.mp3')
            if not all(path.is_file() and path.stat().st_size for path in outputs):
                raise ValueError('Accompaniment or guide audio is missing.')
            separated.touch()
        if on_playable is not None:
            on_playable()
        step += 1
    if generate_subtitles:
        def find_lyrics() -> None:
            document = source_lyrics(info, pasted, log)
            raw.write_text(yaml.safe_dump(document, allow_unicode=True, sort_keys=False), encoding='utf-8')

        def normalize_lyrics() -> None:
            document = yaml.safe_load(raw.read_text(encoding='utf-8'))
            write_normalized_lyrics(document, folder, log)

        label, tool = ('Read pasted lyrics', None) if pasted.is_file() else ('Find lyrics', 'LRCLIB')
        run(step, label, tool, (raw,), find_lyrics)
        original_metadata = yaml.safe_load(raw.read_text(encoding='utf-8'))['metadata']
        metadata(info.track or info.title or original_metadata['title'] or name,
                 artist or original_metadata['artist'])
        run(step + 1, 'Normalize lyrics', None, (normalized,), normalize_lyrics)
        step += 2

    if generate_subtitles:
        def align_track() -> None:
            source = vocals
            if not separate_vocals:
                # Honor previously submitted jobs that explicitly requested the original audio.
                source = folder / 'mix.wav'
                extract_audio(input_video, source, log)
            align_audio(folder, source, log)

        run(step, 'Align words', "TIFA 1.0", (folder / 'lyrics.yaml',), align_track)
        step += 1

    outputs = base + (accompaniment_files if separate_vocals else ())
    run(step, 'Verify playback files', None, tuple(folder / name for name in outputs), lambda: None)


def write_normalized_lyrics(document: dict, folder: Path, log: Callable[[str], None]) -> None:
    removed = clean(document)
    log(f'Normalization removed {removed} non-lyric lines')
    normalized = folder / 'normalized.yaml'
    normalized.write_text(yaml.safe_dump(document, allow_unicode=True, sort_keys=False), encoding='utf-8')
