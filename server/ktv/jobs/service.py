from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import traceback

from pydantic import ValidationError

from ..library.service import Library, MediaFile
from ..lyrics.store import read_lyrics
from ..processing.lyric_source import (
    LyricCandidate, LyricsUnavailable, lyric_candidates, plain_lyrics_document, selected_lyrics,
)
from ..processing.media import align_audio, extract_audio
from ..processing.pipeline import build_song, write_normalized_lyrics
from ..processing.youtube import VideoInfo, playlist_entries
from .models import AlignmentState, Job, JobKind, JobState
from .repository import ALIGNING_STATES, JobRepository

LOGGER = logging.getLogger(__name__)


class JobRunner:
    def __init__(self, repository: JobRepository, library: Library, notify: Callable[..., None]) -> None:
        self.repository, self.library, self.notify = repository, library, notify
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ktv-processing")
        self.preview_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ktv-preview")
        self.closing = False

    def shutdown(self) -> None:
        with self.library.lock:
            self.closing = True
            self.preview_worker.shutdown(wait=False, cancel_futures=True)
            self.worker.shutdown(wait=False, cancel_futures=True)

    def update(self, job_id: str, state: JobState, stage: str, step: int) -> Job:
        result = self.repository.update(job_id, state, stage, step)
        self.notify("library")
        return result

    def log(self, job_id: str, message: str, elapsed_ms: int | None = None) -> None:
        self.repository.log(job_id, message, elapsed_ms)
        self.notify("logs")

    def set_metadata(self, job_id: str, title: str, artist: str) -> None:
        self.repository.set_metadata(job_id, title, artist)
        self.notify("library")

    def enqueue(self, kind: JobKind, source: str, title: str | None = None, *,
                subtitles: bool = True, separate_vocals: bool | None = None, reuse_failed: bool = False) -> Job:
        with self.library.lock:
            existing = self.repository.find_source(kind, source, reuse_failed=reuse_failed)
            if existing is not None:
                return existing
            separate = subtitles if separate_vocals is None else separate_vocals
            job = Job(
                kind=kind, source=source, title=(title or ("YouTube playlist" if kind == JobKind.PLAYLIST else source))[:150],
                total=1 if kind == JobKind.PLAYLIST else 2 + 3 * subtitles + separate,
                generate_subtitles=subtitles, separate_vocals=separate,
            )
            job = self.repository.save(job, f"Queued YouTube {kind}: {source}")
            if not self.closing:
                self.preview_worker.submit(self.process, job.id, preview=True)
        self.notify("library", "logs")
        return job

    def retry(self, job_id: str) -> Job | None:
        with self.library.lock:
            job = self.repository.get(job_id)
            if job is None or job.state not in (JobState.FAILED, JobState.AWAITING_LYRICS):
                return None
            if self.repository.find_source(job.kind, job.source, exclude=job.id) is not None:
                return None
            job = self.update(job.id, JobState.QUEUED, "Queued for retry", job.step)
            self.log(job.id, "Retrying with existing completed outputs.")
            if not self.closing:
                if self.library.get(job.id) is None:
                    self.preview_worker.submit(self.process, job.id, preview=True)
                else:
                    self.worker.submit(self.process, job.id)
            return job

    def find_lyric_candidates(self, job_id: str, *, query: str = '') -> list[LyricCandidate] | None:
        job = self.repository.get(job_id)
        if job is None or job.state != JobState.AWAITING_LYRICS:
            return None
        info_path = self.library.root / job.id / "input.info.json"
        try:
            info = VideoInfo.model_validate_json(info_path.read_text(encoding="utf-8"))
        except (OSError, ValidationError, UnicodeError):
            info = VideoInfo(track=job.title, artist=job.artist)
        return lyric_candidates(info, lambda message: self.log(job_id, message), query=query)

    def choose_lyrics(self, job_id: str, candidate_id: int) -> Job | None:
        job = self.repository.get(job_id)
        if job is None or job.state != JobState.AWAITING_LYRICS:
            return None
        return self.supply_lyrics(job_id, selected_lyrics(candidate_id))

    def supply_lyrics(self, job_id: str, text: str) -> Job | None:
        text = text.strip()
        if not any(character.isalpha() for character in text):
            raise ValueError("Enter non-empty lyrics.")
        with self.library.lock:
            job = self.repository.get(job_id)
            if job is None or job.state != JobState.AWAITING_LYRICS:
                return None
            (self.library.root / job_id / "pasted-lyrics.txt").write_text(text, encoding="utf-8")
            job = self.update(job_id, JobState.QUEUED, "Lyrics received", job.step)
            if not self.closing:
                self.worker.submit(self.process, job_id)
            return job

    def process(self, job_id: str, *, preview: bool = False) -> None:
        job = self.repository.get(job_id)
        if job is None or job.state != JobState.QUEUED:
            return
        folder = self.library.root / job_id
        started = perf_counter()
        progress = job.step
        label = "Processing"
        stage_started = started

        def stage(step: int, name: str, tool: str | None = None) -> None:
            nonlocal progress, label, stage_started
            if label != "Processing":
                self.log(job_id, f"Finished: {label}", round((perf_counter() - stage_started) * 1000))
            progress, label, stage_started = step, name, perf_counter()
            self.update(job_id, JobState.RUNNING, name, step)
            self.log(job_id, f"Started: {name}" + (f" ({tool})" if tool else ""))

        prepare_only = preview and (job.generate_subtitles or job.separate_vocals)
        try:
            if job.kind == JobKind.PLAYLIST:
                stage(1, "Read YouTube playlist", "yt-dlp")
                title, entries = playlist_entries(job.source)
                self.set_metadata(job_id, title, "")
                for video_id, name in entries.items():
                    self.enqueue(JobKind.VIDEO, video_id, name, subtitles=job.generate_subtitles,
                                 separate_vocals=job.separate_vocals, reuse_failed=job.step > 0)
                self.update(job_id, JobState.READY, f"Scanned {len(entries)} videos", 1)
                return
            folder.mkdir(exist_ok=True)
            build_song(
                job.source, folder, stage, lambda title, artist: self.set_metadata(job_id, title, artist),
                lambda message: self.log(job_id, message), generate_subtitles=job.generate_subtitles,
                separate_vocals=job.separate_vocals, on_playable=lambda: self.library.publish(job_id),
                playback_only=prepare_only,
            )
            if prepare_only:
                self.update(job_id, JobState.QUEUED, "Video available; waiting for further processing", 1)
                with self.library.lock:
                    if not self.closing:
                        self.worker.submit(self.process, job_id)
                return
            self.library.publish(job_id, complete=True)
            self.clean_intermediates(job_id)
        except LyricsUnavailable as error:
            self.log(job_id, str(error))
            self.update(job_id, JobState.AWAITING_LYRICS, "Lyrics are required to continue", progress)
        except Exception:
            LOGGER.exception("Job %s failed", job_id)
            self.log(job_id, traceback.format_exc())
            self.update(job_id, JobState.FAILED, f"{label} failed; see log for details", progress)
        finally:
            self.log(job_id, "Processing pass ended.", round((perf_counter() - started) * 1000))

    def clean_intermediates(self, job_id: str) -> None:
        folder = self.library.root / job_id
        names = ("pasted-lyrics.txt", "source-lyrics.yaml", "normalized.yaml", ".pipeline-step", ".pipeline-step.tmp",
                 ".playback-ready", ".accompaniment-ready", "mix.wav", "htdemucs/mix/vocals.wav",
                 "htdemucs/mix/no_vocals.wav")
        for path in (*folder.glob("input.*"), *(folder / name for name in names)):
            try:
                path.unlink(missing_ok=True)
            except OSError as error:
                self.log(job_id, f"Could not remove temporary file {path.name}: {error}")

    def find_alignment_candidates(self, song_id: str, *, query: str = '') -> list[LyricCandidate] | None:
        song = self.library.get(song_id)
        if song is None or not self.library.can_realign(song):
            return None
        return lyric_candidates(VideoInfo(), lambda message: self.log(song_id, message),
                                query=query, saved_names=(song.title, song.artist))

    def queue_alignment(self, song_id: str, text: str) -> bool:
        text = text.strip()
        if not any(character.isalpha() for character in text):
            raise ValueError("Enter non-empty lyrics.")
        with self.library.lock:
            song = self.library.get(song_id)
            if (self.closing or song is None or not self.library.can_realign(song)
                    or song.alignment_state in ALIGNING_STATES):
                return False
            self.library.set_alignment(song_id, AlignmentState.QUEUED)
            self.worker.submit(self.realign, song_id, song.title, song.artist, text)
            return True

    def realign(self, song_id: str, title: str, artist: str, text: str) -> None:
        folder = self.library.root / song_id
        self.library.set_alignment(song_id, AlignmentState.RUNNING)
        self.log(song_id, "Regenerating subtitles from the newly supplied lyrics.")

        def log(message: str) -> None:
            self.log(song_id, message)

        try:
            with TemporaryDirectory(prefix=".realign-", dir=folder) as temporary:
                work = Path(temporary)
                replacement = work / "lyrics.yaml"
                write_normalized_lyrics(plain_lyrics_document(title, artist, text), work, log)
                guide = self.library.file(song_id, MediaFile.GUIDE)
                audio = work / "audio.wav"
                extract_audio(guide if guide.is_file() else self.library.file(song_id, MediaFile.VIDEO), audio, log)
                align_audio(work, audio, log)
                document, _ = read_lyrics(replacement)
                if not any(line.words for line in document.lines):
                    raise ValueError("Alignment did not produce any word timings.")
                with self.library.lock:
                    self.library.set_alignment(song_id, AlignmentState.DONE, replacement)
            log("Subtitle alignment complete.")
        except Exception:
            LOGGER.exception("Realignment failed for %s", song_id)
            log(traceback.format_exc())
            self.library.set_alignment(song_id, AlignmentState.FAILED)
