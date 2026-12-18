from io import BytesIO

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel

from ..http import asset, require_write_request
from ..jobs.models import JobResponse, JobState
from ..jobs.repository import JobRepository
from .service import Library, MediaFile, SongView

COVER_LIMIT = 5 * 1024 * 1024


class JobView(JobResponse):
    poster: str | None = None


class LibraryView(BaseModel):
    songs: list[SongView]
    jobs: list[JobView]


class DeleteResult(BaseModel):
    deleted: bool


def cover_jpeg(upload: UploadFile) -> bytes:
    data = upload.file.read(COVER_LIMIT + 1)
    if len(data) > COVER_LIMIT:
        raise HTTPException(413, "Cover image must be 5 MB or smaller.")
    try:
        with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > 25_000_000:
                raise HTTPException(400, "Cover image dimensions are too large.")
            corrected = ImageOps.exif_transpose(image)
            corrected.thumbnail((960, 960))
            result = BytesIO()
            corrected.convert("RGB").save(result, format="JPEG", quality=88)
            return result.getvalue()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as error:
        raise HTTPException(400, "Choose a valid JPEG, PNG, or WebP image.") from error


def library_router(library: Library, jobs: JobRepository) -> APIRouter:
    router = APIRouter()
    write = [Depends(require_write_request)]

    @router.get("/api/library")
    def list_library() -> LibraryView:
        views = [
            JobView(
                **JobResponse.model_validate(job).model_dump(),
                poster=f"/media/{job.id}/poster.jpg" if library.file(job.id, MediaFile.POSTER).is_file() else None,
            )
            for job in jobs.active()
        ]
        return LibraryView(songs=[library.view(song) for song in library.songs()], jobs=views)

    @router.api_route("/media/{song_id}/{name}", methods=["GET", "HEAD"], include_in_schema=False)
    def media(song_id: str, name: MediaFile, request: Request, original: bool = False) -> Response:
        song = library.get(song_id)
        if name == MediaFile.POSTER and song is None:
            job = jobs.get(song_id)
            if job is not None and job.state != JobState.DELETED:
                return asset(library.file(song_id, name), "image/jpeg")
        if song is None:
            raise HTTPException(404, "Song not found.")
        if name == MediaFile.POSTER and song.cover_version and not original:
            cover = library.cover(song_id)
            if cover is not None:
                return Response(cover if request.method == "GET" else b"", media_type="image/jpeg", headers={
                    "Cache-Control": "no-store", "Content-Length": str(len(cover)),
                })
        if not library.available(song, name):
            raise HTTPException(404, "Media is not available.")
        return asset(library.file(song_id, name), "application/yaml" if name == MediaFile.LYRICS else None)

    @router.patch("/api/songs/{song_id}", dependencies=write)
    def edit_song(song_id: str, title: str = Form(max_length=150), artist: str = Form(default="", max_length=150),
                  poster: UploadFile | None = File(default=None), use_original: bool = Form(default=False)) -> SongView:
        if not title.strip():
            raise HTTPException(400, "Enter a song title.")
        if library.get(song_id) is None:
            raise HTTPException(404, "Song not found.")
        if use_original and (poster is not None or not library.file(song_id, MediaFile.POSTER).is_file()):
            raise HTTPException(400, "The original cover cannot be restored.")
        updated = library.edit(song_id, title.strip(), artist.strip(), cover_jpeg(poster) if poster else None, use_original)
        if updated is None:
            raise HTTPException(404, "Song not found.")
        return library.view(updated)

    @router.delete("/api/songs/{song_id}", dependencies=write)
    def delete_song(song_id: str) -> DeleteResult:
        try:
            deleted = library.delete(song_id)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        except OSError as error:
            raise HTTPException(409, "Media could not be moved. Close any players using it and try again.") from error
        if not deleted:
            raise HTTPException(404, "Song not found.")
        return DeleteResult(deleted=True)

    return router
