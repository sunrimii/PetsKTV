from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..http import require_write_request
from ..jobs.repository import ALIGNING_STATES
from ..jobs.service import JobRunner
from ..library.service import Library, MediaFile
from ..processing.lyric_source import LyricCandidate, LyricsUnavailable
from .store import LyricsView, Revision, TimingEdit, lyrics_editor_data, save_timings


class AlignmentResult(BaseModel):
    state: Literal["queued"] = "queued"


class AlignmentLyrics(BaseModel):
    text: str = Field(max_length=30_000)


def lyrics_router(library: Library, runner: JobRunner) -> APIRouter:
    router = APIRouter(prefix="/api/songs/{song_id}/lyrics")
    write = [Depends(require_write_request)]

    def editable_file(song_id: str, *, changing: bool = False) -> Path:
        song = library.get(song_id)
        if song is None or not song.has_lyrics:
            raise HTTPException(404, "Editable subtitles not found.")
        if changing and song.alignment_state in ALIGNING_STATES:
            raise HTTPException(409, "Wait for subtitle alignment to finish before saving.")
        return library.file(song_id, MediaFile.LYRICS)

    @router.get("")
    def get_lyrics(song_id: str) -> LyricsView:
        return lyrics_editor_data(editable_file(song_id))

    @router.patch("", dependencies=write)
    def patch_lyrics(song_id: str, edit: TimingEdit) -> Revision:
        with library.lock:
            return save_timings(editable_file(song_id, changing=True), edit)

    @router.get("/candidates")
    def candidates(song_id: str, q: str = Query(default='', max_length=200)) -> list[LyricCandidate]:
        try:
            results = runner.find_alignment_candidates(song_id, query=q)
        except LyricsUnavailable as error:
            raise HTTPException(502, str(error)) from error
        if results is None:
            raise HTTPException(404, "Editable subtitles not found.")
        return results

    @router.post("/realign", status_code=202, dependencies=write)
    def realign(song_id: str, lyrics: AlignmentLyrics) -> AlignmentResult:
        try:
            queued = runner.queue_alignment(song_id, lyrics.text)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        if not queued:
            raise HTTPException(409, "Subtitles cannot be realigned in their current state.")
        return AlignmentResult()

    return router
