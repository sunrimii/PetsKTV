from __future__ import annotations

from collections.abc import Callable, Sequence
from enum import StrEnum
from pathlib import Path
from _thread import LockType
from uuid import uuid4

from pydantic import BaseModel
from sqlmodel import Session, col, select

from ..jobs.models import AlignmentState, Cover, Job, JobLog, JobState, Song
from ..jobs.repository import ALIGNING_STATES, JobRepository


class MediaFile(StrEnum):
    VIDEO = "mv.mp4"
    ACCOMPANIMENT = "accompaniment.mp4"
    GUIDE = "guide.mp3"
    BACKING = "backing.mp3"
    ACCOMPANIMENT_AUDIO = "accompaniment.mp3"
    POSTER = "poster.jpg"
    LYRICS = "lyrics.yaml"


class SongView(BaseModel):
    id: str
    title: str
    artist: str
    source: str
    poster: str
    video: str
    original_poster: str
    accompaniment: str | None
    guide: str | None
    backing_audio: str | None
    lyrics: str | None
    offset: int = 0
    can_realign: bool
    alignment_state: AlignmentState | None
    preview: bool


class Library:
    def __init__(self, root: Path, repository: JobRepository, changed: Callable[..., None], lock: LockType) -> None:
        self.root = root
        self.repository = repository
        self.changed = changed
        self.lock = lock

    def songs(self) -> Sequence[Song]:
        with Session(self.repository.engine) as session:
            return session.exec(select(Song).join(Job).order_by(col(Job.created_at).desc())).all()

    def get(self, song_id: str) -> Song | None:
        with Session(self.repository.engine) as session:
            return session.get(Song, song_id)

    def publish(self, job_id: str, *, complete: bool = False) -> None:
        with Session(self.repository.engine) as session:
            job = self.repository.require(session, job_id)
            song = session.get(Song, job_id)
            if song is None:
                song = Song(id=job.id, title=job.title, artist=job.artist, source=job.source)
                session.add(song)
            if complete:
                song.complete = True
                song.has_lyrics = job.generate_subtitles and self.file(song.id, MediaFile.LYRICS).is_file()
                job.state, job.stage, job.step = JobState.READY, "Complete", job.total
            session.commit()
        self.changed("library")

    def file(self, song_id: str, media: MediaFile) -> Path:
        return self.root / song_id / media.value

    def available(self, song: Song, media: MediaFile) -> bool:
        if media == MediaFile.LYRICS and not song.has_lyrics:
            return False
        if media in (MediaFile.ACCOMPANIMENT, MediaFile.ACCOMPANIMENT_AUDIO, MediaFile.GUIDE):
            if not song.complete and not (self.root / song.id / ".accompaniment-ready").is_file():
                return False
        return self.file(song.id, media).is_file()

    def view(self, song: Song) -> SongView:
        base = f"/media/{song.id}"

        def url(media: MediaFile, version: str | None = None) -> str:
            suffix = f"?v={version}" if version else ""
            return f"{base}/{media.value}{suffix}"

        def optional(media: MediaFile, version: str | None = None) -> str | None:
            return url(media, version) if self.available(song, media) else None

        return SongView(
            id=song.id, title=song.title, artist=song.artist, source=song.source,
            poster=url(MediaFile.POSTER, song.cover_version), video=url(MediaFile.VIDEO),
            original_poster=f"{url(MediaFile.POSTER)}?original=1",
            accompaniment=optional(MediaFile.ACCOMPANIMENT), guide=optional(MediaFile.GUIDE),
            backing_audio=optional(MediaFile.ACCOMPANIMENT_AUDIO) or optional(MediaFile.BACKING),
            lyrics=optional(MediaFile.LYRICS, song.alignment_version), can_realign=self.can_realign(song),
            alignment_state=song.alignment_state, preview=not song.complete,
        )

    def can_realign(self, song: Song) -> bool:
        return song.complete and song.has_lyrics

    def cover(self, song_id: str) -> bytes | None:
        with Session(self.repository.engine) as session:
            cover = session.get(Cover, song_id)
            return cover.jpeg if cover else None

    def edit(self, song_id: str, title: str, artist: str, cover: bytes | None, original: bool) -> Song | None:
        with self.lock, Session(self.repository.engine, expire_on_commit=False) as session:
            song = session.get(Song, song_id)
            if song is None or not song.complete:
                return None
            song.title, song.artist = title, artist
            if cover is not None:
                session.merge(Cover(song_id=song_id, jpeg=cover))
                song.cover_version = uuid4().hex
            elif original:
                current = session.get(Cover, song_id)
                if current is not None:
                    session.delete(current)
                song.cover_version = None
            session.add(JobLog(job_id=song_id, message="Updated song details."))
            session.commit()
        self.changed("library", "logs")
        return song

    def delete(self, song_id: str) -> bool:
        with self.lock, Session(self.repository.engine) as session:
            song = session.get(Song, song_id)
            if song is None or not song.complete:
                return False
            if song.alignment_state in ALIGNING_STATES:
                raise ValueError("Wait for subtitle alignment to finish before deleting this song.")
            folder = self.root / song_id
            destination = self.root / ".trash" / song_id
            moved = folder.is_dir()
            if moved:
                destination.parent.mkdir(exist_ok=True)
                folder.rename(destination)
            try:
                cover = session.get(Cover, song_id)
                if cover is not None:
                    session.delete(cover)
                    session.flush()
                session.delete(song)
                job = self.repository.require(session, song_id)
                job.state, job.stage = JobState.DELETED, "Moved to trash"
                session.add(JobLog(job_id=song_id, message="Removed song from the library."))
                session.commit()
            except Exception:
                if moved:
                    destination.rename(folder)
                raise
        self.changed("library", "logs")
        return True

    def set_alignment(self, song_id: str, state: AlignmentState, replacement: Path | None = None) -> None:
        with Session(self.repository.engine) as session:
            song = session.get(Song, song_id)
            if song is None:
                raise LookupError("Song not found.")
            song.alignment_state = state
            if replacement is not None:
                replacement.replace(self.file(song_id, MediaFile.LYRICS))
                song.alignment_version = uuid4().hex
            session.commit()
        self.changed("library")
