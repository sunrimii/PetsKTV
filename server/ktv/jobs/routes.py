from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel, Field

from ..http import require_write_request
from ..processing.lyric_source import LyricCandidate, LyricsUnavailable, selected_lyrics
from ..processing.youtube import youtube_source
from .models import JobKind, JobResponse, LogEntry
from .service import JobRunner


class SourceRequest(BaseModel):
    url: str = Field(max_length=4096)
    generate_subtitles: bool = True


class PastedLyrics(BaseModel):
    text: str = Field(max_length=30_000)


class LyricsSelection(BaseModel):
    id: int = Field(gt=0)


class LyricsPreview(BaseModel):
    text: str


class LogPage(BaseModel):
    entries: list[LogEntry]


def jobs_router(runner: JobRunner) -> APIRouter:
    router = APIRouter()
    write = [Depends(require_write_request)]

    @router.get("/api/job-logs")
    def logs(job_id: str | None = None, before: int | None = None, after: int | None = None) -> LogPage:
        return LogPage(entries=runner.repository.logs(job_id, before, after))

    @router.delete("/api/job-logs", status_code=204, dependencies=write)
    def clear_logs(job_id: str | None = None) -> None:
        runner.repository.clear_logs(job_id)
        runner.notify("logs-cleared")

    @router.post("/api/jobs", status_code=202, dependencies=write)
    def submit_source(source: SourceRequest) -> JobResponse:
        try:
            kind, source_id = youtube_source(source.url)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        return JobResponse.model_validate(runner.enqueue(
            JobKind(kind), source_id, subtitles=source.generate_subtitles,
        ))

    @router.post("/api/jobs/{job_id}/retry", status_code=202, dependencies=write)
    def retry(job_id: str) -> JobResponse:
        job = runner.retry(job_id)
        if job is None:
            raise HTTPException(409, "This job cannot be retried in its current state.")
        return JobResponse.model_validate(job)

    @router.get("/api/jobs/{job_id}/lyric-candidates")
    def find_lyric_candidates(job_id: str, q: str = Query(default='', max_length=200)) -> list[LyricCandidate]:
        try:
            candidates = runner.find_lyric_candidates(job_id, query=q)
        except LyricsUnavailable as error:
            raise HTTPException(502, str(error)) from error
        if candidates is None:
            raise HTTPException(409, "This job is not waiting for lyrics.")
        return candidates

    @router.get("/api/lyrics/candidates/{candidate_id}")
    def preview_lyrics(candidate_id: int = Path(gt=0)) -> LyricsPreview:
        try:
            return LyricsPreview(text=selected_lyrics(candidate_id))
        except LyricsUnavailable as error:
            raise HTTPException(502, str(error)) from error

    @router.post("/api/jobs/{job_id}/lyric-selection", status_code=202, dependencies=write)
    def choose_lyrics(job_id: str, selection: LyricsSelection) -> JobResponse:
        try:
            job = runner.choose_lyrics(job_id, selection.id)
        except LyricsUnavailable as error:
            raise HTTPException(502, str(error)) from error
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        if job is None:
            raise HTTPException(409, "This job is not waiting for lyrics.")
        return JobResponse.model_validate(job)

    @router.post("/api/jobs/{job_id}/lyrics", status_code=202, dependencies=write)
    def supply_lyrics(job_id: str, lyrics: PastedLyrics) -> JobResponse:
        try:
            job = runner.supply_lyrics(job_id, lyrics.text)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        if job is None:
            raise HTTPException(409, "This job is not waiting for lyrics.")
        return JobResponse.model_validate(job)

    return router
