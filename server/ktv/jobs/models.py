from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from pydantic import BaseModel, ConfigDict
from sqlmodel import Field, SQLModel


class JobKind(StrEnum):
    VIDEO = "video"
    PLAYLIST = "playlist"


class JobState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_LYRICS = "awaiting_lyrics"
    READY = "ready"
    FAILED = "failed"
    DELETED = "deleted"


class AlignmentState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class Job(SQLModel, table=True):
    id: str = Field(default_factory=lambda: uuid4().hex, primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), index=True)
    title: str
    artist: str = ""
    source: str = Field(index=True)
    kind: JobKind
    state: JobState = JobState.QUEUED
    stage: str = "Queued"
    step: int = 0
    total: int
    generate_subtitles: bool = True
    separate_vocals: bool = True


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    artist: str
    kind: JobKind
    state: JobState
    stage: str
    step: int
    total: int
    generate_subtitles: bool
    separate_vocals: bool


class Song(SQLModel, table=True):
    id: str = Field(primary_key=True, foreign_key="job.id")
    title: str
    artist: str
    source: str
    complete: bool = False
    has_lyrics: bool = False
    cover_version: str | None = None
    alignment_state: AlignmentState | None = None
    alignment_version: str | None = None


class Cover(SQLModel, table=True):
    song_id: str = Field(primary_key=True, foreign_key="song.id")
    jpeg: bytes


class JobLog(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    job_id: str = Field(foreign_key="job.id", index=True)
    at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    message: str
    elapsed_ms: int | None = None


class LogScope(BaseModel):
    job_id: str
    title: str
    artist: str


class LogEntry(BaseModel):
    id: int | None
    scope: LogScope
    at: str
    message: str
    elapsed_ms: int | None
